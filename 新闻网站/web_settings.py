from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import json
import marshal
import os
import signal
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Any

import xlsx_source_test
import runtime_paths
from country_config import (
    DEFAULT_COUNTRY_CODE,
    get_country_config,
    normalize_country_code,
    resolve_project_path,
)


BASE_DIR = Path(__file__).resolve().parent
APP_SETTINGS_PATH = runtime_paths.app_settings_path()
SETTINGS_SECRET_PREFIX = 'enc-v1:'
SURVEY_API_SETTING_FIELDS = ('survey_api_url', 'survey_api_key', 'survey_api_model')
EMAIL_SETTING_SECRET_FIELDS = ('password',)
EMAIL_SETTING_PROVIDERS = {'office365', 'gmail', 'qq', 'netease163', 'aliyun', 'custom'}
DEFAULT_EMAIL_TEMPLATES = {
    'password_code': {
        'enabled': True,
        'name': '忘记密码验证码',
        'subject': '【{{site_name}}】您的验证码是 {{code}}',
        'body': (
            '您好，{{username}}：\n\n'
            '您正在进行密码重置操作，您的验证码是：\n\n'
            '{{code}}\n\n'
            '验证码有效期为 {{expire_minutes}} 分钟，请尽快完成验证。\n\n'
            '如果这不是您的操作，请忽略此邮件。'
        ),
    },
    'task_complete': {
        'enabled': True,
        'name': '任务完成通知',
        'subject': '【Kantar Insight Engine】任务「{{task_name}}」已完成',
        'body': (
            'KANTAR\nInsight Engine\n\n'
            '您好，{{username}}：\n\n'
            '您的任务「{{task_name}}」已于 {{date}} {{time}} 完成。\n\n'
            '任务摘要：\n\n'
            '任务状态：{{status}}\n监测国家：{{country}}\n覆盖品牌：{{brand_count}} 个\n新闻数量：{{news_count}} 条\n'
            '系统已完成新闻抓取、筛选与结果整理。\n\n'
            '点击下方链接查看完整结果：\n\n{{download_url}}\n\n感谢使用 Kantar Insight Engine。'
        ),
    },
    'scheduled_task': {
        'enabled': True,
        'name': '定时任务执行通知',
        'subject': '【Kantar Insight Engine】定时任务「{{task_name}}」执行完成',
        'body': (
            'KANTAR\nInsight Engine\n\n'
            '您好，{{username}}：\n\n'
            '您设置的定时任务「{{task_name}}」已于 {{date}} {{time}} 自动执行完成。\n\n'
            '任务摘要：\n\n'
            '任务状态：{{status}}\n监测国家：{{country}}\n覆盖品牌：{{brand_count}} 个\n新闻数量：{{news_count}} 条\n\n'
            '系统已按照您设置的定时规则完成新闻抓取、筛选与结果整理。\n\n'
            '点击下方链接查看完整结果：\n\n{{download_url}}\n\n感谢使用 Kantar Insight Engine。'
        ),
    },
    'task_failed': {
        'enabled': True,
        'name': '任务失败通知',
        'subject': '【Kantar Insight Engine】任务「{{task_name}}」执行失败',
        'body': (
            'KANTAR\nInsight Engine\n\n'
            '您好，{{username}}：\n\n'
            '您的任务「{{task_name}}」于 {{date}} {{time}} 执行失败。\n\n'
            '任务摘要：\n\n'
            '任务状态：{{status}}\n监测国家：{{country}}\n覆盖品牌：{{brand_count}} 个\n新闻数量：{{news_count}} 条\n\n'
            '系统未能完成本次新闻抓取、筛选与结果整理。\n\n'
            '请登录 Kantar Insight Engine 查看任务详情，检查任务配置或重新执行任务。\n\n'
            '如果问题持续出现，请联系管理员协助排查。\n\n'
            '感谢使用 Kantar Insight Engine。'
        ),
    },
}
CONFIG_PREVIOUS_FIELD_MAP = {
    'related_news_search_keywords': 'related_news_search_keywords_previous',
    'report_search_keywords': 'report_search_keywords_previous',
    'survey_system_prompt': 'survey_system_prompt_previous',
}


def app_secret_dir() -> Path:
    if runtime_paths.data_dir_enabled():
        return runtime_paths.get_data_dir()
    if os.name == 'nt':
        root = Path(os.environ.get('APPDATA') or (Path.home() / 'AppData' / 'Roaming'))
        generic_dir = root / 'market_news_catch_auto'
        legacy_dir = root / 'japan_news_catch_auto'
        return legacy_dir if legacy_dir.exists() else generic_dir
    xdg_root = os.environ.get('XDG_CONFIG_HOME')
    if xdg_root:
        generic_dir = Path(xdg_root) / 'market_news_catch_auto'
        legacy_dir = Path(xdg_root) / 'japan_news_catch_auto'
        return legacy_dir if legacy_dir.exists() else generic_dir
    generic_dir = Path.home() / '.config' / 'market_news_catch_auto'
    legacy_dir = Path.home() / '.config' / 'japan_news_catch_auto'
    return legacy_dir if legacy_dir.exists() else generic_dir


APP_SECRET_PATH = runtime_paths.app_secret_path()


def normalize_country_request(value: Any) -> str:
    return normalize_country_code(str(value or '').strip())


def country_path(country_code: str, key: str) -> Path:
    return runtime_paths.runtime_project_path(str(get_country_config(country_code)[key]), copy_from_template=True)


def output_dir_matches_country(path: Path, country_code: str) -> bool:
    if not path.is_dir():
        return False
    name = path.name
    country_config = get_country_config(country_code)
    slug = str(country_config['output_slug'])
    if name.startswith(f'{slug}_'):
        return True
    legacy_prefixes = country_config.get('legacy_output_prefixes') or []
    return any(name.startswith(str(prefix)) for prefix in legacy_prefixes)


def install_terminal_signal_guards() -> None:
    def ignore_suspend_signal(signum, frame) -> None:
        sys.stdout.write('\n已忽略 Ctrl+Z 挂起操作。请使用 Ctrl+C 停止当前 Web 服务。\n')
        sys.stdout.flush()

    for signal_name in ('SIGTSTP', 'SIGQUIT'):
        signal_value = getattr(signal, signal_name, None)
        if signal_value is None:
            continue
        try:
            signal.signal(signal_value, ignore_suspend_signal)
        except (ValueError, OSError, RuntimeError):
            continue


def ensure_secret_file_permissions(path: Path) -> None:
    if os.name == 'nt':
        return
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


PLACEHOLDER_APP_SECRETS = {
    'change-me',
    'change-me-to-a-long-random-secret',
}


def load_or_create_app_secret() -> bytes:
    env_secret = os.environ.get('SECRET_KEY') or os.environ.get('MARKET_NEWS_SECRET_KEY')
    normalized_env_secret = str(env_secret or '').strip()
    if normalized_env_secret and normalized_env_secret not in PLACEHOLDER_APP_SECRETS:
        return hashlib.sha256(normalized_env_secret.encode('utf-8')).digest()
    if APP_SECRET_PATH.exists():
        try:
            secret = base64.urlsafe_b64decode(APP_SECRET_PATH.read_text(encoding='utf-8').strip().encode('ascii'))
            if len(secret) >= 32:
                return secret[:32]
        except (OSError, ValueError, binascii.Error):
            pass

    APP_SECRET_PATH.parent.mkdir(parents=True, exist_ok=True)
    secret = os.urandom(32)
    encoded = base64.urlsafe_b64encode(secret).decode('ascii')
    APP_SECRET_PATH.write_text(encoded, encoding='utf-8')
    ensure_secret_file_permissions(APP_SECRET_PATH)
    return secret


def derive_secret_keys(master_secret: bytes) -> tuple[bytes, bytes]:
    encryption_key = hmac.new(master_secret, b'web-app-settings-encryption', hashlib.sha256).digest()
    mac_key = hmac.new(master_secret, b'web-app-settings-mac', hashlib.sha256).digest()
    return encryption_key, mac_key


def build_keystream(encryption_key: bytes, nonce: bytes, length: int) -> bytes:
    blocks: list[bytes] = []
    counter = 0
    while sum(len(block) for block in blocks) < length:
        counter_bytes = counter.to_bytes(4, 'big')
        blocks.append(hmac.new(encryption_key, nonce + counter_bytes, hashlib.sha256).digest())
        counter += 1
    return b''.join(blocks)[:length]


def encrypt_secret_value(value: str) -> str:
    normalized = str(value or '')
    if not normalized:
        return ''
    master_secret = load_or_create_app_secret()
    encryption_key, mac_key = derive_secret_keys(master_secret)
    nonce = os.urandom(16)
    plaintext = normalized.encode('utf-8')
    keystream = build_keystream(encryption_key, nonce, len(plaintext))
    ciphertext = bytes(left ^ right for left, right in zip(plaintext, keystream))
    tag = hmac.new(mac_key, nonce + ciphertext, hashlib.sha256).digest()
    token = base64.urlsafe_b64encode(nonce + ciphertext + tag).decode('ascii')
    return f'{SETTINGS_SECRET_PREFIX}{token}'


def decrypt_secret_value(value: str) -> str:
    normalized = str(value or '')
    if not normalized:
        return ''
    if not normalized.startswith(SETTINGS_SECRET_PREFIX):
        return normalized

    encoded = normalized[len(SETTINGS_SECRET_PREFIX):]
    try:
        blob = base64.urlsafe_b64decode(encoded.encode('ascii'))
    except (ValueError, binascii.Error):
        return ''

    if len(blob) < 16 + 32:
        return ''

    nonce = blob[:16]
    tag = blob[-32:]
    ciphertext = blob[16:-32]
    master_secret = load_or_create_app_secret()
    encryption_key, mac_key = derive_secret_keys(master_secret)
    expected_tag = hmac.new(mac_key, nonce + ciphertext, hashlib.sha256).digest()
    if not hmac.compare_digest(tag, expected_tag):
        return ''

    keystream = build_keystream(encryption_key, nonce, len(ciphertext))
    plaintext = bytes(left ^ right for left, right in zip(ciphertext, keystream))
    try:
        return plaintext.decode('utf-8')
    except UnicodeDecodeError:
        return ''


def iter_news_api_setting_states(payload: dict[str, Any]):
    news_state = payload.get('news_filter_state')
    if isinstance(news_state, dict):
        yield news_state
    ai_settings = payload.get('ai_settings')
    if isinstance(ai_settings, dict):
        yield ai_settings
    countries = payload.get('countries')
    if isinstance(countries, dict):
        for country_payload in countries.values():
            if not isinstance(country_payload, dict):
                continue
            country_news_state = country_payload.get('news_filter_state')
            if isinstance(country_news_state, dict):
                yield country_news_state


def encrypt_settings_payload(payload: dict[str, Any]) -> dict[str, Any]:
    encrypted = json.loads(json.dumps(payload, ensure_ascii=False))
    for news_state in iter_news_api_setting_states(encrypted):
        news_state['survey_api_key'] = encrypt_secret_value(str(news_state.get('survey_api_key') or ''))
        provider_keys = news_state.get('provider_api_keys')
        if isinstance(provider_keys, dict):
            for provider, value in list(provider_keys.items()):
                provider_keys[provider] = encrypt_secret_value(str(value or ''))
    source_state = encrypted.get('source_state')
    if isinstance(source_state, dict):
        source_state['api_key'] = encrypt_secret_value(str(source_state.get('api_key') or ''))
    user_model_settings = encrypted.get('user_model_settings')
    if isinstance(user_model_settings, dict):
        for user_payload in user_model_settings.values():
            if not isinstance(user_payload, dict):
                continue
            user_payload['survey_api_key'] = encrypt_secret_value(str(user_payload.get('survey_api_key') or ''))
            provider_keys = user_payload.get('provider_api_keys')
            if isinstance(provider_keys, dict):
                for provider, value in list(provider_keys.items()):
                    provider_keys[provider] = encrypt_secret_value(str(value or ''))
            custom_models = user_payload.get('custom_models')
            if isinstance(custom_models, list):
                for item in custom_models:
                    if isinstance(item, dict):
                        item['api_key'] = encrypt_secret_value(str(item.get('api_key') or ''))
    email_settings = encrypted.get('email_settings')
    if isinstance(email_settings, dict):
        for field in EMAIL_SETTING_SECRET_FIELDS:
            email_settings[field] = encrypt_secret_value(str(email_settings.get(field) or ''))
        provider_settings = email_settings.get('provider_settings')
        if isinstance(provider_settings, dict):
            for provider_payload in provider_settings.values():
                if not isinstance(provider_payload, dict):
                    continue
                for field in EMAIL_SETTING_SECRET_FIELDS:
                    provider_payload[field] = encrypt_secret_value(str(provider_payload.get(field) or ''))
    return encrypted


def decrypt_settings_payload(payload: dict[str, Any]) -> dict[str, Any]:
    decrypted = json.loads(json.dumps(payload, ensure_ascii=False))
    for news_state in iter_news_api_setting_states(decrypted):
        news_state['survey_api_key'] = decrypt_secret_value(str(news_state.get('survey_api_key') or ''))
        provider_keys = news_state.get('provider_api_keys')
        if isinstance(provider_keys, dict):
            for provider, value in list(provider_keys.items()):
                provider_keys[provider] = decrypt_secret_value(str(value or ''))
    source_state = decrypted.get('source_state')
    if isinstance(source_state, dict):
        source_state['api_key'] = decrypt_secret_value(str(source_state.get('api_key') or ''))
    user_model_settings = decrypted.get('user_model_settings')
    if isinstance(user_model_settings, dict):
        for user_payload in user_model_settings.values():
            if not isinstance(user_payload, dict):
                continue
            user_payload['survey_api_key'] = decrypt_secret_value(str(user_payload.get('survey_api_key') or ''))
            provider_keys = user_payload.get('provider_api_keys')
            if isinstance(provider_keys, dict):
                for provider, value in list(provider_keys.items()):
                    provider_keys[provider] = decrypt_secret_value(str(value or ''))
            custom_models = user_payload.get('custom_models')
            if isinstance(custom_models, list):
                for item in custom_models:
                    if isinstance(item, dict):
                        item['api_key'] = decrypt_secret_value(str(item.get('api_key') or ''))
    email_settings = decrypted.get('email_settings')
    if isinstance(email_settings, dict):
        for field in EMAIL_SETTING_SECRET_FIELDS:
            email_settings[field] = decrypt_secret_value(str(email_settings.get(field) or ''))
        provider_settings = email_settings.get('provider_settings')
        if isinstance(provider_settings, dict):
            for provider_payload in provider_settings.values():
                if not isinstance(provider_payload, dict):
                    continue
                for field in EMAIL_SETTING_SECRET_FIELDS:
                    provider_payload[field] = decrypt_secret_value(str(provider_payload.get(field) or ''))
    return decrypted


def settings_payload_needs_secret_migration(payload: dict[str, Any]) -> bool:
    for news_state in iter_news_api_setting_states(payload):
        survey_api_key = str(news_state.get('survey_api_key') or '')
        if survey_api_key and not survey_api_key.startswith(SETTINGS_SECRET_PREFIX):
            return True
        provider_keys = news_state.get('provider_api_keys')
        if isinstance(provider_keys, dict):
            for api_key in provider_keys.values():
                normalized_key = str(api_key or '')
                if normalized_key and not normalized_key.startswith(SETTINGS_SECRET_PREFIX):
                    return True
    source_state = payload.get('source_state')
    if isinstance(source_state, dict):
        api_key = str(source_state.get('api_key') or '')
        if api_key and not api_key.startswith(SETTINGS_SECRET_PREFIX):
            return True
    user_model_settings = payload.get('user_model_settings')
    if isinstance(user_model_settings, dict):
        for user_payload in user_model_settings.values():
            if not isinstance(user_payload, dict):
                continue
            survey_api_key = str(user_payload.get('survey_api_key') or '')
            if survey_api_key and not survey_api_key.startswith(SETTINGS_SECRET_PREFIX):
                return True
            provider_keys = user_payload.get('provider_api_keys')
            if isinstance(provider_keys, dict):
                for api_key in provider_keys.values():
                    normalized_key = str(api_key or '')
                    if normalized_key and not normalized_key.startswith(SETTINGS_SECRET_PREFIX):
                        return True
            custom_models = user_payload.get('custom_models')
            if isinstance(custom_models, list):
                for item in custom_models:
                    if not isinstance(item, dict):
                        continue
                    api_key = str(item.get('api_key') or '')
                    if api_key and not api_key.startswith(SETTINGS_SECRET_PREFIX):
                        return True
    email_settings = payload.get('email_settings')
    if isinstance(email_settings, dict):
        for field in EMAIL_SETTING_SECRET_FIELDS:
            secret_value = str(email_settings.get(field) or '')
            if secret_value and not secret_value.startswith(SETTINGS_SECRET_PREFIX):
                return True
        provider_settings = email_settings.get('provider_settings')
        if isinstance(provider_settings, dict):
            for provider_payload in provider_settings.values():
                if not isinstance(provider_payload, dict):
                    continue
                for field in EMAIL_SETTING_SECRET_FIELDS:
                    secret_value = str(provider_payload.get(field) or '')
                    if secret_value and not secret_value.startswith(SETTINGS_SECRET_PREFIX):
                        return True
    return False


def normalize_email_provider_settings(settings: dict[str, Any] | None) -> dict[str, str]:
    if not isinstance(settings, dict):
        settings = {}
    security = str(settings.get('security') or '').strip().lower()
    if security not in {'starttls', 'ssl', 'none'}:
        security = ''
    return {
        'smtp_host': str(settings.get('smtp_host') or '').strip(),
        'smtp_port': str(settings.get('smtp_port') or '').strip(),
        'security': security,
        'from_address': str(settings.get('from_address') or '').strip(),
        'from_name': str(settings.get('from_name') or '').strip(),
        'username': str(settings.get('username') or '').strip(),
        'password': str(settings.get('password') or ''),
    }


def normalize_email_settings(settings: dict[str, Any] | None) -> dict[str, Any]:
    if not isinstance(settings, dict):
        settings = {}
    provider = str(settings.get('provider') or '').strip().lower() or 'office365'
    if provider not in EMAIL_SETTING_PROVIDERS:
        provider = 'office365'
    provider_settings: dict[str, dict[str, str]] = {}
    raw_provider_settings = settings.get('provider_settings')
    if isinstance(raw_provider_settings, dict):
        for provider_key, provider_payload in raw_provider_settings.items():
            normalized_provider = str(provider_key or '').strip().lower()
            if normalized_provider in EMAIL_SETTING_PROVIDERS and isinstance(provider_payload, dict):
                provider_settings[normalized_provider] = normalize_email_provider_settings(provider_payload)

    legacy_settings = normalize_email_provider_settings(settings)
    if any(legacy_settings.values()) and provider not in provider_settings:
        provider_settings[provider] = legacy_settings

    active_settings = provider_settings.get(provider, normalize_email_provider_settings({}))
    return {
        'provider': provider,
        'provider_settings': provider_settings,
        **active_settings,
    }


def read_email_settings() -> dict[str, Any]:
    email_settings = read_app_settings_section('email_settings')
    return normalize_email_settings(email_settings if isinstance(email_settings, dict) else {})


def persist_email_settings(settings: dict[str, Any]) -> dict[str, Any]:
    normalized_request = normalize_email_settings(settings)
    provider = normalized_request['provider']
    payload = read_app_settings()
    current_settings = normalize_email_settings(payload.get('email_settings') if isinstance(payload.get('email_settings'), dict) else {})
    provider_settings = current_settings.get('provider_settings')
    if not isinstance(provider_settings, dict):
        provider_settings = {}
    provider_settings[provider] = normalize_email_provider_settings(settings)
    payload['email_settings'] = {
        'provider': provider,
        'provider_settings': provider_settings,
    }
    write_app_settings(payload)
    return normalize_email_settings(payload['email_settings'])


def normalize_email_template(template: dict[str, Any] | None, template_key: str = 'password_code') -> dict[str, Any]:
    default_template = DEFAULT_EMAIL_TEMPLATES.get(template_key, DEFAULT_EMAIL_TEMPLATES['password_code'])
    if not isinstance(template, dict):
        template = {}
    return {
        'template_id': str(template.get('template_id') or template_key).strip(),
        'enabled': bool(template.get('enabled', default_template.get('enabled', True))),
        'name': str(template.get('name') or default_template.get('name') or '').strip(),
        'subject': str(template.get('subject') or default_template.get('subject') or '').strip(),
        'body': str(template.get('body') or template.get('content') or default_template.get('body') or '').strip(),
        'content': str(template.get('content') or template.get('body') or default_template.get('body') or '').strip(),
        'variables': template.get('variables') if isinstance(template.get('variables'), list) else [],
        'status': str(template.get('status') or ('enabled' if bool(template.get('enabled', default_template.get('enabled', True))) else 'disabled')).strip(),
    }


def read_email_templates() -> dict[str, dict[str, Any]]:
    raw_templates = read_app_settings_section('email_templates')
    if not isinstance(raw_templates, dict):
        raw_templates = {}
    return {
        key: normalize_email_template(raw_templates.get(key), key)
        for key in DEFAULT_EMAIL_TEMPLATES
    }


def persist_email_template(template_key: str, template: dict[str, Any]) -> dict[str, Any]:
    normalized_key = str(template_key or '').strip()
    if normalized_key not in DEFAULT_EMAIL_TEMPLATES:
        normalized_key = 'password_code'
    payload = read_app_settings()
    templates = payload.get('email_templates')
    if not isinstance(templates, dict):
        templates = {}
    templates[normalized_key] = normalize_email_template(template, normalized_key)
    payload['email_templates'] = templates
    write_app_settings(payload)
    return normalize_email_template(templates[normalized_key], normalized_key)


# Windows 上文件被占用时 os.replace 和读取都会短暂报 PermissionError，重试即可恢复。
_SETTINGS_FILE_RETRY_DELAYS = (0.02, 0.05, 0.1, 0.2, 0.4, 0.8)
_SETTINGS_WRITE_LOCK = threading.RLock()
# (路径, mtime_ns, 大小, 序列化后的解密结果)。设置只含 JSON 基础类型，marshal 还原比重新解密快一个数量级。
_settings_cache: tuple[str, int, int, bytes] | None = None
# 单独一节的缓存：{键: ((路径, mtime_ns, 大小), 序列化后的这一节)}。整份设置几百 KB，还原一次要 2 ms，
# 而账号、模型设置这些小节一次页面要读几十次。
_settings_section_cache: dict[str, tuple[tuple[str, int, int], bytes]] = {}


def _with_settings_file_retry(action):
    for delay in _SETTINGS_FILE_RETRY_DELAYS:
        try:
            return action()
        except PermissionError:
            time.sleep(delay)
    return action()


def _settings_file_signature() -> tuple[str, int, int]:
    stat = _with_settings_file_retry(APP_SETTINGS_PATH.stat)
    return str(APP_SETTINGS_PATH), stat.st_mtime_ns, stat.st_size


class _SettingsSnapshot(dict):
    """Remember only the original serialized snapshot, never share a mutable copy."""
    def __init__(self,data,signature,baseline):
        super().__init__(data)
        self.signature = signature
        self.baseline = baseline


def _merge_edits(before, edited, current):
    # Independent account keys merge, scalar/list edits to the same key are last-writer-wins.
    merged = dict(current)
    for key in before.keys()-edited.keys():
        merged.pop(key,None)
    for key,value in edited.items():
        if key in before and before[key]==value:
            continue
        if (isinstance(value,dict) and isinstance(before.get(key,{}),dict)
                and isinstance(current.get(key,{}),dict)):
            merged[key] = _merge_edits(before.get(key,{}),value,current.get(key,{}))
        else:
            merged[key]=value
    return merged


def read_app_settings() -> dict[str, Any]:
    with _SETTINGS_WRITE_LOCK:
        return _read_app_settings()


def _read_app_settings() -> dict[str, Any]:
    global _settings_cache
    if not APP_SETTINGS_PATH.exists():
        write_app_settings({})
    signature = _settings_file_signature()
    cached = _settings_cache
    if cached is not None and cached[:3] == signature:
        return _SettingsSnapshot(marshal.loads(cached[3]),signature,cached[3])
    try:
        payload = json.loads(_with_settings_file_retry(lambda: APP_SETTINGS_PATH.read_text(encoding='utf-8')))
    except PermissionError:
        # 读不到不等于没有配置：返回 {} 会让调用方把空配置写回，清空所有设置。
        if cached is not None and cached[0] == signature[0]:
            return _SettingsSnapshot(marshal.loads(cached[3]),cached[:3],cached[3])
        raise
    except Exception:
        return {}
    if not isinstance(payload, dict):
        return {}
    decrypted = decrypt_settings_payload(payload)
    if settings_payload_needs_secret_migration(payload):
        try:
            write_app_settings(decrypted)
        except Exception:
            pass
        return _SettingsSnapshot(decrypted,_settings_file_signature(),marshal.dumps(decrypted))
    _settings_cache = (*signature, marshal.dumps(decrypted))
    return _SettingsSnapshot(decrypted,signature,_settings_cache[3])


def read_app_settings_section(key: str) -> Any:
    """只取设置里的一节（如 'auth'），结果和 read_app_settings().get(key) 一样，也是可以随便改的新副本。"""
    if not APP_SETTINGS_PATH.exists():
        return read_app_settings().get(key)
    signature = _settings_file_signature()
    cached = _settings_section_cache.get(key)
    if cached is not None and cached[0] == signature:
        return marshal.loads(cached[1])
    value = read_app_settings().get(key)
    full = _settings_cache
    # 只有整份设置是按这个文件版本正常读出来的，才把这一节记下来
    if full is not None and full[:3] == signature:
        _settings_section_cache[key] = (signature, marshal.dumps(value))
    return value


def write_app_settings(payload: dict[str, Any]) -> None:
    with _SETTINGS_WRITE_LOCK:
        if isinstance(payload,_SettingsSnapshot):
            if payload.signature[0]!=str(APP_SETTINGS_PATH):
                raise ValueError("配置文件路径已改变，请重新加载。")
            if payload.signature!=_settings_file_signature():
                current=_read_app_settings()
                if not isinstance(current,_SettingsSnapshot):
                    raise ValueError("无法读取当前账号配置，请检查设置文件。")
                payload=_merge_edits(marshal.loads(payload.baseline),payload,current)
        _write_app_settings(payload)


def _write_app_settings(payload: dict[str, Any]) -> None:
    global _settings_cache
    encrypted_payload = encrypt_settings_payload(payload)
    APP_SETTINGS_PATH.parent.mkdir(parents=True, exist_ok=True)
    # Atomic replace prevents readers from seeing a partially written settings file.
    fd, temporary = tempfile.mkstemp(prefix='.settings-', suffix='.tmp', dir=APP_SETTINGS_PATH.parent)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as handle:
            json.dump(encrypted_payload, handle, ensure_ascii=False, indent=2)
            handle.flush()
            os.fsync(handle.fileno())
        with _SETTINGS_WRITE_LOCK:
            _with_settings_file_retry(lambda: os.replace(temporary, APP_SETTINGS_PATH))
            _settings_cache = None
            _settings_section_cache.clear()
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def read_country_settings(country_code: str = DEFAULT_COUNTRY_CODE) -> dict[str, Any]:
    normalized_country = normalize_country_request(country_code)
    payload = read_app_settings()
    countries = payload.get('countries')
    if isinstance(countries, dict):
        country_payload = countries.get(normalized_country)
        if isinstance(country_payload, dict):
            return country_payload

    if normalized_country != DEFAULT_COUNTRY_CODE:
        return {}

    legacy_payload: dict[str, Any] = {}
    if isinstance(payload.get('news_filter_state'), dict):
        legacy_payload['news_filter_state'] = payload['news_filter_state']
    if isinstance(payload.get('news_form_state'), dict):
        legacy_payload['news_form_state'] = payload['news_form_state']
    return legacy_payload


def text_config_changed(previous_value: Any, next_value: Any) -> bool:
    return str(previous_value or '').strip() != str(next_value or '').strip()


def set_country_previous_config_value(country_code: str, field: str, value: Any) -> None:
    normalized_country_code = normalize_country_request(country_code)
    text_value = str(value or '').strip()
    if not text_value:
        return

    payload = read_app_settings()
    countries = payload.get('countries')
    if not isinstance(countries, dict):
        countries = {}
    country_payload = countries.get(normalized_country_code)
    if not isinstance(country_payload, dict):
        country_payload = {}
    country_payload[field] = text_value
    countries[normalized_country_code] = country_payload
    payload['countries'] = countries
    write_app_settings(payload)


def read_country_previous_config_value(country_code: str, field: str) -> str:
    country_payload = read_country_settings(country_code)
    return str(country_payload.get(field) or '').strip()


def backup_news_filter_previous_values(
    country_payload: dict[str, Any],
    current_state: dict[str, Any],
    next_state: dict[str, Any],
) -> None:
    for state_field, previous_field in CONFIG_PREVIOUS_FIELD_MAP.items():
        current_value = str(current_state.get(state_field) or '').strip()
        next_value = str(next_state.get(state_field) or '').strip()
        if current_value and current_value != next_value:
            country_payload[previous_field] = current_value


def extract_survey_api_settings(state: dict[str, Any] | None) -> dict[str, str]:
    if not isinstance(state, dict):
        return {}
    return {
        key: str(state.get(key) or '').strip()
        for key in SURVEY_API_SETTING_FIELDS
    }


def read_global_survey_api_settings() -> dict[str, str]:
    payload = read_app_settings()
    global_settings = extract_survey_api_settings(payload.get('ai_settings') if isinstance(payload.get('ai_settings'), dict) else None)
    if global_settings:
        return global_settings

    countries = payload.get('countries')
    if isinstance(countries, dict):
        last_country = normalize_country_request(payload.get('last_country_code') or DEFAULT_COUNTRY_CODE)
        country_order = [last_country] + [code for code in countries if code != last_country]
        for country_code in country_order:
            country_payload = countries.get(country_code)
            if not isinstance(country_payload, dict):
                continue
            country_settings = extract_survey_api_settings(country_payload.get('news_filter_state'))
            if country_settings:
                return country_settings

    return extract_survey_api_settings(payload.get('news_filter_state') if isinstance(payload.get('news_filter_state'), dict) else None)


def extract_survey_api_settings_from_form(form) -> dict[str, str]:
    api_url = xlsx_source_test.normalize_chat_completions_url(
        form.get('alias_ai_api_url') or form.get('country_ai_api_url') or form.get('survey_api_url') or ''
    )
    api_key = (form.get('alias_ai_api_key') or form.get('country_ai_api_key') or form.get('survey_api_key') or '').strip()
    api_model = (form.get('alias_ai_api_model') or form.get('country_ai_api_model') or form.get('survey_api_model') or '').strip()
    return {
        'survey_api_url': api_url,
        'survey_api_key': api_key,
        'survey_api_model': api_model,
    }


def persist_global_survey_api_settings(settings: dict[str, str]) -> None:
    if not settings:
        return
    payload = read_app_settings()
    ai_settings = payload.get('ai_settings')
    if not isinstance(ai_settings, dict):
        ai_settings = {}
    for key, value in settings.items():
        if key in SURVEY_API_SETTING_FIELDS and str(value or '').strip():
            ai_settings[key] = str(value).strip()
    payload['ai_settings'] = ai_settings
    write_app_settings(payload)


def read_provider_api_keys() -> dict[str, str]:
    payload = read_app_settings()
    ai_settings = payload.get('ai_settings')
    if not isinstance(ai_settings, dict):
        return {}
    provider_keys = ai_settings.get('provider_api_keys')
    if not isinstance(provider_keys, dict):
        return {}
    return {
        str(provider): str(api_key or '').strip()
        for provider, api_key in provider_keys.items()
        if str(provider).strip() and str(api_key or '').strip()
    }


def normalize_user_model_settings_key(username: str) -> str:
    normalized = xlsx_source_test.clean_text(username).lower()
    return normalized or 'default'


def read_user_provider_api_keys(username: str) -> dict[str, str]:
    if not xlsx_source_test.clean_text(username):
        return {}
    user_model_settings = read_app_settings_section('user_model_settings')
    user_key = normalize_user_model_settings_key(username)
    provider_keys: dict[str, Any] | None = None
    if isinstance(user_model_settings, dict):
        user_payload = user_model_settings.get(user_key)
        if isinstance(user_payload, dict) and isinstance(user_payload.get('provider_api_keys'), dict):
            provider_keys = user_payload.get('provider_api_keys')
    if provider_keys is None:
        return {}
    return {
        str(provider).strip().lower(): str(api_key or '').strip()
        for provider, api_key in provider_keys.items()
        if str(provider).strip() and str(api_key or '').strip()
    }


def read_user_survey_api_settings(username: str) -> dict[str, str]:
    if not xlsx_source_test.clean_text(username):
        return {}
    user_model_settings = read_app_settings_section('user_model_settings')
    user_key = normalize_user_model_settings_key(username)
    if not isinstance(user_model_settings, dict):
        return {}
    user_payload = user_model_settings.get(user_key)
    if not isinstance(user_payload, dict):
        return {}
    return extract_survey_api_settings(user_payload)


def read_user_model_settings(username: str) -> dict[str, Any]:
    if not xlsx_source_test.clean_text(username):
        return {}
    user_model_settings = read_app_settings_section('user_model_settings')
    user_key = normalize_user_model_settings_key(username)
    if not isinstance(user_model_settings, dict):
        return {}
    user_payload = user_model_settings.get(user_key)
    if not isinstance(user_payload, dict):
        return {}
    provider_keys = user_payload.get('provider_api_keys')
    if not isinstance(provider_keys, dict):
        provider_keys = {}
    return {
        **extract_survey_api_settings(user_payload),
        'provider_api_keys': {
            str(provider).strip().lower(): str(api_key or '').strip()
            for provider, api_key in provider_keys.items()
            if str(provider).strip()
        },
        'custom_api_url': str(user_payload.get('custom_api_url') or '').strip(),
        'custom_api_model': str(user_payload.get('custom_api_model') or '').strip(),
        'custom_models': [
            {
                'id': str(item.get('id') or '').strip(),
                'label': str(item.get('label') or '').strip(),
                'api_key': str(item.get('api_key') or '').strip(),
                'api_url': str(item.get('api_url') or '').strip(),
                'api_model': str(item.get('api_model') or '').strip(),
            }
            for item in (user_payload.get('custom_models') if isinstance(user_payload.get('custom_models'), list) else [])
            if isinstance(item, dict)
        ],
    }


def persist_user_survey_api_settings(username: str, settings: dict[str, str]) -> None:
    normalized = extract_survey_api_settings(settings)
    payload = read_app_settings()
    user_model_settings = payload.get('user_model_settings')
    if not isinstance(user_model_settings, dict):
        user_model_settings = {}
    user_key = normalize_user_model_settings_key(username)
    user_payload = user_model_settings.get(user_key)
    if not isinstance(user_payload, dict):
        user_payload = {}
    for key in SURVEY_API_SETTING_FIELDS:
        user_payload[key] = str(normalized.get(key) or '').strip()
    user_model_settings[user_key] = user_payload
    payload['user_model_settings'] = user_model_settings
    write_app_settings(payload)


def persist_provider_api_keys(provider_keys: dict[str, str]) -> None:
    normalized = {
        str(provider).strip().lower(): str(api_key or '').strip()
        for provider, api_key in provider_keys.items()
        if str(provider).strip() and str(api_key or '').strip()
    }
    if not normalized:
        return
    payload = read_app_settings()
    ai_settings = payload.get('ai_settings')
    if not isinstance(ai_settings, dict):
        ai_settings = {}
    current_provider_keys = ai_settings.get('provider_api_keys')
    if not isinstance(current_provider_keys, dict):
        current_provider_keys = {}
    current_provider_keys.update(normalized)
    ai_settings['provider_api_keys'] = current_provider_keys
    payload['ai_settings'] = ai_settings
    write_app_settings(payload)


def persist_user_provider_api_keys(username: str, provider_keys: dict[str, Any]) -> None:
    model_provider_fields = {'gemini', 'azure', 'deepseek', 'custom'}
    normalized = {
        str(provider).strip().lower(): str(api_key or '').strip()
        for provider, api_key in provider_keys.items()
        if str(provider).strip().lower() in model_provider_fields
    }
    payload = read_app_settings()
    user_model_settings = payload.get('user_model_settings')
    if not isinstance(user_model_settings, dict):
        user_model_settings = {}
    user_key = normalize_user_model_settings_key(username)
    user_payload = user_model_settings.get(user_key)
    if not isinstance(user_payload, dict):
        user_payload = {}
    user_payload['provider_api_keys'] = normalized
    for field in ('custom_api_url', 'custom_api_model'):
        if field in provider_keys:
            user_payload[field] = str(provider_keys.get(field) or '').strip()
    if 'custom_models' in provider_keys:
        raw_models = provider_keys.get('custom_models')
        models = raw_models if isinstance(raw_models, list) else []
        user_payload['custom_models'] = [
            {
                'id': str(item.get('id') or '').strip(),
                'label': str(item.get('label') or '').strip(),
                'api_key': str(item.get('api_key') or '').strip(),
                'api_url': str(item.get('api_url') or '').strip(),
                'api_model': str(item.get('api_model') or '').strip(),
            }
            for item in models
            if isinstance(item, dict) and str(item.get('id') or '').strip()
        ]
    user_model_settings[user_key] = user_payload
    payload['user_model_settings'] = user_model_settings
    write_app_settings(payload)


def read_country_ai_prompt_setting() -> str:
    payload = read_app_settings()
    return str(payload.get('country_ai_prompt') or '').strip()


def persist_country_ai_prompt_setting(prompt: str) -> None:
    payload = read_app_settings()
    normalized_prompt = str(prompt or '').strip()
    if normalized_prompt:
        payload['country_ai_prompt'] = normalized_prompt
    else:
        payload.pop('country_ai_prompt', None)
    write_app_settings(payload)


def remove_country_settings(country_code: str) -> None:
    payload = read_app_settings()
    countries = payload.get('countries')
    if isinstance(countries, dict) and country_code in countries:
        countries.pop(country_code, None)
        payload['countries'] = countries
    if normalize_country_request(payload.get('last_country_code')) == country_code:
        payload['last_country_code'] = DEFAULT_COUNTRY_CODE
    write_app_settings(payload)


def read_last_country_code() -> str:
    return normalize_country_request(read_app_settings_section('last_country_code') or DEFAULT_COUNTRY_CODE)
