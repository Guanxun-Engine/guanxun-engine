#!/usr/bin/env python3
from __future__ import annotations

import base64
import binascii
import calendar
import csv
import hashlib
import html
import hmac
import json
import io
import logging
import marshal
import math
import os
import re
import shutil
import signal
import smtplib
import tempfile
import threading
import time
import traceback
import unicodedata
import uuid
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout, redirect_stderr
from copy import copy, deepcopy
from datetime import date, datetime, timedelta, timezone
from email.header import Header
from email.message import EmailMessage
from email.utils import formataddr
from functools import lru_cache
from pathlib import Path
import sys
from typing import Any, Sequence
from urllib.parse import quote, unquote, urlparse

import requests
from flask import Flask, Response, jsonify, make_response, redirect, render_template, request, send_file, send_from_directory, session, url_for, has_request_context, g, copy_current_request_context
from werkzeug.middleware.proxy_fix import ProxyFix
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from werkzeug.exceptions import HTTPException

import article_browser as article_browser_utils
import briefing_table as briefing_table_utils
import news_summary as news_summary_utils
import runtime_paths
import web_settings as web_settings_utils
import dedupe
import gx_marks
import db_store

try:
    import gx_native as gx_native_runtime
except ModuleNotFoundError as exc:
    if exc.name != 'gx_native':
        raise
    gx_native_runtime = None

from country_config import (
    countries_supporting_fetch_mode,
    COUNTRY_CONFIGS,
    DEFAULT_COUNTRY_CODE,
    country_dict_setting,
    default_country_file_paths,
    country_options,
    delete_custom_country_config,
    get_country_config,
    legacy_country_file_names,
    normalize_country_code,
    normalize_new_country_code,
    normalize_project_relative_path,
    resolve_project_path,
    save_country_config_patch,
    save_custom_country_config,
)
import news_crawler
import source_manager
import xlsx_source_test
import kpi_anomaly as kpi_anomaly_utils
import anomaly_report as anomaly_report_utils
import tabbook_reader
import verbatim_reader
import external_ai_search
import project_library
import project_routes
import insight_review
import insight_qc
import account_scope
import news_worker
import public_pipeline

BASE_DIR = Path(__file__).resolve().parent
OUTPUT_DIR = runtime_paths.outputs_dir()
RUNTIME_OUTPUT_DIR = Path.cwd() / 'outputs'
LEGACY_WORKSPACE_OUTPUT_DIR = BASE_DIR.parents[2] / 'outputs' if len(BASE_DIR.parents) > 2 else RUNTIME_OUTPUT_DIR
DEFAULT_COUNTRY_FILE_PATHS = default_country_file_paths(DEFAULT_COUNTRY_CODE)
DEFAULT_EXTRA_SOURCES_PATH = DEFAULT_COUNTRY_FILE_PATHS['extra_sources_path']
DEFAULT_ARTICLES_CSV_PATH = BASE_DIR / 'articles.csv'
APP_SETTINGS_PATH = runtime_paths.app_settings_path()
ARTICLE_STAR_STORE_PATH = runtime_paths.article_star_store_path()
SOURCE_CAPABILITY_CACHE_PATH = BASE_DIR / DEFAULT_COUNTRY_FILE_PATHS['source_capability_cache_path']
JOB_TIMING_HISTORY_PATH = runtime_paths.job_timing_history_path()
BRIEFING_TABLE_TEMPLATE_FILENAME = '生成资讯表.xlsx'
BRIEFING_TABLE_OUTPUT_DIR = OUTPUT_DIR / 'generated_briefing_tables'
NEWS_SUMMARY_OUTPUT_DIR = OUTPUT_DIR / 'generated_news_summaries'
EXPORT_CACHE_PATH = OUTPUT_DIR / 'generated_export_cache.json'
EXPORT_CACHE_LOCK = threading.Lock()
APP_SETTINGS_RW_LOCK = threading.RLock()
EXTRA_MAPPING_DIR = OUTPUT_DIR / 'extra_mapping_indicators'
SETTINGS_SECRET_PREFIX = 'enc-v1:'
SURVEY_API_SETTING_FIELDS = ('survey_api_url', 'survey_api_key', 'survey_api_model')
MASKED_API_KEY_PLACEHOLDER = '__CONFIGURED_API_KEY__'
PROTECTED_PROVIDER_API_KEYS = {'gemini', 'azure'}
CONFIG_PREVIOUS_FIELD_MAP = {
    'related_news_search_keywords': 'related_news_search_keywords_previous',
    'report_search_keywords': 'report_search_keywords_previous',
    'survey_system_prompt': 'survey_system_prompt_previous',
}
PLATFORM_ALIASES_PREVIOUS_FIELD = 'platform_aliases_text_previous'

TIMING_HISTORY_LIMIT = 80
TOKEN_DAILY_LIMITS = {
    'gemini': 10_000_000,
    'azure': 10_000_000,
    'deepseek': 10_000_000,
}
API_TEST_TOKEN_LIMIT_MESSAGE = '测试失败，已达到该模型今日Token消耗上限，请明日再尝试！'
NEWS_STAGE_ORDER = [
    'setup',
    'crawl_site',
    'promo_search',
    'translation',
    'survey_filter',
    'ai_dedupe',
    'finalize_output',
    'capability_refresh',
    'export_prebuild',
    'done',
]
SOURCE_STAGE_ORDER = ['setup', 'run', 'done']

app = Flask(__name__)
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

_AUTH_TOKEN_IN_LOG_RE = re.compile(r'(auth_session=)[^&\s"\']+')


class _RedactAuthSessionFilter(logging.Filter):
    """访问日志里的地址带着登录令牌（auth_session=…），写进日志前换成 ***，日志文件被别人看到也拿不到登录态。"""

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            message = record.getMessage()
        except Exception:
            return True
        if 'auth_session=' in message:
            record.msg = _AUTH_TOKEN_IN_LOG_RE.sub(r'\g<1>***', message)
            record.args = ()
        return True


for _logger_name in ('werkzeug', 'waitress', ''):
    logging.getLogger(_logger_name).addFilter(_RedactAuthSessionFilter())
app.logger.addFilter(_RedactAuthSessionFilter())
app.secret_key = web_settings_utils.load_or_create_app_secret()
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE='Lax',
                  SESSION_COOKIE_SECURE=os.getenv('MARKET_NEWS_HTTPS', '') == '1')
app.config['TEMPLATES_AUTO_RELOAD'] = True
app.jinja_env.auto_reload = True
app.config['SEND_FILE_MAX_AGE_DEFAULT'] = 86400

@app.template_global()
def platform_logo_files() -> list[str]:
    """static/platform-logos 下实际有的图标文件；前端只请求列表里有的，其他直接用默认图标，不再产生 404。"""
    folder = Path(app.static_folder) / 'platform-logos'
    try:
        return sorted(p.name for p in folder.iterdir() if p.is_file() and p.suffix.lower() in {'.svg', '.png', '.jpg', '.jpeg', '.webp'})
    except OSError:
        return []


@app.template_global()
def workspace_asset(filename: str) -> str:
    asset = Path(app.static_folder) / filename
    return url_for('static', filename=filename, v=asset.stat().st_mtime_ns)


@app.context_processor
def xun_workspace_marks() -> dict[str, Any]:
    return {'gx_channel': gx_marks.channel_token()}


@app.before_request
def sync_xun_runtime() -> None:
    if gx_native_runtime is not None and hasattr(gx_native_runtime, 'sync_runtime'):
        gx_native_runtime.sync_runtime()


@app.get('/api/ui/nps')
def api_workspace_nps():
    html = render_template(
        'user_nps.html', country_options=country_options(),
        feishu_publish_enabled=bool(current_user_role() == 'admin' and os.getenv('GX_FEISHU_FOLDER_TOKEN')
                                    and os.getenv('GX_FEISHU_ACCESS_TOKEN')),
        selected_country_code=normalize_country_request(request.args.get('country_code')),
    )
    response = jsonify({'ok': True, 'html': html})
    response.cache_control.private = True
    response.cache_control.no_store = True
    return response


SIDES = [('media', '\u5a92\u4f53\u4fa7'), ('buyer', '\u4e70\u5bb6\u4fa7'), ('seller', '\u5356\u5bb6\u4fa7')]
DEFAULT_NEWS_SIDES = ['media', 'buyer', 'seller']
USER_DEFAULT_SURVEY_FILTER_MODE = 'ai_keyword'
def default_web_view_state() -> dict[str, Any]:
    return {
        'result': None,
        'active_tab': 'home',
        'country_code': DEFAULT_COUNTRY_CODE,
        'news_form_state': None,
        'news_platforms_text': None,
        'news_sides': DEFAULT_NEWS_SIDES.copy(),
        'news_filter_state': None,
        'source_state': None,
    }


WEB_VIEW_STATE: dict[str, Any] = default_web_view_state()
USER_WEB_VIEW_STATES: dict[str, dict[str, Any]] = {}
JOB_STORE: dict[str, dict[str, Any]] = {}
JOB_STORE_LOCK = threading.Lock()
JOB_CANCEL_REQUESTS: set[str] = set()
DASHBOARD_STAT_CACHE_LOCK = threading.Lock()
DASHBOARD_COMPLETED_TASK_RECORDS_CACHE: dict[str, Any] = {'expires_at': 0.0, 'records': []}
SYSTEM_ACCOUNT_SUMMARY_CACHE: dict[str, Any] = {'expires_at': 0.0, 'summary': None}
TOKEN_BACKFILL_CACHE: dict[str, float] = {}


def clear_dashboard_stat_cache() -> None:
    with DASHBOARD_STAT_CACHE_LOCK:
        DASHBOARD_COMPLETED_TASK_RECORDS_CACHE['expires_at'] = 0.0
        DASHBOARD_COMPLETED_TASK_RECORDS_CACHE['records'] = []
        SYSTEM_ACCOUNT_SUMMARY_CACHE['expires_at'] = 0.0
        SYSTEM_ACCOUNT_SUMMARY_CACHE['summary'] = None


def refresh_dashboard_stats_if_requested() -> None:
    refresh_value = str(request.args.get('refresh') or request.args.get('force_refresh') or '').strip().lower()
    if refresh_value and refresh_value not in {'0', 'false', 'no'}:
        clear_dashboard_stat_cache()


def persist_job_state(job: dict[str, Any] | None) -> None:
    if not isinstance(job, dict) or not news_crawler.clean_text(job.get('job_id')):
        return
    job_id = news_crawler.clean_text(job.get('job_id'))
    with JOB_STORE_LOCK:
        if job_id in JOB_CANCEL_REQUESTS:
            return
    try:
        db_store.save_web_job(job)
        persisted = db_store.load_web_job(job_id)
        if isinstance(persisted, dict):
            with JOB_STORE_LOCK:
                if job_id in JOB_CANCEL_REQUESTS:
                    return
                JOB_STORE[job_id] = persisted
            if str(persisted.get('task_kind') or '') == 'news':
                clear_dashboard_stat_cache()
    except Exception as exc:
        print(f'Failed to persist job state: {exc}')


def load_persisted_job(job_id: str) -> dict[str, Any] | None:
    normalized_job_id = news_crawler.clean_text(job_id)
    if not normalized_job_id:
        return None
    try:
        persisted_job = db_store.load_web_job(normalized_job_id)
    except Exception as exc:
        print(f'Failed to load persisted job {normalized_job_id}: {exc}')
        persisted_job = None
    if isinstance(persisted_job, dict):
        with JOB_STORE_LOCK:
            JOB_STORE[normalized_job_id] = persisted_job
        return persisted_job
    return None


def list_persisted_jobs(owner_key: str = '', limit: int = 120) -> list[dict[str, Any]]:
    jobs_by_id: dict[str, dict[str, Any]] = {}
    try:
        for job in db_store.list_web_jobs(owner_key=owner_key, limit=limit):
            job_id = news_crawler.clean_text(job.get('job_id'))
            if job_id:
                jobs_by_id[job_id] = job
    except Exception as exc:
        print(f'Failed to list persisted jobs: {exc}')
    return sorted(jobs_by_id.values(), key=lambda item: float(item.get('started_at') or item.get('created_at') or 0), reverse=True)[:limit]


def active_job_is_live(job: dict[str, Any]) -> bool:
    job_id = news_crawler.clean_text(job.get('job_id'))
    if not job_id:
        return False
    with JOB_STORE_LOCK:
        live_job = JOB_STORE.get(job_id)
    if not isinstance(live_job, dict):
        return False
    return str(live_job.get('status') or '') in {'queued', 'running'}


def delete_stale_active_job(job: dict[str, Any]) -> bool:
    if str(job.get('status') or '') not in {'queued', 'running'}:
        return False
    if active_job_is_live(job):
        return False
    job_id = news_crawler.clean_text(job.get('job_id'))
    if not job_id:
        return False
    return delete_persisted_job(job_id)


def delete_persisted_job(job_id: str) -> bool:
    deleted = False
    with JOB_STORE_LOCK:
        JOB_CANCEL_REQUESTS.add(job_id)
        deleted = JOB_STORE.pop(job_id, None) is not None
    try:
        deleted = db_store.delete_web_job(job_id) or deleted
    except Exception:
        pass
    return deleted

# Scheduler state for background polling of enabled schedules
SCHEDULE_POLLER_RUNNING = False
SCHEDULE_LAST_RUN: dict[str, float] = {}


class _DictFormWrapper(dict):
    """Minimal form-like wrapper implementing `.get` and `.getlist` used by build_news_crawler_argv.

    We populate keys from persisted `news_form_state` and `news_filter_state` so existing
    argument-building code can be reused for scheduled runs.
    """
    def getlist(self, key: str):
        val = self.get(key)
        if val is None:
            return []
        if isinstance(val, list):
            return val
        return [val]


class JobCancelled(RuntimeError):
    pass
ARTICLE_STAR_STORE_LOCK = threading.Lock()


APP_SECRET_PATH = web_settings_utils.APP_SECRET_PATH


def _sync_web_settings_paths() -> None:
    web_settings_utils.APP_SETTINGS_PATH = APP_SETTINGS_PATH
    web_settings_utils.APP_SECRET_PATH = APP_SECRET_PATH


def _sync_runtime_paths() -> None:
    _sync_web_settings_paths()
    db_store.DEFAULT_DB_PATH = runtime_paths.sqlite_db_path()
    article_browser_utils.OUTPUT_DIR = OUTPUT_DIR
    article_browser_utils.RUNTIME_OUTPUT_DIR = runtime_paths.outputs_dir()
    article_browser_utils.ARTICLE_STAR_STORE_PATH = ARTICLE_STAR_STORE_PATH
    briefing_table_utils.OUTPUT_DIR = OUTPUT_DIR
    briefing_table_utils.BRIEFING_TABLE_OUTPUT_DIR = BRIEFING_TABLE_OUTPUT_DIR
    news_summary_utils.OUTPUT_DIR = OUTPUT_DIR
    news_summary_utils.NEWS_SUMMARY_OUTPUT_DIR = NEWS_SUMMARY_OUTPUT_DIR


_sync_runtime_paths()


AUTH_SESSION_KEY = 'market_news_authenticated'
AUTH_SESSION_ID_KEY = 'market_news_session_id'
AUTH_SESSION_USER_ID_KEY = 'market_news_user_id'
AUTH_SESSION_USER_KEY = 'market_news_user'
AUTH_SESSION_ROLE_KEY = 'market_news_role'
AUTH_SESSION_STATUS_KEY = 'market_news_status'
AUTH_SESSION_LOGIN_AT_KEY = 'market_news_login_at'
AUTH_SESSION_EXPIRES_AT_KEY = 'market_news_expires_at'
AUTH_SESSION_PASSWORD_UPDATED_KEY = 'market_news_password_updated_at'
AUTH_SESSION_TTL_SECONDS = 60 * 60 * 24 * 7
AUTH_REQUEST_HEADER = 'X-Market-News-Session'
AUTH_REQUEST_ARG = 'auth_session'
AUTH_TOKEN_VERSION = 'v1'
AUTH_BROWSER_SESSIONS: dict[str, dict[str, Any]] = {}
AUTH_BROWSER_SESSIONS_LOCK = threading.Lock()
USER_API_TEST_SUCCESS_CACHE_KEY = 'marketNewsCrawlerUserApiTestSuccessV1'
AUTH_ALLOWED_ENDPOINTS = {
    'favicon',
    'login',
    'logout',
    'setup_admin',
    'api_send_auth_email_code',
    'api_save_ui_language',
    'locale_file',
    'help_page',
    'static',
}
PASSWORD_HASH_ITERATIONS = 240_000
AUTH_EMAIL_CODE_SESSION_KEY = 'market_news_email_code'
AUTH_EMAIL_CODE_TTL_SECONDS = 600
EMAIL_PROVIDER_PRESETS = {
    'office365': {'smtp_host': 'smtp.office365.com', 'smtp_port': '587', 'security': 'starttls'},
    'gmail': {'smtp_host': 'smtp.gmail.com', 'smtp_port': '587', 'security': 'starttls'},
    'qq': {'smtp_host': 'smtp.qq.com', 'smtp_port': '465', 'security': 'ssl'},
    'netease163': {'smtp_host': 'smtp.163.com', 'smtp_port': '465', 'security': 'ssl'},
    'aliyun': {'smtp_host': 'smtp.qiye.aliyun.com', 'smtp_port': '465', 'security': 'ssl'},
}
EMAIL_PROVIDER_LABELS = {
    'office365': 'Microsoft 365 / Outlook',
    'gmail': 'Gmail',
    'qq': 'QQ邮箱',
    'netease163': '网易163邮箱',
    'aliyun': '阿里企业邮箱',
}
EMAIL_PROVIDER_DOMAIN_MAP = {
    'outlook.com': 'office365',
    'hotmail.com': 'office365',
    'live.com': 'office365',
    'msn.com': 'office365',
    'office365.com': 'office365',
    'onmicrosoft.com': 'office365',
    'gmail.com': 'gmail',
    'googlemail.com': 'gmail',
    'qq.com': 'qq',
    '163.com': 'netease163',
    'aliyun.com': 'aliyun',
    'qiye.aliyun.com': 'aliyun',
    'mxhichina.com': 'aliyun',
}
UNSUPPORTED_EMAIL_PROVIDER_MESSAGE = '暂不支持该邮箱服务，请使用 Microsoft 365、Gmail、QQ邮箱、网易163邮箱或阿里企业邮箱。'
DEVELOPER_USERNAME = 'Ethan'
DEVELOPER_EMAIL = '778633857@qq.com'


def auth_settings() -> dict[str, Any]:
    # 一次页面要查几十次账号：只取 auth 这一节，不必每次还原整份设置
    auth_payload = read_app_settings_section('auth')
    return auth_payload if isinstance(auth_payload, dict) else {}


def auth_users() -> list[dict[str, Any]]:
    auth_payload = auth_settings()
    users = auth_payload.get('users')
    if isinstance(users, list):
        return [user for user in users if isinstance(user, dict)]
    if auth_payload.get('admin_password_hash') and auth_payload.get('admin_password_salt'):
        return [auth_payload]
    return []


def admin_password_configured() -> bool:
    return any(user.get('admin_password_hash') and user.get('admin_password_salt') for user in auth_users())


def configured_username() -> str:
    users = auth_users()
    return str(users[0].get('username') or '').strip() if users else ''


def configured_email() -> str:
    users = auth_users()
    return str(users[0].get('email') or '').strip() if users else ''


def hash_admin_password(password: str, salt_hex: str | None = None) -> tuple[str, str]:
    normalized = str(password or '')
    salt = bytes.fromhex(salt_hex) if salt_hex else os.urandom(16)
    digest = hashlib.pbkdf2_hmac('sha256', normalized.encode('utf-8'), salt, PASSWORD_HASH_ITERATIONS)
    return salt.hex(), digest.hex()


def generate_email_code() -> str:
    return f'{int.from_bytes(os.urandom(4), "big") % 1_000_000:06d}'


def detect_email_provider_config(email_address: str) -> dict[str, Any] | None:
    normalized_email = str(email_address or '').strip().lower()
    if '@' not in normalized_email:
        return None
    domain = normalized_email.rsplit('@', 1)[-1].strip().strip('.')
    if not domain:
        return None
    provider = EMAIL_PROVIDER_DOMAIN_MAP.get(domain)
    if provider is None:
        for suffix, suffix_provider in EMAIL_PROVIDER_DOMAIN_MAP.items():
            if domain.endswith(f'.{suffix}'):
                provider = suffix_provider
                break
    if provider is None:
        return None
    preset = EMAIL_PROVIDER_PRESETS.get(provider)
    if not preset:
        return None
    return {
        'provider': provider,
        'provider_label': EMAIL_PROVIDER_LABELS.get(provider, provider),
        'domain': domain,
        'smtp_server': preset.get('smtp_host', ''),
        'smtp_host': preset.get('smtp_host', ''),
        'port': int(preset.get('smtp_port') or 0),
        'smtp_port': preset.get('smtp_port', ''),
        'encryption': (preset.get('security') or '').upper(),
        'security': preset.get('security', ''),
    }


def build_email_settings_from_request() -> tuple[dict[str, str], dict[str, Any] | None, str | None]:
    from_address = request.form.get('from_address') or request.form.get('username') or ''
    username = request.form.get('username') or from_address
    detected = detect_email_provider_config(from_address)
    if detected is None:
        return {}, None, UNSUPPORTED_EMAIL_PROVIDER_MESSAGE
    settings = {
        'provider': detected['provider'],
        'smtp_host': detected['smtp_host'],
        'smtp_port': detected['smtp_port'],
        'security': detected['security'],
        'from_address': from_address,
        'from_name': request.form.get('from_name') or '',
        'username': username,
        'password': request.form.get('password') or '',
    }
    if api_key_is_masked_placeholder(settings['password']):
        previous = read_email_settings().get('provider_settings', {}).get(detected['provider'], {})
        if str(previous.get('username') or previous.get('from_address') or '').casefold() != username.casefold():
            return {}, None, '发件人已更改，请重新填写邮箱授权码。'
        settings['password'] = previous.get('password', '')
    return settings, detected, None


def effective_email_settings(override_settings: dict[str, Any] | None = None) -> dict[str, str]:
    settings = override_settings if isinstance(override_settings, dict) else read_email_settings()
    preset = EMAIL_PROVIDER_PRESETS.get(settings.get('provider') or '')
    env_tls = os.environ.get('SMTP_USE_TLS', '').strip().lower()
    env_security = 'starttls' if env_tls not in {'0', 'false', 'no'} else 'none'
    return {
        'provider': settings.get('provider') or '',
        'smtp_host': settings.get('smtp_host') or (preset or {}).get('smtp_host', '') or os.environ.get('SMTP_HOST', '').strip(),
        'smtp_port': settings.get('smtp_port') or (preset or {}).get('smtp_port', '') or os.environ.get('SMTP_PORT', '').strip() or '587',
        'security': settings.get('security') or (preset or {}).get('security', '') or os.environ.get('SMTP_SECURITY', '').strip().lower() or env_security,
        'from_address': settings.get('from_address') or os.environ.get('SMTP_FROM', '').strip(),
        'from_name': settings.get('from_name', ''),
        'username': settings.get('username') or os.environ.get('SMTP_USERNAME', '').strip(),
        'password': settings.get('password') or os.environ.get('SMTP_PASSWORD', ''),
    }


def send_email_message(
    to_email: str,
    subject: str,
    body: str,
    settings_override: dict[str, Any] | None = None,
    html_body: str | None = None,
) -> None:
    settings = effective_email_settings(settings_override)
    smtp_host = settings.get('smtp_host', '').strip()
    smtp_port_text = settings.get('smtp_port', '').strip()
    smtp_username = settings.get('username', '').strip()
    smtp_password = settings.get('password', '')
    smtp_from = settings.get('from_address', '').strip() or smtp_username
    smtp_from_name = settings.get('from_name', '').strip()
    security = settings.get('security', '').strip().lower() or 'starttls'
    if not smtp_host:
        raise RuntimeError('邮件服务未配置 SMTP 服务器。')
    if not smtp_password:
        raise RuntimeError('邮件服务未配置密码/授权码。')
    try:
        smtp_port = int(smtp_port_text or '587')
    except ValueError as exc:
        raise RuntimeError('SMTP 端口必须是数字。') from exc
    if not smtp_from:
        raise RuntimeError('邮件服务未配置发件人邮箱或用户名。')

    message = EmailMessage()
    message['Subject'] = subject
    message['From'] = formataddr((str(Header(smtp_from_name, 'utf-8')), smtp_from)) if smtp_from_name else smtp_from
    message['To'] = to_email
    message.set_content(body)
    if html_body:
        message.add_alternative(html_body, subtype='html')
        if 'cid:kantar-logo' in html_body:
            logo_path = Path(app.static_folder or '') / 'kantar-logo-email.png'
            try:
                html_part = message.get_payload()[-1]
                html_part.add_related(
                    logo_path.read_bytes(),
                    maintype='image',
                    subtype='png',
                    cid='<kantar-logo>',
                    filename='kantar-logo.png',
                )
            except OSError:
                pass

    smtp_class = smtplib.SMTP_SSL if security == 'ssl' else smtplib.SMTP
    with smtp_class(smtp_host, smtp_port, timeout=15) as smtp:
        if security == 'starttls':
            smtp.starttls()
        if smtp_username or smtp_password:
            smtp.login(smtp_username, smtp_password)
        smtp.send_message(message)


def send_verification_email(to_email: str, code: str) -> None:
    if not email_service_configured():
        raise RuntimeError('邮箱服务尚未配置。')
    subject = '邮箱验证码'
    body = (
        f'你的邮箱验证码是：{code}\n\n'
        f'验证码将在 {AUTH_EMAIL_CODE_TTL_SECONDS // 60} 分钟后失效。'
    )
    log_id = db_store.create_email_log(
        'email_verification',
        to_email,
        subject,
        body_text=body,
        template_id='email_verification',
        template_version='v1.0',
        language='中文',
        smtp_provider=smtp_provider_label_from_settings(read_email_settings()),
        email_source='user_email',
    )
    try:
        send_email_message(to_email, subject, body)
    except Exception as exc:
        db_store.update_email_log_status(log_id, 'failed', error_code=exc.__class__.__name__, error_message=str(exc))
        raise
    db_store.update_email_log_status(log_id, 'success')


def send_password_reset_email(to_email: str, code: str, username: str = '') -> None:
    if not email_service_configured():
        raise RuntimeError('邮箱服务尚未配置。')
    template = read_email_templates().get('password_code', {})
    variables = resolve_email_template_variables(
        to_email,
        {'task_name': '密码重置', 'status': '待验证'},
        username=username,
        code=code,
    )
    subject = render_email_template_text(str(template.get('subject') or '【{{site_name}}】您的验证码是 {{code}}'), variables)
    body = render_email_template_text(str(template.get('body') or '{{code}}'), variables)
    html_body = render_email_template_html(str(template.get('body') or '{{code}}'), variables)
    log_id = db_store.create_email_log(
        'password_code',
        to_email,
        subject,
        body_text=body,
        body_html=html_body,
        template_id='password_code',
        template_version='v1.0',
        language='中文 + English',
        smtp_provider=smtp_provider_label_from_settings(read_email_settings()),
        email_source='user_email',
    )
    try:
        send_email_message(to_email, subject, body, html_body=html_body)
    except Exception as exc:
        db_store.update_email_log_status(log_id, 'failed', error_code=exc.__class__.__name__, error_message=str(exc))
        raise
    db_store.update_email_log_status(log_id, 'success')


def email_template_variables(
    username: str = '',
    code: str = '',
    task: str = '',
    download_url: str = '',
    brand_count: str | int = '',
    brands: str = '',
    news_count: str | int = '',
    country: str = '',
    status: str = '',
    error_message: str = '',
    date: str = '',
    time: str = '',
    date_range: str = '',
    schedule_info: str = '',
    schedule_manage_url: str = '',
    failure_detail_url: str = '',
) -> dict[str, str]:
    text_variables = {
        'task_name': task or '',
        'country': country or '',
        'status': status or '',
        'error_message': error_message or '',
        'date_range': date_range or '',
        'schedule_info': schedule_info or '未开启定时任务',
        'brands': str(brands or ''),
    }
    localized_text_variables = build_localized_email_text_variables(text_variables)
    return {
        'username': username or 'User',
        'code': code or generate_email_code(),
        'expire_minutes': str(AUTH_EMAIL_CODE_TTL_SECONDS // 60),
        'site_name': 'Kantar Insight Engine',
        'task': task or '',
        'task_name': task or '',
        'download_url': str(download_url or ''),
        'download_url_cn': str(download_url or ''),
        'download_url_en': str(download_url or ''),
        'brand_count': str(brand_count or '0'),
        'brands': str(brands or ''),
        'news_count': str(news_count or '0'),
        'country': country or '',
        'status': status or '',
        'error_message': error_message or '',
        'date': date or '',
        'time': time or '',
        'date_range': date_range or '',
        'schedule_info': schedule_info or '未开启定时任务',
        'schedule_manage_url': schedule_manage_url or '',
        'failure_detail_url': failure_detail_url or '',
        **localized_text_variables,
    }


def build_localized_email_text_variables(values: dict[str, str]) -> dict[str, str]:
    result: dict[str, str] = {}
    for key, value in values.items():
        text = news_crawler.clean_text(value)
        result[f'{key}_cn'] = localize_email_text_variable(key, text, 'zh-CN')
        result[f'{key}_en'] = localize_email_text_variable(key, text, 'en-US')
    result['task_cn'] = result.get('task_name_cn', '')
    result['task_en'] = result.get('task_name_en', '')
    return result


def localize_email_text_variable(key: str, value: str, language: str) -> str:
    text = news_crawler.clean_text(value)
    if not text:
        return ''
    country_map = {
        '日本': 'Japan',
        '法国': 'France',
        '德国': 'Germany',
        '西班牙': 'Spain',
        '意大利': 'Italy',
        '英国': 'United Kingdom',
        '美国': 'United States',
        '巴西': 'Brazil',
        '墨西哥': 'Mexico',
    }
    status_map = {
        '已完成': 'Completed',
        '执行完成': 'Completed',
        '完成': 'Completed',
        '执行失败': 'Failed',
        '失败': 'Failed',
        '部分完成': 'Partially Completed',
        '执行中': 'Running',
        '排队中': 'Queued',
        '未开始': 'Not Started',
        '草稿': 'Draft',
    }
    reverse_country_map = {value: key for key, value in country_map.items()}
    reverse_status_map = {value: key for key, value in status_map.items()}
    if language != 'en-US':
        if key == 'country':
            return reverse_country_map.get(text, text)
        if key == 'status':
            return reverse_status_map.get(text, text)
        if key in {'task_name', 'task'}:
            if text == 'Japan e-commerce news monitoring':
                return '日本电商新闻监控'
            for en_country, zh_country in reverse_country_map.items():
                text = text.replace(en_country, zh_country)
            return text.replace('e-commerce news monitoring', '电商新闻监控').replace('e-commerce news crawl', '电商新闻抓取')
        if key == 'error_message' and 'API Key' in text and ('permissions' in text or 'quota' in text or 'configuration' in text):
            return 'API Key 配置异常，请检查密钥权限与额度。'
        if key == 'date_range':
            return re.sub(r'\s+to\s+', ' 至 ', text, flags=re.IGNORECASE).replace('Last ', '最近').replace(' days', '天')
        if key == 'schedule_info':
            if text == 'Scheduled task is not enabled':
                return '未开启定时任务'
            return text.replace('Runs daily at', '每天').replace('Daily', '每天').replace('automatic run', '自动执行')
        if key == 'brands':
            return text.replace(', ', '、')
        return text
    if key == 'country':
        return country_map.get(text, text)
    if key == 'status':
        return status_map.get(text, text)
    if key in {'task_name', 'task'}:
        if text == '日本电商新闻监控':
            return 'Japan e-commerce news monitoring'
        for zh_country, en_country in country_map.items():
            text = text.replace(zh_country, en_country)
        return text.replace('电商新闻监控', 'e-commerce news monitoring').replace('电商新闻抓取', 'e-commerce news crawl')
    if key == 'error_message' and 'API Key' in text and ('配置异常' in text or '权限' in text or '额度' in text):
        return 'API Key configuration error. Please check key permissions and quota.'
    if key == 'date_range':
        return re.sub(r'\s*至\s*', ' to ', text).replace('最近', 'Last ').replace('天', ' days')
    if key == 'schedule_info':
        if text == '未开启定时任务':
            return 'Scheduled task is not enabled'
        return text.replace('每天', 'Daily').replace('自动执行', 'automatic run').replace('每周', 'Every week ')
    if key == 'brands':
        return text.replace('、', ', ')
    return text


def email_template_variables_for_recipient(
    recipient: str,
    username: str = '',
    code: str = '',
    task: str = '',
    download_url: str = '',
    brand_count: str | int = '',
    brands: str = '',
    news_count: str | int = '',
    country: str = '',
    status: str = '',
    error_message: str = '',
    date: str = '',
    time: str = '',
    date_range: str = '',
    schedule_info: str = '',
    schedule_manage_url: str = '',
    failure_detail_url: str = '',
) -> dict[str, str]:
    normalized_recipient = news_crawler.clean_text(recipient)
    auth_user = find_auth_user(normalized_recipient) if normalized_recipient else None
    resolved_username = (
        news_crawler.clean_text(username)
        or news_crawler.clean_text((auth_user or {}).get('username'))
        or normalized_recipient
    )
    return email_template_variables(
        username=resolved_username,
        code=code,
        task=task,
        download_url=download_url,
        brand_count=brand_count,
        brands=brands,
        news_count=news_count,
        country=country,
        status=status,
        error_message=error_message,
        date=date,
        time=time,
        date_range=date_range,
        schedule_info=schedule_info,
        schedule_manage_url=schedule_manage_url,
        failure_detail_url=failure_detail_url,
    )


def find_auth_user_by_identifier(identifier: str) -> dict[str, Any] | None:
    normalized_identifier = news_crawler.clean_text(identifier).lower()
    if not normalized_identifier:
        return None
    for user in auth_users():
        candidates = {
            news_crawler.clean_text(user.get('id')).lower(),
            news_crawler.clean_text(user.get('user_id')).lower(),
            news_crawler.clean_text(user.get('username')).lower(),
            news_crawler.clean_text(user.get('email')).lower(),
        }
        candidates.discard('')
        if normalized_identifier in candidates:
            return user
    return None


def resolve_notification_recipient_username(
    recipient: str,
    notification_event: dict[str, Any] | None = None,
    fallback_username: str = '',
) -> str:
    event = notification_event if isinstance(notification_event, dict) else {}
    auth_user = find_auth_user_by_identifier(str(event.get('recipient_user_id') or ''))
    if not auth_user:
        auth_user = find_auth_user_by_identifier(recipient)
    return (
        news_crawler.clean_text((auth_user or {}).get('username'))
        or news_crawler.clean_text(fallback_username)
        or news_crawler.clean_text(recipient)
    )


def notification_owner_key(recipient: str, event: dict[str, Any]) -> str:
    auth_user = find_auth_user_by_identifier(str(event.get('recipient_user_id') or ''))
    if not auth_user:
        auth_user = find_auth_user_by_identifier(recipient)
    return normalize_owner_key((auth_user or {}).get('username') or (auth_user or {}).get('email') or recipient)


def task_owner_matches_recipient(task: dict[str, Any], recipient_owner_key: str) -> bool:
    if not recipient_owner_key:
        return False
    task_owner = normalize_owner_key(task.get('owner_key') or task.get('owner_username') or task.get('created_by') or task.get('account_username'))
    return bool(task_owner and task_owner == recipient_owner_key)


def task_context_from_notification_event(notification_event: dict[str, Any] | None, recipient: str = '') -> dict[str, Any]:
    event = notification_event if isinstance(notification_event, dict) else {}
    recipient_owner_key = notification_owner_key(recipient, event) if recipient else ''
    task_id = (
        news_crawler.clean_text(event.get('task_id'))
        or news_crawler.clean_text(event.get('job_id'))
        or news_crawler.clean_text(event.get('schedule_task_id'))
        or news_crawler.clean_text(event.get('failed_task_id'))
    )
    task = event.get('task') if isinstance(event.get('task'), dict) else {}
    if task and recipient_owner_key and not task_owner_matches_recipient(task, recipient_owner_key):
        task = {}
    if task_id:
        stored_task = load_persisted_job(task_id)
        if isinstance(stored_task, dict) and task_owner_matches_recipient(stored_task, recipient_owner_key):
            task = {**stored_task, **task}
    form_state = task.get('form_state') if isinstance(task.get('form_state'), dict) else {}
    copy_config = task.get('copy_config') if isinstance(task.get('copy_config'), dict) else {}
    country_label = resolve_notification_country(event, task, form_state)
    task_name = (
        news_crawler.clean_text(event.get('task_name'))
        or news_crawler.clean_text(task.get('task_name'))
        or news_crawler.clean_text(task.get('title'))
        or news_crawler.clean_text(form_state.get('task_name'))
    )
    download_url = news_crawler.clean_text(event.get('download_url'))
    if not download_url and task_id and task_has_generated_result(task):
        download_url = task_result_url(task_id)
    completed_date, completed_time = resolve_notification_completed_parts(event, task)
    status = resolve_notification_status(event, task)
    return {
        'task_id': task_id,
        'task_name': task_name,
        'download_url': download_url,
        'brand_count': resolve_notification_brand_count(event, task, form_state),
        'brands': resolve_notification_brands(event, task, form_state, copy_config),
        'news_count': resolve_notification_news_count(event, task),
        'country': country_label,
        'status': status,
        'error_message': news_crawler.clean_text(event.get('error_message') or task.get('error_message') or task.get('error')),
        'date': completed_date,
        'time': completed_time,
        'date_range': resolve_notification_date_range(event, task, form_state, copy_config),
        'schedule_info': resolve_notification_schedule_info(event, task, form_state, copy_config),
        'schedule_manage_url': resolve_notification_schedule_manage_url(event, task_id),
        'failure_detail_url': resolve_notification_failure_detail_url(event, task_id, task),
    }


def resolve_notification_country(event: dict[str, Any], task: dict[str, Any], form_state: dict[str, Any]) -> str:
    raw_country = (
        news_crawler.clean_text(event.get('country'))
        or news_crawler.clean_text(task.get('country'))
        or news_crawler.clean_text(task.get('country_label'))
        or news_crawler.clean_text(form_state.get('country'))
        or news_crawler.clean_text(form_state.get('country_label'))
    )
    if raw_country:
        return raw_country
    country_code = normalize_country_request(
        event.get('country_code')
        or task.get('country_code')
        or form_state.get('country_code')
        or DEFAULT_COUNTRY_CODE
    )
    try:
        return news_crawler.clean_text(get_country_config(country_code).get('label')) or country_code
    except Exception:
        return country_code


def resolve_notification_brand_count(event: dict[str, Any], task: dict[str, Any], form_state: dict[str, Any]) -> int:
    if event.get('brand_count') not in {None, ''}:
        try:
            return int(event.get('brand_count') or 0)
        except (TypeError, ValueError):
            return 0
    brand_list = task.get('brand_list')
    if not isinstance(brand_list, list):
        brand_list = form_state.get('brand_list')
    if isinstance(brand_list, list):
        return len([brand for brand in brand_list if news_crawler.clean_text(brand)])
    return 0


def normalize_notification_brand_list(value: Any) -> list[str]:
    if isinstance(value, list):
        raw_items = value
    else:
        raw_items = parse_platform_text(str(value or ''))
    brands: list[str] = []
    seen: set[str] = set()
    for item in raw_items:
        label = user_platform_display_label(news_crawler.clean_text(item))
        normalized = label.lower()
        if label and normalized not in seen:
            brands.append(label)
            seen.add(normalized)
    return brands


def resolve_notification_brands(
    event: dict[str, Any],
    task: dict[str, Any],
    form_state: dict[str, Any],
    copy_config: dict[str, Any],
) -> str:
    candidates = [
        event.get('brands'),
        event.get('brand_list'),
        task.get('brand_list'),
        task.get('platforms'),
        task.get('news_platforms_text'),
        form_state.get('brand_list'),
        form_state.get('platforms'),
        form_state.get('news_platforms_text'),
        copy_config.get('platforms'),
    ]
    for candidate in candidates:
        brands = normalize_notification_brand_list(candidate)
        if brands:
            return '、'.join(brands)
    return ''


def resolve_notification_news_count(event: dict[str, Any], task: dict[str, Any]) -> int:
    if event.get('news_count') not in {None, ''}:
        try:
            return int(event.get('news_count') or 0)
        except (TypeError, ValueError):
            return 0
    task_result = task.get('task_result') if isinstance(task.get('task_result'), dict) else {}
    try:
        return int(task_result.get('news_count') or 0)
    except (TypeError, ValueError):
        return 0


def resolve_notification_status(event: dict[str, Any], task: dict[str, Any]) -> str:
    raw_status = (
        news_crawler.clean_text(event.get('status'))
        or news_crawler.clean_text(task.get('status'))
    ).lower()
    status_labels = {
        'completed': '已完成',
        'complete': '已完成',
        'success': '已完成',
        'succeeded': '已完成',
        'failed': '执行失败',
        'failure': '执行失败',
        'error': '执行失败',
        'partial': '部分完成',
        'partially_completed': '部分完成',
        'partial_completed': '部分完成',
        'running': '执行中',
        'queued': '排队中',
        'draft': '未开始',
    }
    if raw_status in status_labels:
        return status_labels[raw_status]
    return news_crawler.clean_text(event.get('status_label') or task.get('status_label')) or news_crawler.clean_text(event.get('status') or task.get('status'))


def resolve_notification_completed_parts(event: dict[str, Any], task: dict[str, Any]) -> tuple[str, str]:
    raw_completed_at = (
        news_crawler.clean_text(event.get('completed_at'))
        or news_crawler.clean_text(task.get('completed_at'))
        or news_crawler.clean_text(task.get('finished_at_display'))
    )
    if not raw_completed_at and task.get('finished_at'):
        try:
            raw_completed_at = datetime.fromtimestamp(float(task.get('finished_at'))).strftime('%Y-%m-%d %H:%M:%S')
        except (TypeError, ValueError, OSError):
            raw_completed_at = ''
    if not raw_completed_at:
        return '', ''
    normalized = raw_completed_at.replace('T', ' ').strip()
    match = re.match(r'(\d{4}-\d{2}-\d{2})(?:\s+(\d{2}:\d{2}(?::\d{2})?))?', normalized)
    if not match:
        return '', ''
    time_value = match.group(2) or ''
    if re.fullmatch(r'\d{2}:\d{2}', time_value):
        time_value = f'{time_value}:00'
    return match.group(1), time_value


def resolve_notification_date_range(
    event: dict[str, Any],
    task: dict[str, Any],
    form_state: dict[str, Any],
    copy_config: dict[str, Any],
) -> str:
    direct_value = news_crawler.clean_text(event.get('date_range') or task.get('date_range') or copy_config.get('range_value'))
    if direct_value:
        return direct_value
    start_value = news_crawler.clean_text(
        event.get('start_date') or task.get('start_date') or form_state.get('start_date') or copy_config.get('start_date')
    )[:10]
    end_value = news_crawler.clean_text(
        event.get('end_date') or task.get('end_date') or form_state.get('end_date') or copy_config.get('end_date')
    )[:10]
    if start_value and end_value:
        return f'{start_value} 至 {end_value}'
    days_value = news_crawler.clean_text(event.get('days') or task.get('days') or form_state.get('days') or copy_config.get('days'))
    if days_value:
        return f'最近{days_value}天'
    return ''


def resolve_notification_schedule_info(
    event: dict[str, Any],
    task: dict[str, Any],
    form_state: dict[str, Any],
    copy_config: dict[str, Any],
) -> str:
    direct_value = news_crawler.clean_text(event.get('schedule_info') or task.get('schedule_info'))
    if direct_value:
        return direct_value
    enabled_value = event.get('schedule_enabled')
    if enabled_value in {None, ''}:
        enabled_value = task.get('schedule_enabled')
    if enabled_value in {None, ''}:
        enabled_value = form_state.get('schedule_enabled')
    if enabled_value in {None, ''}:
        enabled_value = copy_config.get('schedule_enabled')
    enabled = bool(enabled_value) and str(enabled_value).strip().lower() not in {'0', 'false', 'no', 'off'}
    if not enabled:
        return '未开启定时任务'
    frequency = news_crawler.clean_text(
        event.get('schedule_frequency')
        or task.get('schedule_frequency')
        or form_state.get('schedule_frequency')
        or copy_config.get('schedule_frequency')
        or ''
    )
    schedule_time = news_crawler.clean_text(
        event.get('schedule_time') or task.get('schedule_time') or form_state.get('schedule_time') or copy_config.get('schedule_time') or '09:00'
    )
    weekdays = event.get('schedule_weekdays') or task.get('schedule_weekdays') or form_state.get('schedule_weekdays') or copy_config.get('schedule_weekdays')
    if isinstance(weekdays, list) and weekdays:
        weekday_text = '、'.join(news_crawler.clean_text(item) for item in weekdays if news_crawler.clean_text(item))
        if weekday_text:
            frequency = f'每周{weekday_text}'
    return f'{frequency} {schedule_time} 自动执行'.strip()


def resolve_notification_schedule_manage_url(event: dict[str, Any], task_id: str) -> str:
    direct_value = news_crawler.clean_text(event.get('schedule_manage_url'))
    if direct_value:
        return direct_value
    normalized_task_id = news_crawler.clean_text(task_id)
    try:
        base_url = url_for('index', _external=True)
    except RuntimeError:
        base_url = '/'
    if not normalized_task_id:
        return f'{base_url}#user-home-section'
    separator = '&' if '?' in base_url else '?'
    return f'{base_url}{separator}task_id={normalized_task_id}&panel=schedule#user-home-section'


def resolve_notification_failure_detail_url(event: dict[str, Any], task_id: str, task: dict[str, Any]) -> str:
    direct_value = news_crawler.clean_text(event.get('failure_detail_url'))
    if direct_value:
        return direct_value
    normalized_task_id = news_crawler.clean_text(task_id)
    if not normalized_task_id:
        return ''
    status = (news_crawler.clean_text(event.get('status') or task.get('status')) or '').lower()
    status_label = news_crawler.clean_text(event.get('status_label') or task.get('status_label'))
    is_failed = status in {'failed', 'failure', 'error'} or status_label == '失败' or bool(event.get('failed_task_id'))
    if not is_failed:
        return ''
    try:
        return url_for('task_failure_detail_page', task_id=normalized_task_id, _external=True)
    except RuntimeError:
        return f'/tasks/{normalized_task_id}/failure'


def task_has_generated_result(task: dict[str, Any]) -> bool:
    if not isinstance(task, dict):
        return False
    if news_crawler.clean_text(task.get('briefing_download_url')) or news_crawler.clean_text(task.get('summary_excel_download_url')):
        return True
    export_artifacts = task.get('export_artifacts') if isinstance(task.get('export_artifacts'), dict) else {}
    if news_crawler.clean_text(export_artifacts.get('briefing_filename')) or news_crawler.clean_text(export_artifacts.get('summary_excel_filename')):
        return True
    return int(task.get('article_count') or 0) > 0 and str(task.get('status') or '').strip().lower() == 'completed'


def task_result_url(task_id: str) -> str:
    normalized_task_id = news_crawler.clean_text(task_id)
    if not normalized_task_id:
        return ''
    try:
        return url_for('task_result_page', task_id=normalized_task_id, _external=True)
    except RuntimeError:
        return f'/tasks/{normalized_task_id}/result'


def resolve_email_template_variables(
    recipient: str,
    notification_event: dict[str, Any] | None = None,
    username: str = '',
    code: str = '',
) -> dict[str, str]:
    task_context = task_context_from_notification_event(notification_event, recipient)
    resolved_username = resolve_notification_recipient_username(recipient, notification_event, username)
    return email_template_variables_for_recipient(
        recipient,
        username=resolved_username,
        code=code,
        task=task_context.get('task_name') or '',
        download_url=task_context.get('download_url') or '',
        brand_count=task_context.get('brand_count') or '',
        brands=task_context.get('brands') or '',
        news_count=task_context.get('news_count') or '',
        country=task_context.get('country') or '',
        status=task_context.get('status') or '',
        error_message=task_context.get('error_message') or '',
        date=task_context.get('date') or '',
        time=task_context.get('time') or '',
        date_range=task_context.get('date_range') or '',
        schedule_info=task_context.get('schedule_info') or '',
        schedule_manage_url=task_context.get('schedule_manage_url') or '',
        failure_detail_url=task_context.get('failure_detail_url') or '',
    )


def render_email_template_text(template_text: str, variables: dict[str, str]) -> str:
    rendered = strip_empty_download_prompt(migrate_email_download_url_variables(str(template_text or '')), variables)
    for key, value in variables.items():
        if key == 'download_url_cn' and value:
            replacement = '查看任务结果'
        elif key == 'download_url_en' and value:
            replacement = 'View task results'
        elif key == 'download_url' and value:
            replacement = '查看任务结果'
        else:
            replacement = str(value)
        rendered = rendered.replace('{{' + key + '}}', replacement)
    if re.search(r'<[a-zA-Z][^>]*>', rendered):
        rendered = re.sub(r'<br\s*/?>', '\n', rendered, flags=re.IGNORECASE)
        rendered = re.sub(r'</(p|div|h1|h2|h3|li|ul|ol)>', '\n', rendered, flags=re.IGNORECASE)
        rendered = re.sub(r'<[^>]+>', '', rendered)
        rendered = html.unescape(rendered)
    return rendered


EMAIL_BRAND_HEADER_TEXT = 'KANTAR\nInsight Engine\n\n'
EMAIL_BRAND_HEADER_PATTERN = re.compile(r'^\s*KANTAR\s*(?:\r?\n|<br\s*/?>)+\s*Insight Engine\s*(?:\r?\n|<br\s*/?>)*', re.IGNORECASE)


def email_brand_logo_src() -> str:
    try:
        if has_request_context():
            return url_for('static', filename='kantar-logo.svg', _external=True)
    except RuntimeError:
        pass
    public_base = (
        os.environ.get('APP_PUBLIC_URL', '').strip()
        or os.environ.get('PUBLIC_BASE_URL', '').strip()
        or os.environ.get('SYSTEM_PUBLIC_URL', '').strip()
    )
    if public_base:
        return f"{public_base.rstrip('/')}/static/kantar-logo.svg"
    logo_path = Path(app.static_folder or '') / 'kantar-logo.svg'
    try:
        encoded_logo = base64.b64encode(logo_path.read_bytes()).decode('ascii')
        return f'data:image/svg+xml;base64,{encoded_logo}'
    except OSError:
        return ''


def render_email_brand_header_html() -> str:
    return (
        '<div style="margin:0 0 22px 0;padding:0 0 18px 0;border-bottom:1px solid #edf0f3;">'
        '<img src="cid:kantar-logo" alt="KANTAR" '
        'style="display:block;width:240px;max-width:72%;height:auto;margin:0 0 10px 0;border:0;">'
        '<div style="font-size:30px;line-height:1.1;font-weight:900;color:#111827;">Insight Engine</div>'
        '</div>'
    )


def render_email_template_html(template_text: str, variables: dict[str, str]) -> str:
    source_text = strip_empty_download_prompt(migrate_email_download_url_variables(str(template_text or '')), variables)
    brand_match = EMAIL_BRAND_HEADER_PATTERN.match(source_text)
    has_brand_header = bool(brand_match)
    if brand_match:
        source_text = source_text[brand_match.end():].lstrip('\r\n ')
    source_is_html = bool(re.search(r'<[a-zA-Z][^>]*>', source_text))
    rendered = source_text if source_is_html else html.escape(source_text)
    for key, value in variables.items():
        token = '{{' + key + '}}'
        escaped_token = token if source_is_html else html.escape(token)
        if key in {'download_url', 'download_url_cn', 'download_url_en'}:
            label = 'View task results' if key == 'download_url_en' else '查看任务结果'
            replacement = (
                f'<a href="{html.escape(str(value), quote=True)}" target="_blank" rel="noopener">{label}</a>'
                if value
                else ''
            )
        elif key in {'schedule_manage_url', 'failure_detail_url'}:
            replacement = (
                f'<a href="{html.escape(str(value), quote=True)}" target="_blank" rel="noopener">{html.escape(str(value))}</a>'
                if value
                else ''
            )
        else:
            replacement = html.escape(str(value))
        rendered = rendered.replace(escaped_token, replacement)
    if not source_is_html:
        rendered = rendered.replace('\n', '<br>')
    return f'{render_email_brand_header_html()}{rendered}' if has_brand_header else rendered


def strip_empty_download_prompt(template_text: str, variables: dict[str, str]) -> str:
    if variables.get('download_url') or variables.get('download_url_cn') or variables.get('download_url_en'):
        return str(template_text or '')
    lines = str(template_text or '').splitlines()
    next_lines: list[str] = []
    for line in lines:
        if '{{download_url}}' in line or '{{download_url_cn}}' in line or '{{download_url_en}}' in line:
            if next_lines and re.search(r'(下载|链接|结果)', next_lines[-1]):
                next_lines.pop()
            continue
        next_lines.append(line)
    return '\n'.join(next_lines)


def migrate_email_download_url_variables(template_text: str) -> str:
    text = str(template_text or '')
    legacy_token = '{{download_url}}'
    if legacy_token not in text:
        return text
    english_match = re.search(r'\n\s*Dear\s+\{\{username\}\}', text, flags=re.IGNORECASE)
    if not english_match:
        return text.replace(legacy_token, '{{download_url_cn}}')
    chinese_section = text[:english_match.start()].replace(legacy_token, '{{download_url_cn}}')
    english_section = text[english_match.start():].replace(legacy_token, '{{download_url_en}}')
    return f'{chinese_section}{english_section}'


EMAIL_LOG_TEMPLATE_LABELS = {
    'task_completed': '任务完成通知',
    'scheduled_task_completed': '定时任务执行通知',
    'task_failed': '任务失败通知',
    'smtp_test': '邮箱服务测试',
    'template_test': '模板测试',
    'email_verification': '邮箱验证码',
    'password_code': '密码重置验证码',
}

EMAIL_TEMPLATE_KEY_TO_LOG_TYPE = {
    'task_complete': 'task_completed',
    'scheduled_task': 'scheduled_task_completed',
    'task_failed': 'task_failed',
}

EMAIL_TEMPLATE_ALLOWED_VARIABLES = {
    'site_name', 'code', 'expire_minutes', 'username',
    'task_name', 'task_name_cn', 'task_name_en',
    'country', 'country_cn', 'country_en',
    'date_range', 'date_range_cn', 'date_range_en',
    'schedule_info', 'schedule_info_cn', 'schedule_info_en',
    'status', 'status_cn', 'status_en',
    'error_message', 'error_message_cn', 'error_message_en',
    'brands', 'brand_count', 'news_count', 'date', 'time',
    'download_url', 'download_url_cn', 'download_url_en',
    'schedule_manage_url', 'failure_detail_url',
}

EMAIL_TEMPLATE_REQUIRED_VARIABLES = {
    'task_complete': {'task_name', 'download_url', 'news_count'},
    'scheduled_task': {'task_name', 'schedule_info', 'download_url'},
    'task_failed': {'task_name', 'error_message', 'failure_detail_url'},
}


def extract_email_template_variables(*parts: str) -> set[str]:
    found: set[str] = set()
    for part in parts:
        for match in re.findall(r'\{\{\s*([a-zA-Z_][a-zA-Z0-9_]*)\s*\}\}', str(part or '')):
            found.add(match)
    return found


def validate_email_template_payload(template_key: str, subject: str, body: str) -> str:
    variables = extract_email_template_variables(subject, body)
    unknown = sorted(item for item in variables if item not in EMAIL_TEMPLATE_ALLOWED_VARIABLES)
    if unknown:
        return '模板包含未知变量：' + ', '.join(f'{{{{{item}}}}}' for item in unknown)
    required = EMAIL_TEMPLATE_REQUIRED_VARIABLES.get(template_key, set())
    missing = []
    for item in sorted(required):
        family = {item, f'{item}_cn', f'{item}_en'}
        if not variables.intersection(family):
            missing.append(item)
    if missing:
        return '模板缺少必需变量：' + ', '.join(f'{{{{{item}}}}}' for item in missing)
    return ''


def format_email_log_time(timestamp: Any) -> str:
    try:
        value = int(timestamp or 0)
    except (TypeError, ValueError):
        value = 0
    return datetime.fromtimestamp(value).strftime('%Y-%m-%d %H:%M:%S') if value > 0 else ''


def serialize_email_log(row: dict[str, Any]) -> dict[str, Any]:
    template_type = news_crawler.clean_text(row.get('template_type'))
    status = news_crawler.clean_text(row.get('status')) or 'failed'
    email_source = news_crawler.clean_text(row.get('email_source'))
    return {
        'id': int(row.get('id') or 0),
        'template_type': template_type,
        'scene': EMAIL_LOG_TEMPLATE_LABELS.get(template_type, template_type or '-'),
        'receiver_email': news_crawler.clean_text(row.get('receiver_email')),
        'subject': str(row.get('subject') or ''),
        'status': status,
        'status_label': {'sending': '发送中', 'success': '发送成功', 'failed': '发送失败'}.get(status, status),
        'created_at': format_email_log_time(row.get('created_at')),
        'sent_at': format_email_log_time(row.get('sent_at')),
        'task_id': news_crawler.clean_text(row.get('task_id')),
        'task_name': news_crawler.clean_text(row.get('task_name')),
        'email_source': email_source,
        'email_source_label': {
            'task_email': '任务通知邮箱',
            'scheduled_email': '定时任务邮箱',
            'user_email': '用户注册邮箱',
            'smtp_test': '邮箱服务测试',
            'template_test': '模板测试',
            'resend': '重新发送',
        }.get(email_source, email_source or '-'),
    }


def serialize_email_log_detail(row: dict[str, Any]) -> dict[str, Any]:
    payload = serialize_email_log(row)
    body_text = str(row.get('body_text') or '')
    body_html = str(row.get('body_html') or '')
    if payload.get('template_type') == 'smtp_test' and not body_text and not body_html:
        body_text = SMTP_TEST_BODY
    payload.update(
        {
            'body_text': body_text,
            'body_html': body_html,
            'template_id': news_crawler.clean_text(row.get('template_id')) or news_crawler.clean_text(row.get('template_type')),
            'template_version': news_crawler.clean_text(row.get('template_version')) or 'v1.2',
            'language': news_crawler.clean_text(row.get('language')) or '中文 + English',
            'smtp_provider': news_crawler.clean_text(row.get('smtp_provider')) or '-',
            'email_source': news_crawler.clean_text(row.get('email_source')),
            'error_code': news_crawler.clean_text(row.get('error_code')),
            'error_message': str(row.get('error_message') or ''),
        }
    )
    return payload


SMTP_TEST_SUBJECT = '邮箱服务测试'
SMTP_TEST_BODY = '这是一封邮箱服务测试邮件。如果你收到这封邮件，说明当前邮箱服务配置已连接成功。'


def smtp_provider_label_from_settings(settings: dict[str, Any] | None) -> str:
    settings = settings if isinstance(settings, dict) else {}
    provider = news_crawler.clean_text(settings.get('provider'))
    label = EMAIL_PROVIDER_LABELS.get(provider, provider)
    host = news_crawler.clean_text(settings.get('smtp_host'))
    return label or host or 'SMTP'


def current_smtp_provider_label() -> str:
    return smtp_provider_label_from_settings(read_email_settings())


def email_service_configured(settings: dict[str, Any] | None = None) -> bool:
    candidate = settings if isinstance(settings, dict) else read_email_settings()
    effective = effective_email_settings(candidate)
    sender = news_crawler.clean_text(effective.get('from_address') or effective.get('username'))
    password = str(effective.get('password') or '')
    smtp_host = news_crawler.clean_text(effective.get('smtp_host'))
    return bool(sender and password and smtp_host)


def create_email_log(
    template_type: str,
    receiver_email: str,
    subject: str,
    notification_event: dict[str, Any] | None = None,
    *,
    body_text: str = '',
    body_html: str = '',
    template_id: str = '',
    template_version: str = 'v1.2',
    language: str = '中文 + English',
    email_source: str = '',
) -> int:
    event = notification_event if isinstance(notification_event, dict) else {}
    return db_store.create_email_log(
        template_type,
        receiver_email,
        subject,
        body_text=body_text,
        body_html=body_html,
        template_id=template_id or template_type,
        template_version=template_version,
        language=language,
        smtp_provider=current_smtp_provider_label(),
        email_source=email_source or news_crawler.clean_text(event.get('email_source')),
        task_id=news_crawler.clean_text(event.get('task_id') or event.get('job_id') or event.get('schedule_task_id') or event.get('failed_task_id')),
        task_name=news_crawler.clean_text(event.get('task_name')),
    )


def send_logged_template_email(
    template_key: str,
    receiver_email: str,
    notification_event: dict[str, Any] | None = None,
    *,
    username: str = '',
    email_source: str = '',
) -> int:
    if not email_service_configured():
        raise RuntimeError('邮箱服务尚未配置。')
    template = read_email_templates().get(template_key) or {}
    variables = resolve_email_template_variables(receiver_email, notification_event, username=username)
    subject = render_email_template_text(str(template.get('subject') or ''), variables)
    body = render_email_template_text(str(template.get('body') or ''), variables)
    html_body = render_email_template_html(str(template.get('body') or ''), variables)
    template_type = EMAIL_TEMPLATE_KEY_TO_LOG_TYPE.get(template_key, template_key)
    log_id = create_email_log(
        template_type,
        receiver_email,
        subject,
        notification_event,
        body_text=body,
        body_html=html_body,
        template_id=template_key,
        email_source=email_source,
    )
    try:
        send_email_message(receiver_email, subject, body, html_body=html_body)
    except Exception as exc:
        db_store.update_email_log_status(log_id, 'failed', error_code=exc.__class__.__name__, error_message=str(exc))
        raise
    db_store.update_email_log_status(log_id, 'success')
    return log_id


def app_secret_bytes() -> bytes:
    secret_key = app.secret_key or b''
    return secret_key if isinstance(secret_key, bytes) else str(secret_key).encode('utf-8')


def store_email_verification_code(email: str, code: str) -> None:
    session[AUTH_EMAIL_CODE_SESSION_KEY] = {
        'email': news_crawler.clean_text(email).lower(),
        'code_hash': hmac.new(app_secret_bytes(), code.encode('utf-8'), hashlib.sha256).hexdigest(),
        'expires_at': time.time() + AUTH_EMAIL_CODE_TTL_SECONDS,
    }


def verify_email_code(email: str, code: str) -> bool:
    payload = session.get(AUTH_EMAIL_CODE_SESSION_KEY)
    if not isinstance(payload, dict):
        return False
    if time.time() > float(payload.get('expires_at') or 0):
        session.pop(AUTH_EMAIL_CODE_SESSION_KEY, None)
        return False
    normalized_email = news_crawler.clean_text(email).lower()
    if normalized_email != str(payload.get('email') or ''):
        return False
    expected_hash = str(payload.get('code_hash') or '')
    actual_hash = hmac.new(app_secret_bytes(), str(code or '').strip().encode('utf-8'), hashlib.sha256).hexdigest()
    return hmac.compare_digest(actual_hash, expected_hash)


def build_user_account(username: str, password: str, email: str = '') -> dict[str, str]:
    normalized_username = str(username or '').strip()
    normalized_email = str(email or '').strip()
    normalized_password = str(password or '')
    salt_hex, password_hash = hash_admin_password(password)
    return {
        'user_id': uuid.uuid4().hex,
        'username': normalized_username,
        'email': normalized_email,
        'role': 'user',
        'status': 'enabled',
        'admin_password_salt': salt_hex,
        'admin_password_hash': password_hash,
        'created_at': datetime.now().isoformat(timespec='seconds'),
    }


SYSTEM_DEFAULT_TEMPLATE_USERNAME = 'admin'
DEFAULT_PROJECT_SOURCE_TEMPLATE_KEY = 'default_project_source_urls_by_country_template'
DEFAULT_EXTRA_MAPPING_TEMPLATE_KEY = 'default_extra_mapping_records_by_country_template'
DEFAULT_MAPPING_SETTINGS_TEMPLATE_KEY = 'default_mapping_settings_by_country_template'
DEFAULT_USER_COUNTRY_SETTINGS_TEMPLATE_KEY = 'default_user_country_settings_template'


def empty_initial_user_model_settings() -> dict[str, Any]:
    return {
        'survey_api_url': '',
        'survey_api_key': '',
        'survey_api_model': '',
        'provider_api_keys': {
            'gemini': '',
            'azure': '',
            'deepseek': '',
            'custom': '',
        },
        'custom_api_url': '',
        'custom_api_model': '',
        'custom_models': [],
        'model_test_status': {},
    }


def app_settings_user_key(username: str) -> str:
    return web_settings_utils.normalize_user_model_settings_key(username)


def template_user_project_sources_snapshot(payload: dict[str, Any]) -> dict[str, list[dict[str, Any]]] | None:
    all_user_sources = payload.get('user_project_source_urls_by_country')
    template_key = app_settings_user_key(SYSTEM_DEFAULT_TEMPLATE_USERNAME)
    if isinstance(all_user_sources, dict):
        for key, value in all_user_sources.items():
            if app_settings_user_key(str(key)) == template_key and isinstance(value, dict):
                return normalize_project_source_payload_for_save(deepcopy(value))
    return None


def project_source_payload_has_urls(payload: Any) -> bool:
    if not isinstance(payload, dict):
        return False
    return any(isinstance(items, list) and bool(items) for items in payload.values())


def template_user_project_sources(payload: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    fixed_template = payload.get(DEFAULT_PROJECT_SOURCE_TEMPLATE_KEY)
    if isinstance(fixed_template, dict):
        normalized_template = normalize_project_sources_for_display(
            normalize_project_source_payload_for_save(deepcopy(fixed_template))
        )
        if project_source_payload_has_urls(normalized_template):
            payload[DEFAULT_PROJECT_SOURCE_TEMPLATE_KEY] = deepcopy(normalized_template)
            return normalized_template
    snapshot = template_user_project_sources_snapshot(payload)
    if snapshot is None or not project_source_payload_has_urls(snapshot):
        snapshot = build_project_source_urls_by_country(include_user_saved=False)
    snapshot = normalize_project_sources_for_display(snapshot)
    payload[DEFAULT_PROJECT_SOURCE_TEMPLATE_KEY] = deepcopy(snapshot)
    return snapshot


def template_extra_mapping_records_by_country_snapshot(payload: dict[str, Any]) -> dict[str, list[dict[str, str]]] | None:
    template_key = app_settings_user_key(SYSTEM_DEFAULT_TEMPLATE_USERNAME)
    user_records = payload.get('user_extra_mapping_records_by_country')
    if isinstance(user_records, dict):
        for key, value in user_records.items():
            if app_settings_user_key(str(key)) == template_key and isinstance(value, dict):
                return {
                    normalize_country_request(country_code): normalize_extra_mapping_records_payload(records)
                    for country_code, records in deepcopy(value).items()
                    if normalize_country_request(country_code)
                }
    return None


def system_extra_mapping_records_by_country_snapshot() -> dict[str, list[dict[str, str]]]:
    records_by_country: dict[str, list[dict[str, str]]] = {}
    country_codes = {normalize_country_request(code) for code in COUNTRY_CONFIGS}
    country_codes.update(PROJECT_SOURCE_COUNTRY_CODES.values())
    for country_code in sorted(code for code in country_codes if code):
        path = extra_mapping_records_path(country_code)
        records_by_country[country_code] = read_extra_mapping_records_from_path(path)
    return records_by_country


def template_extra_mapping_records_by_country(payload: dict[str, Any] | None = None) -> dict[str, list[dict[str, str]]]:
    payload = payload if isinstance(payload, dict) else read_app_settings()
    fixed_template = payload.get(DEFAULT_EXTRA_MAPPING_TEMPLATE_KEY)
    if isinstance(fixed_template, dict):
        return {
            normalize_country_request(country_code): normalize_extra_mapping_records_payload(records)
            for country_code, records in deepcopy(fixed_template).items()
            if normalize_country_request(country_code)
        }
    snapshot = template_extra_mapping_records_by_country_snapshot(payload)
    if snapshot is None:
        snapshot = system_extra_mapping_records_by_country_snapshot()
    payload[DEFAULT_EXTRA_MAPPING_TEMPLATE_KEY] = deepcopy(snapshot)
    return snapshot


def template_mapping_settings_by_country_snapshot(payload: dict[str, Any]) -> dict[str, dict[str, list[str]]] | None:
    template_key = app_settings_user_key(SYSTEM_DEFAULT_TEMPLATE_USERNAME)
    user_settings = payload.get('user_mapping_settings_by_country')
    if isinstance(user_settings, dict):
        for key, value in user_settings.items():
            if app_settings_user_key(str(key)) == template_key and isinstance(value, dict):
                return deepcopy(value)
    return None


def system_mapping_settings_by_country_snapshot() -> dict[str, dict[str, list[str]]]:
    settings_by_country: dict[str, dict[str, list[str]]] = {}
    country_codes = {normalize_country_request(code) for code in COUNTRY_CONFIGS}
    country_codes.update(PROJECT_SOURCE_COUNTRY_CODES.values())
    for country_code in sorted(code for code in country_codes if code):
        country_config = get_country_config(country_code)
        settings_by_country[country_code] = {
            'disabled_survey_question_ids': [
                value
                for value in (country_config.get('disabled_survey_question_ids') or [])
                if isinstance(value, str) and value.strip()
            ],
            'custom_mapping_dimensions': [
                value
                for value in (country_config.get('custom_mapping_dimensions') or [])
                if isinstance(value, str) and value.strip()
            ],
        }
    return settings_by_country


def template_mapping_settings_by_country(payload: dict[str, Any] | None = None) -> dict[str, dict[str, list[str]]]:
    payload = payload if isinstance(payload, dict) else read_app_settings()
    fixed_template = payload.get(DEFAULT_MAPPING_SETTINGS_TEMPLATE_KEY)
    if isinstance(fixed_template, dict):
        return deepcopy(fixed_template)
    snapshot = template_mapping_settings_by_country_snapshot(payload)
    if snapshot is None:
        snapshot = system_mapping_settings_by_country_snapshot()
    payload[DEFAULT_MAPPING_SETTINGS_TEMPLATE_KEY] = deepcopy(snapshot)
    return snapshot


def template_user_country_settings_snapshot(payload: dict[str, Any]) -> dict[str, dict[str, Any]] | None:
    template_key = app_settings_user_key(SYSTEM_DEFAULT_TEMPLATE_USERNAME)
    all_user_settings = payload.get('user_country_settings')
    if isinstance(all_user_settings, dict):
        for key, value in all_user_settings.items():
            if app_settings_user_key(str(key)) == template_key and isinstance(value, dict):
                return {
                    normalize_country_request(country_code): deepcopy(country_payload)
                    for country_code, country_payload in value.items()
                    if normalize_country_request(country_code) and isinstance(country_payload, dict)
                }
    return None


def template_user_country_settings(payload: dict[str, Any]) -> dict[str, dict[str, Any]]:
    fixed_template = payload.get(DEFAULT_USER_COUNTRY_SETTINGS_TEMPLATE_KEY)
    if isinstance(fixed_template, dict) and fixed_template:
        return {
            normalize_country_request(country_code): deepcopy(country_payload)
            for country_code, country_payload in fixed_template.items()
            if normalize_country_request(country_code) and isinstance(country_payload, dict)
        }
    snapshot = template_user_country_settings_snapshot(payload) or {}
    payload[DEFAULT_USER_COUNTRY_SETTINGS_TEMPLATE_KEY] = deepcopy(snapshot)
    return snapshot


def initialize_new_user_defaults(payload: dict[str, Any], username: str) -> None:
    user_key = app_settings_user_key(username)
    user_model_settings = payload.get('user_model_settings')
    if not isinstance(user_model_settings, dict):
        user_model_settings = {}
    user_model_settings[user_key] = empty_initial_user_model_settings()
    payload['user_model_settings'] = user_model_settings

    all_user_sources = payload.get('user_project_source_urls_by_country')
    if not isinstance(all_user_sources, dict):
        all_user_sources = {}
    all_user_sources[user_key] = template_user_project_sources(payload)
    payload['user_project_source_urls_by_country'] = all_user_sources

    user_mapping_records = payload.get('user_extra_mapping_records_by_country')
    if not isinstance(user_mapping_records, dict):
        user_mapping_records = {}
    user_mapping_records[user_key] = template_extra_mapping_records_by_country(payload)
    payload['user_extra_mapping_records_by_country'] = user_mapping_records

    user_mapping_settings = payload.get('user_mapping_settings_by_country')
    if not isinstance(user_mapping_settings, dict):
        user_mapping_settings = {}
    user_mapping_settings[user_key] = template_mapping_settings_by_country(payload)
    payload['user_mapping_settings_by_country'] = user_mapping_settings

    user_country_settings = payload.get('user_country_settings')
    if not isinstance(user_country_settings, dict):
        user_country_settings = {}
    defaults = template_user_country_settings(payload)
    safe_defaults = {}
    for code, settings in defaults.items():
        safe_defaults[code] = {}
        for section in ('news_form_state','news_filter_state'):
            state = settings.get(section)
            if isinstance(state, dict):
                safe_defaults[code][section] = {
                    k:v for k,v in state.items() if k in {
                        'date_mode','days','translate_to','recall_mode','news_platforms_text','news_sides',
                        'survey_filter_mode','promo_search_engine','related_news_search_enabled',
                        'report_ranking_search_enabled','brand_preset','output_dir','task_name'
                    }
                }
                if section == 'news_form_state' and account_scope.web_login():
                    safe_defaults[code][section].pop('task_name',None)
                    safe_defaults[code][section]['output_dir'] = 'outputs'
    user_country_settings[user_key] = safe_defaults
    payload['user_country_settings'] = user_country_settings


def save_user_account(username: str, password: str, email: str = '') -> None:
    with APP_SETTINGS_RW_LOCK:
        _add_user_account(username, password, email)


def _add_user_account(username: str, password: str, email: str = '') -> None:
    payload = read_app_settings()
    users = auth_users()
    if auth_identity_exists(username) or (email and auth_identity_exists(email)):
        raise ValueError('用户名或邮箱已被使用。')
    if app_settings_user_key(username) in payload.get('retired_account_names', []):
        raise ValueError('这个用户名曾用于其他账号，请换一个用户名。')
    new_user = build_user_account(username, password, email)
    if not users:
        new_user['role'] = 'admin'
    users.append(new_user)
    payload['auth'] = {'users': users}
    initialize_new_user_defaults(payload, username)
    write_app_settings(payload)


def save_admin_password(password: str) -> None:
    payload = read_app_settings()
    users = auth_users()
    if users:
        updated_user = dict(users[0])
        salt_hex, password_hash = hash_admin_password(password)
        updated_user['admin_password_salt'] = salt_hex
        updated_user['admin_password_hash'] = password_hash
        updated_user['password_updated_at'] = datetime.now().isoformat(timespec='seconds')
        users[0] = updated_user
        payload['auth'] = {'users': users}
        write_app_settings(payload)
        return
    save_user_account(configured_username() or 'admin', password)


def verify_user_password(user: dict[str, Any], password: str) -> bool:
    salt_hex = str(user.get('admin_password_salt') or '')
    expected_hash = str(user.get('admin_password_hash') or '')
    if not salt_hex or not expected_hash:
        return False
    try:
        _, actual_hash = hash_admin_password(password, salt_hex)
    except ValueError:
        return False
    return hmac.compare_digest(actual_hash, expected_hash)


def verify_admin_password(password: str) -> bool:
    users = auth_users()
    return bool(users and verify_user_password(users[0], password))


def find_auth_user(login: str) -> dict[str, Any] | None:
    normalized_login = news_crawler.clean_text(login).lower()
    if not normalized_login:
        return None
    for user in auth_users():
        allowed_logins = {
            news_crawler.clean_text(user.get('username')).lower(),
            news_crawler.clean_text(user.get('email')).lower(),
        }
        allowed_logins.discard('')
        if normalized_login in allowed_logins:
            return user
    return None


def find_auth_user_with_index(login: str) -> tuple[int, dict[str, Any]] | None:
    normalized_login = news_crawler.clean_text(login).lower()
    if not normalized_login:
        return None
    for index, user in enumerate(auth_users()):
        allowed_logins = {
            news_crawler.clean_text(user.get('username')).lower(),
            news_crawler.clean_text(user.get('email')).lower(),
        }
        if normalized_login in allowed_logins:
            return index, user
    return None


def auth_identity_exists(value: str) -> bool:
    return find_auth_user(value) is not None


def verify_user_credentials(username: str, password: str) -> dict[str, Any] | None:
    user_entry = find_auth_user_with_index(username)
    if not user_entry:
        return None
    index, user = user_entry
    if not is_fixed_admin_account(user, index) and normalize_account_status(user) == 'disabled':
        return None
    return user if verify_user_password(user, password) else None


def auth_user_is_disabled(user: dict[str, Any], index: int) -> bool:
    return not is_fixed_admin_account(user, index) and normalize_account_status(user) == 'disabled'


def auth_user_stable_id(user: dict[str, Any]) -> str:
    explicit_id = news_crawler.clean_text(user.get('user_id'))
    if explicit_id:
        return explicit_id
    username = news_crawler.clean_text(user.get('username')).lower()
    if username:
        return username
    return news_crawler.clean_text(user.get('email')).lower()


def find_auth_user_by_user_id(user_id: str) -> tuple[int, dict[str, Any]] | None:
    normalized_id = news_crawler.clean_text(user_id).lower()
    if not normalized_id:
        return None
    for index, user in enumerate(auth_users()):
        if auth_user_stable_id(user).lower() == normalized_id:
            return index, user
    return None


def update_auth_user_fields(identity: str, updates: dict[str, Any]) -> dict[str, Any] | None:
    with APP_SETTINGS_RW_LOCK:
        return _update_user_fields(identity, updates)


def _update_user_fields(identity: str, updates: dict[str, Any]) -> dict[str, Any] | None:
    normalized_identity = news_crawler.clean_text(identity).lower()
    if not normalized_identity or not updates:
        return None
    payload = read_app_settings()
    users = auth_users()
    updated_user: dict[str, Any] | None = None
    for index, user in enumerate(users):
        allowed_logins = {
            news_crawler.clean_text(user.get('username')).lower(),
            news_crawler.clean_text(user.get('email')).lower(),
        }
        allowed_logins.discard('')
        if normalized_identity not in allowed_logins:
            continue
        next_user = dict(user)
        next_user.update(updates)
        users[index] = next_user
        updated_user = next_user
        break
    if updated_user is None:
        return None
    payload['auth'] = {'users': users}
    write_app_settings(payload)
    return updated_user


def delete_auth_user(identity: str) -> dict[str, Any] | None:
    with APP_SETTINGS_RW_LOCK:
        return _remove_auth_user(identity)


def _remove_auth_user(identity: str) -> dict[str, Any] | None:
    normalized_identity = news_crawler.clean_text(identity).lower()
    if not normalized_identity:
        return None
    payload = read_app_settings()
    users = auth_users()
    next_users: list[dict[str, Any]] = []
    deleted_user: dict[str, Any] | None = None
    for user in users:
        allowed_logins = {
            news_crawler.clean_text(user.get('username')).lower(),
            news_crawler.clean_text(user.get('email')).lower(),
        }
        allowed_logins.discard('')
        if normalized_identity in allowed_logins and deleted_user is None:
            deleted_user = dict(user)
            continue
        next_users.append(user)
    if deleted_user is None:
        return None
    if is_fixed_admin_account(deleted_user, users.index(deleted_user)):
        return None
    name = app_settings_user_key(deleted_user.get('username') or '')
    payload['retired_account_names'] = sorted(set(payload.get('retired_account_names', [])) | {name})
    project_library.remove_account(auth_user_stable_id(deleted_user))
    USER_WEB_VIEW_STATES.pop(name, None)
    payload['auth'] = {'users': next_users}
    user_model_settings = payload.get('user_model_settings')
    if isinstance(user_model_settings, dict):
        for key in {
            web_settings_utils.normalize_user_model_settings_key(str(deleted_user.get('username') or '')),
            web_settings_utils.normalize_user_model_settings_key(str(deleted_user.get('email') or '')),
        }:
            user_model_settings.pop(key, None)
        payload['user_model_settings'] = user_model_settings
    for settings_key in ('user_project_source_urls_by_country', 'user_extra_mapping_records_by_country', 'user_mapping_settings_by_country', 'user_country_settings'):
        user_settings = payload.get(settings_key)
        if isinstance(user_settings, dict):
            for key in {
                app_settings_user_key(str(deleted_user.get('username') or '')),
                app_settings_user_key(str(deleted_user.get('email') or '')),
            }:
                user_settings.pop(key, None)
            payload[settings_key] = user_settings
    write_app_settings(payload)
    return deleted_user


def auth_session_payload(
    auth_user: dict[str, Any],
    index: int,
    session_id: str,
    now_ts: int | None = None,
) -> dict[str, Any]:
    login_ts = int(now_ts if now_ts is not None else time.time())
    return {
        'session_id': session_id,
        'user_id': auth_user_stable_id(auth_user),
        'username': str(auth_user.get('username') or auth_user.get('email') or '').strip(),
        'role': normalize_account_role(auth_user, index),
        'status': normalize_account_status(auth_user),
        'login_at': login_ts,
        'expires_at': login_ts + AUTH_SESSION_TTL_SECONDS,
        'password_updated_at': str(auth_user.get('password_updated_at') or ''),
    }


def auth_token_b64encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode('ascii').rstrip('=')


def auth_token_b64decode(value: str) -> bytes:
    padding = '=' * (-len(value) % 4)
    return base64.urlsafe_b64decode((value + padding).encode('ascii'))


def auth_token_signing_key() -> bytes:
    secret = str(app.secret_key or '').encode('utf-8')
    return hashlib.sha256(secret + b':market-news-auth-session').digest()


def encode_auth_session_token(payload: dict[str, Any]) -> str:
    token_payload = {
        key: payload.get(key)
        for key in (
            'session_id',
            'user_id',
            'username',
            'role',
            'status',
            'login_at',
            'expires_at',
            'password_updated_at',
        )
    }
    raw_payload = json.dumps(token_payload, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf-8')
    body = auth_token_b64encode(raw_payload)
    signature = hmac.new(auth_token_signing_key(), body.encode('ascii'), hashlib.sha256).digest()
    return f'{AUTH_TOKEN_VERSION}.{body}.{auth_token_b64encode(signature)}'


def decode_auth_session_token(token: str) -> dict[str, Any] | None:
    parts = str(token or '').strip().split('.')
    if len(parts) != 3 or parts[0] != AUTH_TOKEN_VERSION:
        return None
    body = parts[1]
    expected = auth_token_b64encode(hmac.new(auth_token_signing_key(), body.encode('ascii'), hashlib.sha256).digest())
    if not hmac.compare_digest(expected, parts[2]):
        return None
    try:
        payload = json.loads(auth_token_b64decode(body).decode('utf-8'))
    except (ValueError, TypeError, binascii.Error, UnicodeDecodeError):
        return None
    return payload if isinstance(payload, dict) else None


def create_browser_auth_session(auth_user: dict[str, Any], index: int, now_ts: int | None = None) -> str:
    session_id = uuid.uuid4().hex
    payload = auth_session_payload(auth_user, index, session_id, now_ts)
    token = encode_auth_session_token(payload)
    payload['session_id'] = token
    with AUTH_BROWSER_SESSIONS_LOCK:
        AUTH_BROWSER_SESSIONS[token] = payload
    return token


def prune_expired_browser_auth_sessions(now_ts: int | None = None) -> None:
    now_value = int(now_ts if now_ts is not None else time.time())
    with AUTH_BROWSER_SESSIONS_LOCK:
        expired_tokens = [
            token
            for token, payload in AUTH_BROWSER_SESSIONS.items()
            if not isinstance(payload, dict) or int(payload.get('expires_at') or 0) < now_value
        ]
        for token in expired_tokens:
            AUTH_BROWSER_SESSIONS.pop(token, None)


def active_browser_auth_usernames(now_ts: int | None = None) -> set[str]:
    prune_expired_browser_auth_sessions(now_ts)
    usernames: set[str] = set()
    with AUTH_BROWSER_SESSIONS_LOCK:
        payloads = list(AUTH_BROWSER_SESSIONS.values())
    for payload in payloads:
        if not isinstance(payload, dict):
            continue
        username = normalize_owner_key(payload.get('username'))
        if username:
            usernames.add(username)
    return usernames


def login_conflicts_with_active_account(username: str, now_ts: int | None = None) -> bool:
    return False


def request_auth_session_token() -> str:
    if account_scope.web_login():
        return ''
    token = str(request.headers.get(AUTH_REQUEST_HEADER) or '').strip()
    if token:
        return token
    return str(request.values.get(AUTH_REQUEST_ARG) or '').strip()


def request_has_auth_session_token() -> bool:
    if not has_request_context():
        return False
    return bool(request_auth_session_token())


def token_looks_like_signed_auth_session(value: Any) -> bool:
    text = str(value or '').strip()
    return text.startswith(f'{AUTH_TOKEN_VERSION}.') and text.count('.') == 2


def current_request_auth_session() -> dict[str, Any] | None:
    if not has_request_context():
        return None
    cached = getattr(g, '_market_news_auth_session', None)
    if cached is not None:
        return cached or None
    token = request_auth_session_token()
    if not token:
        g._market_news_auth_session = {}
        g._market_news_auth_session_invalid = False
        return None
    with AUTH_BROWSER_SESSIONS_LOCK:
        payload = AUTH_BROWSER_SESSIONS.get(token)
    if not isinstance(payload, dict):
        payload = decode_auth_session_token(token)
        if isinstance(payload, dict):
            payload = dict(payload)
            payload['session_id'] = token
            with AUTH_BROWSER_SESSIONS_LOCK:
                AUTH_BROWSER_SESSIONS[token] = payload
        else:
            g._market_news_auth_session = {}
            g._market_news_auth_session_invalid = True
            return None
    try:
        expires_at = int(payload.get('expires_at') or 0)
    except (TypeError, ValueError):
        expires_at = 0
    if expires_at and expires_at < int(time.time()):
        with AUTH_BROWSER_SESSIONS_LOCK:
            AUTH_BROWSER_SESSIONS.pop(token, None)
        g._market_news_auth_session = {}
        g._market_news_auth_session_invalid = True
        return None
    user_entry = find_auth_user_by_user_id(str(payload.get('user_id') or ''))
    if not user_entry:
        with AUTH_BROWSER_SESSIONS_LOCK:
            AUTH_BROWSER_SESSIONS.pop(token, None)
        g._market_news_auth_session = {}
        g._market_news_auth_session_invalid = True
        return None
    index, user = user_entry
    if str(payload.get('password_updated_at') or '') != str(user.get('password_updated_at') or ''):
        with AUTH_BROWSER_SESSIONS_LOCK:
            AUTH_BROWSER_SESSIONS.pop(token, None)
        g._market_news_auth_session = {}
        g._market_news_auth_session_invalid = True
        return None
    refreshed = dict(payload)
    refreshed['user_index'] = index
    refreshed['user'] = user
    refreshed['role'] = normalize_account_role(user, index)
    refreshed['status'] = 'enabled' if is_fixed_admin_account(user, index) else normalize_account_status(user)
    g._market_news_auth_session = refreshed
    g._market_news_auth_session_invalid = False
    return refreshed


def current_request_auth_session_invalid() -> bool:
    if not has_request_context() or not request_has_auth_session_token():
        return False
    current_request_auth_session()
    return bool(getattr(g, '_market_news_auth_session_invalid', False))


def current_auth_session_id() -> str:
    if account_scope.web_login():
        return ''
    payload = current_request_auth_session()
    if payload:
        return str(payload.get('session_id') or '').strip()
    if request_has_auth_session_token():
        return ''
    return str(session.get(AUTH_SESSION_ID_KEY) or '').strip()


def clear_current_request_auth_session() -> None:
    tokens = [
        request_auth_session_token(),
        str(session.get(AUTH_SESSION_ID_KEY) or '').strip() if has_request_context() else '',
    ]
    with AUTH_BROWSER_SESSIONS_LOCK:
        for token in tokens:
            if token:
                AUTH_BROWSER_SESSIONS.pop(token, None)
    if has_request_context():
        g._market_news_auth_session = {}


def url_with_auth_session(target_url: str, token: str) -> str:
    clean_target = str(target_url or '/').strip() or '/'
    clean_token = str(token or '').strip()
    if not clean_token or account_scope.web_login():
        return clean_target
    from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

    parts = urlsplit(clean_target)
    query_pairs = [(key, value) for key, value in parse_qsl(parts.query, keep_blank_values=True) if key != AUTH_REQUEST_ARG]
    query_pairs.append((AUTH_REQUEST_ARG, clean_token))
    return urlunsplit((parts.scheme, parts.netloc, parts.path or '/', urlencode(query_pairs), parts.fragment))


def mark_logged_in(username: str | None = None, password: str | None = None) -> str:
    normalized_username = str(username or configured_username()).strip() or configured_username()
    user_entry = find_auth_user_with_index(normalized_username)
    if not user_entry:
        session.clear()
        return ''
    index, auth_user = user_entry
    now_ts = int(time.time())
    session_username = normalize_owner_key(session.get(AUTH_SESSION_USER_KEY))
    login_username = normalize_owner_key(auth_user.get('username') or normalized_username)
    if session_username and session_username != login_username:
        clear_current_request_auth_session()
        session.clear()
    token = create_browser_auth_session(auth_user, index, now_ts)
    session.permanent = False
    session[AUTH_SESSION_KEY] = True
    session[AUTH_SESSION_ID_KEY] = token
    session[AUTH_SESSION_USER_ID_KEY] = auth_user_stable_id(auth_user)
    session[AUTH_SESSION_USER_KEY] = str(auth_user.get('username') or normalized_username).strip()
    session[AUTH_SESSION_ROLE_KEY] = normalize_account_role(auth_user, index)
    session[AUTH_SESSION_STATUS_KEY] = normalize_account_status(auth_user)
    session[AUTH_SESSION_LOGIN_AT_KEY] = now_ts
    session[AUTH_SESSION_EXPIRES_AT_KEY] = now_ts + AUTH_SESSION_TTL_SECONDS
    session[AUTH_SESSION_PASSWORD_UPDATED_KEY] = str(auth_user.get('password_updated_at') or '')
    # Passwords are kept only as a salted hash; no readable copy is saved at login.
    updates: dict[str, Any] = {'last_login_at': datetime.now().isoformat(timespec='seconds')}
    update_auth_user_fields(normalized_username, updates)
    return token


def logged_in() -> bool:
    if current_request_auth_session():
        return True
    if request_has_auth_session_token():
        return False
    if not session.get(AUTH_SESSION_KEY):
        return False
    try:
        expires_at = int(session.get(AUTH_SESSION_EXPIRES_AT_KEY) or 0)
    except (TypeError, ValueError):
        expires_at = 0
    if expires_at and expires_at < int(time.time()):
        session.clear()
        return False
    return True


def hydrate_legacy_session_user() -> tuple[int, dict[str, Any]] | None:
    if not session.get(AUTH_SESSION_KEY):
        return None
    user_entry: tuple[int, dict[str, Any]] | None = None
    session_user = str(session.get(AUTH_SESSION_USER_KEY) or '').strip()
    if session_user:
        user_entry = find_auth_user_with_index(session_user)
    else:
        users = auth_users()
        if len(users) == 1:
            user_entry = (0, users[0])
    if not user_entry:
        return None
    index, user = user_entry
    session[AUTH_SESSION_USER_ID_KEY] = auth_user_stable_id(user)
    session[AUTH_SESSION_USER_KEY] = str(user.get('username') or user.get('email') or '').strip()
    session[AUTH_SESSION_ROLE_KEY] = normalize_account_role(user, index)
    session[AUTH_SESSION_STATUS_KEY] = normalize_account_status(user)
    if not session.get(AUTH_SESSION_ID_KEY):
        session[AUTH_SESSION_ID_KEY] = uuid.uuid4().hex
    if not session.get(AUTH_SESSION_LOGIN_AT_KEY):
        session[AUTH_SESSION_LOGIN_AT_KEY] = int(time.time())
    if not session.get(AUTH_SESSION_EXPIRES_AT_KEY):
        session[AUTH_SESSION_EXPIRES_AT_KEY] = int(time.time()) + AUTH_SESSION_TTL_SECONDS
    return user_entry


def current_auth_user() -> dict[str, Any] | None:
    token_payload = current_request_auth_session()
    if token_payload:
        user = token_payload.get('user')
        return user if isinstance(user, dict) else None
    if request_has_auth_session_token():
        return None
    session_user_id = str(session.get(AUTH_SESSION_USER_ID_KEY) or '').strip()
    if session_user_id:
        user_entry = find_auth_user_by_user_id(session_user_id)
        return user_entry[1] if user_entry else None
    session_user = str(session.get(AUTH_SESSION_USER_KEY) or '').strip()
    if session_user:
        return find_auth_user(session_user)
    user_entry = hydrate_legacy_session_user()
    if user_entry:
        return user_entry[1]
    return None


def current_auth_user_with_index() -> tuple[int, dict[str, Any]] | None:
    token_payload = current_request_auth_session()
    if token_payload:
        user = token_payload.get('user')
        index = token_payload.get('user_index')
        if isinstance(user, dict) and isinstance(index, int):
            return index, user
    if request_has_auth_session_token():
        return None
    session_user_id = str(session.get(AUTH_SESSION_USER_ID_KEY) or '').strip()
    if session_user_id:
        return find_auth_user_by_user_id(session_user_id)
    session_user = str(session.get(AUTH_SESSION_USER_KEY) or '').strip()
    if session_user:
        return find_auth_user_with_index(session_user)
    return hydrate_legacy_session_user()


def current_user_role() -> str:
    user_entry = current_auth_user_with_index()
    if not user_entry:
        return 'user'
    index, user = user_entry
    return normalize_account_role(user, index)


def current_user_status() -> str:
    user_entry = current_auth_user_with_index()
    if not user_entry:
        return 'disabled'
    index, user = user_entry
    if is_fixed_admin_account(user, index):
        return 'enabled'
    return normalize_account_status(user)


def session_password_is_current(user: dict[str, Any] | None = None) -> bool:
    auth_user = user if user is not None else current_auth_user()
    if not auth_user:
        return False
    token_payload = current_request_auth_session()
    if token_payload:
        session_version = str(token_payload.get('password_updated_at') or '')
        current_version = str(auth_user.get('password_updated_at') or '')
        return session_version == current_version
    session_version = str(session.get(AUTH_SESSION_PASSWORD_UPDATED_KEY) or '')
    current_version = str(auth_user.get('password_updated_at') or '')
    return session_version == current_version


def user_can_access_developer(user: dict[str, Any] | None = None) -> bool:
    auth_user = user if user is not None else current_auth_user()
    if not auth_user or (account_scope.web_login() and current_user_role() != 'admin'):
        return False
    return (
        news_crawler.clean_text(auth_user.get('username')).lower() == DEVELOPER_USERNAME.lower()
        and news_crawler.clean_text(auth_user.get('email')).lower() == DEVELOPER_EMAIL.lower()
    )


def forbidden_response(message: str = '您没有权限执行该操作。'):
    wants_json = request.path.startswith('/api/') or request.accept_mimetypes.best == 'application/json'
    if wants_json:
        return jsonify({'ok': False, 'error': message}), 403
    return redirect(url_for('index', permission_denied='1'))


def require_admin(fn):
    def wrapper(*args, **kwargs):
        if current_user_status() == 'disabled':
            session.clear()
            return jsonify({'ok': False, 'error': '该账号已被禁用，详情请联系管理员！'}), 403
        if current_user_role() != 'admin':
            return forbidden_response()
        return fn(*args, **kwargs)

    wrapper.__name__ = fn.__name__
    return wrapper


def require_account_dashboard_access(fn):
    def wrapper(*args, **kwargs):
        if current_user_status() == 'disabled':
            session.clear()
            return jsonify({'ok': False, 'error': '该账号已被禁用，详情请联系管理员！'}), 403
        if current_user_role() not in {'admin', 'power_user'}:
            return forbidden_response()
        return fn(*args, **kwargs)

    wrapper.__name__ = fn.__name__
    return wrapper


@app.before_request
def require_login():
    endpoint = request.endpoint or ''
    if account_scope.wrong_origin():
        return jsonify(ok=False,error='请求来源不一致，请从本站页面重试。'),403
    if account_scope.web_login() and AUTH_REQUEST_ARG in request.args:
        if request.method == 'GET' and not request.path.startswith('/api/'):
            return redirect(request.path)
        return jsonify(ok=False,error='请登录后从本站页面重试。'),401
    if endpoint in ('setup_admin','api_send_auth_email_code'):
        if not admin_password_configured():
            if account_scope.web_login():
                return Response('请先在服务器本机初始化管理员。',status=403)
            return None
        if (not logged_in() or current_user_role() != 'admin' or current_user_status() == 'disabled'
                or not session_password_is_current()):
            return jsonify(ok=False,error='只有管理员可以添加账号。'),403
        return None
    if request.path == '/help':
        return None
    if endpoint in AUTH_ALLOWED_ENDPOINTS:
        return None
    if endpoint.startswith('static'):
        return None

    wants_json = request.path.startswith('/api/') or request.accept_mimetypes.best == 'application/json'
    if not admin_password_configured():
        if wants_json:
            return jsonify({'ok': False, 'error': 'auth_not_configured'}), 401
        return redirect(url_for('setup_admin', next=request.full_path if request.query_string else request.path))
    if not logged_in():
        if current_request_auth_session_invalid():
            clear_current_request_auth_session()
            login_target = url_for('login', next=request.path)
            if wants_json:
                return jsonify({'ok': False, 'error': 'auth_invalid', 'redirect_url': login_target}), 401
            return redirect(login_target)
        if wants_json:
            return jsonify({'ok': False, 'error': 'auth_required'}), 401
        return redirect(url_for('login', next=request.full_path if request.query_string else request.path))
    auth_user = current_auth_user()
    if auth_user is None:
        if request_auth_session_token():
            clear_current_request_auth_session()
        else:
            session.clear()
        if wants_json:
            return jsonify({'ok': False, 'error': 'auth_invalid'}), 401
        return redirect(url_for('login', next=request.full_path if request.query_string else request.path))
    if current_user_status() == 'disabled':
        if request_auth_session_token():
            clear_current_request_auth_session()
        else:
            session.clear()
        disabled_message = '该账号已被禁用，详情请联系管理员！'
        if wants_json:
            return jsonify({'ok': False, 'error': disabled_message}), 403
        return redirect(url_for('login', error='disabled'))
    if not session_password_is_current(auth_user):
        if request_auth_session_token():
            clear_current_request_auth_session()
        else:
            session.clear()
        next_url = request.full_path if request.query_string else request.path
        login_url = url_for('login', next=next_url)
        if wants_json:
            return jsonify({'ok': False, 'error': 'auth_stale', 'redirect_url': login_url}), 401
        return redirect(login_url)
    account_scope.bind(current_task_owner_key(),current_user_role() == 'admin',auth_user_stable_id(auth_user))
    if current_user_role() != 'admin':
        if (endpoint in ('api_run_source_manager','run_source_manager','run_news_crawler','api_source_records')
                or request.path.startswith('/api/countries') or request.path in ('/api/brands/add','/api/brands/delete')):
            return forbidden_response()
        if endpoint in ('api_generate_article_news_summary','api_generate_article_briefing_table',
                        'api_save_manual_article','api_suggest_manual_article','api_export_article_stars'):
            source = str(request.values.get('article_source') or '').strip()
            if ((source or endpoint != 'api_export_article_stars')
                    and not account_scope.can_read_source(source,article_browser_utils)):
                return jsonify(ok=False,error='没有可用的新闻批次，请重新选择自己的任务。'),404
        if endpoint == 'api_disable_manual_article':
            source = db_store.manual_article_run_id(request.view_args['manual_article_id'])
            if not source or not account_scope.matches_run(db_store.get_run(source),current_task_owner_key()):
                return jsonify(ok=False,error='未找到本账号的手动新闻。'),404
    if account_scope.web_login():
        expected_user = request.headers.get('X-Workspace-Account')
        if expected_user and unquote(expected_user) != auth_user_stable_id(auth_user):
            return jsonify(ok=False,error='当前登录账号已切换，请刷新页面。'),409
    return None


def api_navigation_redirect_target() -> str:
    referrer = str(request.referrer or '').strip()
    if referrer:
        try:
            from urllib.parse import urlparse

            parsed = urlparse(referrer)
            if not parsed.netloc or parsed.netloc == request.host:
                path = parsed.path or '/'
                if not path.startswith('/api/'):
                    return path + (f'?{parsed.query}' if parsed.query else '')
        except ValueError:
            pass
    return '/'


@app.after_request
def redirect_api_document_navigation(response):
    if not request.path.startswith('/api/'):
        return response
    if response.status_code == 403 or response.headers.get('Content-Disposition'):
        return response
    is_document_navigation = request.headers.get('Sec-Fetch-Dest') == 'document'
    accepts_html = 'text/html' in str(request.headers.get('Accept') or '')
    if is_document_navigation or accepts_html:
        return redirect(api_navigation_redirect_target(), code=303)
    return response


@app.after_request
def disable_html_cache_for_fresh_templates(response):
    if request.path.startswith('/static/'):
        return response
    content_type = str(response.headers.get('Content-Type') or '')
    # Preserve a same-origin form's Origin header. Never send a local tab token as Referer.
    response.headers['Referrer-Policy'] = 'no-referrer' if AUTH_REQUEST_ARG in request.args else 'same-origin'
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['X-Frame-Options'] = 'SAMEORIGIN'
    if request.path.startswith('/api/'):
        response.headers['Cache-Control'] = 'private, no-store'
    if 'text/html' in content_type:
        response.headers['Cache-Control'] = 'no-store, no-cache, must-revalidate, max-age=0'
        response.headers['Pragma'] = 'no-cache'
        response.headers['Expires'] = '0'
    return response


app_secret_dir = web_settings_utils.app_secret_dir
normalize_country_request = web_settings_utils.normalize_country_request
country_path = web_settings_utils.country_path
output_dir_matches_country = web_settings_utils.output_dir_matches_country
install_terminal_signal_guards = web_settings_utils.install_terminal_signal_guards
ensure_secret_file_permissions = web_settings_utils.ensure_secret_file_permissions
derive_secret_keys = web_settings_utils.derive_secret_keys
build_keystream = web_settings_utils.build_keystream
iter_news_api_setting_states = web_settings_utils.iter_news_api_setting_states
settings_payload_needs_secret_migration = web_settings_utils.settings_payload_needs_secret_migration
text_config_changed = web_settings_utils.text_config_changed
backup_news_filter_previous_values = web_settings_utils.backup_news_filter_previous_values
extract_survey_api_settings = web_settings_utils.extract_survey_api_settings
extract_survey_api_settings_from_form = web_settings_utils.extract_survey_api_settings_from_form


def load_or_create_app_secret() -> bytes:
    _sync_web_settings_paths()
    return web_settings_utils.load_or_create_app_secret()


def encrypt_secret_value(value: str) -> str:
    _sync_web_settings_paths()
    return web_settings_utils.encrypt_secret_value(value)


def decrypt_secret_value(value: str) -> str:
    _sync_web_settings_paths()
    return web_settings_utils.decrypt_secret_value(value)


def encrypt_settings_payload(payload: dict[str, Any]) -> dict[str, Any]:
    _sync_web_settings_paths()
    return web_settings_utils.encrypt_settings_payload(payload)


def decrypt_settings_payload(payload: dict[str, Any]) -> dict[str, Any]:
    _sync_web_settings_paths()
    return web_settings_utils.decrypt_settings_payload(payload)


def read_app_settings() -> dict[str, Any]:
    _sync_web_settings_paths()
    return web_settings_utils.read_app_settings()


def read_app_settings_section(key: str) -> Any:
    _sync_web_settings_paths()
    return web_settings_utils.read_app_settings_section(key)


def write_app_settings(payload: dict[str, Any]) -> None:
    _sync_web_settings_paths()
    web_settings_utils.write_app_settings(payload)


def normalize_ui_language(value: Any) -> str:
    text = str(value or '').strip()
    if text in {'en', 'en-US'}:
        return 'en-US'
    return 'zh-CN'


def read_ui_language() -> str:
    return normalize_ui_language(read_app_settings().get('ui_language'))


def persist_ui_language(language: Any) -> str:
    normalized = normalize_ui_language(language)
    payload = read_app_settings()
    payload['ui_language'] = normalized
    write_app_settings(payload)
    return normalized


def read_country_settings(country_code: str = DEFAULT_COUNTRY_CODE) -> dict[str, Any]:
    _sync_web_settings_paths()
    return web_settings_utils.read_country_settings(country_code)


def current_user_country_settings_key() -> str:
    if not has_request_context():
        return ''
    return app_settings_user_key(current_user_storage_key())


def current_user_config_key() -> str:
    if not has_request_context():
        return ''
    return app_settings_user_key(current_user_storage_key())


def user_config_version_from_payload(payload: dict[str, Any], user_key: str | None = None) -> int:
    normalized_user_key = user_key or current_user_config_key()
    versions = payload.get('user_config_versions')
    if not normalized_user_key or not isinstance(versions, dict):
        return 0
    try:
        return max(0, int(versions.get(normalized_user_key) or 0))
    except (TypeError, ValueError):
        return 0


def bump_user_config_version(payload: dict[str, Any], user_key: str | None = None) -> int:
    normalized_user_key = user_key or current_user_config_key()
    if not normalized_user_key:
        return 0
    versions = payload.get('user_config_versions')
    if not isinstance(versions, dict):
        versions = {}
    next_version = user_config_version_from_payload(payload, normalized_user_key) + 1
    versions[normalized_user_key] = next_version
    payload['user_config_versions'] = versions
    return next_version


def current_user_config_version() -> int:
    if not has_request_context():
        return 0
    return user_config_version_from_payload(read_app_settings())


def bump_current_user_config_version() -> int:
    if not has_request_context():
        return 0
    payload = read_app_settings()
    version = bump_user_config_version(payload)
    write_app_settings(payload)
    return version


def user_country_settings_payload(payload: dict[str, Any], username: str | None = None) -> dict[str, Any]:
    user_key = app_settings_user_key(username or current_user_storage_key())
    if not user_key:
        return {}
    all_user_settings = payload.get('user_country_settings')
    if not isinstance(all_user_settings, dict):
        return {}
    user_payload = all_user_settings.get(user_key)
    return user_payload if isinstance(user_payload, dict) else {}


def read_current_user_country_settings(country_code: str = DEFAULT_COUNTRY_CODE) -> dict[str, Any]:
    if not has_request_context():
        _sync_web_settings_paths()
        return web_settings_utils.read_country_settings(country_code)
    payload = read_app_settings()
    normalized_country_code = normalize_country_request(country_code)
    user_payload = user_country_settings_payload(payload)
    country_payload = user_payload.get(normalized_country_code) if isinstance(user_payload, dict) else {}
    return country_payload if isinstance(country_payload, dict) else {}


def read_current_user_all_country_settings() -> dict[str, dict[str, Any]]:
    if not has_request_context():
        return {}
    payload = read_app_settings()
    user_payload = user_country_settings_payload(payload)
    if not isinstance(user_payload, dict):
        return {}
    normalized_payload: dict[str, dict[str, Any]] = {}
    for raw_country_code, country_payload in user_payload.items():
        if not isinstance(country_payload, dict):
            continue
        normalized_country_code = normalize_country_request(raw_country_code)
        if normalized_country_code:
            normalized_payload[normalized_country_code] = country_payload
    return normalized_payload


def find_current_user_draft_task(draft_id: str) -> tuple[str, dict[str, Any]] | tuple[str, None]:
    target_id = sanitize_draft_task_id(draft_id)
    if not target_id:
        return '', None
    for country_code, country_payload in read_current_user_all_country_settings().items():
        drafts = country_payload.get('draft_tasks') if isinstance(country_payload, dict) else None
        if not isinstance(drafts, list):
            continue
        for item in drafts:
            if isinstance(item, dict) and sanitize_draft_task_id(item.get('id')) == target_id:
                return country_code, item
    return '', None


def write_current_user_country_settings_payload(payload: dict[str, Any], country_code: str, country_payload: dict[str, Any]) -> None:
    user_key = current_user_country_settings_key()
    normalized_country_code = normalize_country_request(country_code)
    if not has_request_context():
        countries = payload.setdefault('countries', {})
        countries[normalized_country_code] = country_payload
        return
    if not user_key:
        return
    all_user_settings = payload.get('user_country_settings')
    if not isinstance(all_user_settings, dict):
        all_user_settings = {}
    user_payload = all_user_settings.get(user_key)
    if not isinstance(user_payload, dict):
        user_payload = {}
    user_payload[normalized_country_code] = country_payload
    all_user_settings[user_key] = user_payload
    payload['user_country_settings'] = all_user_settings


def set_country_previous_config_value(country_code: str, field: str, value: Any) -> None:
    _sync_web_settings_paths()
    if not has_request_context():
        web_settings_utils.set_country_previous_config_value(country_code, field, value)
        return
    if not str(value or '').strip():
        return
    payload = read_app_settings()
    country_payload = dict(read_current_user_country_settings(country_code))
    country_payload[field] = str(value).strip()
    write_current_user_country_settings_payload(payload, country_code, country_payload)
    write_app_settings(payload)


def read_country_previous_config_value(country_code: str, field: str) -> str:
    _sync_web_settings_paths()
    if not has_request_context():
        return web_settings_utils.read_country_previous_config_value(country_code, field)
    return str(read_current_user_country_settings(country_code).get(field) or '').strip()


def read_global_survey_api_settings() -> dict[str, str]:
    _sync_web_settings_paths()
    return web_settings_utils.read_global_survey_api_settings()


def persist_global_survey_api_settings(settings: dict[str, str]) -> None:
    _sync_web_settings_paths()
    web_settings_utils.persist_global_survey_api_settings(settings)


def read_provider_api_keys() -> dict[str, str]:
    _sync_web_settings_paths()
    return web_settings_utils.read_provider_api_keys()


def persist_provider_api_keys(provider_keys: dict[str, str]) -> None:
    _sync_web_settings_paths()
    web_settings_utils.persist_provider_api_keys(provider_keys)


def current_user_storage_key() -> str:
    auth_user = current_auth_user()
    if isinstance(auth_user, dict):
        username = str(auth_user.get('username') or '').strip()
        if username:
            return username
        email = str(auth_user.get('email') or '').strip()
        if email:
            return email
    return str(session.get(AUTH_SESSION_USER_KEY) or '').strip()


def read_current_user_provider_api_keys() -> dict[str, str]:
    _sync_web_settings_paths()
    return web_settings_utils.read_user_provider_api_keys(current_user_storage_key())


def persist_current_user_provider_api_keys(provider_keys: dict[str, Any]) -> None:
    _sync_web_settings_paths()
    web_settings_utils.persist_user_provider_api_keys(current_user_storage_key(), provider_keys)


def api_key_is_masked_placeholder(value: Any) -> bool:
    return str(value or '').strip() == MASKED_API_KEY_PLACEHOLDER


def mask_api_key_for_client(value: Any) -> str:
    return MASKED_API_KEY_PLACEHOLDER if str(value or '').strip() else ''


def provider_api_keys_for_client(provider_keys: dict[str, Any], *, role: str = '') -> dict[str, Any]:
    visible: dict[str, Any] = {}
    for provider, api_key in (provider_keys or {}).items():
        normalized_provider = str(provider).strip().lower()
        if normalized_provider == 'custom_models':
            continue
        visible[str(provider)] = mask_api_key_for_client(api_key)
    return visible


def user_model_settings_for_client(settings: dict[str, Any], *, role: str = '') -> dict[str, Any]:
    safe_settings = dict(settings or {})
    safe_settings['survey_api_key'] = mask_api_key_for_client(safe_settings.get('survey_api_key'))
    provider_keys = safe_settings.get('provider_api_keys')
    if isinstance(provider_keys, dict):
        safe_settings['provider_api_keys'] = provider_api_keys_for_client(provider_keys, role=role)
    safe_models: list[dict[str, Any]] = []
    for item in safe_settings.get('custom_models') if isinstance(safe_settings.get('custom_models'), list) else []:
        if not isinstance(item, dict):
            continue
        next_item = dict(item)
        next_item['api_key'] = mask_api_key_for_client(next_item.get('api_key'))
        safe_models.append(next_item)
    safe_settings['custom_models'] = safe_models
    return safe_settings


def news_filter_state_for_client(news_filter_state: dict[str, Any], *, role: str = '') -> dict[str, Any]:
    safe_state = dict(news_filter_state or {})
    provider = ai_provider_key_for_model(
        str(safe_state.get('survey_api_url') or ''),
        str(safe_state.get('survey_api_model') or ''),
    )
    safe_state['survey_api_key'] = mask_api_key_for_client(safe_state.get('survey_api_key'))
    return safe_state


def read_current_user_survey_api_settings() -> dict[str, str]:
    if not has_request_context():
        return {}
    _sync_web_settings_paths()
    return web_settings_utils.read_user_survey_api_settings(current_user_storage_key())


def persist_current_user_survey_api_settings(settings: dict[str, str]) -> None:
    if not has_request_context():
        return
    _sync_web_settings_paths()
    web_settings_utils.persist_user_survey_api_settings(current_user_storage_key(), settings)


def read_email_settings() -> dict[str, Any]:
    _sync_web_settings_paths()
    return web_settings_utils.read_email_settings()


def public_email_settings() -> dict[str, Any]:
    settings = read_email_settings()
    def safe(row):
        return {**row, 'password': mask_api_key_for_client(row.get('password'))}
    return {**safe(settings), 'provider_settings': {
        key: safe(entry) for key, entry in settings.get('provider_settings', {}).items()
    }}


def persist_email_settings(settings: dict[str, Any]) -> dict[str, Any]:
    _sync_web_settings_paths()
    return web_settings_utils.persist_email_settings(settings)


def read_email_templates() -> dict[str, dict[str, Any]]:
    _sync_web_settings_paths()
    return web_settings_utils.read_email_templates()


def persist_email_template(template_key: str, template: dict[str, Any]) -> dict[str, Any]:
    _sync_web_settings_paths()
    return web_settings_utils.persist_email_template(template_key, template)


def provider_api_keys_from_form(form: Any) -> dict[str, Any]:
    existing_provider_keys = read_current_user_provider_api_keys()
    provider_keys: dict[str, Any] = {}
    for provider in ('gemini', 'azure', 'deepseek', 'custom'):
        form_key = form.get(f'{provider}_api_key')
        provider_keys[provider] = (
            str(existing_provider_keys.get(provider) or '').strip()
            if api_key_is_masked_placeholder(form_key)
            else str(form_key or '').strip()
        )
    raw_custom_models = str(form.get('custom_models') or '').strip()
    if raw_custom_models:
        try:
            parsed = json.loads(raw_custom_models)
        except Exception:
            parsed = []
        if isinstance(parsed, list):
            existing_models = {
                str(item.get('id') or '').strip(): item
                for item in (current_user_model_settings().get('custom_models') or [])
                if isinstance(item, dict) and str(item.get('id') or '').strip()
            }
            for item in parsed:
                if not isinstance(item, dict):
                    continue
                model_id = str(item.get('id') or '').strip()
                if api_key_is_masked_placeholder(item.get('api_key')):
                    item['api_key'] = str((existing_models.get(model_id) or {}).get('api_key') or '').strip()
            provider_keys['custom_models'] = parsed
    return provider_keys


def resolve_current_user_api_key_for_model(api_url: str, api_model: str, api_key: Any = '') -> str:
    normalized_key = str(api_key or '').strip()
    if normalized_key and not api_key_is_masked_placeholder(normalized_key):
        return normalized_key
    provider = ai_provider_key_for_model(api_url, api_model) or 'custom'
    return str(read_current_user_provider_api_keys().get(provider, '') if provider else '').strip()


def resolve_user_api_key_for_model(username: str, api_url: str = '', api_model: str = '') -> str:
    provider = ai_provider_key_for_model(api_url, api_model) or 'custom'
    if not provider:
        return ''
    return str(web_settings_utils.read_user_provider_api_keys(username).get(provider, '')).strip()


def strip_cli_option(argv: list[str], option_name: str) -> list[str]:
    stripped: list[str] = []
    skip_next = False
    for item in argv:
        if skip_next:
            skip_next = False
            continue
        if item == option_name:
            skip_next = True
            continue
        stripped.append(item)
    return stripped


def cli_option_value(argv: list[str], option_name: str) -> str:
    try:
        index = argv.index(option_name)
    except ValueError:
        return ''
    if index + 1 >= len(argv):
        return ''
    return str(argv[index + 1] or '').strip()


def argv_with_resolved_survey_api_key(argv: list[str], owner_username: str = '') -> list[str]:
    next_argv = strip_cli_option(list(argv or []), '--survey-api-key')
    api_url = cli_option_value(next_argv, '--survey-api-url')
    api_model = cli_option_value(next_argv, '--survey-api-model')
    filter_mode = cli_option_value(next_argv, '--survey-filter-mode').lower()
    if filter_mode not in {'ai', 'ai_keyword'} or not api_url or not api_model:
        return next_argv
    api_key = resolve_user_api_key_for_model(owner_username, api_url, api_model)
    provider = ai_provider_key_for_model(api_url, api_model) or 'custom'
    if not api_key:
        provider_label = {'gemini': 'Gemini', 'azure': 'ChatGPT/Azure', 'deepseek': 'DeepSeek', 'custom': 'Custom Model'}.get(provider, provider)
        raise RuntimeError(f'当前账号尚未配置 {provider_label} API Key。')
    next_argv += ['--survey-api-key', api_key]
    return next_argv


def current_user_model_settings() -> dict[str, Any]:
    _sync_web_settings_paths()
    return web_settings_utils.read_user_model_settings(current_user_storage_key())


def normalize_account_role(user: dict[str, Any], index: int) -> str:
    raw_role = news_crawler.clean_text(user.get('role')).lower()
    username = news_crawler.clean_text(user.get('username')).lower()
    email = news_crawler.clean_text(user.get('email')).lower()
    if raw_role in {'admin', 'administrator', '管理员'} or index == 0:
        return 'admin'
    if raw_role in {'power_user', 'power user', 'advanced', 'advanced_user', '高级用户'}:
        return 'power_user'
    if not account_scope.web_login() and username == DEVELOPER_USERNAME.lower() and email == DEVELOPER_EMAIL.lower():
        return 'admin'
    return 'user'


def account_role_label(role: str) -> str:
    if role == 'admin':
        return '管理员'
    if role == 'power_user':
        return '高级用户'
    return '普通用户'


def normalize_account_status(user: dict[str, Any]) -> str:
    raw_status = news_crawler.clean_text(user.get('status')).lower()
    if raw_status in {'disabled', '禁用', 'inactive', '0', 'false', 'off'}:
        return 'disabled'
    return 'enabled'


def account_status_label(status: str) -> str:
    return '禁用' if status == 'disabled' else '启用'


def is_fixed_admin_account(user: dict[str, Any], index: int = -1) -> bool:
    username = news_crawler.clean_text(user.get('username')).lower()
    email = news_crawler.clean_text(user.get('email')).lower()
    if index == 0:
        return True
    return not account_scope.web_login() and username == DEVELOPER_USERNAME.lower() and email == DEVELOPER_EMAIL.lower()


def format_account_datetime(value: Any) -> str:
    raw_value = str(value or '').strip()
    if not raw_value:
        return '-'
    try:
        return datetime.fromisoformat(raw_value).strftime('%Y-%m-%d %H:%M')
    except ValueError:
        return raw_value


def build_api_key_overview(username: str) -> list[dict[str, Any]]:
    _sync_web_settings_paths()
    provider_keys = web_settings_utils.read_user_provider_api_keys(username)
    return [
        {'provider': 'gemini', 'label': 'Gemini', 'configured': 1 if provider_keys.get('gemini') else 0, 'total': 1},
        {'provider': 'chatgpt', 'label': 'ChatGPT', 'configured': 1 if provider_keys.get('azure') else 0, 'total': 1},
        {'provider': 'deepseek', 'label': 'DeepSeek', 'configured': 1 if provider_keys.get('deepseek') else 0, 'total': 1},
    ]


def display_api_key(value: Any) -> str:
    raw_value = str(value or '').strip()
    if not raw_value:
        return '未配置'
    return '•' * 40


def format_token_total(value: Any) -> str:
    try:
        total = max(0, int(value or 0))
    except (TypeError, ValueError):
        total = 0
    return f"{total:,} Tokens"


def parse_token_limit_value(value: Any) -> int:
    text = str(value or '').strip()
    if not text:
        return 0
    try:
        return max(0, int(re.sub(r'[^\d]', '', text) or '0'))
    except (TypeError, ValueError):
        return 0


def read_user_token_daily_limits(username: str) -> dict[str, int]:
    user_model_settings = read_app_settings_section('user_model_settings')
    if not isinstance(user_model_settings, dict):
        return {}
    candidate_keys = [web_settings_utils.normalize_user_model_settings_key(username)]
    auth_user = find_auth_user(username)
    if isinstance(auth_user, dict):
        for value in (
            auth_user.get('username'),
            auth_user.get('email'),
            auth_user_stable_id(auth_user),
        ):
            key = web_settings_utils.normalize_user_model_settings_key(str(value or ''))
            if key and key not in candidate_keys:
                candidate_keys.append(key)
    user_payload = next(
        (
            user_model_settings.get(key)
            for key in candidate_keys
            if isinstance(user_model_settings.get(key), dict)
        ),
        {},
    )
    if not isinstance(user_payload, dict):
        return {}
    limits = user_payload.get('token_daily_limits')
    if not isinstance(limits, dict):
        return {}
    normalized_limits: dict[str, int] = {}
    for provider, value in limits.items():
        normalized_provider = str(provider or '').strip().lower()
        if not normalized_provider:
            continue
        normalized_limits[normalized_provider] = parse_token_limit_value(value)
    return normalized_limits


def token_daily_limit_for_user_provider(username: str, provider: str) -> int:
    normalized_provider = str(provider or '').strip().lower()
    custom_limits = read_user_token_daily_limits(username)
    if normalized_provider in custom_limits:
        return int(custom_limits.get(normalized_provider) or 0)
    return token_daily_limit_for_provider(normalized_provider)


def build_api_key_details(username: str) -> list[dict[str, str]]:
    _sync_web_settings_paths()
    backfill_token_usage_records()
    provider_keys = web_settings_utils.read_user_provider_api_keys(username)
    owner_key = normalize_owner_key(username)
    token_totals = db_store.aggregate_token_usage_by_provider(owner_key)
    day_start, day_end = token_day_window()
    daily_token_totals = db_store.aggregate_token_usage_by_provider_for_day(owner_key, day_start, day_end)
    def provider_token_total(provider: str) -> str:
        usage = token_totals.get(provider) if isinstance(token_totals, dict) else {}
        return format_token_total((usage or {}).get('total_tokens'))
    def provider_daily_token_total(provider: str) -> str:
        usage = daily_token_totals.get(provider) if isinstance(daily_token_totals, dict) else {}
        return format_token_total((usage or {}).get('total_tokens'))
    def provider_daily_token_total_value(provider: str) -> int:
        usage = daily_token_totals.get(provider) if isinstance(daily_token_totals, dict) else {}
        return int((usage or {}).get('total_tokens') or 0)
    def provider_daily_limit(provider: str) -> int:
        return token_daily_limit_for_user_provider(username, provider)
    def provider_daily_limit_label(provider: str) -> str:
        limit = provider_daily_limit(provider)
        return format_token_total(limit)
    def detail(provider_class: str, key: str, label: str) -> dict[str, Any]:
        configured = bool(str(provider_keys.get(key) or '').strip())
        protected = True
        return {
            'provider': provider_class,
            'key': key,
            'label': label,
            'api_key': display_api_key(provider_keys.get(key)),
            'api_key_value': '',
            'api_key_configured': configured,
            'api_key_protected': protected,
            'token_total': provider_token_total(key),
            'token_daily_total': provider_daily_token_total(key),
            'token_daily_total_value': provider_daily_token_total_value(key),
            'token_daily_limit': provider_daily_limit_label(key),
            'token_daily_limit_value': provider_daily_limit(key),
        }
    return [
        detail('gemini', 'gemini', 'Gemini'),
        detail('chatgpt', 'azure', 'ChatGPT'),
        detail('deepseek', 'deepseek', 'DeepSeek'),
    ]


def token_day_window(now_ts: float | None = None) -> tuple[int, int]:
    current = datetime.fromtimestamp(now_ts or time.time())
    day_start = current.replace(hour=0, minute=0, second=0, microsecond=0)
    return int(day_start.timestamp()), int((day_start + timedelta(days=1)).timestamp())


def token_daily_limit_for_provider(provider: str) -> int:
    return int(TOKEN_DAILY_LIMITS.get(str(provider or '').strip().lower()) or 0)


def assert_token_daily_limit_available(user_id: str, api_url: str = '', api_model: str = '') -> None:
    provider = normalize_token_provider_key(api_url, api_model)
    limit = token_daily_limit_for_user_provider(user_id, provider)
    if not provider or limit <= 0:
        return
    day_start, day_end = token_day_window()
    usage_by_provider = db_store.aggregate_token_usage_by_provider_for_day(
        normalize_owner_key(user_id),
        day_start,
        day_end,
    )
    used_tokens = int((usage_by_provider.get(provider) or {}).get('total_tokens') or 0)
    if used_tokens >= limit:
        raise RuntimeError(
            '该模型今日Token消耗已达到上限，请明日继续使用。'
        )


def assert_token_daily_limit_available_for_api_test(user_id: str, api_url: str = '', api_model: str = '') -> None:
    try:
        assert_token_daily_limit_available(user_id, api_url, api_model)
    except RuntimeError as exc:
        if 'Token' in str(exc):
            raise RuntimeError(API_TEST_TOKEN_LIMIT_MESSAGE) from exc
        raise


def build_system_account_rows() -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for index, user in enumerate(auth_users()):
        username = news_crawler.clean_text(user.get('username')) or f'User {index + 1}'
        email = news_crawler.clean_text(user.get('email'))
        fixed_admin = is_fixed_admin_account(user, index)
        role = normalize_account_role(user, index)
        status = 'enabled' if fixed_admin else normalize_account_status(user)
        role_label = account_role_label(role)
        status_label = account_status_label(status)
        department = news_crawler.clean_text(user.get('department'))
        rows.append(
            {
                'username': username,
                'email': email or '-',
                'department': department,
                'avatar': (username[:1] or '?').upper(),
                'role': role,
                'role_label': role_label,
                'status': status,
                'status_label': status_label,
                'is_fixed_admin': fixed_admin,
                'api_key_overview': build_api_key_overview(username),
                'api_key_details': build_api_key_details(username),
                # Never send a password to the page; only whether one is set.
                'password_set': bool(user.get('admin_password_hash')),
                'search': f'{username} {email} {department} {role_label} {status_label}'.lower(),
            }
        )
    return rows


def build_system_account_identity_rows() -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for index, user in enumerate(auth_users()):
        username = news_crawler.clean_text(user.get('username')) or f'User {index + 1}'
        email = news_crawler.clean_text(user.get('email'))
        fixed_admin = is_fixed_admin_account(user, index)
        role = normalize_account_role(user, index)
        status = 'enabled' if fixed_admin else normalize_account_status(user)
        role_label = account_role_label(role)
        status_label = account_status_label(status)
        department = news_crawler.clean_text(user.get('department'))
        rows.append(
            {
                'username': username,
                'email': email or '-',
                'department': department,
                'role': role,
                'role_label': role_label,
                'status': status,
                'status_label': status_label,
            }
        )
    return rows


def build_system_account_summary(
    account_rows: list[dict[str, Any]] | None = None,
    start_date_text: str | None = None,
    end_date_text: str | None = None,
    user_id: str | None = None,
) -> dict[str, Any]:
    rows = account_rows if isinstance(account_rows, list) else build_system_account_rows()
    selected_owner_key = normalize_owner_key(user_id)
    if selected_owner_key:
        rows = [
            row for row in rows
            if isinstance(row, dict) and normalize_owner_key(row.get('username')) == selected_owner_key
        ]
    filter_start_date = None
    filter_end_date = None
    if start_date_text and end_date_text:
        filter_start_date, filter_end_date, _ = dashboard_trend_date_range(30, start_date_text, end_date_text)
    cache_key = '|'.join(
        sorted(
            normalize_owner_key(row.get('username'))
            for row in rows
            if isinstance(row, dict) and normalize_owner_key(row.get('username'))
        )
    ) + f'|{filter_start_date or ""}|{filter_end_date or ""}|{selected_owner_key}'
    now = time.time()
    with DASHBOARD_STAT_CACHE_LOCK:
        cached_summary = SYSTEM_ACCOUNT_SUMMARY_CACHE.get('summary')
        if (
            isinstance(cached_summary, dict)
            and cached_summary.get('_cache_key') == cache_key
            and float(SYSTEM_ACCOUNT_SUMMARY_CACHE.get('expires_at') or 0) > now
        ):
            return {key: value for key, value in cached_summary.items() if key != '_cache_key'}
    owner_keys = {
        normalize_owner_key(row.get('username'))
        for row in rows
        if isinstance(row, dict) and normalize_owner_key(row.get('username'))
    }
    row_by_owner = {
        normalize_owner_key(row.get('username')): row
        for row in rows
        if isinstance(row, dict) and normalize_owner_key(row.get('username'))
    }
    department_completed_task_counts: dict[str, int] = {}
    user_completed_task_counts: dict[str, int] = {}
    user_completed_task_durations: dict[str, list[int]] = {}
    all_completed_durations: list[int] = []
    def department_for_owner(owner_key: str) -> str:
        return news_crawler.clean_text((row_by_owner.get(owner_key) or {}).get('department')) or '__unassigned__'
    def median_duration_seconds(values: list[int]) -> int:
        ordered = sorted(int(value or 0) for value in values if int(value or 0) > 0)
        if not ordered:
            return 0
        middle = len(ordered) // 2
        if len(ordered) % 2:
            return ordered[middle]
        return int(round((ordered[middle - 1] + ordered[middle]) / 2))

    for record in iter_completed_task_stat_records():
        if filter_start_date and filter_end_date and not completed_record_in_date_range(record, filter_start_date, filter_end_date):
            continue
        owner_key = normalize_owner_key(
            record.get('owner_key')
            or record.get('owner_username')
            or record.get('created_by')
            or record.get('account_username')
        )
        if not owner_key or owner_key not in owner_keys:
            continue
        department = department_for_owner(owner_key)
        department_completed_task_counts[department] = department_completed_task_counts.get(department, 0) + 1
        user_completed_task_counts[owner_key] = user_completed_task_counts.get(owner_key, 0) + 1
        duration = valid_completed_duration_seconds(completed_task_started_timestamp(record), completed_task_finished_timestamp(record))
        if duration > 0:
            user_completed_task_durations.setdefault(owner_key, []).append(duration)
            all_completed_durations.append(duration)
    token_providers = ('gemini', 'azure', 'deepseek')
    total_token_values = {provider: 0 for provider in token_providers}
    today_token_values = {provider: 0 for provider in token_providers}
    department_call_counts: dict[str, int] = {}
    department_user_counts: dict[str, int] = {}
    user_token_totals: dict[str, int] = {}
    try:
        call_counts_by_user = db_store.aggregate_token_call_count_by_user()
    except Exception:
        call_counts_by_user = {}
    day_start, day_end = token_day_window()
    for owner_key in owner_keys:
        token_totals = db_store.aggregate_token_usage_by_provider(
            owner_key,
            date_start=filter_start_date.strftime('%Y-%m-%d') if filter_start_date else '',
            date_end=filter_end_date.strftime('%Y-%m-%d') if filter_end_date else '',
        )
        daily_token_totals = db_store.aggregate_token_usage_by_provider_for_day(owner_key, day_start, day_end)
        for provider in token_providers:
            total_token_values[provider] += int((token_totals.get(provider) or {}).get('total_tokens') or 0)
            today_token_values[provider] += int((daily_token_totals.get(provider) or {}).get('total_tokens') or 0)
        user_token_totals[owner_key] = sum(int((token_totals.get(provider) or {}).get('total_tokens') or 0) for provider in token_providers)
        department = news_crawler.clean_text((row_by_owner.get(owner_key) or {}).get('department')) or '__unassigned__'
        department_user_counts[department] = department_user_counts.get(department, 0) + 1
        department_call_counts[department] = department_call_counts.get(department, 0) + int(call_counts_by_user.get(owner_key) or 0)
    summary = {
        'user_count': len(rows),
        'completed_project_count': sum(user_completed_task_counts.values()),
        'completed_task_average_seconds': int(round(sum(all_completed_durations) / len(all_completed_durations))) if all_completed_durations else 0,
        'today_token_total': sum(today_token_values.values()),
        'total_token_total': sum(total_token_values.values()),
        'today_token_by_provider': today_token_values,
        'total_token_by_provider': total_token_values,
        'department_call_counts': department_call_counts,
        'department_user_counts': department_user_counts,
        'department_completed_task_counts': department_completed_task_counts,
        'user_call_counts': {owner_key: int(call_counts_by_user.get(owner_key) or 0) for owner_key in owner_keys},
        'user_token_totals': {owner_key: int(user_token_totals.get(owner_key) or 0) for owner_key in owner_keys},
        'user_completed_task_counts': {owner_key: int(user_completed_task_counts.get(owner_key) or 0) for owner_key in owner_keys},
        'user_completed_task_median_seconds': {owner_key: median_duration_seconds(user_completed_task_durations.get(owner_key) or []) for owner_key in owner_keys},
    }
    with DASHBOARD_STAT_CACHE_LOCK:
        SYSTEM_ACCOUNT_SUMMARY_CACHE['summary'] = {**summary, '_cache_key': cache_key}
        SYSTEM_ACCOUNT_SUMMARY_CACHE['expires_at'] = time.time() + 8
    return summary


def failed_status_value(value: Any) -> bool:
    return str(value or '').strip().lower() in {'failed', 'error', 'cancelled', 'canceled', '失败', '抓取失败'}


def completed_status_value(value: Any) -> bool:
    status = str(value or '').strip().lower()
    return status in {'completed', 'success', '已完成'}


def valid_completed_duration_seconds(started_at: Any, completed_at: Any) -> int:
    started = parse_float_value(started_at)
    completed = parse_float_value(completed_at)
    if not started or not completed or completed <= started:
        return 0
    return int(round(completed - started))


def output_completed_duration_seconds(metadata: dict[str, Any], fallback_completed_at: Any = 0) -> int:
    if not isinstance(metadata, dict):
        return 0
    execution_info = metadata.get('execution_info') if isinstance(metadata.get('execution_info'), dict) else {}
    started_at = (
        execution_info.get('start_time')
        or execution_info.get('started_at')
        or metadata.get('started_at')
        or metadata.get('start_time')
    )
    completed_at = (
        execution_info.get('end_time')
        or execution_info.get('completed_at')
        or metadata.get('completed_at')
        or metadata.get('finished_at')
        or metadata.get('end_time')
        or fallback_completed_at
    )
    return valid_completed_duration_seconds(started_at, completed_at)


def build_admin_dashboard_summary(
    start_date_text: str | None = None,
    end_date_text: str | None = None,
    user_id: str | None = None,
    account_rows: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """The account page's top cards.

    Counted from the same records, owners and date range as the Top 10 and the
    department charts, so the cards and the tables below them always agree.
    """
    backfill_token_usage_records()
    rows = account_rows if isinstance(account_rows, list) else build_system_account_rows()
    summary = build_system_account_summary(rows, start_date_text, end_date_text, user_id)
    return {
        'total_users': len(rows),
        'completed_tasks': int(summary.get('completed_project_count') or 0),
        'today_tokens': int(summary.get('today_token_total') or 0),
        'total_tokens': int(summary.get('total_token_total') or 0),
        'average_task_duration_seconds': int(summary.get('completed_task_average_seconds') or 0),
    }


def build_system_dashboard_user_rows(account_rows: list[dict[str, Any]], summary: dict[str, Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    completed_counts = summary.get('user_completed_task_counts') if isinstance(summary.get('user_completed_task_counts'), dict) else {}
    median_seconds = summary.get('user_completed_task_median_seconds') if isinstance(summary.get('user_completed_task_median_seconds'), dict) else {}
    user_token_totals = summary.get('user_token_totals') if isinstance(summary.get('user_token_totals'), dict) else {}
    for row in account_rows:
        if not isinstance(row, dict):
            continue
        username = news_crawler.clean_text(row.get('username'))
        if not username:
            continue
        owner_key = normalize_owner_key(username)
        token_total = 0
        token_today = 0
        for item in row.get('api_key_details') or []:
            if not isinstance(item, dict):
                continue
            token_total += parse_int_value(str(item.get('token_total') or '').replace(',', '').replace(' Tokens', '')) or 0
            token_today += parse_int_value(str(item.get('token_daily_total') or '').replace(',', '').replace(' Tokens', '')) or 0
        rows.append(
            {
                'user_id': owner_key,
                'username': username,
                'email': news_crawler.clean_text(row.get('email')) if news_crawler.clean_text(row.get('email')) != '-' else username,
                'department': news_crawler.clean_text(row.get('department')) or '__unassigned__',
                'total': int(user_token_totals.get(owner_key)) if owner_key in user_token_totals else token_total,
                'today': token_today,
                'completedTaskCount': int(completed_counts.get(owner_key) or 0),
                'medianSeconds': int(median_seconds.get(owner_key) or 0),
            }
        )
    ranked_rows = [
        row for row in rows
        if int(row.get('completedTaskCount') or 0) > 0
    ]
    ranked_rows.sort(
        key=lambda item: (
            -int(item.get('completedTaskCount') or 0),
            -int(item.get('total') or 0),
            str(item.get('user_id') or item.get('username') or '').lower(),
        )
    )
    for index, row in enumerate(ranked_rows, start=1):
        row['rank'] = index
        row['completed_tasks'] = int(row.get('completedTaskCount') or 0)
        row['total_tokens'] = int(row.get('total') or 0)
        row['median_duration_seconds'] = int(row.get('medianSeconds') or 0)
    return ranked_rows


def dashboard_trend_date_range(days: int = 14, start_date_text: str | None = None, end_date_text: str | None = None) -> tuple[date, date, int]:
    today = datetime.now().date()
    start_date = None
    end_date = None
    try:
        if start_date_text:
            start_date = datetime.strptime(str(start_date_text).strip()[:10], '%Y-%m-%d').date()
        if end_date_text:
            end_date = datetime.strptime(str(end_date_text).strip()[:10], '%Y-%m-%d').date()
    except ValueError:
        start_date = None
        end_date = None
    if start_date and end_date:
        if start_date > end_date:
            start_date, end_date = end_date, start_date
        if end_date > today:
            end_date = today
        safe_days = max(1, min(360, (end_date - start_date).days + 1))
        start_date = end_date - timedelta(days=safe_days - 1)
        return start_date, end_date, safe_days
    safe_days = max(1, min(360, int(days or 14)))
    end_date = today
    start_date = end_date - timedelta(days=safe_days - 1)
    return start_date, end_date, safe_days


def parse_dashboard_activity_date(value: Any) -> date | None:
    timestamp = parse_float_value(value)
    if timestamp:
        try:
            return datetime.fromtimestamp(timestamp).date()
        except Exception:
            pass
    text = news_crawler.clean_text(str(value) if value is not None else '')
    if not text:
        return None
    for candidate in (text[:10], text.replace('Z', '+00:00')):
        try:
            return datetime.fromisoformat(candidate).date()
        except Exception:
            pass
    return None


def completed_task_finished_timestamp(record: dict[str, Any]) -> float:
    execution_info = record.get('execution_info') if isinstance(record.get('execution_info'), dict) else {}
    return (
        parse_float_value(record.get('completed_at'))
        or parse_float_value(record.get('finished_at'))
        or parse_float_value(record.get('end_time'))
        or parse_float_value(execution_info.get('end_time'))
        or parse_float_value(record.get('updated_at'))
        or 0
    )


def completed_task_started_timestamp(record: dict[str, Any]) -> float:
    execution_info = record.get('execution_info') if isinstance(record.get('execution_info'), dict) else {}
    return (
        parse_float_value(record.get('started_at'))
        or parse_float_value(record.get('start_time'))
        or parse_float_value(execution_info.get('started_at'))
        or parse_float_value(execution_info.get('start_time'))
        or 0
    )


def completed_record_in_date_range(record: dict[str, Any], start_date: date, end_date: date) -> bool:
    completed_ts = completed_task_finished_timestamp(record)
    if not completed_ts:
        return False
    completed_date = datetime.fromtimestamp(float(completed_ts)).date()
    return start_date <= completed_date <= end_date


def completed_record_owner_key(record: dict[str, Any]) -> str:
    return normalize_owner_key(
        record.get('owner_key')
        or record.get('owner_username')
        or record.get('created_by')
        or record.get('account_username')
    )


def completed_record_matches_owner(record: dict[str, Any], owner_key: str) -> bool:
    normalized_owner = normalize_owner_key(owner_key)
    if not normalized_owner:
        return True
    return completed_record_owner_key(record) == normalized_owner


def output_row_resolved_key(output_path: Path) -> str:
    try:
        resolved = output_path.resolve()
    except Exception:
        resolved = output_path
    return str(resolved).lower() if os.name == 'nt' else str(resolved)


def task_stat_metadata_from_job(job: dict[str, Any]) -> dict[str, Any]:
    form_state = job.get('form_state') if isinstance(job.get('form_state'), dict) else {}
    execution_info = job.get('execution_info') if isinstance(job.get('execution_info'), dict) else task_execution_info(job)
    return {
        **form_state,
        **job,
        'form_state': form_state,
        'execution_info': execution_info,
        'country_code': normalize_country_request(job.get('country_code') or form_state.get('country_code') or ''),
        'completed_at': job.get('completed_at') or job.get('finished_at'),
        'finished_at': job.get('finished_at'),
        'updated_at': job.get('updated_at'),
    }


def task_stat_metadata_from_output(output_row: dict[str, Any], output_path: Path, metadata: dict[str, Any]) -> dict[str, Any]:
    form_state = metadata.get('form_state') if isinstance(metadata.get('form_state'), dict) else {}
    execution_info = metadata.get('execution_info') if isinstance(metadata.get('execution_info'), dict) else {}
    country_code = normalize_country_request(
        metadata.get('country_code')
        or form_state.get('country_code')
        or output_row.get('country_code')
        or infer_completed_output_country_code(output_path)
        or ''
    )
    return {
        **form_state,
        **metadata,
        'form_state': form_state,
        'execution_info': execution_info,
        'country_code': country_code,
        'updated_at': output_row.get('updated_at'),
        'output_path': str(output_path),
    }


def iter_completed_task_stat_records() -> list[dict[str, Any]]:
    now = time.time()
    with DASHBOARD_STAT_CACHE_LOCK:
        cached_records = DASHBOARD_COMPLETED_TASK_RECORDS_CACHE.get('records')
        if (
            isinstance(cached_records, list)
            and float(DASHBOARD_COMPLETED_TASK_RECORDS_CACHE.get('expires_at') or 0) > now
        ):
            return [dict(item) for item in cached_records if isinstance(item, dict)]

    records: list[dict[str, Any]] = []
    seen_task_ids: set[str] = set()
    seen_outputs: set[str] = set()
    for job in list_persisted_jobs(limit=100000):
        if not isinstance(job, dict) or str(job.get('task_kind') or '') != 'news':
            continue
        task_id = news_crawler.clean_text(job.get('job_id') or job.get('task_id'))
        output = completed_output_for_job(job)
        if failed_status_value(job.get('status')):
            # Remember its folder so it is not counted again below as an ownerless output.
            if output and output.get('path'):
                seen_outputs.add(output_row_resolved_key(Path(str(output.get('path')))))
            if task_id:
                seen_task_ids.add(task_id)
            continue
        if not completed_status_value(job.get('status')) and not output:
            continue
        metadata = task_stat_metadata_from_job(job)
        if output:
            output_path = Path(str(output.get('path') or ''))
            output_metadata = output.get('metadata') if isinstance(output.get('metadata'), dict) else {}
            metadata = {**task_stat_metadata_from_output(output, output_path, output_metadata), **metadata}
            if output_path:
                seen_outputs.add(output_row_resolved_key(output_path))
        if task_id:
            metadata['task_id'] = task_id
            seen_task_ids.add(task_id)
        records.append(metadata)

    for output_row in list_recent_output_dirs(limit=100000, country_code=None):
        output_path = Path(str(output_row.get('path') or ''))
        if not output_path.exists() or not output_path.is_dir():
            continue
        resolved_key = output_row_resolved_key(output_path)
        if resolved_key in seen_outputs:
            continue
        metadata = read_output_dir_metadata(output_path)
        task_id = news_crawler.clean_text(metadata.get('task_id'))
        if task_id and task_id in seen_task_ids:
            continue
        is_task_output = bool(
            task_id
            or metadata.get('task_name')
            or metadata.get('country_code')
            or isinstance(metadata.get('execution_info'), dict)
            or infer_completed_output_country_code(output_path)
        )
        if not is_task_output:
            continue
        record = task_stat_metadata_from_output(output_row, output_path, metadata)
        if task_id:
            record['task_id'] = task_id
            seen_task_ids.add(task_id)
        records.append(record)
        seen_outputs.add(resolved_key)
    with DASHBOARD_STAT_CACHE_LOCK:
        DASHBOARD_COMPLETED_TASK_RECORDS_CACHE['records'] = [dict(item) for item in records]
        DASHBOARD_COMPLETED_TASK_RECORDS_CACHE['expires_at'] = time.time() + 8
    return records


def build_completed_task_trend(days: int = 14, start_date_text: str | None = None, end_date_text: str | None = None, user_id: str | None = None) -> list[dict[str, Any]]:
    start_date, end_date, safe_days = dashboard_trend_date_range(days, start_date_text, end_date_text)
    owner_key = normalize_owner_key(user_id)
    counts: dict[str, int] = {
        (start_date + timedelta(days=index)).strftime('%Y-%m-%d'): 0
        for index in range(safe_days)
    }
    for record in iter_completed_task_stat_records():
        if not completed_record_matches_owner(record, owner_key):
            continue
        completed_ts = completed_task_finished_timestamp(record)
        if not completed_ts:
            continue
        completed_date = datetime.fromtimestamp(float(completed_ts)).date()
        if completed_date < start_date or completed_date > end_date:
            continue
        counts[completed_date.strftime('%Y-%m-%d')] += 1
    return [
        {'date': date_key, 'completed_tasks': counts.get(date_key, 0)}
        for date_key in sorted(counts.keys())
    ]


def build_active_user_trend(days: int = 14, start_date_text: str | None = None, end_date_text: str | None = None, user_id: str | None = None) -> dict[str, int]:
    start_date, end_date, safe_days = dashboard_trend_date_range(days, start_date_text, end_date_text)
    selected_owner_key = normalize_owner_key(user_id)
    active_by_date: dict[str, set[str]] = {
        (start_date + timedelta(days=index)).strftime('%Y-%m-%d'): set()
        for index in range(safe_days)
    }
    activity_start_date = start_date - timedelta(days=2)

    def add_active_user(owner_key: str, activity_date: date | None) -> None:
        if not owner_key or not activity_date or activity_date < activity_start_date or activity_date > end_date:
            return
        first_chart_date = max(start_date, activity_date)
        last_chart_date = min(end_date, activity_date + timedelta(days=2))
        current_date = first_chart_date
        while current_date <= last_chart_date:
            active_by_date.setdefault(current_date.strftime('%Y-%m-%d'), set()).add(owner_key)
            current_date += timedelta(days=1)

    for job in list_persisted_jobs(limit=100000):
        if not isinstance(job, dict) or str(job.get('task_kind') or '') != 'news':
            continue
        owner_key = normalize_owner_key(job.get('owner_key') or job.get('owner_username') or job.get('created_by'))
        if selected_owner_key and owner_key != selected_owner_key:
            continue
        activity_date = parse_dashboard_activity_date(job.get('created_at') or job.get('started_at'))
        add_active_user(owner_key, activity_date)
    for output_row in list_recent_output_dirs(limit=100000, country_code=None):
        output_path = Path(str(output_row.get('path') or ''))
        metadata = read_output_dir_metadata(output_path)
        owner_key = normalize_owner_key(
            metadata.get('owner_key')
            or metadata.get('owner_username')
            or metadata.get('created_by')
            or metadata.get('account_username')
        )
        if selected_owner_key and owner_key != selected_owner_key:
            continue
        activity_date = parse_dashboard_activity_date(
            metadata.get('created_at')
            or metadata.get('started_at')
            or metadata.get('generated_at')
            or metadata.get('completed_at')
            or output_row.get('updated_at')
        )
        add_active_user(owner_key, activity_date)
    settings_payload = read_app_settings()
    all_user_settings = settings_payload.get('user_country_settings')
    if isinstance(all_user_settings, dict):
        for raw_user_key, user_payload in all_user_settings.items():
            owner_key = normalize_owner_key(str(raw_user_key).replace('user:', '', 1))
            if selected_owner_key and owner_key != selected_owner_key:
                continue
            if not owner_key or not isinstance(user_payload, dict):
                continue
            for country_payload in user_payload.values():
                if not isinstance(country_payload, dict):
                    continue
                drafts = country_payload.get('draft_tasks')
                if not isinstance(drafts, list):
                    continue
                for draft in drafts:
                    if not isinstance(draft, dict):
                        continue
                    activity_date = parse_dashboard_activity_date(draft.get('updated_at'))
                    add_active_user(owner_key, activity_date)
    return {date_key: len(users) for date_key, users in active_by_date.items()}


def completed_task_country_label(country_code: str, metadata: dict[str, Any]) -> str:
    normalized_country = normalize_country_request(country_code)
    if normalized_country:
        try:
            return news_crawler.clean_text(get_country_config(normalized_country).get('label')) or normalized_country
        except Exception:
            return normalized_country
    return news_crawler.clean_text(metadata.get('country_label') or metadata.get('country') or metadata.get('market')) or 'Unknown'


def infer_completed_output_country_code(output_path: Path) -> str:
    name = str(Path(output_path).name or '').strip().lower()
    if not name:
        return ''
    candidates: dict[str, str] = {}
    for code, _label in country_options():
        normalized_code = normalize_country_request(code)
        if not normalized_code:
            continue
        candidates[normalized_code] = normalized_code
        try:
            output_slug = news_crawler.clean_text(get_country_config(normalized_code).get('output_slug')).lower()
            if output_slug:
                candidates[output_slug] = normalized_code
        except Exception:
            pass
    for ui_code, country_code in PROJECT_SOURCE_COUNTRY_CODES.items():
        normalized_country = normalize_country_request(country_code)
        if normalized_country:
            candidates[str(ui_code).strip().lower()] = normalized_country
            candidates[normalized_country] = normalized_country
    for prefix in sorted(candidates, key=len, reverse=True):
        if name == prefix or name.startswith(f'{prefix}_') or name.startswith(f'{prefix}-'):
            return candidates[prefix]
    return ''


def build_completed_country_distribution(days: int = 14, start_date_text: str | None = None, end_date_text: str | None = None, *, all_time: bool = True, user_id: str | None = None) -> list[dict[str, Any]]:
    owner_key = normalize_owner_key(user_id)
    if all_time:
        start_date = date.min
        end_date = date.max
    else:
        start_date, end_date, _safe_days = dashboard_trend_date_range(days, start_date_text, end_date_text)
    counts: dict[str, dict[str, Any]] = {}
    for metadata in iter_completed_task_stat_records():
        if not completed_record_matches_owner(metadata, owner_key):
            continue
        completed_ts = completed_task_finished_timestamp(metadata)
        if not completed_ts:
            continue
        completed_date = datetime.fromtimestamp(float(completed_ts)).date()
        if completed_date < start_date or completed_date > end_date:
            continue
        country_code = normalize_country_request(metadata.get('country_code') or metadata.get('country') or '')
        country_label = completed_task_country_label(country_code, metadata)
        key = country_code or country_label.lower()
        if key not in counts:
            counts[key] = {'country_code': country_code, 'label': country_label, 'count': 0}
        counts[key]['count'] += 1
    return sorted(counts.values(), key=lambda item: (-int(item.get('count') or 0), str(item.get('label') or '')))


def completed_task_time_range_label(metadata: dict[str, Any]) -> str:
    date_mode = news_crawler.clean_text(metadata.get('date_mode'))
    range_value = news_crawler.clean_text(metadata.get('range_value') or metadata.get('range_label') or metadata.get('date_range'))
    start_date = news_crawler.clean_text(metadata.get('start_date') or metadata.get('date_start'))
    end_date = news_crawler.clean_text(metadata.get('end_date') or metadata.get('date_end'))
    if date_mode == 'range' or start_date or end_date:
        return '自定义日期'
    if range_value:
        if range_value in {'自定义', '自定义日期'} or '~' in range_value or '至' in range_value:
            return '自定义日期'
        return range_value
    days = parse_int_value(metadata.get('days') or metadata.get('range_days') or metadata.get('days_count'))
    if days == 1:
        return '最近24小时'
    if days > 1:
        return f'最近{days}天'
    return '未记录'


def infer_completed_output_time_range_label(output_path: Path) -> str:
    name = str(Path(output_path).name or '')
    match = re.search(r'_range_(\d{8})_(\d{8})(?:_|$)', name)
    if not match:
        return ''
    try:
        start = datetime.strptime(match.group(1), '%Y%m%d').date()
        end = datetime.strptime(match.group(2), '%Y%m%d').date()
    except ValueError:
        return ''
    days = max(1, (end - start).days)
    if days == 1:
        return '最近24小时'
    return f'最近{days}天'


def build_completed_time_range_distribution(days: int = 14, start_date_text: str | None = None, end_date_text: str | None = None, *, all_time: bool = False, user_id: str | None = None) -> list[dict[str, Any]]:
    owner_key = normalize_owner_key(user_id)
    if all_time:
        start_date = date.min
        end_date = date.max
    else:
        start_date, end_date, _safe_days = dashboard_trend_date_range(days, start_date_text, end_date_text)
    counts: dict[str, int] = {}
    for metadata in iter_completed_task_stat_records():
        if not completed_record_matches_owner(metadata, owner_key):
            continue
        completed_ts = completed_task_finished_timestamp(metadata)
        if not completed_ts:
            continue
        completed_date = datetime.fromtimestamp(float(completed_ts)).date()
        if completed_date < start_date or completed_date > end_date:
            continue
        label = completed_task_time_range_label(metadata)
        if label == '未记录':
            output_path = Path(str(metadata.get('output_path') or ''))
            label = infer_completed_output_time_range_label(output_path) or label
        counts[label] = counts.get(label, 0) + 1
    return [
        {'label': label, 'count': count}
        for label, count in sorted(counts.items(), key=lambda item: (-int(item[1] or 0), str(item[0] or '')))
    ]


def build_completed_department_distribution(days: int = 30, start_date_text: str | None = None, end_date_text: str | None = None, user_id: str | None = None) -> list[dict[str, Any]]:
    summary = build_system_account_summary(build_system_account_identity_rows(), start_date_text, end_date_text, user_id)
    counts = summary.get('department_completed_task_counts')
    if not isinstance(counts, dict):
        return []
    def display_department(value: Any) -> str:
        text = news_crawler.clean_text(value)
        return '未分配部门' if not text or text in {'-', '__unassigned__', '未分配部门'} else text
    return [
        {'label': display_department(label), 'count': int(count or 0)}
        for label, count in sorted(counts.items(), key=lambda item: (-int(item[1] or 0), str(item[0] or '')))
        if int(count or 0) > 0
    ]


def completed_task_selected_brands(metadata: dict[str, Any]) -> list[str]:
    candidates = [
        metadata.get('selected_brands'),
        metadata.get('selectedBrands'),
        metadata.get('selected_platforms'),
        metadata.get('platforms'),
        metadata.get('brand_list'),
        metadata.get('news_platforms_text'),
        (metadata.get('form_state') or {}).get('news_platforms_text') if isinstance(metadata.get('form_state'), dict) else None,
    ]
    for candidate in candidates:
        if isinstance(candidate, list):
            brands = unique_texts([news_crawler.clean_text(item) for item in candidate if news_crawler.clean_text(item)])
            if brands:
                return brands
        if isinstance(candidate, str):
            brands = parse_platform_text(candidate)
            if brands:
                return brands
    return []


def build_completed_brand_distribution(days: int = 30, start_date_text: str | None = None, end_date_text: str | None = None, user_id: str | None = None) -> list[dict[str, Any]]:
    start_date, end_date, _safe_days = dashboard_trend_date_range(days, start_date_text, end_date_text)
    owner_key = normalize_owner_key(user_id)
    counts: dict[str, int] = {}
    for metadata in iter_completed_task_stat_records():
        if not completed_record_matches_owner(metadata, owner_key):
            continue
        if not completed_record_in_date_range(metadata, start_date, end_date):
            continue
        for brand in completed_task_selected_brands(metadata):
            counts[brand] = counts.get(brand, 0) + 1
    return [
        {'label': label, 'count': count}
        for label, count in sorted(counts.items(), key=lambda item: (-int(item[1] or 0), str(item[0] or '')))
    ]


FIXED_MODEL_RANKING_OPTIONS: tuple[tuple[str, str], ...] = (
    ('gemini_31_pro', 'Gemini 3.1 Pro'),
    ('gemini_35_flash', 'Gemini 3.5 Flash'),
    ('azure_55', 'Chat GPT（Azure）5.5'),
    ('azure_54', 'Chat GPT（Azure）5.4'),
    ('azure_54_mini', 'Chat GPT（Azure）5.4 Mini'),
    ('deepseek_v4_flash', 'DeepSeek V4 Flash'),
)


def canonical_model_ranking_key(value: Any) -> str:
    text = news_crawler.clean_text(value)
    if not text:
        return ''
    normalized = text.lower()
    normalized = normalized.replace('（', '(').replace('）', ')')
    compact = re.sub(r'[\s/_\-.]+', '', normalized)
    compact = compact.replace('chatgpt', 'chatgpt').replace('chatgpt(azure)', 'chatgptazure')
    if 'custom' in compact or '自定义' in compact:
        return ''
    if compact in {'gemini31propreview', 'gemini31pro', 'gemini3flashpreview'} or ('gemini' in compact and '31pro' in compact):
        return 'gemini_31_pro'
    if compact in {'gemini35flash', 'gemini25pro'} or ('gemini' in compact and '35flash' in compact):
        return 'gemini_35_flash'
    if compact in {'gpt55', 'chatgptazure55', 'chatgpt(azure)55'} or ('gpt55' in compact) or ('azure' in compact and '55' in compact):
        return 'azure_55'
    if compact in {'gpt54mini', 'chatgptazure54mini', 'chatgpt(azure)54mini'} or ('54mini' in compact):
        return 'azure_54_mini'
    if compact in {'gpt54', 'chatgptazure54', 'chatgpt(azure)54'} or ('gpt54' in compact) or ('azure' in compact and '54' in compact):
        return 'azure_54'
    if compact in {'deepseekv4flash'} or ('deepseek' in compact and 'v4flash' in compact):
        return 'deepseek_v4_flash'
    display = ai_model_display_name(text)
    if display != text:
        return canonical_model_ranking_key(display)
    return ''


def completed_task_model_key(metadata: dict[str, Any]) -> str:
    execution_info = metadata.get('execution_info') if isinstance(metadata.get('execution_info'), dict) else {}
    candidates = (
        execution_info.get('model'),
        execution_info.get('model_label'),
        metadata.get('ai_model'),
        metadata.get('ai_model_label'),
        metadata.get('survey_api_model'),
        metadata.get('api_model'),
        (metadata.get('form_state') or {}).get('survey_api_model') if isinstance(metadata.get('form_state'), dict) else '',
    )
    for candidate in candidates:
        key = canonical_model_ranking_key(candidate)
        if key:
            return key
    return ''


def completed_task_model_usage(metadata: dict[str, Any]) -> tuple[str, int]:
    execution_info = metadata.get('execution_info') if isinstance(metadata.get('execution_info'), dict) else {}
    model_key = completed_task_model_key(metadata)
    model_label = dict(FIXED_MODEL_RANKING_OPTIONS).get(model_key, '')
    token_usage = normalize_token_usage(execution_info.get('token_usage') if execution_info else metadata.get('token_usage'))
    total_tokens = int(token_usage.get('total_tokens') or 0)
    return model_label, total_tokens


def build_completed_model_usage_ranking(days: int = 30, start_date_text: str | None = None, end_date_text: str | None = None, user_id: str | None = None) -> list[dict[str, Any]]:
    start_date, end_date, _safe_days = dashboard_trend_date_range(days, start_date_text, end_date_text)
    start_key = start_date.strftime('%Y-%m-%d')
    end_key = end_date.strftime('%Y-%m-%d')
    owner_key = normalize_owner_key(user_id)
    rows: dict[str, dict[str, Any]] = {
        key: {'model_key': key, 'model': label, 'call_count': 0, 'token_total': 0, 'order': index}
        for index, (key, label) in enumerate(FIXED_MODEL_RANKING_OPTIONS)
    }

    for metadata in iter_completed_task_stat_records():
        if not completed_record_matches_owner(metadata, owner_key):
            continue
        if not completed_record_in_date_range(metadata, start_date, end_date):
            continue
        model_key = completed_task_model_key(metadata)
        if not model_key or model_key not in rows:
            continue
        rows[model_key]['call_count'] = int(rows[model_key].get('call_count') or 0) + 1

    backfill_token_usage_records(limit=100000)
    try:
        token_by_model = db_store.aggregate_token_usage_by_model(date_start=start_key, date_end=end_key, user_id=owner_key)
    except Exception:
        token_by_model = {}
    try:
        token_task_count_by_model = db_store.aggregate_token_task_count_by_model(date_start=start_key, date_end=end_key, user_id=owner_key)
    except Exception:
        token_task_count_by_model = {}
    for raw_model_name, token_total in token_by_model.items():
        model_key = canonical_model_ranking_key(raw_model_name)
        if not model_key or model_key not in rows:
            continue
        rows[model_key]['token_total'] = int(rows[model_key].get('token_total') or 0) + max(0, int(token_total or 0))
    for raw_model_name, task_count in token_task_count_by_model.items():
        model_key = canonical_model_ranking_key(raw_model_name)
        if not model_key or model_key not in rows:
            continue
        rows[model_key]['call_count'] = max(int(rows[model_key].get('call_count') or 0), int(task_count or 0))

    total_tokens = sum(int(item.get('token_total') or 0) for item in rows.values())
    max_calls = max([int(item.get('call_count') or 0) for item in rows.values()] or [0])
    ranked_source = [
        item for item in rows.values()
        if int(item.get('token_total') or 0) > 0
    ]
    ranking = sorted(ranked_source, key=lambda item: (-int(item.get('token_total') or 0), int(item.get('order') or 0)))
    previous_tokens: int | None = None
    previous_rank = 0
    output: list[dict[str, Any]] = []
    for index, item in enumerate(ranking, start=1):
        token_total = int(item.get('token_total') or 0)
        rank = previous_rank if previous_tokens is not None and token_total == previous_tokens else index
        previous_tokens = token_total
        previous_rank = rank
        call_count = int(item.get('call_count') or 0)
        output.append(
            {
                'rank': rank,
                'model': item['model'],
                'call_count': call_count,
                'call_percent': (call_count / max_calls * 100) if max_calls else 0,
                'token_total': token_total,
                'token_percent': (token_total / total_tokens * 100) if total_tokens else 0,
            }
        )
    return output[:6]


def legacy_completed_task_model_usage(metadata: dict[str, Any]) -> tuple[str, int]:
    execution_info = metadata.get('execution_info') if isinstance(metadata.get('execution_info'), dict) else {}
    model_value = news_crawler.clean_text(
        execution_info.get('model')
        or metadata.get('ai_model')
        or metadata.get('survey_api_model')
        or metadata.get('api_model')
    )
    model_label = (
        news_crawler.clean_text(execution_info.get('model_label'))
        or news_crawler.clean_text(metadata.get('ai_model_label'))
        or ai_model_display_name(model_value)
        or model_value
        or 'Unknown'
    )
    token_usage = normalize_token_usage(execution_info.get('token_usage') if execution_info else metadata.get('token_usage'))
    total_tokens = int(token_usage.get('total_tokens') or 0)
    return model_label, total_tokens


def build_token_usage_trend(days: int = 14, start_date_text: str | None = None, end_date_text: str | None = None, user_id: str | None = None) -> list[dict[str, Any]]:
    start_date, _end_date, safe_days = dashboard_trend_date_range(days, start_date_text, end_date_text)
    date_keys = [
        (start_date + timedelta(days=index)).strftime('%Y-%m-%d')
        for index in range(safe_days)
    ]
    try:
        backfill_token_usage_records()
        usage_by_date = db_store.aggregate_token_usage_by_date(date_keys[0], date_keys[-1], user_id=normalize_owner_key(user_id))
    except Exception:
        usage_by_date = {}
    return [
        {'date': date_key, 'tokens': int(usage_by_date.get(date_key) or 0)}
        for date_key in date_keys
    ]


def format_dashboard_duration(seconds: Any) -> str:
    total_seconds = max(0, int(parse_int_value(seconds) or 0))
    hours = total_seconds // 3600
    minutes = (total_seconds % 3600) // 60
    remaining_seconds = total_seconds % 60
    if hours:
        return f'{hours}小时{minutes}分{remaining_seconds}秒'
    return f'{minutes}分{remaining_seconds}秒'


def build_account_dashboard_task_detail_rows(days: int, start_date_text: str, end_date_text: str, user_id: str) -> list[dict[str, Any]]:
    start_date, end_date, _safe_days = dashboard_trend_date_range(days, start_date_text, end_date_text)
    owner_key = normalize_owner_key(user_id)
    rows: list[dict[str, Any]] = []
    user_by_owner = {
        normalize_owner_key(row.get('username')): row
        for row in build_system_account_identity_rows()
        if isinstance(row, dict) and normalize_owner_key(row.get('username'))
    }
    for record in iter_completed_task_stat_records():
        if not completed_record_matches_owner(record, owner_key):
            continue
        if not completed_record_in_date_range(record, start_date, end_date):
            continue
        record_owner = completed_record_owner_key(record)
        owner_row = user_by_owner.get(record_owner) or {}
        execution_info = record.get('execution_info') if isinstance(record.get('execution_info'), dict) else {}
        token_usage = normalize_token_usage(execution_info.get('token_usage') or record.get('token_usage'))
        country_code = normalize_country_request(record.get('country_code') or record.get('country') or '')
        country_label = completed_task_country_label(country_code, record)
        rows.append(
            {
                'task_id': news_crawler.clean_text(record.get('task_id') or record.get('job_id')) or '-',
                'username': news_crawler.clean_text(owner_row.get('username')) or record_owner or '-',
                'country': country_label,
                'model': task_ai_model_label_for_values({'ai_model_label': record.get('ai_model_label'), 'survey_api_model': record.get('ai_model') or record.get('survey_api_model')}, execution_info) or '-',
                'status': '成功',
                'started_at': format_dashboard_datetime(completed_task_started_timestamp(record)),
                'completed_at': format_dashboard_datetime(completed_task_finished_timestamp(record)),
                'duration': format_dashboard_duration(valid_completed_duration_seconds(completed_task_started_timestamp(record), completed_task_finished_timestamp(record))),
                'input_tokens': int(token_usage.get('input_tokens') or 0),
                'output_tokens': int(token_usage.get('output_tokens') or 0),
                'total_tokens': int(token_usage.get('total_tokens') or 0),
            }
        )
    rows.sort(key=lambda item: str(item.get('completed_at') or ''), reverse=True)
    return rows


def format_dashboard_datetime(timestamp_value: Any) -> str:
    timestamp = parse_float_value(timestamp_value)
    if not timestamp:
        return '-'
    try:
        return datetime.fromtimestamp(float(timestamp)).strftime('%Y-%m-%d %H:%M:%S')
    except Exception:
        return '-'


def build_account_dashboard_excel_report(days: int, start_date_text: str, end_date_text: str, user_id: str) -> io.BytesIO:
    from openpyxl import Workbook
    from openpyxl.chart import BarChart, DoughnutChart, LineChart, Reference
    from openpyxl.drawing.image import Image as OpenpyxlImage
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    account_rows = build_system_account_rows()
    summary = build_system_account_summary(account_rows, start_date_text, end_date_text, user_id)
    summary['dashboard_user_rows'] = build_system_dashboard_user_rows(account_rows, summary)
    admin_summary = build_admin_dashboard_summary(start_date_text, end_date_text, user_id, account_rows)
    start_date, end_date, _safe_days = dashboard_trend_date_range(days, start_date_text, end_date_text)
    date_label = f'{start_date.strftime("%Y-%m-%d")} ~ {end_date.strftime("%Y-%m-%d")}'
    owner_label = '全部用户'
    normalized_user_id = normalize_owner_key(user_id)
    if normalized_user_id:
        owner_label = next((row.get('username') for row in account_rows if normalize_owner_key(row.get('username')) == normalized_user_id), normalized_user_id)

    task_trend = build_completed_task_trend(days, start_date_text, end_date_text, user_id)
    active_trend = build_active_user_trend(days, start_date_text, end_date_text, user_id)
    token_trend = build_token_usage_trend(days, start_date_text, end_date_text, user_id)
    country_distribution = build_completed_country_distribution(days, start_date_text, end_date_text, all_time=False, user_id=user_id)
    time_range_distribution = build_completed_time_range_distribution(days, start_date_text, end_date_text, all_time=False, user_id=user_id)
    department_distribution = build_completed_department_distribution(days, start_date_text, end_date_text, user_id)
    brand_distribution = build_completed_brand_distribution(days, start_date_text, end_date_text, user_id)
    model_ranking = build_completed_model_usage_ranking(days, start_date_text, end_date_text, user_id)
    dashboard_user_rows = summary.get('dashboard_user_rows') if isinstance(summary.get('dashboard_user_rows'), list) else []
    task_detail_rows = build_account_dashboard_task_detail_rows(days, start_date_text, end_date_text, user_id)

    workbook = Workbook()
    dashboard = workbook.active
    dashboard.title = 'Dashboard'
    user_sheet = workbook.create_sheet('用户明细')
    model_sheet = workbook.create_sheet('模型Token明细')
    task_sheet = workbook.create_sheet('任务明细')
    field_sheet = workbook.create_sheet('字段说明')

    green = '2E7D32'
    light_green = 'EAF4EA'
    gold = 'F2B529'
    blue = '3B82F6'
    red = 'EF4444'
    slate = '526173'
    border_color = 'D9E2D5'
    thin = Side(style='thin', color=border_color)
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    header_fill = PatternFill('solid', fgColor='EAF4EA')
    title_font = Font(name='Microsoft YaHei', size=18, bold=True, color='0B5F36')
    header_font = Font(name='Microsoft YaHei', size=10, bold=True, color='1F2937')
    body_font = Font(name='Microsoft YaHei', size=10, color='1F2937')
    muted_font = Font(name='Microsoft YaHei', size=9, color='64748B')

    def style_sheet(ws):
        ws.sheet_view.showGridLines = True
        for col in range(1, 18):
            ws.column_dimensions[get_column_letter(col)].width = 12

    def write_table(ws, start_row: int, start_col: int, headers: list[str], rows: list[list[Any]], *, title: str = '') -> int:
        row_index = start_row
        if title:
            ws.cell(row_index, start_col, title)
            ws.cell(row_index, start_col).font = Font(name='Microsoft YaHei', size=11, bold=True, color='0B5F36')
            row_index += 1
        for offset, header in enumerate(headers):
            cell = ws.cell(row_index, start_col + offset, header)
            cell.fill = header_fill
            cell.font = header_font
            cell.border = border
            cell.alignment = Alignment(horizontal='center', vertical='center')
        for data_row in rows:
            row_index += 1
            for offset, value in enumerate(data_row):
                cell = ws.cell(row_index, start_col + offset, value)
                cell.font = body_font
                cell.border = border
                cell.alignment = Alignment(horizontal='center', vertical='center')
        return row_index

    def write_stat_card(ws, col: int, title: str, value: str, unit: str, fill: str):
        ws.merge_cells(start_row=4, start_column=col, end_row=6, end_column=col + 1)
        top = ws.cell(4, col)
        top.value = f'{title}\n{value}\n{unit}'
        top.font = Font(name='Microsoft YaHei', size=10, bold=True, color='1F2937')
        top.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
        top.fill = PatternFill('solid', fgColor=fill)
        for r in range(4, 7):
            for c in range(col, col + 2):
                ws.cell(r, c).border = border

    dashboard.merge_cells('A1:D1')
    dashboard['A1'] = '账号管理 - 概览报表'
    dashboard['A1'].font = title_font
    dashboard['A2'] = f'统计周期：{date_label}'
    dashboard['D2'] = f'用户筛选：{owner_label}'
    dashboard['A2'].font = muted_font
    dashboard['D2'].font = muted_font
    write_stat_card(dashboard, 1, '用户总数', f'{admin_summary.get("total_users", 0)}', '个', 'F6FFF4')
    write_stat_card(dashboard, 3, '完成任务数', f'{admin_summary.get("completed_tasks", 0)}', '个任务', 'F8FBFF')
    write_stat_card(dashboard, 5, '今日 Token 消耗', f'{int(admin_summary.get("today_tokens") or 0):,}', 'Tokens', 'FFF7E0')
    write_stat_card(dashboard, 7, '累计 Token 消耗', f'{int(admin_summary.get("total_tokens") or 0):,}', 'Tokens', 'FFF7E0')
    write_stat_card(dashboard, 9, '平均项目耗时', format_dashboard_duration(admin_summary.get('average_task_duration_seconds') or 0), '', 'FFFDF7')
    write_stat_card(dashboard, 11, '今日完成任务', str(sum(1 for item in task_detail_rows if str(item.get('completed_at') or '').startswith(datetime.now().strftime('%Y-%m-%d')))), '个任务', 'F0FDFA')

    trend_rows = []
    active_by_date = {key: value for key, value in active_trend.items()}
    token_by_date = {str(item.get('date')): int(item.get('tokens') or 0) for item in token_trend}
    for item in task_trend:
        date_key = str(item.get('date') or '')
        trend_rows.append([date_key[5:], int(item.get('completed_tasks') or 0), int(active_by_date.get(date_key) or 0), int(token_by_date.get(date_key) or 0)])
    write_table(dashboard, 8, 1, ['日期', '任务数量', '活跃用户数', '消耗 Tokens'], trend_rows, title='每日任务&Token趋势')
    if trend_rows:
        line_chart = LineChart()
        line_chart.title = '每日任务数趋势'
        line_chart.height = 7
        line_chart.width = 14
        data = Reference(dashboard, min_col=2, max_col=3, min_row=9, max_row=9 + len(trend_rows))
        cats = Reference(dashboard, min_col=1, min_row=10, max_row=9 + len(trend_rows))
        line_chart.add_data(data, titles_from_data=True)
        line_chart.set_categories(cats)
        dashboard.add_chart(line_chart, 'A18')

        token_chart = LineChart()
        token_chart.title = '每日 Token 消耗趋势'
        token_chart.height = 7
        token_chart.width = 14
        data = Reference(dashboard, min_col=4, min_row=9, max_row=9 + len(trend_rows))
        token_chart.add_data(data, titles_from_data=True)
        token_chart.set_categories(cats)
        dashboard.add_chart(token_chart, 'G18')

    distribution_rows = [[item.get('label'), int(item.get('count') or 0)] for item in country_distribution[:5]]
    write_table(dashboard, 18, 13, ['热门国家/地区 Top 5', '次数'], distribution_rows)
    if distribution_rows:
        donut = DoughnutChart()
        donut.title = '热门国家/地区 Top 5'
        donut.height = 7
        donut.width = 8
        data = Reference(dashboard, min_col=14, min_row=18, max_row=18 + len(distribution_rows))
        labels = Reference(dashboard, min_col=13, min_row=19, max_row=18 + len(distribution_rows))
        donut.add_data(data, titles_from_data=True)
        donut.set_categories(labels)
        dashboard.add_chart(donut, 'M24')

    top_user_rows = []
    for index, item in enumerate(dashboard_user_rows[:10], start=1):
        top_user_rows.append([
            index,
            item.get('username') or '-',
            item.get('department') or '未分配部门',
            int(item.get('completedTaskCount') or 0),
            f'{int(item.get("total") or 0):,} Tokens',
            format_dashboard_duration(item.get('medianSeconds') or 0) if int(item.get('medianSeconds') or 0) else '-',
        ])
    write_table(dashboard, 35, 1, ['排名', '用户名', '部门', '完成任务数', '累计 Tokens', '中位处理时长'], top_user_rows, title='用户任务量 Top 10')

    model_rows = []
    model_chart_rows = []
    for item in model_ranking:
        token_total = int(item.get('token_total') or 0)
        model_rows.append([
            item.get('model') or '-',
            int(item.get('call_count') or 0),
            f'{token_total:,} Tokens',
            f'{float(item.get("token_percent") or 0):.1f}%',
        ])
        model_chart_rows.append([item.get('model') or '-', token_total])
    write_table(dashboard, 35, 9, ['模型', '调用量', '累计 Tokens', '占比'], model_rows, title='模型 Token 消耗占比（累计）')
    if model_rows:
        write_table(dashboard, 35, 16, ['模型', 'Tokens'], model_chart_rows)
        dashboard.column_dimensions['P'].hidden = True
        dashboard.column_dimensions['Q'].hidden = True
        model_donut = DoughnutChart()
        model_donut.title = '模型 Token 消耗占比'
        model_donut.height = 7
        model_donut.width = 8
        data = Reference(dashboard, min_col=17, min_row=35, max_row=35 + len(model_chart_rows))
        labels = Reference(dashboard, min_col=16, min_row=36, max_row=35 + len(model_chart_rows))
        model_donut.add_data(data, titles_from_data=True)
        model_donut.set_categories(labels)
        dashboard.add_chart(model_donut, 'M35')

    status_rows = [['成功', len(task_detail_rows)], ['失败', 0], ['进行中', 0]]
    write_table(dashboard, 18, 1, ['任务状态分布', '数量'], status_rows)
    if status_rows:
        status_chart = DoughnutChart()
        status_chart.title = '任务状态分布'
        status_chart.height = 7
        status_chart.width = 7
        data = Reference(dashboard, min_col=2, min_row=18, max_row=18 + len(status_rows))
        labels = Reference(dashboard, min_col=1, min_row=19, max_row=18 + len(status_rows))
        status_chart.add_data(data, titles_from_data=True)
        status_chart.set_categories(labels)
        dashboard.add_chart(status_chart, 'A24')

    user_detail_rows = []
    completed_counts = summary.get('user_completed_task_counts') if isinstance(summary.get('user_completed_task_counts'), dict) else {}
    token_totals = summary.get('user_token_totals') if isinstance(summary.get('user_token_totals'), dict) else {}
    median_seconds = summary.get('user_completed_task_median_seconds') if isinstance(summary.get('user_completed_task_median_seconds'), dict) else {}
    for row in account_rows:
        owner = normalize_owner_key(row.get('username'))
        if normalized_user_id and owner != normalized_user_id:
            continue
        user_detail_rows.append([
            row.get('username') or '-',
            row.get('role_label') or '-',
            row.get('department') or '未分配部门',
            row.get('status_label') or '-',
            int(completed_counts.get(owner) or 0),
            f'{int(token_totals.get(owner) or 0):,} Tokens',
            format_dashboard_duration(median_seconds.get(owner) or 0) if int(median_seconds.get(owner) or 0) else '-',
        ])
    write_table(user_sheet, 1, 1, ['用户名', '角色', '部门', '状态', '完成任务数', '累计 Tokens', '中位处理时长'], user_detail_rows)

    write_table(model_sheet, 1, 1, ['模型名称', '使用量', '累计 Tokens', 'Token 占比'], model_rows)
    if model_rows:
        write_table(model_sheet, 1, 6, ['模型名称', 'Tokens'], model_chart_rows)
        model_sheet.column_dimensions['F'].hidden = True
        model_sheet.column_dimensions['G'].hidden = True
        bar_chart = BarChart()
        bar_chart.title = '模型 Token 明细'
        bar_chart.height = 8
        bar_chart.width = 16
        data = Reference(model_sheet, min_col=7, min_row=1, max_row=1 + len(model_chart_rows))
        labels = Reference(model_sheet, min_col=6, min_row=2, max_row=1 + len(model_chart_rows))
        bar_chart.add_data(data, titles_from_data=True)
        bar_chart.set_categories(labels)
        model_sheet.add_chart(bar_chart, 'F2')

    task_rows = [
        [
            item.get('task_id'),
            item.get('username'),
            item.get('country'),
            item.get('model'),
            '实时抓取',
            item.get('status'),
            item.get('started_at'),
            item.get('completed_at'),
            item.get('duration'),
            item.get('input_tokens'),
            item.get('output_tokens'),
            item.get('total_tokens'),
        ]
        for item in task_detail_rows
    ]
    write_table(task_sheet, 1, 1, ['任务ID', '用户名', '国家/地区', 'AI模型', '执行方式', '状态', '开始时间', '结束时间', '耗时', 'Input Tokens', 'Output Tokens', 'Total Tokens'], task_rows)

    field_rows = [
        ['用户总数', 'Dashboard', '当前系统中所有用户账号数量'],
        ['完成任务数', 'Dashboard / 用户明细', '筛选时间范围内已完成任务数量'],
        ['今日 Tokens', 'Dashboard', '当天 00:00 至 23:59 消耗的 Tokens 总和'],
        ['累计 Tokens', 'Dashboard / 模型Token明细', '系统历史已产生 Tokens 总和或筛选范围内模型 Tokens'],
        ['平均项目耗时', 'Dashboard', '已完成任务 started_at 到 completed_at 的平均耗时'],
        ['中位处理时长', '用户明细', '每个用户已完成任务执行时长的中位数'],
        ['任务明细', '任务明细', '筛选范围内完成任务的明细数据'],
    ]
    write_table(field_sheet, 1, 1, ['字段名称', '所属 Sheet', '说明'], field_rows, title='字段说明')
    field_sheet['E2'] = '使用说明：本报表按导出时页面顶部筛选条件生成，Dashboard 为整体概览，明细 Sheet 用于追溯和二次分析。'
    field_sheet['E2'].alignment = Alignment(wrap_text=True, vertical='top')
    field_sheet.merge_cells('E2:I8')
    field_sheet['E2'].fill = PatternFill('solid', fgColor='FFF8E1')
    field_sheet['E2'].border = border

    for ws in workbook.worksheets:
        style_sheet(ws)
        ws.freeze_panes = 'A2'
        for row in ws.iter_rows():
            for cell in row:
                if cell.value is not None:
                    cell.border = border
        for column_cells in ws.columns:
            max_length = max((len(str(cell.value)) for cell in column_cells if cell.value is not None), default=8)
            ws.column_dimensions[get_column_letter(column_cells[0].column)].width = min(max(max_length + 2, 10), 24)

    dashboard.column_dimensions['A'].width = 12
    dashboard.column_dimensions['B'].width = 12
    dashboard.column_dimensions['C'].width = 12
    dashboard.column_dimensions['D'].width = 12
    dashboard.sheet_view.showGridLines = True
    output = io.BytesIO()
    workbook.save(output)
    output.seek(0)
    return output


def build_account_dashboard_excel_report(
    days: int,
    start_date_text: str,
    end_date_text: str,
    user_id: str,
    role_filter: str = '',
    status_filter: str = '',
) -> io.BytesIO:
    from openpyxl import Workbook
    from openpyxl.formatting.rule import CellIsRule, FormulaRule
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    report_start, report_end, safe_days = dashboard_trend_date_range(days, start_date_text, end_date_text)
    start_key = report_start.strftime('%Y-%m-%d')
    end_key = report_end.strftime('%Y-%m-%d')
    today_key = datetime.fromtimestamp(token_day_window()[0]).strftime('%Y-%m-%d')
    selected_owner = normalize_owner_key(user_id)
    selected_role = str(role_filter or '').strip().lower()
    selected_status = str(status_filter or '').strip().lower()
    if selected_role in {'administrator'}:
        selected_role = 'admin'
    if selected_role in {'advanced', 'advanced_user', 'power user'}:
        selected_role = 'power_user'
    if selected_status in {'active', 'normal', '1', 'true', 'on'}:
        selected_status = 'enabled'
    if selected_status in {'inactive', '0', 'false', 'off'}:
        selected_status = 'disabled'

    all_accounts = build_system_account_rows()
    accounts = []
    for row in all_accounts:
        if not isinstance(row, dict):
            continue
        owner = normalize_owner_key(row.get('username'))
        if selected_owner and owner != selected_owner:
            continue
        if selected_role and str(row.get('role') or '').strip().lower() != selected_role:
            continue
        if selected_status and str(row.get('status') or '').strip().lower() != selected_status:
            continue
        accounts.append(row)
    allowed_owners = {normalize_owner_key(row.get('username')) for row in accounts if normalize_owner_key(row.get('username'))}
    account_by_owner = {normalize_owner_key(row.get('username')): row for row in accounts if normalize_owner_key(row.get('username'))}

    def owner_allowed(owner_key: str) -> bool:
        return bool(owner_key and owner_key in allowed_owners)

    def ts_to_date_key(value: Any) -> str:
        ts = parse_float_value(value)
        if not ts:
            return ''
        try:
            return datetime.fromtimestamp(float(ts)).strftime('%Y-%m-%d')
        except Exception:
            return ''

    def in_range_date_key(date_key: str) -> bool:
        return bool(date_key and start_key <= date_key <= end_key)

    def safe_div(numerator: float, denominator: float) -> float | None:
        return (float(numerator) / float(denominator)) if denominator else None

    def pct(numerator: float, denominator: float) -> float:
        value = safe_div(numerator, denominator)
        return value if value is not None else 0

    def duration_seconds(start_value: Any, end_value: Any) -> int:
        return valid_completed_duration_seconds(start_value, end_value)

    def task_status_label(status_value: Any) -> str:
        value = str(status_value or '').strip().lower()
        if value in {'completed', 'success'}:
            return '已完成'
        if value in {'failed', 'failure', 'error'}:
            return '失败'
        if value in {'queued', 'running'}:
            return '进行中'
        if value in {'cancelled', 'canceled'}:
            return '已取消'
        return news_crawler.clean_text(status_value) or '-'

    def task_effective_date_key(task: dict[str, Any]) -> str:
        return (
            ts_to_date_key(task.get('finished_at') or task.get('completed_at'))
            or ts_to_date_key(task.get('started_at'))
            or ts_to_date_key(task.get('created_at'))
            or ts_to_date_key(task.get('updated_at'))
        )

    token_records: list[dict[str, Any]] = []
    try:
        db_store.init_db()
        with db_store.connect() as connection:
            rows = connection.execute(
                """
                SELECT user_id, provider, model_name, task_id,
                       input_tokens, output_tokens, total_tokens, usage_date, created_at, updated_at
                FROM token_usage_records
                WHERE usage_date>=? AND usage_date<=?
                ORDER BY usage_date DESC, updated_at DESC
                """,
                (start_key, end_key),
            ).fetchall()
        for row in rows:
            owner = normalize_owner_key(row['user_id'])
            if not owner_allowed(owner):
                continue
            token_records.append(
                {
                    'user_id': owner,
                    'provider': str(row['provider'] or ''),
                    'model_name': str(row['model_name'] or row['provider'] or ''),
                    'task_id': str(row['task_id'] or ''),
                    'input_tokens': int(row['input_tokens'] or 0),
                    'output_tokens': int(row['output_tokens'] or 0),
                    'total_tokens': int(row['total_tokens'] or 0),
                    'usage_date': str(row['usage_date'] or ''),
                    'created_at': int(row['created_at'] or 0),
                    'updated_at': int(row['updated_at'] or 0),
                }
            )
    except Exception:
        token_records = []

    token_by_task: dict[str, dict[str, int]] = {}
    token_by_user: dict[str, dict[str, int]] = {}
    token_by_user_model: dict[tuple[str, str], dict[str, Any]] = {}
    token_by_day_user_model: dict[tuple[str, str, str], dict[str, Any]] = {}
    token_by_day: dict[str, dict[str, int]] = {}
    token_by_model: dict[str, dict[str, Any]] = {}
    model_names: set[str] = set()
    for rec in token_records:
        owner = rec['user_id']
        model = rec['model_name'] or rec['provider'] or '-'
        day = rec['usage_date']
        model_names.add(model)
        for bucket in (
            token_by_task.setdefault(rec['task_id'], {'input': 0, 'output': 0, 'total': 0}),
            token_by_user.setdefault(owner, {'input': 0, 'output': 0, 'total': 0, 'today': 0}),
            token_by_day.setdefault(day, {'input': 0, 'output': 0, 'total': 0}),
            token_by_model.setdefault(model, {'users': set(), 'tasks': set(), 'input': 0, 'output': 0, 'total': 0}),
            token_by_user_model.setdefault((owner, model), {'tasks': set(), 'input': 0, 'output': 0, 'total': 0, 'today': 0, 'last_used': ''}),
            token_by_day_user_model.setdefault((day, owner, model), {'tasks': set(), 'input': 0, 'output': 0, 'total': 0}),
        ):
            bucket['input'] = int(bucket.get('input') or 0) + rec['input_tokens']
            bucket['output'] = int(bucket.get('output') or 0) + rec['output_tokens']
            bucket['total'] = int(bucket.get('total') or 0) + rec['total_tokens']
        if day == today_key:
            token_by_user[owner]['today'] = int(token_by_user[owner].get('today') or 0) + rec['total_tokens']
            token_by_user_model[(owner, model)]['today'] = int(token_by_user_model[(owner, model)].get('today') or 0) + rec['total_tokens']
        token_by_model[model]['users'].add(owner)
        token_by_model[model]['tasks'].add(rec['task_id'])
        token_by_user_model[(owner, model)]['tasks'].add(rec['task_id'])
        token_by_day_user_model[(day, owner, model)]['tasks'].add(rec['task_id'])
        last_used = format_dashboard_datetime(rec['updated_at'] or rec['created_at'])
        if last_used != '-' and last_used > str(token_by_user_model[(owner, model)].get('last_used') or ''):
            token_by_user_model[(owner, model)]['last_used'] = last_used

    task_rows_raw: list[dict[str, Any]] = []
    for job in list_persisted_jobs(limit=100000):
        if not isinstance(job, dict) or str(job.get('task_kind') or '') != 'news':
            continue
        owner = normalize_owner_key(job.get('owner_key') or job.get('owner_username') or job.get('created_by'))
        if not owner_allowed(owner):
            continue
        date_key = task_effective_date_key(job)
        if not in_range_date_key(date_key):
            continue
        task_rows_raw.append(job_status_payload(dict(job)))

    completed_records_by_id: dict[str, dict[str, Any]] = {}
    for record in iter_completed_task_stat_records():
        owner = completed_record_owner_key(record)
        if not owner_allowed(owner):
            continue
        task_id = news_crawler.clean_text(record.get('task_id') or record.get('job_id'))
        if task_id:
            completed_records_by_id[task_id] = record

    task_detail_rows = []
    for job in task_rows_raw:
        form_state = job.get('form_state') if isinstance(job.get('form_state'), dict) else {}
        execution_info = job.get('execution_info') if isinstance(job.get('execution_info'), dict) else task_execution_info(job)
        task_id = news_crawler.clean_text(job.get('job_id') or job.get('task_id'))
        completed_record = completed_records_by_id.get(task_id, {})
        merged = {**completed_record, **job}
        owner = normalize_owner_key(job.get('owner_key') or job.get('owner_username') or job.get('created_by'))
        token = token_by_task.get(task_id, {'input': 0, 'output': 0, 'total': 0})
        if not int(token.get('total') or 0):
            token_usage = normalize_token_usage(execution_info.get('token_usage') or merged.get('token_usage'))
            token = {
                'input': int(token_usage.get('input_tokens') or 0),
                'output': int(token_usage.get('output_tokens') or 0),
                'total': int(token_usage.get('total_tokens') or 0),
            }
        country_code = normalize_country_request(job.get('country_code') or form_state.get('country_code') or merged.get('country_code') or '')
        range_start, range_end, _range_days = form_state_date_range(form_state)
        started_ts = completed_task_started_timestamp(merged) or parse_float_value(job.get('started_at')) or 0
        finished_ts = completed_task_finished_timestamp(merged) or parse_float_value(job.get('finished_at') or job.get('completed_at')) or 0
        elapsed = duration_seconds(started_ts, finished_ts)
        final_news = max(0, parse_int_value(job.get('article_count') or merged.get('article_count') or merged.get('final_article_count')) or 0)
        candidate_news = max(0, parse_int_value(merged.get('candidate_article_count') or merged.get('source_article_count') or merged.get('raw_article_count')) or 0)
        task_detail_rows.append(
            {
                'task_id': task_id or '-',
                'task_name': news_crawler.clean_text(job.get('task_name') or form_state.get('task_name')) or '-',
                'owner': news_crawler.clean_text((account_by_owner.get(owner) or {}).get('username')) or owner or '-',
                'country': completed_task_country_label(country_code, merged),
                'data_start': range_start or '-',
                'data_end': range_end or '-',
                'created_at': format_dashboard_datetime(job.get('created_at')),
                'started_at': format_dashboard_datetime(started_ts),
                'completed_at': format_dashboard_datetime(finished_ts),
                'status': task_status_label(job.get('status')),
                'model': task_ai_model_label_for_values(form_state, execution_info) or ai_model_display_name(execution_info.get('model') or form_state.get('survey_api_model')) or '-',
                'candidate_news': candidate_news,
                'final_news': final_news,
                'input_tokens': int(token.get('input') or 0),
                'output_tokens': int(token.get('output') or 0),
                'total_tokens': int(token.get('total') or 0),
                'duration_seconds': elapsed,
            }
        )
        if task_detail_rows[-1]['model'] != '-':
            model_names.add(task_detail_rows[-1]['model'])
    task_detail_rows.sort(key=lambda item: item.get('completed_at') or item.get('created_at') or '', reverse=True)

    completed_tasks_by_user = {owner: 0 for owner in allowed_owners}
    failed_tasks_by_user = {owner: 0 for owner in allowed_owners}
    running_tasks_by_user = {owner: 0 for owner in allowed_owners}
    durations_by_user: dict[str, list[int]] = {owner: [] for owner in allowed_owners}
    models_by_user: dict[str, set[str]] = {owner: set() for owner in allowed_owners}
    for task in task_detail_rows:
        owner = normalize_owner_key(task.get('owner'))
        if not owner_allowed(owner):
            continue
        status = task.get('status')
        if status == '已完成':
            completed_tasks_by_user[owner] = completed_tasks_by_user.get(owner, 0) + 1
        elif status == '失败':
            failed_tasks_by_user[owner] = failed_tasks_by_user.get(owner, 0) + 1
        elif status == '进行中':
            running_tasks_by_user[owner] = running_tasks_by_user.get(owner, 0) + 1
        if int(task.get('duration_seconds') or 0) > 0:
            durations_by_user.setdefault(owner, []).append(int(task.get('duration_seconds') or 0))
        if task.get('model') and task.get('model') != '-':
            models_by_user.setdefault(owner, set()).add(str(task.get('model')))

    export_time = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    role_label = account_role_label(selected_role) if selected_role else '全部角色'
    status_label = account_status_label(selected_status) if selected_status else '全部状态'
    owner_label = next((row.get('username') for row in accounts if normalize_owner_key(row.get('username')) == selected_owner), selected_owner or '全部用户')
    total_tokens = sum(int(rec.get('total_tokens') or 0) for rec in token_records)
    today_tokens = sum(int(rec.get('total_tokens') or 0) for rec in token_records if rec.get('usage_date') == today_key)
    completed_count = sum(1 for task in task_detail_rows if task.get('status') == '已完成')
    failed_count = sum(1 for task in task_detail_rows if task.get('status') == '失败')
    running_count = sum(1 for task in task_detail_rows if task.get('status') == '进行中')
    active_users = len({normalize_owner_key(task.get('owner')) for task in task_detail_rows if normalize_owner_key(task.get('owner'))})
    avg_project_token = safe_div(total_tokens, len(task_detail_rows))
    all_durations = [int(task.get('duration_seconds') or 0) for task in task_detail_rows if int(task.get('duration_seconds') or 0) > 0]
    avg_duration = safe_div(sum(all_durations), len(all_durations))

    wb = Workbook()
    ws_overview = wb.active
    ws_overview.title = '01_账号管理总览'
    ws_users = wb.create_sheet('02_用户账号明细')
    ws_tasks = wb.create_sheet('03_任务项目明细')
    ws_tokens = wb.create_sheet('04_Token消耗明细')
    ws_models = wb.create_sheet('05_AI模型分析')
    ws_daily = wb.create_sheet('06_每日趋势')
    ws_user_models = wb.create_sheet('07_用户×模型明细')

    title_fill = PatternFill('solid', fgColor='1F4E78')
    header_fill = PatternFill('solid', fgColor='D9EAF7')
    sub_fill = PatternFill('solid', fgColor='EEF5FB')
    good_fill = PatternFill('solid', fgColor='E2F0D9')
    warn_fill = PatternFill('solid', fgColor='FFF2CC')
    bad_fill = PatternFill('solid', fgColor='F4CCCC')
    border_side = Side(style='thin', color='B7C9D6')
    border = Border(left=border_side, right=border_side, top=border_side, bottom=border_side)
    title_font = Font(name='Microsoft YaHei', size=16, bold=True, color='FFFFFF')
    header_font = Font(name='Microsoft YaHei', size=10, bold=True, color='1F2937')
    body_font = Font(name='Microsoft YaHei', size=10, color='1F2937')

    def write_title(ws, title: str) -> None:
        ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=8)
        cell = ws.cell(1, 1, title)
        cell.fill = title_fill
        cell.font = title_font
        cell.alignment = Alignment(horizontal='left', vertical='center')
        ws.row_dimensions[1].height = 26
        ws.cell(2, 1, f'统计范围：{start_key} ~ {end_key}')
        ws.cell(2, 3, f'导出时间：{export_time}')
        ws.cell(2, 5, f'用户：{owner_label}')
        ws.cell(2, 6, f'角色：{role_label}')
        ws.cell(2, 7, f'状态：{status_label}')
        for cell in ws[2]:
            cell.font = body_font
            cell.fill = sub_fill

    def write_table(ws, start_row: int, headers: list[str], rows: list[list[Any]], start_col: int = 1) -> int:
        for offset, header in enumerate(headers):
            col = start_col + offset
            cell = ws.cell(start_row, col, header)
            cell.fill = header_fill
            cell.font = header_font
            cell.border = border
            cell.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
        for row_index, row_values in enumerate(rows, start_row + 1):
            for offset, value in enumerate(row_values):
                col = start_col + offset
                cell = ws.cell(row_index, col, value)
                cell.font = body_font
                cell.border = border
                cell.alignment = Alignment(vertical='center', wrap_text=True)
        if rows:
            ws.auto_filter.ref = f'{get_column_letter(start_col)}{start_row}:{get_column_letter(start_col + len(headers) - 1)}{start_row + len(rows)}'
        return start_row + len(rows)

    def set_formats(ws) -> None:
        for row in ws.iter_rows():
            for cell in row:
                if cell.value is not None:
                    cell.border = border
        for col in ws.columns:
            letter = get_column_letter(col[0].column)
            max_len = max((len(str(cell.value)) for cell in col if cell.value is not None), default=8)
            ws.column_dimensions[letter].width = min(max(max_len + 2, 10), 32)
        ws.freeze_panes = 'A4'

    for ws, title in [
        (ws_overview, '账号管理报表总览'),
        (ws_users, '用户账号明细'),
        (ws_tasks, '任务项目明细'),
        (ws_tokens, 'Token消耗明细'),
        (ws_models, 'AI模型分析'),
        (ws_daily, '每日趋势'),
        (ws_user_models, '用户×模型明细'),
    ]:
        write_title(ws, title)

    overview_rows = [
        ['统计开始日期', start_key],
        ['统计结束日期', end_key],
        ['导出时间', export_time],
        ['筛选用户', owner_label],
        ['筛选角色', role_label],
        ['筛选状态', status_label],
    ]
    write_table(ws_overview, 4, ['导出条件', '当前值'], overview_rows, 1)
    sheet_index_rows = [
        ['02_用户账号明细', '按用户账号下钻任务、Token、模型使用数据'],
        ['03_任务项目明细', '一行一个任务，包含执行时间、状态、新闻数和 Token'],
        ['04_Token消耗明细', '按日期 × 用户 × AI 模型聚合 Token 消耗'],
        ['05_AI模型分析', '按模型分析用户数、任务数、成功率、Token 和效率'],
        ['06_每日趋势', '按日输出任务、活跃用户、Token 和动态模型 Token 列'],
        ['07_用户×模型明细', '按用户 × 模型下钻配额、今日消耗、累计消耗和成功率'],
    ]
    write_table(ws_overview, 4, ['Sheet', '用途'], sheet_index_rows, 4)
    ws_overview.cell(12, 1, '说明：页面看板已有的用户排行、模型排行、分布图和趋势图不在 Excel 中重复展示；本报表仅保留下钻分析所需的明细与聚合口径。')
    ws_overview.cell(12, 1).alignment = Alignment(wrap_text=True, vertical='top')
    ws_overview.merge_cells(start_row=12, start_column=1, end_row=12, end_column=8)
    ws_overview.cell(12, 1).fill = sub_fill
    ws_overview.cell(12, 1).font = body_font
    ws_overview.row_dimensions[12].height = 36
    ws_overview.freeze_panes = 'A4'
    """
    role_rows = []
    for role in sorted({str(row.get('role') or '') for row in accounts if row.get('role')}):
        count = sum(1 for row in accounts if row.get('role') == role)
        role_rows.append([account_role_label(role), count, pct(count, len(accounts))])
    write_table(ws_overview, 4, ['角色', '用户数', '占比'], role_rows, 4)
    for row in range(5, 5 + len(role_rows)):
        ws_overview.cell(row, 6).number_format = '0.0%'
    status_rows = []
    for status in sorted({str(row.get('status') or '') for row in accounts if row.get('status')}):
        count = sum(1 for row in accounts if row.get('status') == status)
        status_rows.append([account_status_label(status), count, pct(count, len(accounts))])
    write_table(ws_overview, 4, ['状态', '用户数', '占比'], status_rows, 8)
    for row in range(5, 5 + len(status_rows)):
        ws_overview.cell(row, 10).number_format = '0.0%'
    model_overview_rows = []
    for model, info in sorted(token_by_model.items(), key=lambda item: -int(item[1].get('total') or 0)):
        task_count = len(info.get('tasks') or set())
        model_total = int(info.get('total') or 0)
        model_overview_rows.append([model, task_count, model_total, pct(model_total, total_tokens), round(safe_div(model_total, task_count) or 0, 2)])
    write_table(ws_overview, 16, ['AI模型', '任务数', 'Total Token', 'Token占比', '平均任务Token'], model_overview_rows, 1)
    for row in range(17, 17 + len(model_overview_rows)):
        ws_overview.cell(row, 3).number_format = '#,##0'
        ws_overview.cell(row, 4).number_format = '0.0%'
    """

    user_rows = []
    for row in accounts:
        owner = normalize_owner_key(row.get('username'))
        task_total = sum(1 for task in task_detail_rows if normalize_owner_key(task.get('owner')) == owner)
        user_token = token_by_user.get(owner, {})
        duration_values = durations_by_user.get(owner) or []
        user_rows.append([
            row.get('username') or '-',
            row.get('email') or '-',
            row.get('role_label') or '-',
            row.get('status_label') or '-',
            '-',
            '-',
            task_total,
            completed_tasks_by_user.get(owner, 0),
            failed_tasks_by_user.get(owner, 0),
            running_tasks_by_user.get(owner, 0),
            int(user_token.get('today') or 0),
            int(user_token.get('total') or 0),
            round(safe_div(int(user_token.get('total') or 0), task_total) or 0, 2) if task_total else 0,
            round(safe_div(sum(duration_values), len(duration_values)) or 0, 2) if duration_values else '-',
            len(models_by_user.get(owner) or set()),
        ])
    write_table(ws_users, 4, ['用户名', '邮箱', '角色', '状态', '创建时间', '最后登录时间', '项目总数', '已完成任务', '失败任务', '进行中任务', '今日Token', 'Total Token', '平均项目Token', '平均项目耗时(秒)', '使用AI模型数'], user_rows)

    task_rows = []
    for task in task_detail_rows:
        final_news = int(task.get('final_news') or 0)
        total = int(task.get('total_tokens') or 0)
        duration = int(task.get('duration_seconds') or 0)
        task_rows.append([
            task['task_id'], task['task_name'], task['owner'], task['country'], task['data_start'], task['data_end'],
            task['created_at'], task['started_at'], task['completed_at'], task['status'], task['model'],
            task['candidate_news'], final_news, task['input_tokens'], task['output_tokens'], total,
            duration if duration else '-', round(total / final_news, 2) if final_news else '-', round(duration / final_news, 2) if final_news and duration else '-',
        ])
    write_table(ws_tasks, 4, ['任务ID', '任务名称', '用户', '国家/地区', '数据开始日期', '数据结束日期', '创建时间', '开始执行时间', '完成时间', '任务状态', 'AI模型', '候选新闻数', '最终新闻数', 'Input Token', 'Output Token', 'Total Token', '执行耗时(秒)', '平均单条新闻Token', '平均单条新闻耗时(秒)'], task_rows)

    token_detail_rows = []
    for (day, owner, model), info in sorted(token_by_day_user_model.items()):
        account = account_by_owner.get(owner) or {}
        provider = next((rec.get('provider') for rec in token_records if rec.get('usage_date') == day and rec.get('user_id') == owner and rec.get('model_name') == model), '')
        limit = token_daily_limit_for_user_provider(owner, provider) if provider else 0
        total = int(info.get('total') or 0)
        rate = safe_div(total, limit)
        token_detail_rows.append([
            day,
            account.get('username') or owner,
            model,
            len(info.get('tasks') or set()),
            int(info.get('input') or 0),
            int(info.get('output') or 0),
            total,
            pct(total, total_tokens),
            limit if limit > 0 else '未设置',
            rate if rate is not None else '-',
            '达到限额' if rate is not None and rate >= 1 else ('接近限额' if rate is not None and rate >= 0.8 else ('正常' if rate is not None else '-')),
        ])
    write_table(ws_tokens, 4, ['日期', '用户', 'AI模型', '任务数', 'Input Token', 'Output Token', 'Total Token', 'Token占比', 'Token每日限额', '当日限额使用率', '是否达到限额'], token_detail_rows)

    model_rows = []
    for model, info in sorted(token_by_model.items(), key=lambda item: -int(item[1].get('total') or 0)):
        model_tasks = [task for task in task_detail_rows if task.get('model') == model]
        task_count = max(len(info.get('tasks') or set()), len(model_tasks))
        completed = sum(1 for task in model_tasks if task.get('status') == '已完成')
        failed = sum(1 for task in model_tasks if task.get('status') == '失败')
        model_total = int(info.get('total') or 0)
        model_news = sum(int(task.get('final_news') or 0) for task in model_tasks)
        model_durations = [int(task.get('duration_seconds') or 0) for task in model_tasks if int(task.get('duration_seconds') or 0) > 0]
        model_rows.append([
            model, len(info.get('users') or set()), task_count, completed, failed, pct(completed, task_count),
            int(info.get('input') or 0), int(info.get('output') or 0), model_total, pct(model_total, total_tokens),
            round(safe_div(model_total, task_count) or 0, 2) if task_count else 0,
            round(safe_div(sum(model_durations), len(model_durations)) or 0, 2) if model_durations else '-',
            round(safe_div(model_news, task_count) or 0, 2) if task_count else 0,
            round(safe_div(model_total, model_news) or 0, 2) if model_news else '-',
        ])
    write_table(ws_models, 4, ['AI模型', '使用用户数', '任务总数', '完成任务数', '失败任务数', '成功率', 'Input Token', 'Output Token', 'Total Token', 'Token占比', '平均任务Token', '平均任务耗时(秒)', '平均最终新闻数', '平均单条新闻Token'], model_rows)

    model_columns = sorted(model_names)
    daily_rows = []
    for index in range(safe_days):
        day = (report_start + timedelta(days=index)).strftime('%Y-%m-%d')
        day_tasks = [task for task in task_detail_rows if (str(task.get('completed_at') or task.get('created_at') or '')[:10] == day)]
        day_token = token_by_day.get(day, {})
        base = [
            day,
            sum(1 for row in accounts if str(row.get('created_at') or '')[:10] == day),
            len({normalize_owner_key(task.get('owner')) for task in day_tasks if normalize_owner_key(task.get('owner'))}),
            len(day_tasks),
            sum(1 for task in day_tasks if task.get('status') == '已完成'),
            sum(1 for task in day_tasks if task.get('status') == '失败'),
            int(day_token.get('input') or 0),
            int(day_token.get('output') or 0),
            int(day_token.get('total') or 0),
            round(safe_div(int(day_token.get('total') or 0), len(day_tasks)) or 0, 2) if day_tasks else 0,
            round(safe_div(sum(int(task.get('duration_seconds') or 0) for task in day_tasks), len(day_tasks)) or 0, 2) if day_tasks else '-',
        ]
        for model in model_columns:
            base.append(sum(int(info.get('total') or 0) for (d, _owner, m), info in token_by_day_user_model.items() if d == day and m == model))
        daily_rows.append(base)
    write_table(ws_daily, 4, ['日期', '新增用户', '活跃用户', '新建任务', '完成任务', '失败任务', 'Input Token', 'Output Token', 'Total Token', '平均任务Token', '平均任务耗时(秒)', *[f'{model} Token' for model in model_columns]], daily_rows)

    user_model_rows = []
    for (owner, model), info in sorted(token_by_user_model.items()):
        account = account_by_owner.get(owner) or {}
        provider = next((rec.get('provider') for rec in token_records if rec.get('user_id') == owner and rec.get('model_name') == model), '')
        limit = token_daily_limit_for_user_provider(owner, provider) if provider else 0
        today = int(info.get('today') or 0)
        total = int(info.get('total') or 0)
        task_count = len(info.get('tasks') or set())
        related_tasks = [task for task in task_detail_rows if normalize_owner_key(task.get('owner')) == owner and task.get('model') == model]
        completed = sum(1 for task in related_tasks if task.get('status') == '已完成')
        failed = sum(1 for task in related_tasks if task.get('status') == '失败')
        rate = safe_div(today, limit)
        api_status = '达到 Tokens 每日上限' if rate is not None and rate >= 1 else ('已通过' if total > 0 else '未测试')
        user_model_rows.append([
            account.get('username') or owner, model, api_status, limit if limit > 0 else '未设置', today,
            rate if rate is not None else '-', total, task_count, completed, failed, pct(completed, task_count),
            round(safe_div(total, task_count) or 0, 2) if task_count else 0,
            info.get('last_used') or '-',
        ])
    write_table(ws_user_models, 4, ['用户', 'AI模型', 'API测试状态', 'Token每日限额', '今日Token', '今日限额使用率', 'Total Token', '任务数', '完成任务', '失败任务', '成功率', '平均Token/任务', '最近使用时间'], user_model_rows)

    for ws in wb.worksheets:
        set_formats(ws)
        for row in ws.iter_rows():
            for cell in row:
                if isinstance(cell.value, int):
                    cell.number_format = '#,##0'
                elif isinstance(cell.value, float):
                    cell.number_format = '#,##0.00'
        for header_row in (4, 16):
            for cell in ws[header_row]:
                if cell.value:
                    cell.fill = header_fill
                    cell.font = header_font
        ws.sheet_view.showGridLines = False

    for ws in (ws_overview, ws_tokens, ws_models, ws_user_models):
        for row in ws.iter_rows():
            for cell in row:
                if '占比' in str(ws.cell(4, cell.column).value or '') or '使用率' in str(ws.cell(4, cell.column).value or '') or '成功率' in str(ws.cell(4, cell.column).value or ''):
                    if isinstance(cell.value, float):
                        cell.number_format = '0.0%'
    for ws in (ws_tasks,):
        status_col = 10
        if ws.max_row >= 5:
            rng = f'{get_column_letter(status_col)}5:{get_column_letter(status_col)}{ws.max_row}'
            ws.conditional_formatting.add(rng, FormulaRule(formula=[f'${get_column_letter(status_col)}5="失败"'], fill=bad_fill))
            ws.conditional_formatting.add(rng, FormulaRule(formula=[f'${get_column_letter(status_col)}5="进行中"'], fill=warn_fill))
            ws.conditional_formatting.add(rng, FormulaRule(formula=[f'${get_column_letter(status_col)}5="已完成"'], fill=good_fill))
    for ws in (ws_tokens, ws_user_models):
        rate_col = 10 if ws is ws_tokens else 6
        if ws.max_row >= 5:
            rng = f'{get_column_letter(rate_col)}5:{get_column_letter(rate_col)}{ws.max_row}'
            ws.conditional_formatting.add(rng, CellIsRule(operator='greaterThanOrEqual', formula=['1'], fill=bad_fill))
            ws.conditional_formatting.add(rng, CellIsRule(operator='between', formula=['0.8', '0.9999'], fill=warn_fill))
            ws.conditional_formatting.add(rng, CellIsRule(operator='lessThan', formula=['0.8'], fill=good_fill))
    if ws_models.max_row >= 5:
        ws_models.conditional_formatting.add(f'F5:F{ws_models.max_row}', CellIsRule(operator='lessThan', formula=['0.8'], fill=warn_fill))
    if ws_user_models.max_row >= 5:
        ws_user_models.conditional_formatting.add(f'K5:K{ws_user_models.max_row}', CellIsRule(operator='lessThan', formula=['0.8'], fill=warn_fill))

    output = io.BytesIO()
    wb.save(output)
    output.seek(0)
    return output


def read_country_ai_prompt_setting() -> str:
    _sync_web_settings_paths()
    return web_settings_utils.read_country_ai_prompt_setting()


def persist_country_ai_prompt_setting(prompt: str) -> None:
    _sync_web_settings_paths()
    web_settings_utils.persist_country_ai_prompt_setting(prompt)


def remove_country_settings(country_code: str) -> None:
    _sync_web_settings_paths()
    web_settings_utils.remove_country_settings(country_code)


def read_last_country_code() -> str:
    _sync_web_settings_paths()
    user_key = current_user_country_settings_key()
    if user_key:
        payload = read_app_settings()
        previous = payload.get('user_last_countries') or {}
        if isinstance(previous,dict) and previous.get(user_key):
            return normalize_country_request(previous[user_key])
        # Use only this account's own saved settings on the first visit after an upgrade.
        personal = user_country_settings_payload(payload)
        if personal:
            latest = max(personal, key=lambda code: str((personal[code] or {}).get('updated_at') or '')
                         if isinstance(personal[code],dict) else '')
            return normalize_country_request(latest)
        if current_user_role() != 'admin':
            return DEFAULT_COUNTRY_CODE
    return web_settings_utils.read_last_country_code()


def read_article_star_store() -> dict[str, dict[str, Any]]:
    try:
        db_store.migrate_star_json_if_needed(ARTICLE_STAR_STORE_PATH)
        return account_scope.star_store()
    except Exception:
        if account_scope.owner_filter():
            return {}
        if not ARTICLE_STAR_STORE_PATH.exists():
            return {}
        try:
            payload = json.loads(ARTICLE_STAR_STORE_PATH.read_text(encoding='utf-8'))
        except Exception:
            return {}
        if not isinstance(payload, dict):
            return {}
        return {
            str(key): value
            for key, value in payload.items()
            if isinstance(key, str) and isinstance(value, dict)
        }


def write_article_star_store(payload: dict[str, dict[str, Any]]) -> None:
    for article_id, value in payload.items():
        if isinstance(value, dict):
            db_store.set_article_star(str(article_id), value, bool(value.get('starred', True)))


def build_article_star_key(
    *,
    platform_label: str = '',
    title: str = '',
    title_original: str = '',
    source_name: str = '',
    article_url: str = '',
    source_url: str = '',
    published_at: str = '',
) -> str:
    raw = '||'.join(
        item.strip()
        for item in [
            platform_label,
            title,
            title_original,
            source_name,
            article_url,
            source_url,
            published_at,
        ]
    )
    return hashlib.sha1(raw.encode('utf-8')).hexdigest()


def sanitize_news_filter_state_for_storage(
    state: dict[str, Any] | None,
    *,
    country_code: str = DEFAULT_COUNTRY_CODE,
    include_survey_api_settings: bool = True,
) -> dict[str, Any]:
    normalized = build_news_filter_state(state, country_code=country_code)
    sanitized = {
        'survey_filter_mode': normalized.get('survey_filter_mode') or USER_DEFAULT_SURVEY_FILTER_MODE,
        'survey_api_url': normalized.get('survey_api_url') or '',
        'survey_api_key': normalized.get('survey_api_key') or '',
        'survey_api_model': normalized.get('survey_api_model') or '',
        'survey_system_prompt': normalized.get('survey_system_prompt') or xlsx_source_test.default_survey_ai_system_prompt(country_code),
        'promo_search_enabled': bool(normalized.get('promo_search_enabled')),
        'related_news_search_enabled': bool(normalized.get('related_news_search_enabled')),
        'report_ranking_search_enabled': bool(normalized.get('report_ranking_search_enabled')),
        'promo_search_engine': normalized.get('promo_search_engine') or 'both',
        'promo_search_keywords': normalized.get('promo_search_keywords') or xlsx_source_test.default_promo_search_keywords_text(country_code),
        'related_news_search_keywords': normalized.get('related_news_search_keywords') or xlsx_source_test.default_related_news_search_keywords_text(country_code),
        'report_search_keywords': normalized.get('report_search_keywords') or xlsx_source_test.default_report_search_keywords_text(country_code),
    }
    if not include_survey_api_settings:
        return strip_survey_api_settings(sanitized, preserve_model=True) or {}
    return sanitized


def sanitize_news_form_state_for_storage(
    state: dict[str, Any] | None,
    *,
    country_code: str = DEFAULT_COUNTRY_CODE,
) -> dict[str, Any]:
    normalized = build_news_form_state(state, country_code=country_code)
    sanitized = {
        'task_name': normalized.get('task_name') or '',
        'paywall_mode': normalized.get('paywall_mode') or 'standard',
        'brand_preset': normalized.get('brand_preset') or 'ecommerce_nps',
        'survey_api_url': normalized.get('survey_api_url') or '',
        'survey_api_model': normalized.get('survey_api_model') or '',
        'date_mode': normalized.get('date_mode') or 'days',
        'days': str(normalized.get('days') or '7'),
        'start_date': normalized.get('start_date') or '',
        'end_date': normalized.get('end_date') or '',
        'translate_to': normalized.get('translate_to') or 'zh-CN',
        'output_dir': normalized.get('output_dir') or 'outputs',
        'recall_mode': normalized.get('recall_mode') or xlsx_source_test.DEFAULT_RECALL_MODE,
        'news_platforms_text': normalized.get('news_platforms_text') if normalized.get('news_platforms_text') is not None else default_news_platforms_text(country_code),
        'news_sides': list(normalized.get('news_sides') or DEFAULT_NEWS_SIDES.copy()),
        'schedule_enabled': bool(normalized.get('schedule_enabled')),
        'schedule_frequency': normalized.get('schedule_frequency') or '',
        'schedule_time': normalized.get('schedule_time') or '',
        'schedule_email': normalized.get('schedule_email') or '',
        'task_notification_email': normalized.get('task_notification_email') or '',
        'email_notification_source': normalized.get('email_notification_source') or '',
        'email_notify_success': bool(normalized.get('email_notify_success')),
        'email_notify_failure': bool(normalized.get('email_notify_failure')),
        'draft_saved': bool(normalized.get('draft_saved')),
        'draft_saved_at': normalized.get('draft_saved_at') or '',
    }
    task_mapping_config = normalize_task_mapping_config(normalized.get('task_mapping_config'), country_code) if isinstance(normalized.get('task_mapping_config'), dict) else None
    if task_mapping_config:
        sanitized['task_mapping_config'] = task_mapping_config
        sanitized['mapping_source'] = news_crawler.clean_text(normalized.get('mapping_source')) or 'uploaded'
        sanitized['uploaded_mapping_filename'] = news_crawler.clean_text(normalized.get('uploaded_mapping_filename'))
        sanitized['mapping_updated_at'] = news_crawler.clean_text(normalized.get('mapping_updated_at'))
    return sanitized


def task_flow_persisted_news_form_state(
    news_form_state: dict[str, Any],
    *,
    country_code: str,
    normal_user_mode: bool = False,
) -> dict[str, Any]:
    normalized_country = normalize_country_request(country_code)
    return build_news_form_state(news_form_state, country_code=normalized_country)


def sanitize_source_state_for_storage(state: dict[str, Any] | None) -> dict[str, Any]:
    normalized = build_source_manager_state(state)
    return {
        'skip_api': bool(normalized.get('skip_api')),
        'force_api': bool(normalized.get('force_api')),
        'api_url': normalized.get('api_url') or '',
        'api_key': normalized.get('api_key') or '',
        'api_model': normalized.get('api_model') or '',
    }


def ai_provider_display_name(api_url: str, api_model: str) -> str:
    normalized_url = str(api_url or '').lower()
    normalized_model = str(api_model or '').lower()
    if 'generativelanguage.googleapis.com' in normalized_url or normalized_model.startswith('gemini'):
        return 'Gemini'
    if 'openai.azure.com' in normalized_url or 'services.ai.azure.com' in normalized_url or normalized_model.startswith('gpt-'):
        return 'Chat GPT（Azure）'
    if 'api.deepseek.com' in normalized_url or normalized_model.startswith('deepseek'):
        return 'DeepSeek'
    return 'AI'


def ai_model_display_name(api_model: str) -> str:
    normalized_model = str(api_model or '').strip()
    model_names = {
        'gemini-3.1-pro-preview': 'Gemini 3.1 Pro',
        'gemini-3.1-pro': 'Gemini 3.1 Pro',
        'gemini-3.5-flash': 'Gemini 3.5 Flash',
        'gemini-3-flash-preview': 'Gemini 3.1 Pro',
        'gemini-2.5-pro': 'Gemini 3.5 Flash',
        'gpt-5.5': 'Chat GPT（Azure）5.5',
        'gpt-5.4': 'Chat GPT（Azure）5.4',
        'gpt-5.4-mini': 'Chat GPT（Azure）5.4 Mini',
        'deepseek-v4-flash': 'DeepSeek V4 Flash',
        'custom-model': 'Custom Model',
        'deepseek-v4': 'Custom Model',
    }
    return model_names.get(normalized_model, normalized_model or '未指定模型')


# Screening model before report model, matching resolve_model_pair in xlsx_source_test.
# Picking either model of a pair runs the same two models, so the label must not
# depend on which one was picked.
MODEL_LABEL_ORDER = (
    'Chat GPT（Azure）5.4 Mini',
    'Chat GPT（Azure）5.5',
    'Chat GPT（Azure）5.4',
    'Gemini 3.5 Flash',
    'Gemini 3.1 Pro',
    'DeepSeek V4 Flash',
)
MODEL_LABEL_PROVIDER_PREFIXES = ('Chat GPT（Azure）', 'Gemini ', 'DeepSeek ')


def model_label_with_usage(base_label: Any, token_usage: Any = None, selected_model: Any = '') -> str:
    """Label for the models a run actually used.

    Combines the recorded label with every model that has tokens in token_usage
    (for example the report step that runs on gpt-5.5 when 5.4 Mini is picked).
    Labels are ordered screening → report and share one provider prefix:
    'Chat GPT（Azure）5.4 Mini + 5.5'. Empty or placeholder values are ignored, so
    a run without a recorded model reads from its token usage instead of showing
    未指定模型.
    """
    labels: list[str] = []
    base = news_crawler.clean_text(base_label)
    if base and base != '未指定模型':
        labels.append(base)
    usage = normalize_token_usage(token_usage)
    for model_name, model_usage in usage.get('models', {}).items():
        if not int(model_usage.get('total_tokens') or 0):
            continue
        display = ai_model_display_name(news_crawler.clean_text(model_name))
        if display and display != '未指定模型' and display not in labels:
            labels.append(display)
    if not labels:
        selected = news_crawler.clean_text(selected_model)
        if selected:
            labels.append(ai_model_display_name(selected))
    if not labels:
        return '未指定模型'
    if len(labels) == 1:
        return labels[0]
    order = {label: index for index, label in enumerate(MODEL_LABEL_ORDER)}
    labels.sort(key=lambda label: order.get(label, len(order)))
    for prefix in MODEL_LABEL_PROVIDER_PREFIXES:
        if all(label.startswith(prefix) and len(label) > len(prefix) for label in labels):
            return prefix + ' + '.join(label[len(prefix):] for label in labels)
    return ' + '.join(labels)


def normalize_token_usage(value: Any) -> dict[str, Any]:
    usage = value if isinstance(value, dict) else {}
    input_tokens = int(usage.get('input_tokens') or usage.get('prompt_tokens') or 0)
    output_tokens = int(usage.get('output_tokens') or usage.get('completion_tokens') or 0)
    total_tokens = int(usage.get('total_tokens') or 0) or input_tokens + output_tokens
    models = usage.get('models') if isinstance(usage.get('models'), dict) else {}
    normalized_models: dict[str, Any] = {}
    for model_name, model_usage in models.items():
        if not isinstance(model_usage, dict):
            continue
        model_input = int(model_usage.get('input_tokens') or model_usage.get('prompt_tokens') or 0)
        model_output = int(model_usage.get('output_tokens') or model_usage.get('completion_tokens') or 0)
        model_total = int(model_usage.get('total_tokens') or 0) or model_input + model_output
        normalized_models[str(model_name)] = {
            'input_tokens': model_input,
            'output_tokens': model_output,
            'total_tokens': model_total,
        }
    return {
        'input_tokens': input_tokens,
        'output_tokens': output_tokens,
        'total_tokens': total_tokens,
        'models': normalized_models,
    }


def normalize_token_provider_key(api_url: str = '', api_model: str = '') -> str:
    return ai_provider_key_for_model(api_url, api_model) or ai_provider_key_for_model('', api_model)


def _store_token_usage(sink: list[dict[str, Any]] | None, **record: Any) -> None:
    # sink 为列表时只收集，由调用方一次写库（补录几百条时省掉逐条开库提交）
    if sink is None:
        db_store.upsert_token_usage_record(**record)
    else:
        sink.append(record)


def record_job_token_usage(job: dict[str, Any], *, sink: list[dict[str, Any]] | None = None) -> None:
    if not isinstance(job, dict):
        return
    task_id = news_crawler.clean_text(job.get('job_id'))
    user_id = normalize_owner_key(job.get('owner_key') or job.get('owner_username') or job.get('created_by'))
    if not task_id or not user_id:
        return
    token_usage = normalize_token_usage(job.get('token_usage'))
    form_state = job.get('form_state') if isinstance(job.get('form_state'), dict) else {}
    api_url = news_crawler.clean_text(form_state.get('survey_api_url') or '')
    default_model = news_crawler.clean_text(job.get('ai_model') or form_state.get('survey_api_model') or '')
    created_at = int(float(job.get('finished_at') or job.get('created_at') or time.time()))
    model_rows = token_usage.get('models') if isinstance(token_usage.get('models'), dict) else {}
    if model_rows:
        for model_name, model_usage in model_rows.items():
            usage = normalize_token_usage(model_usage)
            model_value = news_crawler.clean_text(model_name)
            provider = normalize_token_provider_key(api_url, model_value)
            if not provider:
                continue
            _store_token_usage(
                sink,
                user_id=user_id,
                provider=provider,
                model_name=model_value or provider,
                task_id=task_id,
                input_tokens=usage['input_tokens'],
                output_tokens=usage['output_tokens'],
                total_tokens=usage['total_tokens'],
                created_at=created_at,
            )
        return
    provider = normalize_token_provider_key(api_url, default_model)
    if not provider:
        return
    _store_token_usage(
        sink,
        user_id=user_id,
        provider=provider,
        model_name=default_model or provider,
        task_id=task_id,
        input_tokens=token_usage['input_tokens'],
        output_tokens=token_usage['output_tokens'],
        total_tokens=token_usage['total_tokens'],
        created_at=created_at,
    )


def record_token_usage_from_metadata(
    metadata: dict[str, Any],
    *,
    fallback_updated_at: float = 0,
    sink: list[dict[str, Any]] | None = None,
) -> None:
    if not isinstance(metadata, dict):
        return
    task_id = news_crawler.clean_text(metadata.get('task_id'))
    user_id = normalize_owner_key(
        metadata.get('owner_key')
        or metadata.get('owner_username')
        or metadata.get('created_by')
        or metadata.get('account_username')
    )
    if not task_id or not user_id:
        return
    execution_info = metadata.get('execution_info') if isinstance(metadata.get('execution_info'), dict) else {}
    token_usage = normalize_token_usage(execution_info.get('token_usage') if execution_info else metadata.get('token_usage'))
    if token_usage['total_tokens'] <= 0 and not token_usage.get('models'):
        return
    api_url = news_crawler.clean_text(metadata.get('survey_api_url') or metadata.get('api_url') or '')
    default_model = news_crawler.clean_text(
        execution_info.get('model')
        or metadata.get('ai_model')
        or metadata.get('survey_api_model')
        or metadata.get('api_model')
    )
    created_at = int(
        parse_float_value(execution_info.get('end_time') if execution_info else 0)
        or parse_float_value(metadata.get('completed_at'))
        or parse_float_value(metadata.get('generated_at'))
        or fallback_updated_at
        or time.time()
    )
    model_rows = token_usage.get('models') if isinstance(token_usage.get('models'), dict) else {}
    if model_rows:
        for model_name, model_usage in model_rows.items():
            usage = normalize_token_usage(model_usage)
            model_value = news_crawler.clean_text(model_name)
            provider = normalize_token_provider_key(api_url, model_value)
            if not provider:
                continue
            _store_token_usage(
                sink,
                user_id=user_id,
                provider=provider,
                model_name=model_value or provider,
                task_id=task_id,
                input_tokens=usage['input_tokens'],
                output_tokens=usage['output_tokens'],
                total_tokens=usage['total_tokens'],
                created_at=created_at,
            )
        return
    provider = normalize_token_provider_key(api_url, default_model)
    if not provider:
        return
    _store_token_usage(
        sink,
        user_id=user_id,
        provider=provider,
        model_name=default_model or provider,
        task_id=task_id,
        input_tokens=token_usage['input_tokens'],
        output_tokens=token_usage['output_tokens'],
        total_tokens=token_usage['total_tokens'],
        created_at=created_at,
    )


def backfill_token_usage_records(limit: int = 240) -> None:
    cache_key = str(max(1, int(limit or 240)))
    now = time.time()
    with DASHBOARD_STAT_CACHE_LOCK:
        if now - float(TOKEN_BACKFILL_CACHE.get(cache_key) or 0) < 30:
            return
        TOKEN_BACKFILL_CACHE[cache_key] = now
    records: list[dict[str, Any]] = []
    job_snapshots = [dict(job) for job in list_persisted_jobs(limit=limit) if isinstance(job, dict)]
    for job in job_snapshots:
        if str(job.get('status') or '').strip().lower() != 'completed':
            continue
        record_job_token_usage(job, sink=records)
    for row in list_recent_output_dirs(limit=limit, country_code=None):
        output_path = Path(str(row.get('path') or ''))
        if not output_path:
            continue
        metadata = read_output_dir_metadata(output_path)
        record_token_usage_from_metadata(metadata, fallback_updated_at=parse_float_value(row.get('updated_at')), sink=records)
    # 原来每条都单独开库、建表、提交，首页要多等一秒；现在按原顺序一次写完
    db_store.upsert_token_usage_records(records)


def task_execution_info(job: dict[str, Any]) -> dict[str, Any]:
    started_at = float(job.get('started_at') or job.get('created_at') or time.time())
    finished_at = job.get('finished_at')
    end_ts = float(finished_at or time.time())
    elapsed_seconds = max(0, int(end_ts - started_at))
    token_usage = normalize_token_usage(job.get('token_usage'))
    ai_model = news_crawler.clean_text(job.get('ai_model') or '')
    ai_model_label = news_crawler.clean_text(job.get('ai_model_label') or '') or ai_model_display_name(ai_model)
    return {
        'task_id': news_crawler.clean_text(job.get('job_id')),
        'start_time': started_at,
        'end_time': float(finished_at) if finished_at else None,
        'execution_seconds': elapsed_seconds,
        'execution_time': format_seconds(elapsed_seconds),
        'model': ai_model,
        'model_label': ai_model_label,
        'input_tokens': token_usage['input_tokens'],
        'output_tokens': token_usage['output_tokens'],
        'total_tokens': token_usage['total_tokens'],
        'token_usage': token_usage,
    }


def user_run_mode_banner_state(news_filter_state: dict[str, Any]) -> dict[str, str]:
    api_url = str(news_filter_state.get('survey_api_url') or '').strip()
    api_model = str(news_filter_state.get('survey_api_model') or '').strip()
    api_key = resolve_user_api_key_for_model(current_user_storage_key(), api_url, api_model) if api_url and api_model else ''
    if api_url and api_key and api_model:
        provider = ai_provider_display_name(api_url, api_model)
        model_name = ai_model_display_name(api_model)
        return {
            'mode': 'ai',
            'text': f'AI智能筛选已就绪：{provider} / {model_name}',
        }
    return {
        'mode': 'alert',
        'text': 'AI 智能筛选等待确定，开始抓取之前，请先点击测试 API 按钮',
    }


def survey_api_configured_for_user(username: str, news_filter_state: dict[str, Any]) -> bool:
    api_url = str((news_filter_state or {}).get('survey_api_url') or '').strip()
    api_model = str((news_filter_state or {}).get('survey_api_model') or '').strip()
    return bool(api_url and api_model and resolve_user_api_key_for_model(username, api_url, api_model))


def persist_app_settings(
    *,
    country_code: str = DEFAULT_COUNTRY_CODE,
    news_form_state: dict[str, Any] | None = None,
    news_filter_state: dict[str, Any] | None = None,
    source_state: dict[str, Any] | None = None,
    include_survey_api_settings: bool = True,
) -> None:
    payload = read_app_settings()
    normalized_country_code = normalize_country_request(country_code)
    country_payload = read_current_user_country_settings(normalized_country_code)
    if not isinstance(country_payload, dict):
        country_payload = {}
    if news_form_state is not None:
        country_payload['news_form_state'] = sanitize_news_form_state_for_storage(news_form_state, country_code=normalized_country_code)
    if news_filter_state is not None:
        existing_news_filter_state = country_payload.get('news_filter_state')
        current_news_filter_state = build_news_filter_state(
            existing_news_filter_state if isinstance(existing_news_filter_state, dict) else None,
            country_code=normalized_country_code,
        )
        sanitized_news_filter_state = sanitize_news_filter_state_for_storage(
            news_filter_state,
            country_code=normalized_country_code,
            include_survey_api_settings=include_survey_api_settings,
        )
        backup_news_filter_previous_values(country_payload, current_news_filter_state, sanitized_news_filter_state)
        country_payload['news_filter_state'] = sanitized_news_filter_state
        if include_survey_api_settings:
            ai_settings = payload.get('ai_settings')
            if not isinstance(ai_settings, dict):
                ai_settings = {}
            for key, value in extract_survey_api_settings(sanitized_news_filter_state).items():
                ai_settings[key] = value
            payload['ai_settings'] = ai_settings
    write_current_user_country_settings_payload(payload, normalized_country_code, country_payload)
    user_key = current_user_country_settings_key()
    if user_key:
        remembered = payload.get('user_last_countries')
        payload['user_last_countries'] = {**(remembered if isinstance(remembered,dict) else {}),
                                          user_key:normalized_country_code}
    else:
        payload['last_country_code'] = normalized_country_code
    if source_state is not None:
        payload['source_state'] = sanitize_source_state_for_storage(source_state)
    normalize_all_draft_storage_payload(payload)
    bump_user_config_version(payload)
    write_app_settings(payload)


def sanitize_draft_task_id(value: Any) -> str:
    draft_id = news_crawler.clean_text(value)
    if not draft_id:
        return ''
    return re.sub(r'[^a-zA-Z0-9_.:-]+', '-', draft_id)[:120]


def normalize_country_draft_storage(country_payload: dict[str, Any] | None) -> bool:
    if not isinstance(country_payload, dict):
        return False
    drafts = country_payload.get('draft_tasks')
    if not isinstance(drafts, list):
        return False
    changed = False
    next_drafts: list[dict[str, Any]] = []
    for item in drafts:
        if not isinstance(item, dict):
            changed = True
            continue
        draft_form_state = item.get('news_form_state') if isinstance(item.get('news_form_state'), dict) else {}
        if draft_form_state and not bool(draft_form_state.get('draft_saved')):
            changed = True
            continue
        next_drafts.append(item)
    if len(next_drafts) != len(drafts):
        country_payload['draft_tasks'] = next_drafts
    form_state = country_payload.get('news_form_state')
    if isinstance(form_state, dict) and form_state.get('draft_saved'):
        country_payload['news_form_state'] = {
            **form_state,
            'draft_saved': False,
            'draft_saved_at': '',
        }
        changed = True
    return changed


def normalize_all_draft_storage_payload(payload: dict[str, Any] | None) -> bool:
    if not isinstance(payload, dict):
        return False
    changed = False
    countries = payload.get('countries')
    if isinstance(countries, dict):
        for country_payload in countries.values():
            changed = normalize_country_draft_storage(country_payload) or changed
    user_country_settings = payload.get('user_country_settings')
    if isinstance(user_country_settings, dict):
        for user_payload in user_country_settings.values():
            if not isinstance(user_payload, dict):
                continue
            for country_payload in user_payload.values():
                changed = normalize_country_draft_storage(country_payload) or changed
    return changed


def normalize_persisted_draft_storage() -> None:
    payload = read_app_settings()
    if normalize_all_draft_storage_payload(payload):
        bump_user_config_version(payload)
        write_app_settings(payload)


def persist_draft_task(
    *,
    country_code: str,
    draft_id: str,
    news_form_state: dict[str, Any],
    news_filter_state: dict[str, Any],
    include_survey_api_settings: bool = True,
    task_mapping_config: dict[str, Any] | None = None,
    mapping_source: str = '',
    uploaded_mapping_filename: str = '',
    mapping_updated_at: str = '',
) -> None:
    payload = read_app_settings()
    normalized_country_code = normalize_country_request(country_code)
    country_payload = read_current_user_country_settings(normalized_country_code)
    if not isinstance(country_payload, dict):
        country_payload = {}
    drafts = country_payload.get('draft_tasks')
    if not isinstance(drafts, list):
        drafts = []
    sanitized_id = sanitize_draft_task_id(draft_id)
    if not sanitized_id:
        return
    normalized_mapping_config = normalize_task_mapping_config(task_mapping_config, normalized_country_code)
    draft_form_state = sanitize_news_form_state_for_storage(news_form_state, country_code=normalized_country_code)
    if normalized_mapping_config:
        draft_form_state = {
            **draft_form_state,
            'task_mapping_config': deepcopy(normalized_mapping_config),
            'mapping_source': mapping_source or 'uploaded',
            'uploaded_mapping_filename': news_crawler.clean_text(uploaded_mapping_filename),
            'mapping_updated_at': mapping_updated_at or datetime.now().isoformat(timespec='seconds'),
        }
    draft_payload = {
        'id': sanitized_id,
        'news_form_state': draft_form_state,
        'news_filter_state': sanitize_news_filter_state_for_storage(
            news_filter_state,
            country_code=normalized_country_code,
            include_survey_api_settings=include_survey_api_settings,
        ),
        'updated_at': datetime.now().isoformat(timespec='seconds'),
    }
    if normalized_mapping_config:
        draft_payload['task_mapping_config'] = deepcopy(normalized_mapping_config)
        draft_payload['mapping_source'] = mapping_source or 'uploaded'
        draft_payload['uploaded_mapping_filename'] = news_crawler.clean_text(uploaded_mapping_filename)
        draft_payload['mapping_updated_at'] = draft_form_state.get('mapping_updated_at') or datetime.now().isoformat(timespec='seconds')
    next_drafts: list[dict[str, Any]] = []
    replaced_existing = False
    for item in drafts:
        if isinstance(item, dict) and sanitize_draft_task_id(item.get('id')) == sanitized_id:
            next_drafts.append(draft_payload)
            replaced_existing = True
        else:
            next_drafts.append(item)
    if not replaced_existing:
        next_drafts.insert(0, draft_payload)
    country_payload['draft_tasks'] = next_drafts[:50]
    normalize_country_draft_storage(country_payload)
    write_current_user_country_settings_payload(payload, normalized_country_code, country_payload)
    bump_user_config_version(payload)
    write_app_settings(payload)


def persist_draft_task_mapping_state(
    *,
    country_code: str,
    draft_id: str,
    task_mapping_config: dict[str, Any],
    mapping_source: str = 'uploaded',
    uploaded_mapping_filename: str = '',
    mapping_updated_at: str = '',
) -> None:
    sanitized_id = sanitize_draft_task_id(draft_id)
    if not sanitized_id:
        return
    normalized_country_code = normalize_country_request(country_code)
    normalized_mapping_config = normalize_task_mapping_config(task_mapping_config, normalized_country_code)
    if not normalized_mapping_config:
        return
    payload = read_app_settings()
    country_payload = read_current_user_country_settings(normalized_country_code)
    if not isinstance(country_payload, dict):
        country_payload = {}
    drafts = country_payload.get('draft_tasks')
    if not isinstance(drafts, list):
        drafts = []
    timestamp = mapping_updated_at or datetime.now().isoformat(timespec='seconds')
    updated = False
    next_drafts: list[dict[str, Any]] = []
    for item in drafts:
        if isinstance(item, dict) and sanitize_draft_task_id(item.get('id')) == sanitized_id:
            form_state = item.get('news_form_state') if isinstance(item.get('news_form_state'), dict) else {}
            next_drafts.append({
                **item,
                'news_form_state': {
                    **form_state,
                    'task_mapping_config': deepcopy(normalized_mapping_config),
                    'mapping_source': mapping_source or 'uploaded',
                    'uploaded_mapping_filename': news_crawler.clean_text(uploaded_mapping_filename),
                    'mapping_updated_at': timestamp,
                },
                'task_mapping_config': normalized_mapping_config,
                'mapping_source': mapping_source or 'uploaded',
                'uploaded_mapping_filename': news_crawler.clean_text(uploaded_mapping_filename),
                'mapping_updated_at': timestamp,
                'updated_at': timestamp,
            })
            updated = True
        else:
            next_drafts.append(item)
    if not updated:
        next_drafts.insert(0, {
            'id': sanitized_id,
            'country_code': normalized_country_code,
            'news_form_state': {
                'country_code': normalized_country_code,
                'draft_saved': True,
                'draft_saved_at': timestamp,
                'task_mapping_config': deepcopy(normalized_mapping_config),
                'mapping_source': mapping_source or 'uploaded',
                'uploaded_mapping_filename': news_crawler.clean_text(uploaded_mapping_filename),
                'mapping_updated_at': timestamp,
            },
            'news_filter_state': {},
            'task_mapping_config': deepcopy(normalized_mapping_config),
            'mapping_source': mapping_source or 'uploaded',
            'uploaded_mapping_filename': news_crawler.clean_text(uploaded_mapping_filename),
            'mapping_updated_at': timestamp,
            'updated_at': timestamp,
        })
    country_payload['draft_tasks'] = next_drafts[:50]
    write_current_user_country_settings_payload(payload, normalized_country_code, country_payload)
    bump_user_config_version(payload)
    write_app_settings(payload)


def delete_draft_task_by_id(draft_id: str) -> bool:
    target_draft_id = sanitize_draft_task_id(draft_id)
    if not target_draft_id:
        return False
    payload = read_app_settings()
    user_key = current_user_country_settings_key()
    all_user_settings = payload.get('user_country_settings') if isinstance(payload.get('user_country_settings'), dict) else {}
    countries = all_user_settings.get(user_key) if isinstance(all_user_settings.get(user_key), dict) else {}
    removed_from_list = False
    cleared_legacy_draft = False
    for country_key, country_payload in list(countries.items()):
        if not isinstance(country_payload, dict):
            continue
        drafts = country_payload.get('draft_tasks')
        if isinstance(drafts, list):
            next_drafts = [
                item for item in drafts
                if not (isinstance(item, dict) and sanitize_draft_task_id(item.get('id')) == target_draft_id)
            ]
            if len(next_drafts) != len(drafts):
                country_payload['draft_tasks'] = next_drafts
                countries[country_key] = country_payload
                removed_from_list = True
        if normalize_country_request(country_key) == target_draft_id:
            if isinstance(drafts, list) and drafts:
                country_payload['draft_tasks'] = []
                countries[country_key] = country_payload
                removed_from_list = True
            form_state = country_payload.get('news_form_state')
            if isinstance(form_state, dict) and form_state.get('draft_saved'):
                country_payload['news_form_state'] = {
                    **form_state,
                    'draft_saved': False,
                    'draft_saved_at': '',
                }
                countries[country_key] = country_payload
                cleared_legacy_draft = True
    if removed_from_list or cleared_legacy_draft:
        all_user_settings[user_key] = countries
        payload['user_country_settings'] = all_user_settings
        bump_user_config_version(payload)
        write_app_settings(payload)
    return removed_from_list or cleared_legacy_draft


def delete_draft_tasks_matching(country_code: str, form_state: dict[str, Any], filter_state: dict[str, Any] | None = None) -> int:
    normalized_country = normalize_country_request(country_code)
    days = news_crawler.clean_text(form_state.get('days')) if isinstance(form_state, dict) else ''
    task_name = news_crawler.clean_text(form_state.get('task_name')) if isinstance(form_state, dict) else ''
    def canonical_platform_set(value: Any) -> set[str]:
        platform_aliases = {
            'rakuten': 'rakuten ichiba',
            'rakuten ichiba': 'rakuten ichiba',
            'tts': 'tiktok shop',
            'tik tok shop': 'tiktok shop',
            'tiktok shop': 'tiktok shop',
            'qoo10': 'qoo10',
            'temu': 'temu',
            'shein': 'shein',
            'amazon': 'amazon japan',
            'amazon japan': 'amazon japan',
            'instagram': 'instagram',
            'ig': 'instagram',
        }
        return {
            platform_aliases.get(
                user_platform_display_label(platform).strip().lower(),
                user_platform_display_label(platform).strip().lower(),
            )
            for platform in parse_platform_text(value or '')
            if user_platform_display_label(platform).strip()
        }

    platforms = canonical_platform_set((form_state or {}).get('news_platforms_text') or '')

    def platform_sets_match(draft_platforms: set[str]) -> bool:
        if not platforms or not draft_platforms:
            return True
        return platforms == draft_platforms or draft_platforms.issubset(platforms) or platforms.issubset(draft_platforms)

    removed_count = 0
    payload = read_app_settings()
    user_key = current_user_country_settings_key()
    all_user_settings = payload.get('user_country_settings') if isinstance(payload.get('user_country_settings'), dict) else {}
    countries = all_user_settings.get(user_key) if isinstance(all_user_settings.get(user_key), dict) else {}
    if not isinstance(countries, dict):
        return 0
    country_payload = countries.get(normalized_country)
    if not isinstance(country_payload, dict):
        return 0
    drafts = country_payload.get('draft_tasks')
    settings_changed = False
    if isinstance(country_payload.get('news_form_state'), dict):
        legacy_state = country_payload.get('news_form_state') or {}
        legacy_days = news_crawler.clean_text(legacy_state.get('days'))
        legacy_task_name = news_crawler.clean_text(legacy_state.get('task_name'))
        legacy_platforms = canonical_platform_set(legacy_state.get('news_platforms_text') or '')
        if (
            legacy_state.get('draft_saved')
            and (not days or not legacy_days or days == legacy_days)
            and (not task_name or not legacy_task_name or task_name == legacy_task_name)
            and platform_sets_match(legacy_platforms)
        ):
            country_payload['news_form_state'] = {
                **legacy_state,
                'draft_saved': False,
                'draft_saved_at': '',
            }
            removed_count += 1
            settings_changed = True
    if isinstance(drafts, list):
        next_drafts: list[dict[str, Any]] = []
        for item in drafts:
            if not isinstance(item, dict):
                continue
            draft_state = item.get('news_form_state') if isinstance(item.get('news_form_state'), dict) else {}
            draft_days = news_crawler.clean_text(draft_state.get('days'))
            draft_task_name = news_crawler.clean_text(draft_state.get('task_name'))
            draft_platforms = canonical_platform_set(draft_state.get('news_platforms_text') or '')
            if (
                (not days or not draft_days or days == draft_days)
                and (not task_name or not draft_task_name or task_name == draft_task_name)
                and platform_sets_match(draft_platforms)
            ):
                removed_count += 1
                continue
            next_drafts.append(item)
        if len(next_drafts) != len(drafts):
            country_payload['draft_tasks'] = next_drafts
            settings_changed = True
    if settings_changed:
        countries[normalized_country] = country_payload
        all_user_settings[user_key] = countries
        payload['user_country_settings'] = all_user_settings
        write_app_settings(payload)
    return removed_count


def apply_overrides_preserving_blank_api_fields(
    base_state: dict[str, Any],
    overrides: dict[str, Any] | None,
    *,
    preserved_fields: list[str],
) -> dict[str, Any]:
    if not overrides:
        return base_state

    for key, value in overrides.items():
        if key in preserved_fields and isinstance(value, str) and not value.strip():
            continue
        base_state[key] = value
    return base_state


def strip_survey_api_settings(state: dict[str, Any] | None, *, preserve_model: bool = False) -> dict[str, Any] | None:
    if not isinstance(state, dict):
        return state
    stripped_fields = {'survey_api_url', 'survey_api_key'} if preserve_model else set(SURVEY_API_SETTING_FIELDS)
    return {
        key: value
        for key, value in state.items()
        if key not in stripped_fields
    }


def run_cli(func, argv: list[str], **kwargs: Any) -> dict[str, Any]:
    identity = account_scope.identity()
    if (identity.get('task_id') and func is xlsx_source_test.main
            and getattr(func,'__module__','') == xlsx_source_test.__name__
            and not getattr(sys, 'frozen', False)):
        result = news_worker.run(argv, identity, kwargs.get('progress_callback') or (lambda event: None))
        xlsx_source_test.reset_token_usage_totals()
        xlsx_source_test.current_token_usage_totals().update(normalize_token_usage(result.pop('token_usage',{})))
        return {**result, 'argv': redact_cli_args(argv)}
    with LEGACY_CLI_LOCK:
        return _run_cli_here(func,argv,**kwargs)


LEGACY_CLI_LOCK = threading.Lock()


def _run_cli_here(func,argv,**kwargs):
    buffer = io.StringIO()
    exit_code = 0
    try:
        with redirect_stdout(buffer), redirect_stderr(buffer):
            result = func(argv, **kwargs)
            exit_code = int(result or 0)
    except SystemExit as exc:
        exit_code = int(exc.code) if isinstance(exc.code, int) else 1
    except Exception:
        exit_code = 1
        buffer.write('\n[\u5185\u90e8\u5f02\u5e38]')
        buffer.write(traceback.format_exc())
    return {
        'argv': redact_cli_args(argv),
        'exit_code': exit_code,
        'output': buffer.getvalue().strip(),
    }


SENSITIVE_CLI_FLAGS = {
    '--survey-api-key',
    '--api-key',
}


def redact_cli_args(argv: list[str] | None) -> list[str]:
    if not argv:
        return []
    redacted: list[str] = []
    hide_next = False
    for item in argv:
        text = str(item)
        if hide_next:
            redacted.append('***')
            hide_next = False
            continue
        matched_flag = next((flag for flag in SENSITIVE_CLI_FLAGS if text == flag), None)
        if matched_flag:
            redacted.append(text)
            hide_next = True
            continue
        matched_prefix = next((flag for flag in SENSITIVE_CLI_FLAGS if text.startswith(f'{flag}=')), None)
        if matched_prefix:
            redacted.append(f'{matched_prefix}=***')
            continue
        redacted.append(text)
    return redacted


def extract_api_error_detail(exc: Exception) -> str:
    response = getattr(exc, 'response', None)
    if response is None:
        message_parts: list[str] = []
        exception_chain = [exc]
        visited_ids = {id(exc)}
        current = exc
        while True:
            next_exc = getattr(current, '__cause__', None) or getattr(current, '__context__', None)
            if not isinstance(next_exc, BaseException) or id(next_exc) in visited_ids:
                break
            visited_ids.add(id(next_exc))
            exception_chain.append(next_exc)
            current = next_exc

        normalized_chain = ' | '.join(
            f'{type(item).__name__}: {str(item or "").strip()}'
            for item in exception_chain
            if str(item or '').strip()
        ).lower()
        if isinstance(exc, requests.exceptions.ProxyError) or 'proxyerror' in normalized_chain:
            message_parts.append('\u8bf7\u6c42\u770b\u8d77\u6765\u53d7\u5230\u4e86\u4ee3\u7406\u6216 VPN \u5f71\u54cd\u3002\u8bf7\u5148\u5173\u95ed\u4ee3\u7406\u3001VPN\uff0c\u6216\u6539\u7528\u53ef\u76f4\u63a5\u8bbf\u95ee HTTPS \u7684\u7f51\u7edc\u540e\u91cd\u8bd5\u3002')
        elif isinstance(exc, requests.exceptions.SSLError) or 'certificate verify failed' in normalized_chain or 'ssl' in normalized_chain:
            message_parts.append('\u8bf7\u6c42\u9047\u5230\u4e86 SSL \u8bc1\u4e66\u6821\u9a8c\u95ee\u9898\u3002\u8bf7\u68c0\u67e5\u7cfb\u7edf\u65f6\u95f4\u3001\u7f51\u7edc\u73af\u5883\uff0c\u6216\u786e\u8ba4\u76ee\u6807 HTTPS \u7ad9\u70b9\u8bc1\u4e66\u662f\u5426\u6b63\u5e38\u3002')
        elif isinstance(exc, requests.exceptions.ConnectTimeout) or 'connecttimeout' in normalized_chain:
            message_parts.append('\u8fde\u63a5\u76ee\u6807\u7ad9\u70b9\u8d85\u65f6\u3002\u8bf7\u68c0\u67e5\u5f53\u524d\u7f51\u7edc\u3001\u4ee3\u7406\u8bbe\u7f6e\uff0c\u6216\u7a0d\u540e\u91cd\u8bd5\u3002')
        elif isinstance(exc, requests.exceptions.ReadTimeout) or 'readtimeout' in normalized_chain:
            message_parts.append('\u76ee\u6807\u7ad9\u70b9\u54cd\u5e94\u8d85\u65f6\u3002\u53ef\u80fd\u662f\u7f51\u7edc\u8f83\u6162\u6216\u5bf9\u65b9\u7ad9\u70b9\u6682\u65f6\u8f83\u5fd9\uff0c\u8bf7\u7a0d\u540e\u91cd\u8bd5\u3002')
        elif isinstance(exc, requests.exceptions.ConnectionError) or 'name resolution' in normalized_chain or 'nodename nor servname provided' in normalized_chain:
            message_parts.append('\u7f51\u7edc\u8fde\u63a5\u6216 DNS \u89e3\u6790\u5931\u8d25\u3002\u8bf7\u68c0\u67e5\u672c\u673a\u7f51\u7edc\u3001\u4ee3\u7406\u8bbe\u7f6e\uff0c\u6216\u786e\u8ba4\u57df\u540d\u53ef\u4ee5\u6b63\u5e38\u8bbf\u95ee\u3002')

        raw_message = ' | '.join(
            str(item or '').strip()
            for item in exception_chain
            if str(item or '').strip()
        )
        if raw_message:
            message_parts.append(raw_message[:500])
        return '\uff1b'.join(part for part in message_parts if part)
    try:
        body_text = str(response.text or '').strip()
    except Exception:
        body_text = ''
    if not body_text:
        return ''
    try:
        payload = json.loads(body_text)
    except Exception:
        return body_text[:500]
    if isinstance(payload, dict):
        error_payload = payload.get('error')
        if isinstance(error_payload, dict):
            message = str(error_payload.get('message') or '').strip()
            if message:
                return message
        message = str(payload.get('message') or '').strip()
        if message:
            return message
    return body_text[:500]


def test_survey_api_connection(
    *,
    api_url: str,
    api_key: str,
    api_model: str,
) -> dict[str, Any]:
    normalized_key = str(api_key or '').strip()
    normalized_model = str(api_model or '').strip()
    normalized_url = xlsx_source_test.canonical_chat_completions_url(api_url, normalized_model)
    if not normalized_url or not normalized_key or not normalized_model:
        raise RuntimeError('调用 AI API 前需要先选择模型并填写对应 API Key。')

    started_at = time.time()
    checked_models: list[str] = []
    payload = {}
    for model in dict.fromkeys(xlsx_source_test.resolve_model_pair(normalized_model)):
        try:
            payload = xlsx_source_test.call_survey_filter_api(
                [
                    {'role': 'system', 'content': 'Return a JSON object only.'},
                    {'role': 'user', 'content': 'Please reply with {"ok":true,"message":"api test passed"} exactly.'},
                ],
                xlsx_source_test.canonical_chat_completions_url(normalized_url, model),
                normalized_key,
                model,
                timeout=25,
            )
            checked_models.append(model)
        except Exception as exc:
            raise RuntimeError(f'{model} 连接失败：{exc}') from exc
    elapsed_ms = int(round((time.time() - started_at) * 1000))
    return {
        'api_url': normalized_url,
        'api_model': normalized_model,
        'elapsed_ms': elapsed_ms,
        'checked_models': checked_models,
        'payload': payload,
    }


read_output_metadata_for_file = article_browser_utils.read_output_metadata_for_file
article_csv_translation_status_label = article_browser_utils.article_csv_translation_status_label
classify_article_csv_label = article_browser_utils.classify_article_csv_label
build_article_csv_display_label = article_browser_utils.build_article_csv_display_label
is_article_browser_csv = article_browser_utils.is_article_browser_csv
count_csv_data_rows = article_browser_utils.count_csv_data_rows
iter_output_dirs = article_browser_utils.iter_output_dirs
article_source_value = article_browser_utils.article_source_value
db_article_source_value = article_browser_utils.db_article_source_value
parse_db_article_source = article_browser_utils.parse_db_article_source
is_db_article_source = article_browser_utils.is_db_article_source
resolve_output_dir_for_run = article_browser_utils.resolve_output_dir_for_run
list_recent_output_dirs = article_browser_utils.list_recent_output_dirs
list_article_csv_paths = article_browser_utils.list_article_csv_paths
list_article_csv_files = article_browser_utils.list_article_csv_files
list_user_article_sources = article_browser_utils.list_user_article_sources
resolve_article_csv_path = article_browser_utils.resolve_article_csv_path
translate_article_summary_fallback = article_browser_utils.translate_article_summary_fallback
translate_article_title_for_display = article_browser_utils.translate_article_title_for_display
normalize_article_card_summary = article_browser_utils.normalize_article_card_summary
format_article_published_date = article_browser_utils.format_article_published_date
fetch_article_summary_fallback = article_browser_utils.fetch_article_summary_fallback
load_article_rows = article_browser_utils.load_article_rows
load_article_rows_from_db_source = article_browser_utils.load_article_rows_from_db_source
article_export_row_score = article_browser_utils.article_export_row_score
format_starred_updated_at = article_browser_utils.format_starred_updated_at
build_starred_export_rows = article_browser_utils.build_starred_export_rows

BRIEFING_TABLE_HEADERS = briefing_table_utils.BRIEFING_TABLE_HEADERS
BRIEFING_AI_HEADERS = briefing_table_utils.BRIEFING_AI_HEADERS

find_briefing_table_template_path = briefing_table_utils.find_briefing_table_template_path
parse_article_publish_dt = briefing_table_utils.parse_article_publish_dt
format_tracking_week = briefing_table_utils.format_tracking_week
format_briefing_publish_date = briefing_table_utils.format_briefing_publish_date
briefing_country_label = briefing_table_utils.briefing_country_label
briefing_country_zh_label = briefing_table_utils.briefing_country_zh_label
briefing_segment_options = briefing_table_utils.briefing_segment_options
compact_cell_text = briefing_table_utils.compact_cell_text
infer_briefing_news_type = briefing_table_utils.infer_briefing_news_type
source_name_for_briefing = briefing_table_utils.source_name_for_briefing
nps_metric_from_dimensions = briefing_table_utils.nps_metric_from_dimensions
direction_symbol = briefing_table_utils.direction_symbol
normalize_briefing_sentiment = briefing_table_utils.normalize_briefing_sentiment
normalize_briefing_segment_text = briefing_table_utils.normalize_briefing_segment_text
is_invalid_briefing_segment = briefing_table_utils.is_invalid_briefing_segment
infer_briefing_segment = briefing_table_utils.infer_briefing_segment
normalize_briefing_segment = briefing_table_utils.normalize_briefing_segment
direct_briefing_fields = briefing_table_utils.direct_briefing_fields
default_briefing_ai_fields = briefing_table_utils.default_briefing_ai_fields
build_briefing_ai_messages = briefing_table_utils.build_briefing_ai_messages
normalize_enum = briefing_table_utils.normalize_enum
get_ai_item_value = briefing_table_utils.get_ai_item_value
normalize_briefing_ai_item = briefing_table_utils.normalize_briefing_ai_item
briefing_payload_items = briefing_table_utils.briefing_payload_items
generate_briefing_ai_fields = briefing_table_utils.generate_briefing_ai_fields


def build_article_briefing_table(
    rows: list[dict[str, Any]],
    *,
    country_code: str,
    api_settings: dict[str, str],
    ai_stats: dict[str, int] | None = None,
    use_ai: bool = True,
    progress_callback=None,
    client_rows: list[dict[str, Any]] | None = None,
) -> Path:
    briefing_table_utils.BRIEFING_TABLE_OUTPUT_DIR = BRIEFING_TABLE_OUTPUT_DIR
    return briefing_table_utils.build_article_briefing_table(
        rows,
        country_code=country_code,
        api_settings=api_settings,
        ai_stats=ai_stats,
        use_ai=use_ai,
        progress_callback=progress_callback,
        client_rows=client_rows,
    )


def build_article_browser_state(
    args=None,
    *,
    country_code: str = DEFAULT_COUNTRY_CODE,
    user_friendly_sources: bool = False,
    lightweight: bool = False,
) -> dict[str, Any]:
    article_sources = (
        list_user_article_sources(country_code=country_code)
        if user_friendly_sources
        else list_article_csv_files(country_code=country_code)
    )
    selected_source = (args.get('article_source') if args else '') or ''
    if user_friendly_sources and selected_source:
        available_source_values = {str(source.get('value') or '') for source in article_sources}
        if selected_source not in available_source_values:
            selected_source = ''
    if not selected_source and article_sources:
        selected_source = article_sources[0]['value']
    selected_platform = (args.get('article_platform') if args else '') or ''
    keyword = (args.get('article_keyword') if args else '') or ''
    raw_star_filter = ((args.get('article_starred_only') if args else '') or '').strip().lower()
    star_filter = raw_star_filter if raw_star_filter in {'starred', 'unstarred'} else ''

    raw_limit = (args.get('article_limit') if args else '') or ('5' if lightweight else 'all')
    if str(raw_limit).strip().lower() == 'all':
        limit = None
    else:
        try:
            limit = int(raw_limit)
        except ValueError:
            limit = 20
        limit = max(5, min(limit, 200))

    if lightweight and not (args and (args.get('article_source') or args.get('article_platform') or args.get('article_keyword') or args.get('article_starred_only'))):
        article_rows, available_platforms, file_total_rows, matching_rows, file_starred_rows = [], [], 0, 0, 0
        selected_source_value = selected_source
        resolved_path = selected_source
        file_exists = bool(selected_source)
    elif is_db_article_source(selected_source):
        article_rows, available_platforms, file_total_rows, matching_rows, file_starred_rows = load_article_rows_from_db_source(
            selected_source,
            selected_platform=selected_platform,
            keyword=keyword,
            star_filter=star_filter,
            limit=limit,
            hydrate_remote_summary=False,
        )
        selected_source_value = selected_source
        resolved_path = selected_source
        file_exists = file_total_rows > 0
    else:
        csv_path = resolve_article_csv_path(selected_source, country_code=country_code)
        article_rows, available_platforms, file_total_rows, matching_rows, file_starred_rows = load_article_rows(
            csv_path,
            selected_platform=selected_platform,
            keyword=keyword,
            star_filter=star_filter,
            limit=limit,
            hydrate_remote_summary=False,
        )
        selected_source_value = article_source_value(csv_path) if csv_path.exists() else selected_source
        resolved_path = str(csv_path)
        file_exists = csv_path.exists()

    return enrich_article_browser_display_state({
        'sources': article_sources,
        'selected_source': selected_source_value,
        'selected_platform': selected_platform,
        'available_platforms': available_platforms,
        'available_platform_options': platform_display_options(available_platforms),
        'keyword': keyword,
        'star_filter': star_filter,
        'starred_only': star_filter == 'starred',
        'limit': 'all' if limit is None else limit,
        'rows': article_rows,
        'total_rows': len(article_rows),
        'file_total_rows': file_total_rows,
        'matching_rows': matching_rows,
        'file_starred_rows': file_starred_rows,
        'resolved_path': resolved_path,
        'file_exists': file_exists,
    })


def build_article_browser_stub_state(
    args=None,
    *,
    country_code: str = DEFAULT_COUNTRY_CODE,
    user_friendly_sources: bool = False,
) -> dict[str, Any]:
    article_sources = (
        list_user_article_sources(country_code=country_code)
        if user_friendly_sources
        else list_article_csv_files(country_code=country_code)
    )
    selected_source = (args.get('article_source') if args else '') or ''
    if user_friendly_sources and selected_source:
        available_source_values = {str(source.get('value') or '') for source in article_sources}
        if selected_source not in available_source_values:
            selected_source = ''
    if not selected_source and article_sources:
        selected_source = article_sources[0]['value']
    selected_platform = (args.get('article_platform') if args else '') or ''
    keyword = (args.get('article_keyword') if args else '') or ''
    raw_star_filter = ((args.get('article_starred_only') if args else '') or '').strip().lower()
    star_filter = raw_star_filter if raw_star_filter in {'starred', 'unstarred'} else ''

    raw_limit = (args.get('article_limit') if args else '') or 'all'
    if str(raw_limit).strip().lower() == 'all':
        limit = None
    else:
        try:
            limit = int(raw_limit)
        except ValueError:
            limit = 20
        limit = max(5, min(limit, 200))

    selected_source_value = selected_source
    resolved_path = selected_source
    file_exists = False
    if not selected_source and article_sources:
        selected_source_value = article_sources[0]['value']
        resolved_path = selected_source_value
        file_exists = True
    elif is_db_article_source(selected_source):
        run_id, stage = parse_db_article_source(selected_source) or ('', 'after')
        selected_source_value = selected_source
        resolved_path = selected_source
        file_exists = bool(run_id and db_store.load_articles(run_id, stage))
    else:
        csv_path = resolve_article_csv_path(selected_source, country_code=country_code)
        resolved_path = str(csv_path)
        file_exists = csv_path.exists()
        if csv_path.exists():
            selected_source_value = article_source_value(csv_path)

    return enrich_article_browser_display_state({
        'sources': article_sources,
        'selected_source': selected_source_value,
        'selected_platform': selected_platform,
        'available_platforms': [],
        'available_platform_options': [],
        'keyword': keyword,
        'star_filter': star_filter,
        'starred_only': star_filter == 'starred',
        'limit': 'all' if limit is None else limit,
        'rows': [],
        'total_rows': 0,
        'file_total_rows': 0,
        'matching_rows': 0,
        'file_starred_rows': 0,
        'resolved_path': resolved_path,
        'file_exists': file_exists,
    })


def manual_article_payload_from_form(form) -> tuple[str, dict[str, Any]]:
    country_code = normalize_country_request(form.get('country_code'))
    raw_article_source = (form.get('article_source') or '').strip()
    parsed = parse_db_article_source(raw_article_source)
    if parsed is None:
        raise ValueError('\u8bf7\u9009\u62e9 SQLite \u7684 after \u6570\u636e\u6e90\uff1bCSV \u5386\u53f2\u6587\u4ef6\u4e0d\u80fd\u76f4\u63a5\u6dfb\u52a0\u624b\u52a8\u65b0\u95fb\u3002')
    run_id, stage = parsed
    if stage != 'after':
        raise ValueError('\u624b\u52a8\u65b0\u95fb\u53ea\u80fd\u6dfb\u52a0\u5230\u7b5b\u9009\u540e\u7684 after \u65b0\u95fb\u5e93\u3002')

    title = (form.get('title') or '').strip()
    title_translated = (form.get('title_translated') or '').strip()
    article_url = (form.get('article_url') or '').strip()
    platform_label = (form.get('platform_label') or '').strip()
    published_at = (form.get('published_at') or '').strip()
    if not (title or article_url):
        raise ValueError('\u8bf7\u81f3\u5c11\u586b\u5199\u65b0\u95fb\u6807\u9898\u6216 URL\u3002')
    if not platform_label:
        raise ValueError('\u8bf7\u586b\u5199\u5e73\u53f0\u540d\u79f0\u3002')
    if not published_at:
        raise ValueError('\u8bf7\u586b\u5199\u53d1\u5e03\u65f6\u95f4\u3002')

    briefing_sentiment = normalize_briefing_sentiment(form.get('briefing_sentiment') or '')
    if not briefing_sentiment:
        briefing_sentiment = 'Neutral'
    industry_trend_flag = str(form.get('industry_trend_flag') or '').strip().lower() in {'1', 'true', 'yes', 'on'}
    source_name = (form.get('source_name') or '').strip()
    payload = {
        'country_code': country_code,
        'platform': platform_label,
        'platform_label': platform_label,
        'matched_brands': [item.strip() for item in re.split(r'[,|/]+', platform_label) if item.strip()] or [platform_label],
        'title': title,
        'title_translated': title_translated,
        'summary': (form.get('summary') or '').strip(),
        'summary_translated': (form.get('summary_translated') or '').strip(),
        'article_url': article_url,
        'verification_final_url': article_url,
        'source_name': source_name,
        'source_site': source_name,
        'source_url': (form.get('source_url') or '').strip(),
        'published_at': published_at,
        'category': (form.get('category') or '').strip(),
        'survey_dimensions': (form.get('survey_dimensions') or '').strip(),
        'survey_question_ids': (form.get('survey_question_ids') or '').strip(),
        'survey_indicator_examples': (form.get('survey_indicator_examples') or '').strip(),
        'briefing_sentiment': briefing_sentiment,
        'briefing_sentiment_reason': (form.get('briefing_sentiment_reason') or '').strip(),
        'industry_trend_flag': industry_trend_flag,
        'industry_trend_category': (form.get('industry_trend_category') or '').strip() if industry_trend_flag else '',
        'industry_trend_impact': xlsx_source_test.normalize_industry_trend_impact(form.get('industry_trend_impact')) if industry_trend_flag else '',
        'industry_trend_reason': (form.get('industry_trend_reason') or '').strip() if industry_trend_flag else '',
        'source_discovery': 'manual_added',
        'manual_added': True,
    }
    return run_id, payload


def saved_survey_api_settings_for_country(country_code: str) -> dict[str, str]:
    api_settings = read_current_user_survey_api_settings()
    api_settings['survey_api_url'] = xlsx_source_test.canonical_chat_completions_url(
        api_settings.get('survey_api_url') or '',
        api_settings.get('survey_api_model') or '',
    )
    return api_settings


def ai_provider_key_for_model(api_url: str, api_model: str) -> str:
    normalized_url = str(api_url or '').lower()
    normalized_model = str(api_model or '').lower()
    if 'generativelanguage.googleapis.com' in normalized_url or normalized_model.startswith('gemini'):
        return 'gemini'
    if 'openai.azure.com' in normalized_url or 'services.ai.azure.com' in normalized_url or normalized_model.startswith('gpt-'):
        return 'azure'
    if 'api.deepseek.com' in normalized_url or normalized_model.startswith('deepseek'):
        return 'deepseek'
    return ''


def survey_api_settings_for_request(country_code: str, form: Any) -> dict[str, str]:
    submitted_settings = extract_survey_api_settings_from_form(form)
    request_settings = dict(read_current_user_survey_api_settings())
    # A new model must resolve its own provider key, never inherit another provider's.
    if submitted_settings.get('survey_api_model') or submitted_settings.get('survey_api_url'):
        request_settings = submitted_settings
    else:
        request_settings.update({key: value for key, value in submitted_settings.items() if value})
    if request_settings.get('survey_api_url') and request_settings.get('survey_api_model'):
        request_settings['survey_api_key'] = resolve_current_user_api_key_for_model(
            request_settings.get('survey_api_url') or '',
            request_settings.get('survey_api_model') or '',
            request_settings.get('survey_api_key') or '',
        )
    if request_settings.get('survey_api_url') and request_settings.get('survey_api_model'):
        request_settings['survey_api_url'] = xlsx_source_test.canonical_chat_completions_url(
            request_settings.get('survey_api_url') or '',
            request_settings.get('survey_api_model') or '',
        )
    persist_current_user_survey_api_settings(request_settings)
    return request_settings


def validate_manual_article_source(raw_article_source: str) -> tuple[str, str]:
    parsed = parse_db_article_source((raw_article_source or '').strip())
    if parsed is None:
        raise ValueError('\u8bf7\u9009\u62e9 SQLite \u7684 after \u6570\u636e\u6e90\uff1bCSV \u5386\u53f2\u6587\u4ef6\u4e0d\u80fd\u76f4\u63a5\u6dfb\u52a0\u624b\u52a8\u65b0\u95fb\u3002')
    run_id, stage = parsed
    if stage != 'after':
        raise ValueError('\u624b\u52a8\u65b0\u95fb\u53ea\u80fd\u6dfb\u52a0\u5230\u7b5b\u9009\u540e\u7684 after \u65b0\u95fb\u5e93\u3002')
    return run_id, stage


def filter_rows_by_selected_article_ids(rows: list[dict[str, Any]], form: Any) -> list[dict[str, Any]]:
    selection_mode = str(form.get('article_selection_mode') or '').strip().lower()
    if selection_mode != 'selected':
        return rows
    selected_ids = [
        str(item).strip()
        for item in form.getlist('selected_article_ids')
        if str(item).strip()
    ]
    if not selected_ids:
        raise ValueError('\u8bf7\u81f3\u5c11\u9009\u62e9 1 \u6761\u65b0\u95fb\u518d\u751f\u6210\u6750\u6599\u3002')
    selected_id_set = set(selected_ids)
    filtered_rows = [
        row
        for row in rows
        if str(row.get('article_id') or '').strip() in selected_id_set
    ]
    if not filtered_rows:
        raise ValueError('\u5f53\u524d\u52fe\u9009\u7684\u65b0\u95fb\u5df2\u66f4\u65b0\u6216\u4e0d\u5b58\u5728\uff0c\u8bf7\u5237\u65b0\u5217\u8868\u540e\u91cd\u8bd5\u3002')
    return filtered_rows


def forced_article_urls_from_rows_and_form(rows: list[dict[str, Any]], form: Any) -> list[str]:
    urls: list[str] = []
    for row in rows:
        article_url = str(row.get('article_url') or row.get('resolved_article_url') or '').strip()
        if article_url and article_url not in urls:
            urls.append(article_url)
    raw_values: list[str] = []
    try:
        raw_values.extend(str(item or '') for item in form.getlist('forced_article_urls'))
        raw_values.extend(str(item or '') for item in form.getlist('force_article_urls'))
    except Exception:
        pass
    raw_values.append(str(form.get('forced_article_urls') or ''))
    raw_values.append(str(form.get('force_article_urls') or ''))
    for raw_value in raw_values:
        for item in re.split(r'[\s,]+', raw_value):
            article_url = item.strip()
            if article_url and article_url not in urls:
                urls.append(article_url)
    return urls


def fetch_manual_article_url_context(article_url: str) -> dict[str, Any]:
    normalized_url = (article_url or '').strip()
    context: dict[str, Any] = {'article_url': normalized_url}
    if not normalized_url:
        return context
    session = requests.Session()
    start = datetime(2000, 1, 1, tzinfo=timezone.utc)
    end = datetime.now(timezone.utc) + timedelta(days=3650)
    meta = xlsx_source_test.extract_article_metadata(
        normalized_url,
        session,
        start,
        end,
        source_discovery='manual_ai_suggest',
    )
    if isinstance(meta, dict):
        context.update({key: value for key, value in meta.items() if value})
        return context
    try:
        response = session.get(
            normalized_url,
            timeout=15,
            headers={'User-Agent': 'Mozilla/5.0 (compatible; MarketNewsCrawler/1.0)'},
        )
        context['article_url'] = response.url or normalized_url
        context['http_status'] = response.status_code
        html = response.text[:200000]
        title_match = re.search(r'<title[^>]*>(.*?)</title>', html, flags=re.I | re.S)
        if title_match:
            context['title'] = xlsx_source_test.clean_text(re.sub(r'<[^>]+>', ' ', title_match.group(1)))
        description_match = re.search(
            r'<meta[^>]+(?:name|property)=["\'](?:description|og:description)["\'][^>]+content=["\']([^"\']+)["\']',
            html,
            flags=re.I | re.S,
        )
        if description_match:
            context['summary'] = xlsx_source_test.clean_text(description_match.group(1))
    except Exception as exc:
        context['fetch_error'] = str(exc)[:200]
    return context


def manual_article_suggestion_messages(
    *,
    country_code: str,
    article_url: str,
    article_context: dict[str, Any],
    platform_hint: str = '',
) -> list[dict[str, str]]:
    country_label = get_country_config(country_code)['label']
    platforms = xlsx_source_test.list_available_platform_labels(country_code)
    try:
        indicators = load_effective_survey_indicators(country_code)
    except Exception:
        indicators = []
    indicator_lines = [
        f'{item.question_id}: {item.dimension} - {item.prompt_zh or item.prompt_en}'
        for item in indicators[:80]
    ]
    return [
        {
            'role': 'system',
            'content': (
                '\u4f60\u662f\u4e00\u4e2a\u7528\u4e8e\u65b0\u95fb\u5f55\u5165\u7684\u7ed3\u6784\u5316\u52a9\u624b\u3002'
                '\u8bf7\u6839\u636e URL \u3001\u9875\u9762\u4e0a\u4e0b\u6587\u3001\u56fd\u5bb6\u548c\u53ef\u7528\u5e73\u53f0\u5217\u8868\uff0c'
                '\u63a8\u6d4b\u5e76\u586b\u5199\u65b0\u95fb\u624b\u52a8\u5f55\u5165\u6240\u9700\u5b57\u6bb5\u3002'
                '\u8f93\u51fa\u5fc5\u987b\u662f JSON object\uff0c\u4e0d\u8981\u8f93\u51fa markdown \u6216\u989d\u5916\u89e3\u91ca\u3002'
                '\u6807\u9898\u3001\u6458\u8981\u3001\u5173\u8054\u8bf4\u660e\u7528\u4e2d\u6587\u3002'
                '\u5e73\u53f0\u540d\u53ea\u80fd\u4ece available_platforms \u4e2d\u9009\uff0c\u4e0d\u5141\u8bb8\u81ea\u9020\u65b0\u503c\u3002'
                '\u82e5\u4fe1\u606f\u4e0d\u8db3\uff0c\u53ef\u4ee5\u5408\u7406\u4fdd\u5b88\u63a8\u65ad\uff0c\u4f46\u4e0d\u8981\u7f16\u9020\u7ec6\u8282\u3002'
                '\u8bf7\u4f18\u5148\u8fd4\u56de\u8fd9\u4e9b\u5b57\u6bb5\uff1atitle, title_translated, article_url, published_at, source_name, '
                'platform_label, summary, survey_dimensions, survey_question_ids, '
                'survey_indicator_examples, briefing_sentiment, industry_trend_flag, '
                'industry_trend_category, industry_trend_impact, industry_trend_reason.'
            ),
        },
        {
            'role': 'user',
            'content': json.dumps(
                {
                    'country_code': country_code,
                    'country_label': country_label,
                    'article_url': article_url,
                    'platform_hint': platform_hint,
                    'available_platforms': platforms,
                    'article_context': article_context,
                    'survey_indicators': indicator_lines,
                },
                ensure_ascii=False,
            ),
        },
    ]

def normalize_manual_article_suggestion(payload: dict[str, Any], *, article_url: str, country_code: str) -> dict[str, Any]:
    raw = payload.get('article') if isinstance(payload.get('article'), dict) else payload
    platform = xlsx_source_test.clean_text(raw.get('platform_label') or raw.get('platform') or '')
    known_platforms = set(xlsx_source_test.list_available_platform_labels(country_code))
    platform_lookup = {item.lower(): item for item in known_platforms}
    platform = platform_lookup.get(platform.lower(), platform if platform in known_platforms else '')
    published_at = xlsx_source_test.clean_text(raw.get('published_at') or raw.get('publish_date') or '')
    if published_at:
        parsed_dt = xlsx_source_test.parse_dt(published_at)
        if parsed_dt is not None:
            published_at = parsed_dt.date().isoformat()
    fields = {
        'title': xlsx_source_test.clean_text(raw.get('title') or ''),
        'title_translated': xlsx_source_test.clean_text(raw.get('title_translated') or raw.get('title_zh') or ''),
        'article_url': xlsx_source_test.clean_text(raw.get('article_url') or article_url),
        'published_at': published_at,
        'source_name': xlsx_source_test.clean_text(raw.get('source_name') or ''),
        'platform_label': platform,
        'summary': xlsx_source_test.clean_text(raw.get('summary') or ''),
        'survey_dimensions': xlsx_source_test.clean_text(raw.get('survey_dimensions') or ''),
        'survey_question_ids': xlsx_source_test.clean_text(raw.get('survey_question_ids') or ''),
        'survey_indicator_examples': xlsx_source_test.clean_text(raw.get('survey_indicator_examples') or ''),
        'briefing_sentiment': xlsx_source_test.normalize_briefing_sentiment(raw.get('briefing_sentiment')),
        'industry_trend_flag': bool(raw.get('industry_trend_flag')),
        'industry_trend_category': xlsx_source_test.clean_text(raw.get('industry_trend_category') or ''),
        'industry_trend_impact': xlsx_source_test.normalize_industry_trend_impact(raw.get('industry_trend_impact')),
        'industry_trend_reason': xlsx_source_test.clean_text(raw.get('industry_trend_reason') or ''),
    }
    dataset = {
        'manualArticleId': '',
        'platformLabel': fields['platform_label'],
        'title': fields['title'],
        'titleTranslated': fields['title_translated'],
        'articleUrl': fields['article_url'],
        'sourceName': fields['source_name'],
        'publishedAt': fields['published_at'],
        'summary': fields['summary'],
        'surveyDimensions': fields['survey_dimensions'],
        'surveyQuestionIds': fields['survey_question_ids'],
        'surveyIndicatorExamples': fields['survey_indicator_examples'],
        'briefingSentiment': fields['briefing_sentiment'],
        'industryTrendFlag': '1' if fields['industry_trend_flag'] else '0',
        'industryTrendCategory': fields['industry_trend_category'],
        'industryTrendImpact': fields['industry_trend_impact'],
        'industryTrendReason': fields['industry_trend_reason'],
    }
    return {'fields': fields, 'dataset': dataset}


def build_article_source_payload(country_code: str = DEFAULT_COUNTRY_CODE) -> dict[str, Any]:
    sources = list_article_csv_files(country_code=country_code)
    latest_source = sources[0]['value'] if sources else ''
    return {
        'sources': sources,
        'latest_source': latest_source,
    }


def default_news_platforms_text(country_code: str = DEFAULT_COUNTRY_CODE) -> str:
    return '\n'.join(xlsx_source_test.list_available_platform_labels(country_code))


BRAND_PRESET_TYPES = {'ecommerce_nps', 'ecommerce_bht', 'worldfirst'}
ADDED_COUNTRY_CODES = {'nl', 'pl', 'my', 'sg', 'vn', 'kr', 'au', 'tr', 'cn', 'id', 'th', 'ph'}


def normalize_brand_preset_type(value: Any) -> str:
    normalized = str(value or '').strip().lower().replace('-', '_')
    aliases = {
        'nps': 'ecommerce_nps',
        'ecommerce_nps_default': 'ecommerce_nps',
        'bht': 'ecommerce_bht',
        'ecommerce_bht_default': 'ecommerce_bht',
        'world_first': 'worldfirst',
        'worldfirst_nps': 'worldfirst',
    }
    normalized = aliases.get(normalized, normalized)
    return normalized if normalized in BRAND_PRESET_TYPES else 'ecommerce_nps'


def parse_platform_text(raw_text: str) -> list[str]:
    return [
        item.strip()
        for line in raw_text.replace('\u3001', ',').splitlines()
        for item in line.split(',')
        if item.strip()
    ]


def split_news_platforms_for_country(
    platforms_text: str | None,
    country_code: str = DEFAULT_COUNTRY_CODE,
) -> tuple[list[str], list[str]]:
    known_platforms = xlsx_source_test.list_available_platform_labels(country_code)
    known_lookup = {platform.lower(): platform for platform in known_platforms}
    alias_lookup = {
        alias.lower(): platform
        for alias, platform in xlsx_source_test.requested_display_platform_lookup(country_code).items()
        if platform in known_platforms
    }
    selected_known: list[str] = []
    custom_platforms: list[str] = []

    for item in parse_platform_text(platforms_text or ''):
        matched = known_lookup.get(item.lower()) or alias_lookup.get(item.lower())
        if matched:
            if matched not in selected_known:
                selected_known.append(matched)
        elif item not in custom_platforms:
            custom_platforms.append(item)
    return selected_known, custom_platforms


def normalize_news_platforms_text_for_country(
    platforms_text: str | None,
    country_code: str = DEFAULT_COUNTRY_CODE,
) -> str:
    selected_known, custom_platforms = split_news_platforms_for_country(platforms_text, country_code)
    if not selected_known and not custom_platforms and platforms_text is None:
        return default_news_platforms_text(country_code)
    return '\n'.join([*selected_known, *custom_platforms])


def parse_multiline_items(raw_text: str) -> list[str]:
    items: list[str] = []
    for line in str(raw_text or '').replace('\u3001', ',').splitlines():
        for item in line.split(','):
            normalized = item.strip()
            if normalized and normalized not in items:
                items.append(normalized)
    return items


def unique_texts(values: list[str]) -> list[str]:
    items: list[str] = []
    for value in values:
        normalized = str(value or '').strip()
        if normalized and normalized not in items:
            items.append(normalized)
    return items


def contains_cjk(value: str) -> bool:
    return bool(re.search(r'[\u3400-\u9fff]', str(value or '')))


def alias_country_terms(market_terms: list[str], country_code: str) -> list[str]:
    terms = [
        str(term or '').strip()
        for term in market_terms
        if str(term or '').strip() and not contains_cjk(str(term or ''))
    ]
    terms.append(country_code.title())
    return unique_texts(terms)


def normalize_platform_alias_token(value: str) -> str:
    normalized = str(value or '').strip()
    if not normalized:
        return ''
    normalized = normalized.replace('\uff08', '(').replace('\uff09', ')')
    normalized = re.sub(r'\([^)]*\)', ' ', normalized)
    normalized = re.sub(r'[^A-Za-z0-9]+', ' ', normalized).strip().lower()
    return re.sub(r'\s+', ' ', normalized)


def platform_alias_concept(platform: str) -> str:
    normalized = normalize_platform_alias_token(platform)
    collapsed = normalized.replace(' ', '')
    if not normalized:
        return ''
    if (
        'instagram' in normalized
        or collapsed in {'ig', 'ins', 'insdtc', 'insshop', 'instagramshop', 'instagramshopping'}
        or ('ins' in normalized and 'dtc' in normalized)
    ):
        return 'instagram_shopping'
    if 'tiktok' in normalized or collapsed in {'tts', 'ttsop', 'tiktokshop', 'ttshop'}:
        return 'tiktok_shop'
    if 'amazon' in normalized:
        return 'amazon'
    if 'otto' in normalized:
        return 'otto'
    if 'zalando' in normalized:
        return 'zalando'
    if 'ebay' in normalized:
        return 'ebay'
    if 'mediamarkt' in collapsed or ('media' in normalized and 'markt' in normalized) or 'saturn' in normalized:
        return 'mediamarkt_saturn'
    if 'shein' in normalized:
        return 'shein'
    if 'temu' in normalized:
        return 'temu'
    if 'rakuten' in normalized:
        return 'rakuten'
    return ''


def platform_alias_seed_terms(platform: str) -> list[str]:
    platform_name = str(platform or '').strip()
    concept = platform_alias_concept(platform_name)
    concept_terms = {
        'instagram_shopping': [
            platform_name,
            'Instagram Shopping',
            'Instagram Shop',
            'Instagram',
            'Instagram DTC',
            'IG',
            'INS',
            'INS-DTC',
        ],
        'tiktok_shop': [
            platform_name,
            'TikTok Shop',
            'TikTok',
            'TTS',
            'TT Shop',
        ],
        'amazon': [platform_name, 'Amazon'],
        'otto': [platform_name, 'Otto', 'OTTO', 'Otto.de', 'OTTO Market'],
        'zalando': [platform_name, 'Zalando', 'Zalando.de'],
        'ebay': [platform_name, 'eBay', 'eBay.de'],
        'mediamarkt_saturn': [
            platform_name,
            'MediaMarkt / Saturn',
            'MediaMarkt',
            'Media Markt',
            'MediaMarktSaturn',
            'Saturn',
            'mediamarkt.de',
            'saturn.de',
        ],
        'shein': [platform_name, 'SHEIN', 'Shein'],
        'temu': [platform_name, 'Temu', 'TEMU'],
        'rakuten': [platform_name, 'Rakuten', 'Rakuten Ichiba'],
    }
    return unique_texts(concept_terms.get(concept, [platform_name]))


def build_semantic_platform_aliases(
    platform: str,
    *,
    country_code: str,
    google_gl: str,
    market_terms: list[str],
) -> list[str]:
    platform_name = str(platform or '').strip()
    if not platform_name:
        return []
    country_terms = alias_country_terms(market_terms, country_code)
    primary_country = next((term for term in country_terms if str(term or '').isascii()), country_terms[0] if country_terms else country_code.title())
    seed_terms = platform_alias_seed_terms(platform_name)
    candidates: list[str] = []

    def add_candidate(value: str) -> None:
        normalized = str(value or '').strip()
        if normalized:
            candidates.append(normalized)

    for seed in seed_terms:
        add_candidate(seed)
        if google_gl:
            add_candidate(f'{seed} {google_gl}')
        if primary_country:
            add_candidate(f'{seed} {primary_country}')
        for term in country_terms[:4]:
            add_candidate(f'{seed} {term}')

    concept = platform_alias_concept(platform_name)
    if concept == 'amazon' and google_gl:
        add_candidate(f'Amazon {google_gl}')
        if len(google_gl) == 2:
            add_candidate(f'Amazon.{google_gl.lower()}')
    elif concept == 'instagram_shopping':
        for term in country_terms[:4]:
            add_candidate(f'Instagram Shopping {term}')
            add_candidate(f'Instagram {term}')
            add_candidate(f'Instagram DTC {term}')
        if google_gl:
            add_candidate(f'Instagram Shopping {google_gl}')
            add_candidate(f'Instagram {google_gl}')
    elif concept == 'tiktok_shop':
        for term in country_terms[:4]:
            add_candidate(f'TikTok Shop {term}')
            add_candidate(f'TikTok {term}')
        if google_gl:
            add_candidate(f'TikTok Shop {google_gl}')

    return [
        alias
        for alias in unique_texts(candidates)
        if alias and not contains_cjk(alias)
    ]


def parse_platform_alias_text(raw_text: str) -> dict[str, list[str]]:
    aliases: dict[str, list[str]] = {}
    for line in str(raw_text or '').splitlines():
        normalized = line.replace('\uff5c', '|').strip()
        if not normalized:
            continue
        if '|' in normalized:
            parts = [part.strip() for part in normalized.split('|') if part.strip()]
        elif '=' in normalized:
            platform, raw_aliases = normalized.split('=', 1)
            parts = [platform.strip()] + parse_multiline_items(raw_aliases)
        else:
            parts = parse_multiline_items(normalized)
        platform = parts[0]
        aliases[platform] = unique_texts(parts[1:] or [platform])
    return aliases


def format_platform_alias_text(alias_map: dict[str, list[str]], platform_order: list[str] | None = None) -> str:
    lines: list[str] = []
    emitted: set[str] = set()
    order = platform_order or []
    for platform in order + sorted(alias_map):
        if platform in emitted:
            continue
        emitted.add(platform)
        aliases = [
            alias
            for alias in unique_texts(list(alias_map.get(platform, [])))
            if alias != platform
        ]
        lines.append(' | '.join([platform, *aliases]))
    return '\n'.join(lines)


def generate_platform_aliases(
    platform: str,
    *,
    country_code: str,
    country_label: str,
    google_gl: str,
    market_terms: list[str],
) -> list[str]:
    platform_name = str(platform or '').strip()
    if not platform_name:
        return []
    return build_semantic_platform_aliases(
        platform_name,
        country_code=country_code,
        google_gl=google_gl,
        market_terms=market_terms,
    )


def quote_search_term(term: str) -> str:
    normalized = str(term or '').strip()
    if not normalized:
        return ''
    if re.search(r'\s', normalized):
        return f'"{normalized}"'
    return normalized


def build_market_search_block(terms: list[str]) -> str:
    tokens = [quote_search_term(term) for term in terms if quote_search_term(term)]
    return f"({' OR '.join(tokens)})" if tokens else ''


def parse_official_sources(raw_text: str) -> dict[str, dict[str, str]]:
    sources: dict[str, dict[str, str]] = {}
    for line in str(raw_text or '').splitlines():
        normalized = line.strip()
        if not normalized:
            continue
        parts = [part.strip() for part in normalized.split('|')]
        if len(parts) < 3:
            continue
        platform, label, url = parts[0], parts[1], parts[2]
        if platform and label and url:
            sources[platform] = {'label': label, 'url': url}
    return sources


def generic_promo_query_blocks() -> list[list[str]]:
    return [
        [
            'promo_core',
            '(promotion OR promo OR discount OR coupon OR sale OR deal OR offer OR campaign OR cashback)',
        ],
        [
            'points_rewards',
            '(points OR loyalty OR reward OR rewards OR cashback)',
        ],
        [
            'price_event',
            '("flash sale" OR voucher OR bundle OR "special offer" OR "limited time" OR "price cut" OR markdown)',
        ],
        [
            'shopping_festivals',
            '("black friday" OR "cyber monday" OR "prime day" OR "shopping festival" OR "shopping season")',
        ],
        [
            'seasonal_holidays',
            '(christmas OR valentine OR "mothers day" OR "father\'s day" OR holiday OR seasonal OR gift)',
        ],
    ]


def generic_report_query_blocks() -> list[list[str]]:
    return [
        [
            'ranking_report',
            '(ranking OR rankings OR benchmark OR report OR survey OR study OR index OR data OR stats OR "market share" OR comparison)',
        ],
    ]


def query_blocks_from_text(raw_text: str, fallback: list[list[str]], prefix: str) -> list[list[str]]:
    blocks: list[list[str]] = []
    for index, line in enumerate(str(raw_text or '').splitlines(), start=1):
        normalized = line.strip()
        if normalized:
            blocks.append([f'{prefix}_{index}', normalized])
    return blocks or fallback


def create_minimal_country_xlsx(path: Path) -> None:
    from openpyxl import Workbook

    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = 'survey_indicators'
    worksheet.cell(1, 1, '\u95ee\u5377\u6307\u6807\u7ef4\u62a4\u8868')
    worksheet.cell(3, 1, '\u7ef4\u5ea6')
    worksheet.cell(3, 2, '\u6807\u7b7e')
    worksheet.cell(3, 3, '\u82f1\u6587\u63cf\u8ff0')
    worksheet.cell(3, 4, '\u4e2d\u6587\u63cf\u8ff0')
    worksheet.cell(4, 1, 'Price')
    worksheet.cell(4, 2, 'Price')
    worksheet.cell(4, 3, 'Price perception and promotion relevance')
    worksheet.cell(4, 4, '\u4ef7\u683c\u611f\u77e5\u4e0e\u4fc3\u9500\u76f8\u5173\u6027')
    workbook.save(path)


def ensure_country_xlsx_file(config: dict[str, Any]) -> None:
    target_path = runtime_paths.runtime_project_path(str(config['xlsx_path']), copy_from_template=True)
    if target_path.exists():
        return

    template_candidates: list[Path] = []
    for candidate in [BASE_DIR / 'source_survey.xlsx', BASE_DIR / 'source_survey_france.xlsx']:
        if candidate not in template_candidates:
            template_candidates.append(candidate)
    for existing_xlsx in BASE_DIR.glob('*.xlsx'):
        if existing_xlsx not in template_candidates:
            template_candidates.append(existing_xlsx)
    for existing_xlsx in BASE_DIR.glob('country_data/*/*.xlsx'):
        if existing_xlsx not in template_candidates:
            template_candidates.append(existing_xlsx)

    for template_path in template_candidates:
        if template_path == target_path or not template_path.exists():
            continue
        target_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(template_path, target_path)
        return

    target_path.parent.mkdir(parents=True, exist_ok=True)
    create_minimal_country_xlsx(target_path)


def source_registry_has_records(path: Path) -> bool:
    try:
        return bool(source_manager.load_source_registry(str(path)))
    except Exception:
        return False


def repair_empty_runtime_extra_sources(path: Path, template_path: Path) -> None:
    if (
        not runtime_paths.data_dir_enabled()
        or not template_path.exists()
        or path.resolve() == template_path.resolve()
    ):
        return
    if source_registry_has_records(path):
        return
    if not source_registry_has_records(template_path):
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(template_path, path)


def repair_empty_runtime_adapter_configs(path: Path, template_path: Path) -> None:
    if (
        not runtime_paths.data_dir_enabled()
        or not template_path.exists()
        or path.resolve() == template_path.resolve()
    ):
        return
    try:
        current_payload = json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}
    except Exception:
        current_payload = {}
    if isinstance(current_payload, dict) and current_payload:
        return
    try:
        template_payload = json.loads(template_path.read_text(encoding='utf-8'))
    except Exception:
        template_payload = {}
    if not isinstance(template_payload, dict) or not template_payload:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(template_path, path)


def ensure_country_support_files(config: dict[str, Any]) -> None:
    initial_files = {
        'extra_sources_path': [],
        'adapter_configs_path': {},
        'site_credentials_path': {},
        'source_capability_cache_path': {'version': 1, 'entries': {}},
    }
    for key, default_payload in initial_files.items():
        configured_path = str(config[key])
        path = runtime_paths.runtime_project_path(configured_path, copy_from_template=True)
        template_path = (BASE_DIR / configured_path).resolve()
        if key == 'extra_sources_path':
            repair_empty_runtime_extra_sources(path, template_path)
        elif key == 'adapter_configs_path':
            repair_empty_runtime_adapter_configs(path, template_path)
        if path.exists():
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(default_payload, ensure_ascii=False, indent=2), encoding='utf-8')
    ensure_country_xlsx_file(config)


def cleanup_custom_country_generated_files(country_code: str, config: dict[str, Any]) -> None:
    expected_name_options = {
        key: {
            str(default_country_file_paths(country_code).get(key) or '').strip(),
            str(legacy_country_file_names(country_code).get(key) or '').strip(),
        }
        for key in ['xlsx_path', 'extra_sources_path', 'adapter_configs_path', 'site_credentials_path', 'source_capability_cache_path']
    }
    removed_dirs: set[Path] = set()
    for key, expected_names in expected_name_options.items():
        configured_name = str(config.get(key) or '').strip()
        if not configured_name or configured_name not in expected_names:
            continue
        target_path = runtime_paths.runtime_project_path(configured_name)
        if target_path.is_file():
            try:
                target_path.unlink()
                removed_dirs.add(target_path.parent)
            except OSError:
                continue
    for directory in sorted(removed_dirs, key=lambda item: len(item.parts), reverse=True):
        if directory == BASE_DIR:
            continue
        try:
            directory.rmdir()
        except OSError:
            continue


def build_country_config_from_form(form) -> tuple[str, dict[str, Any], list[str]]:
    errors: list[str] = []
    raw_code = (form.get('country_code') or '').strip()
    country_code = normalize_new_country_code(raw_code)
    if not country_code:
        errors.append('\u56fd\u5bb6\u4ee3\u7801\u4e0d\u80fd\u4e3a\u7a7a\uff1b\u5efa\u8bae\u4f7f\u7528\u5c0f\u5199\u82f1\u6587\uff0c\u4f8b\u5982 germany\u3001italy\u3001spain\u3002')
    if country_code in COUNTRY_CONFIGS:
        errors.append('\u8fd9\u4e2a\u56fd\u5bb6\u4ee3\u7801\u5df2\u7ecf\u662f\u5185\u7f6e\u914d\u7f6e\uff0c\u8bf7\u6362\u4e00\u4e2a\u65b0\u4ee3\u7801\u3002')

    label = (form.get('country_label') or '').strip()
    if not label:
        errors.append('\u8bf7\u586b\u5199\u56fd\u5bb6\u663e\u793a\u540d\u3002')

    google_hl = (form.get('google_news_hl') or '').strip().lower() or 'en'
    google_gl = (form.get('google_news_gl') or '').strip().upper()
    if not google_gl:
        google_gl = country_code[:2].upper() if len(country_code) >= 2 else country_code.upper()
    google_ceid = (form.get('google_news_ceid') or '').strip() or f'{google_gl}:{google_hl}'
    bing_market = (form.get('bing_news_market') or '').strip() or f'{google_hl}-{google_gl}'
    timezone_name = (form.get('timezone') or '').strip() or 'UTC'

    market_terms = parse_multiline_items(form.get('market_terms') or '')
    if not market_terms:
        market_terms = [country_code, label]
    market_search_block = (form.get('market_search_block') or '').strip() or build_market_search_block(market_terms)
    platform_labels = parse_multiline_items(form.get('platform_labels') or '')
    platform_aliases = parse_platform_alias_text(form.get('platform_aliases') or '')

    output_slug = (form.get('output_slug') or '').strip() or country_code
    output_slug = normalize_new_country_code(output_slug) or country_code
    default_paths = default_country_file_paths(country_code)
    xlsx_path = normalize_project_relative_path((form.get('xlsx_path') or '').strip() or default_paths['xlsx_path'])
    include_xlsx_sources = str(form.get('include_xlsx_sources') or '').strip().lower() in {'1', 'true', 'on', 'yes'}
    promo_query_blocks = query_blocks_from_text(
        form.get('promo_search_keywords') or '',
        generic_promo_query_blocks(),
        'promo',
    )
    report_query_blocks = query_blocks_from_text(
        form.get('report_search_keywords') or '',
        generic_report_query_blocks(),
        'report',
    )
    platform_search_term_overrides: dict[str, list[str]] = {}
    for platform in platform_labels:
        platform_search_term_overrides[platform] = platform_aliases.get(platform) or generate_platform_aliases(
            platform,
            country_code=country_code,
            country_label=label,
            google_gl=google_gl,
            market_terms=market_terms,
        )
    for platform, aliases in platform_aliases.items():
        if platform not in platform_search_term_overrides:
            platform_search_term_overrides[platform] = unique_texts([platform, *aliases])

    config = {
        'code': country_code,
        'label': label,
        'consumer_label': (form.get('consumer_label') or '').strip() or f'{label}\u6d88\u8d39\u8005',
        'market_label': (form.get('market_label') or '').strip() or f'{label}\u5e02\u573a',
        'timezone': timezone_name,
        'google_news_hl': google_hl,
        'google_news_gl': google_gl,
        'google_news_ceid': google_ceid,
        'bing_news_market': bing_market,
        'market_terms': market_terms,
        'market_search_block': market_search_block,
        'xlsx_path': xlsx_path,
        'include_xlsx_sources': include_xlsx_sources,
        'extra_sources_path': default_paths['extra_sources_path'],
        'adapter_configs_path': default_paths['adapter_configs_path'],
        'site_credentials_path': default_paths['site_credentials_path'],
        'source_capability_cache_path': default_paths['source_capability_cache_path'],
        'output_slug': output_slug,
        'legacy_output_prefixes': [],
        'app_title': '\u65b0\u95fb\u8d44\u8baf\u6293\u53d6\u5de5\u5177',
        'promo_search_query_blocks': promo_query_blocks,
        'related_news_query_blocks': promo_query_blocks,
        'report_query_blocks': report_query_blocks,
        'dimension_search_term_overrides': {},
        'platform_display_overrides': {},
        'platform_search_term_overrides': platform_search_term_overrides,
        'default_platform_search_term_overrides': platform_search_term_overrides,
        'available_platform_labels': platform_labels,
        'platform_alias_exclude_tokens': [],
        'official_sources': parse_official_sources(form.get('official_sources') or ''),
        'rakuten_press_path_date_pattern': r'/(\d{4})/(\d{2})/(\d{2})/',
        'rakuten_press_date_group_mode': 'ymd',
        'tiktok_newsroom_lang': (form.get('tiktok_newsroom_lang') or '').strip() or google_hl,
    }
    return country_code, config, errors

def normalize_ai_string_list(value: Any) -> list[str]:
    if isinstance(value, list):
        return [
            str(item).strip()
            for item in value
            if str(item or '').strip()
        ]
    if isinstance(value, str):
        return parse_multiline_items(value)
    return []


def normalize_ai_query_lines(value: Any) -> list[str]:
    if isinstance(value, list):
        return [
            str(item).strip()
            for item in value
            if str(item or '').strip()
        ]
    if isinstance(value, str):
        return [
            line.strip()
            for line in value.splitlines()
            if line.strip()
        ]
    return []


def ensure_country_ai_query_lines(
    value: Any,
    fallback_blocks: list[list[str]],
    *,
    minimum_lines: int | None = None,
) -> list[str]:
    lines = unique_texts(normalize_ai_query_lines(value))
    fallback_lines = unique_texts([
        str(block[1]).strip()
        for block in fallback_blocks
        if isinstance(block, (list, tuple)) and len(block) >= 2 and str(block[1]).strip()
    ])
    target_count = max(0, minimum_lines if minimum_lines is not None else len(fallback_lines))
    if not lines:
        return fallback_lines[:target_count] if target_count else fallback_lines
    if target_count <= 0:
        return lines
    for line in fallback_lines:
        if len(lines) >= target_count:
            break
        if line not in lines:
            lines.append(line)
    return lines


def normalize_ai_official_sources(value: Any) -> str:
    lines: list[str] = []
    if isinstance(value, dict):
        iterable = [
            {
                'platform': platform,
                **source,
            }
            for platform, source in value.items()
            if isinstance(source, dict)
        ]
    elif isinstance(value, list):
        iterable = value
    else:
        iterable = []

    for item in iterable:
        if not isinstance(item, dict):
            continue
        platform = str(item.get('platform') or item.get('name') or '').strip()
        label = str(item.get('label') or item.get('source_label') or '').strip()
        url = str(item.get('url') or item.get('source_url') or '').strip()
        if platform and label and url:
            line = f'{platform} | {label} | {url}'
            if line not in lines:
                lines.append(line)
    return '\n'.join(lines)


def normalize_ai_platform_aliases(
    value: Any,
    platform_labels: list[str],
    *,
    country_code: str = '',
    google_gl: str = '',
    market_terms: list[str] | None = None,
) -> str:
    alias_map: dict[str, list[str]] = {}
    if isinstance(value, dict):
        for platform, aliases in value.items():
            normalized_platform = str(platform or '').strip()
            if not normalized_platform:
                continue
            alias_map[normalized_platform] = normalize_ai_string_list(aliases)
    elif isinstance(value, list):
        for item in value:
            if not isinstance(item, dict):
                continue
            platform = str(item.get('platform') or item.get('label') or item.get('name') or '').strip()
            if not platform:
                continue
            alias_map[platform] = normalize_ai_string_list(item.get('aliases') or item.get('terms'))
    for platform in platform_labels:
        semantic_aliases = build_semantic_platform_aliases(
            platform,
            country_code=country_code or 'global',
            google_gl=google_gl,
            market_terms=market_terms or [],
        )
        alias_map[platform] = unique_texts([platform, *(alias_map.get(platform) or []), *semantic_aliases])
    return format_platform_alias_text(alias_map, platform_labels)


def build_platform_alias_suggestion_messages(
    *,
    country_code: str,
    platforms: list[str],
    current_alias_text: str,
) -> list[dict[str, str]]:
    country = get_country_config(country_code)
    return [
        {
            'role': 'system',
            'content': (
                'You generate search aliases for ecommerce platforms. Return JSON only. '
                'Keep platform keys unchanged and provide practical local-language aliases. '
                'Do not add platforms that are not requested.'
            ),
        },
        {
            'role': 'user',
            'content': json.dumps(
                {
                    'country_code': country_code,
                    'country_label': country.get('label', country_code),
                    'platforms': platforms,
                    'current_alias_text': current_alias_text,
                    'expected_schema': {'aliases': {'Platform': ['alias1', 'alias2']}},
                },
                ensure_ascii=False,
            ),
        },
    ]

def suggest_platform_aliases_with_ai(form) -> dict[str, Any]:
    country_code = normalize_country_request(form.get('country_code'))
    api_settings = require_survey_api_settings_from_form(form)
    api_url = api_settings.get('survey_api_url') or ''
    api_key = api_settings.get('survey_api_key') or ''
    api_model = api_settings.get('survey_api_model') or ''

    existing_alias_map = parse_platform_alias_text(form.get('platform_aliases_text') or '')
    selected_known_platforms = [
        item.strip()
        for item in form.getlist('news_builtin_platforms')
        if item.strip()
    ]
    custom_platforms = parse_platform_text(form.get('news_custom_platforms') or '')
    target_platforms = unique_texts(selected_known_platforms + custom_platforms)
    if not target_platforms:
        target_platforms = xlsx_source_test.list_available_platform_labels(country_code)
    for platform in target_platforms:
        existing_alias_map.setdefault(platform, [platform])

    payload = xlsx_source_test.call_survey_filter_api(
        build_platform_alias_suggestion_messages(
            country_code=country_code,
            target_platforms=target_platforms,
            existing_alias_map=existing_alias_map,
        ),
        api_url,
        api_key,
        api_model,
    )
    persist_current_user_survey_model_selection(api_settings)
    if not isinstance(payload, dict):
        raise RuntimeError('AI returned an invalid JSON object.')

    suggested_alias_text = normalize_ai_platform_aliases(
        payload.get('platform_aliases') or payload.get('aliases') or payload,
        target_platforms,
        country_code=country_code,
        google_gl=str(get_country_config(country_code).get('google_news_gl') or '').upper(),
        market_terms=[str(item) for item in get_country_config(country_code).get('market_terms', []) if str(item).strip()],
    )
    suggested_alias_map = parse_platform_alias_text(suggested_alias_text)
    merged_alias_map: dict[str, list[str]] = {
        platform: unique_texts([platform, *aliases])
        for platform, aliases in existing_alias_map.items()
        if platform.strip()
    }
    for platform, aliases in suggested_alias_map.items():
        merged_alias_map[platform] = unique_texts([platform, *merged_alias_map.get(platform, []), *aliases])
    merged_alias_map = canonicalize_platform_alias_map(merged_alias_map, country_code)
    known_platforms = xlsx_source_test.list_available_platform_labels(country_code)
    next_text = format_platform_alias_text(merged_alias_map, unique_texts([*known_platforms, *target_platforms]))
    backup_platform_aliases_previous_value(country_code, next_text)
    save_country_config_patch(country_code, {'platform_search_term_overrides': merged_alias_map})

    return {
        'country_code': country_code,
        'platform_count': len(merged_alias_map),
        'optimized_platforms': target_platforms,
        'text': next_text,
        'api_url': api_url,
        'api_model': api_model,
    }


def brand_match_messages(
    *,
    country_code: str,
    input_brands: list[str],
    existing_brands: list[str],
) -> list[dict[str, str]]:
    country = get_country_config(country_code)
    return [
        {
            'role': 'system',
            'content': (
                'You validate ecommerce marketplace/platform brand names for a country. '
                'The user may enter a full brand name or alias that is not in the existing website list. '
                'Use your web-scale knowledge of real ecommerce platforms/marketplaces in the specified country. '
                'Return JSON only. If the input clearly refers to a real ecommerce marketplace/platform or shopping service '
                'that exists or operates in that country, return matched=true and the canonical public brand name. '
                'If it is not a real relevant brand/platform, or you are uncertain, return matched=false. '
                'Do not restrict answers to existing_brands; they are only provided to avoid duplicates and show current context.'
            ),
        },
        {
            'role': 'user',
            'content': json.dumps(
                {
                    'country_code': country_code,
                    'country_label': country.get('label', country_code),
                    'input_brands': input_brands,
                    'existing_brands': existing_brands,
                    'expected_schema': {
                        'items': [
                            {
                                'input': 'original user input',
                                'matched': True,
                                'brand': 'canonical public brand name or empty string',
                                'confidence': 0.0,
                                'reason': 'short reason in Chinese',
                                'suggestions': ['possible correct brand name 1', 'possible correct brand name 2'],
                            }
                        ]
                    },
                },
                ensure_ascii=False,
            ),
        },
    ]


def normalize_brand_match_payload(payload: Any, input_brands: list[str]) -> list[dict[str, Any]]:
    raw_items = []
    if isinstance(payload, dict):
        raw_items = payload.get('items') or payload.get('matches') or payload.get('results') or []
    if not isinstance(raw_items, list):
        raw_items = []
    by_input: dict[str, dict[str, Any]] = {}
    for item in raw_items:
        if not isinstance(item, dict):
            continue
        raw_input = xlsx_source_test.clean_text(item.get('input') or item.get('name') or item.get('alias'))
        if not raw_input:
            continue
        brand = xlsx_source_test.clean_text(item.get('brand') or item.get('canonical_brand') or item.get('matched_brand'))
        matched = bool(item.get('matched')) and bool(brand)
        suggestions = unique_texts(
            [
                xlsx_source_test.clean_text(value)
                for value in (item.get('suggestions') or item.get('possible_brands') or item.get('candidates') or [])
                if xlsx_source_test.clean_text(value)
            ]
        )[:5]
        try:
            confidence = float(item.get('confidence') or 0)
        except (TypeError, ValueError):
            confidence = 0.0
        by_input[raw_input.lower()] = {
            'input': raw_input,
            'matched': matched,
            'brand': brand if matched else '',
            'confidence': max(0.0, min(1.0, confidence)),
            'reason': xlsx_source_test.clean_text(item.get('reason') or ''),
            'suggestions': suggestions,
        }
    normalized: list[dict[str, Any]] = []
    for value in input_brands:
        item = by_input.get(value.lower())
        if item:
            item['input'] = value
            normalized.append(item)
        else:
            normalized.append({'input': value, 'matched': False, 'brand': '', 'confidence': 0.0, 'reason': '', 'suggestions': []})
    return normalized


def local_brand_alias_matches(input_brands: list[str], existing_brands: list[str]) -> dict[str, dict[str, Any]]:
    def key(value: str) -> str:
        return re.sub(r'[^a-z0-9]+', '', str(value or '').lower())

    matches: dict[str, dict[str, Any]] = {}
    brand_keys = [(brand, key(brand)) for brand in existing_brands if key(brand)]
    for raw in input_brands:
        raw_key = key(raw)
        if not raw_key:
            continue
        exact = next((brand for brand, brand_key in brand_keys if brand_key == raw_key), '')
        prefix = next(
            (
                brand
                for brand, brand_key in brand_keys
                if len(raw_key) >= 4 and (brand_key.startswith(raw_key) or raw_key.startswith(brand_key))
            ),
            '',
        )
        brand = exact or prefix
        if brand:
            matches[raw.lower()] = {
                'input': raw,
                'matched': True,
                'brand': brand,
                'confidence': 1.0 if exact else 0.86,
                'reason': '与已有品牌名称高度一致。',
                'suggestions': [],
            }
    return matches


def require_survey_api_settings_from_form(form) -> dict[str, str]:
    api_settings = extract_survey_api_settings_from_form(form)
    api_url = api_settings.get('survey_api_url') or ''
    api_model = api_settings.get('survey_api_model') or ''
    api_key = resolve_current_user_api_key_for_model(api_url, api_model, api_settings.get('survey_api_key')) if api_url and api_model else ''
    api_settings['survey_api_key'] = api_key
    if not api_url or not api_key or not api_model:
        raise RuntimeError('Please select an AI model and fill the API key first.')
    return api_settings


def persist_current_user_survey_model_selection(api_settings: dict[str, Any]) -> None:
    persist_current_user_survey_api_settings({
        **(api_settings or {}),
        'survey_api_key': '',
    })


def normalize_ai_text_block(value: Any) -> str:
    if isinstance(value, list):
        return '\n'.join(str(item or '').strip() for item in value if str(item or '').strip())
    return str(value or '').strip()


def survey_indicator_prompt_brief(country_code: str, limit: int = 80) -> list[dict[str, str]]:
    try:
        indicators = load_effective_survey_indicators(country_code)
    except Exception:
        return []
    rows: list[dict[str, str]] = []
    for indicator in indicators[:limit]:
        rows.append(
            {
                'dimension': indicator.dimension,
                'question_id': indicator.question_id,
                'prompt_en': indicator.prompt_en,
                'prompt_zh': indicator.prompt_zh,
            }
        )
    return rows


def build_keyword_suggestion_messages(
    *,
    country_code: str,
    related_keywords_text: str,
    report_keywords_text: str,
    mode: str,
) -> list[dict[str, str]]:
    country = get_country_config(country_code)
    return [
        {
            'role': 'system',
            'content': (
                'You optimize ecommerce news search keyword blocks. Return JSON only. '
                'Each keyword block should be one line and should improve recall while avoiding generic noise.'
            ),
        },
        {
            'role': 'user',
            'content': json.dumps(
                {
                    'country_code': country_code,
                    'country_label': country.get('label', country_code),
                    'mode': mode,
                    'related_news_search_keywords': related_keywords_text,
                    'report_search_keywords': report_keywords_text,
                    'expected_fields': ['related_news_search_keywords', 'report_search_keywords'],
                },
                ensure_ascii=False,
            ),
        },
    ]

def suggest_news_filter_keywords_with_ai(form) -> dict[str, Any]:
    country_code = normalize_country_request(form.get('country_code'))
    api_settings = require_survey_api_settings_from_form(form)
    related_keywords = (form.get('related_news_search_keywords') or '').strip()
    report_keywords = (form.get('report_search_keywords') or '').strip()
    if not related_keywords:
        related_keywords = xlsx_source_test.default_related_news_search_keywords_text(country_code)
    if not report_keywords:
        report_keywords = xlsx_source_test.default_report_search_keywords_text(country_code)

    payload = xlsx_source_test.call_survey_filter_api(
        build_keyword_suggestion_messages(
            country_code=country_code,
            related_news_keywords=related_keywords,
            report_keywords=report_keywords,
        ),
        api_settings['survey_api_url'],
        api_settings['survey_api_key'],
        api_settings['survey_api_model'],
    )
    persist_current_user_survey_model_selection(api_settings)
    if not isinstance(payload, dict):
        raise RuntimeError('AI returned an invalid JSON object.')

    suggested_related = normalize_ai_text_block(
        payload.get('related_news_search_keywords')
        or payload.get('promo_search_keywords')
        or payload.get('related_keywords')
    )
    suggested_report = normalize_ai_text_block(
        payload.get('report_search_keywords')
        or payload.get('report_keywords')
    )
    if not suggested_related or not suggested_report:
        raise RuntimeError('AI did not return related_news_search_keywords and report_search_keywords.')

    related_auto_split_count = xlsx_source_test.keyword_auto_split_count(suggested_related)
    report_auto_split_count = xlsx_source_test.keyword_auto_split_count(suggested_report)
    suggested_related = xlsx_source_test.normalize_keyword_blocks_for_storage(suggested_related)
    suggested_report = xlsx_source_test.normalize_keyword_blocks_for_storage(suggested_report)

    existing_state = read_current_user_country_settings(country_code).get('news_filter_state')
    news_filter_state = build_news_filter_state(existing_state if isinstance(existing_state, dict) else None, country_code=country_code)
    news_filter_state['related_news_search_keywords'] = suggested_related
    news_filter_state['report_search_keywords'] = suggested_report
    news_filter_state = build_news_filter_state(news_filter_state, country_code=country_code)
    persist_app_settings(country_code=country_code, news_filter_state=news_filter_state)
    related_block_count = len(xlsx_source_test.normalize_related_news_search_keyword_blocks(
        news_filter_state['related_news_search_keywords'],
        country_code,
        xlsx_source_test.DEFAULT_RECALL_MODE,
    ))
    default_related_block_count = len(xlsx_source_test.normalize_related_news_search_keyword_blocks('', country_code, xlsx_source_test.DEFAULT_RECALL_MODE))
    keyword_warning = ''
    if related_block_count < max(1, default_related_block_count // 2):
        keyword_warning = 'Keyword block count is low and may reduce recall.'
    return {
        'country_code': country_code,
        'related_news_search_keywords': news_filter_state['related_news_search_keywords'],
        'report_search_keywords': news_filter_state['report_search_keywords'],
        'related_news_keyword_auto_split_count': related_auto_split_count,
        'report_keyword_auto_split_count': report_auto_split_count,
        'related_news_search_keyword_block_count': related_block_count,
        'keyword_warning': keyword_warning,
        'api_url': api_settings['survey_api_url'],
        'api_model': api_settings['survey_api_model'],
    }


def build_survey_prompt_suggestion_messages(
    *,
    country_code: str,
    current_prompt: str,
) -> list[dict[str, str]]:
    country = get_country_config(country_code)
    return [
        {
            'role': 'system',
            'content': (
                'You improve an AI survey-filter prompt for ecommerce market news. Return JSON only. '
                'The prompt should keep relevant platform, NPS, consumer perception, regulation, service, trend, and industry-impact news.'
            ),
        },
        {
            'role': 'user',
            'content': json.dumps(
                {
                    'country_code': country_code,
                    'country_label': country.get('label', country_code),
                    'current_prompt': current_prompt,
                    'expected_field': 'survey_system_prompt',
                },
                ensure_ascii=False,
            ),
        },
    ]

def suggest_news_filter_survey_prompt_with_ai(form) -> dict[str, Any]:
    country_code = normalize_country_request(form.get('country_code'))
    api_settings = require_survey_api_settings_from_form(form)
    current_prompt = (form.get('survey_system_prompt') or '').strip() or xlsx_source_test.default_survey_ai_system_prompt(country_code)

    payload = xlsx_source_test.call_survey_filter_api(
        build_survey_prompt_suggestion_messages(
            country_code=country_code,
            current_prompt=current_prompt,
        ),
        api_settings['survey_api_url'],
        api_settings['survey_api_key'],
        api_settings['survey_api_model'],
    )
    persist_current_user_survey_model_selection(api_settings)
    if not isinstance(payload, dict):
        raise RuntimeError('AI returned an invalid JSON object.')
    suggested_prompt = str(
        payload.get('survey_system_prompt')
        or payload.get('system_prompt')
        or payload.get('prompt')
        or ''
    ).strip()
    if not suggested_prompt:
        raise RuntimeError('AI did not return survey_system_prompt.')

    existing_state = read_current_user_country_settings(country_code).get('news_filter_state')
    news_filter_state = build_news_filter_state(existing_state if isinstance(existing_state, dict) else None, country_code=country_code)
    news_filter_state['survey_system_prompt'] = suggested_prompt
    news_filter_state = build_news_filter_state(news_filter_state, country_code=country_code)
    persist_app_settings(country_code=country_code, news_filter_state=news_filter_state)
    return {
        'country_code': country_code,
        'survey_system_prompt': news_filter_state['survey_system_prompt'],
        'survey_system_prompt_source': news_filter_state['survey_system_prompt_source'],
        'survey_system_prompt_source_label': news_filter_state['survey_system_prompt_source_label'],
        'api_url': api_settings['survey_api_url'],
        'api_model': api_settings['survey_api_model'],
    }


def default_country_ai_prompt_text() -> str:
    return (
        'You are helping configure a market news crawler country profile. '
        'Return JSON only. Include country_code, country_label, google_news_gl, '
        'market_terms, default_platforms, platform_aliases, related_news_keywords, '
        'report_keywords, official_sources, and survey_prompt when useful.'
    )

def build_country_suggestion_messages(country_name: str, form) -> list[dict[str, str]]:
    return [
        {
            'role': 'system',
            'content': (
                'You help configure a country for an ecommerce news crawler. Return JSON only. '
                'Use concise country settings, market terms, platform labels, aliases, and search keyword blocks.'
            ),
        },
        {
            'role': 'user',
            'content': json.dumps(
                {
                    'country_name': country_name,
                    'existing_form': {key: form.get(key) for key in form.keys()},
                    'expected_fields': [
                        'country_code', 'country_label', 'consumer_label', 'market_label',
                        'google_news_hl', 'google_news_gl', 'google_news_ceid', 'bing_news_market',
                        'market_terms', 'platform_labels', 'platform_aliases',
                        'promo_search_keywords', 'report_search_keywords', 'official_sources',
                    ],
                },
                ensure_ascii=False,
            ),
        },
    ]

def suggest_country_form_fields_with_ai(form) -> dict[str, Any]:
    country_name = (form.get('country_label') or form.get('country_name') or '').strip()
    if not country_name:
        raise RuntimeError('Please enter a country name first.')

    api_settings = require_survey_api_settings_from_form(form)
    api_url = api_settings.get('survey_api_url') or ''
    api_key = api_settings.get('survey_api_key') or ''
    api_model = api_settings.get('survey_api_model') or ''

    payload = xlsx_source_test.call_survey_filter_api(
        build_country_suggestion_messages(country_name, form),
        api_url,
        api_key,
        api_model,
    )
    persist_current_user_survey_model_selection({
        'survey_api_url': api_url,
        'survey_api_key': api_key,
        'survey_api_model': api_model,
    })
    if not isinstance(payload, dict):
        raise RuntimeError('AI returned an invalid JSON object.')

    return {
        'country_code': str(payload.get('country_code') or form.get('country_code') or '').strip(),
        'country_label': str(payload.get('country_label') or country_name).strip(),
        'consumer_label': str(payload.get('consumer_label') or '').strip(),
        'market_label': str(payload.get('market_label') or country_name).strip(),
        'google_news_hl': str(payload.get('google_news_hl') or '').strip(),
        'google_news_gl': str(payload.get('google_news_gl') or '').strip(),
        'google_news_ceid': str(payload.get('google_news_ceid') or '').strip(),
        'bing_news_market': str(payload.get('bing_news_market') or '').strip(),
        'market_terms': normalize_ai_string_list(payload.get('market_terms')),
        'platform_labels': normalize_ai_string_list(payload.get('platform_labels') or payload.get('default_platforms')),
        'platform_aliases': normalize_ai_text_block(payload.get('platform_aliases') or payload.get('aliases')),
        'promo_search_keywords': normalize_ai_text_block(payload.get('promo_search_keywords') or payload.get('related_news_keywords')),
        'report_search_keywords': normalize_ai_text_block(payload.get('report_search_keywords') or payload.get('report_keywords')),
        'official_sources': normalize_ai_official_sources(payload.get('official_sources')),
        'survey_prompt': str(payload.get('survey_prompt') or payload.get('survey_system_prompt') or '').strip(),
        'api_url': api_url,
        'api_model': api_model,
    }

def build_news_platform_ui_state(
    platforms_text: str | None = None,
    country_code: str = DEFAULT_COUNTRY_CODE,
    *,
    include_added_platforms: bool = True,
    include_custom_platforms: bool = True,
) -> dict[str, Any]:
    known_platforms = xlsx_source_test.list_available_platform_labels(country_code)
    builtin_config = COUNTRY_CONFIGS.get(normalize_country_code(country_code))
    if builtin_config is None:
        default_platforms = known_platforms.copy()
    else:
        builtin_platforms = [
            str(item)
            for item in (builtin_config.get('available_platform_labels') or [])
            if str(item).strip()
        ]
        default_platforms = builtin_platforms or [
            xlsx_source_test.display_platform_label(platform, country_code)
            for platform in xlsx_source_test.DISPLAY_TO_SOURCE_PLATFORM.values()
        ]
    default_platform_set = {platform.strip().lower() for platform in default_platforms}
    added_platforms = [
        platform
        for platform in known_platforms
        if platform.strip().lower() not in default_platform_set
    ]
    if not include_added_platforms:
        added_platforms = []
    default_platforms = [
        platform
        for platform in default_platforms
        if platform in known_platforms
    ]
    if platforms_text is None:
        return {
            'known_platforms': known_platforms,
            'default_platforms': default_platforms,
            'added_platforms': added_platforms,
            'selected_known_platforms': known_platforms,
            'custom_platforms': [],
            'custom_platforms_text': '',
        }

    selected_known, custom_platforms = split_news_platforms_for_country(platforms_text, country_code)
    if not include_custom_platforms:
        custom_platforms = []

    return {
        'known_platforms': known_platforms,
        'default_platforms': default_platforms,
        'added_platforms': added_platforms,
        'selected_known_platforms': selected_known,
        'custom_platforms': custom_platforms,
        'custom_platforms_text': '\n'.join(custom_platforms),
    }


UI_PLATFORM_DISPLAY_OVERRIDES = {
    'amazon': 'Amazon',
    'ebay': 'eBay',
    'ebay.de': 'eBay',
    'ig': 'Instagram',
    'instagram': 'Instagram',
    'mediamarkt': 'MediaMarkt',
    'mediamarkt / saturn': 'MediaMarkt / Saturn',
    'mediamarktsaturn': 'MediaMarkt / Saturn',
    'otto': 'Otto',
    'otto.de': 'Otto',
    'saturn': 'Saturn',
    'shein': 'SHEIN',
    'temu': 'TEMU',
    'tts': 'TikTok Shop',
    'tiktok shop': 'TikTok Shop',
    'zalando': 'Zalando',
}


def user_platform_display_label(platform: str) -> str:
    text = str(platform or '').strip()
    if not text:
        return ''
    pieces = re.split(r'(\s*(?:\||,|/|、|，)\s*)', text)
    display_parts: list[str] = []
    for piece in pieces:
        if not piece:
            continue
        if re.fullmatch(r'\s*(?:\||,|/|、|，)\s*', piece):
            display_parts.append(piece)
            continue
        token = piece.strip()
        mapped = UI_PLATFORM_DISPLAY_OVERRIDES.get(token.lower())
        display_parts.append(piece.replace(token, mapped) if mapped else piece)
    return ''.join(display_parts).strip()


def user_platform_display_labels(platforms: list[str]) -> dict[str, str]:
    return {platform: user_platform_display_label(platform) for platform in platforms}


def ecommerce_nps_default_platform_options(country_code: str) -> list[dict[str, str]]:
    normalized_country = normalize_country_request(country_code)
    try:
        ui_state = build_news_platform_ui_state(
            None,
            normalized_country,
            include_added_platforms=False,
            include_custom_platforms=False,
        )
        platforms = ui_state.get('default_platforms') or []
        labels = user_platform_display_labels(ui_state.get('known_platforms') or [])
        return [
            {'value': str(platform), 'label': labels.get(platform, platform)}
            for platform in platforms
        ]
    except Exception:
        return []


def configured_preset_payload(country_code: str, preset_type: str) -> dict[str, Any]:
    config = get_country_config(country_code)
    preset_defaults = config.get('preset_defaults')
    if isinstance(preset_defaults, dict):
        payload = preset_defaults.get(normalize_brand_preset_type(preset_type))
        if isinstance(payload, dict):
            return payload
    return {}


def platform_options_from_values(values: Any) -> list[dict[str, str]]:
    if not isinstance(values, list):
        return []
    options: list[dict[str, str]] = []
    seen: set[str] = set()
    for item in values:
        if isinstance(item, dict):
            value = str(item.get('value') or item.get('label') or '').strip()
            label = str(item.get('label') or value).strip()
        else:
            value = str(item or '').strip()
            label = user_platform_display_label(value)
        if not value or value.lower() in seen:
            continue
        seen.add(value.lower())
        options.append({'value': value, 'label': label or value})
    return options


WORLDFIRST_DEFAULT_PLATFORM_OPTIONS = [
    {'value': 'WorldFirst', 'label': 'WorldFirst'},
    {'value': 'Payoneer', 'label': 'Payoneer'},
    {'value': 'Wise Business', 'label': 'Wise Business'},
    {'value': 'Pingpong', 'label': 'Pingpong'},
    {'value': 'Xtransfer', 'label': 'Xtransfer'},
    {'value': 'Lianlian', 'label': 'Lianlian'},
    {'value': 'Airwallex', 'label': 'Airwallex'},
    {'value': 'Revolut Business', 'label': 'Revolut Business'},
    {'value': 'OFX', 'label': 'OFX'},
    {'value': 'Monzo', 'label': 'Monzo'},
    {'value': 'ebury', 'label': 'ebury'},
    {'value': 'Aspire', 'label': 'Aspire'},
    {'value': 'Corpay', 'label': 'Corpay'},
    {'value': 'Cenoa', 'label': 'Cenoa'},
]


def default_platform_options_for_preset(country_code: str, preset_type: str = 'ecommerce_nps') -> list[dict[str, str]]:
    normalized_country = normalize_country_request(country_code)
    normalized_preset = normalize_brand_preset_type(preset_type)
    preset_payload = configured_preset_payload(normalized_country, normalized_preset)
    configured_platforms = platform_options_from_values(
        preset_payload.get('default_brands')
        or preset_payload.get('platforms')
        or preset_payload.get('brands')
    )
    if configured_platforms:
        return configured_platforms
    if normalized_preset == 'worldfirst':
        return deepcopy(WORLDFIRST_DEFAULT_PLATFORM_OPTIONS)
    if normalized_preset == 'ecommerce_nps':
        return deepcopy(ecommerce_nps_default_platform_options(normalized_country))
    return []


def create_task_country_platforms_payload() -> dict[str, list[dict[str, str]]]:
    payload: dict[str, list[dict[str, str]]] = {}
    for country_code, _label in country_options():
        payload[country_code] = default_platform_options_for_preset(country_code, 'ecommerce_nps')
    return payload


def create_task_country_preset_defaults_payload(*, include_mapping: bool = True) -> dict[str, dict[str, dict[str, Any]]]:
    # include_mapping=False 只带平台列表：首页用这个（含映射时有近 800 KB），映射部分由页面加载完后再取
    payload: dict[str, dict[str, dict[str, Any]]] = {}
    for country_code, _label in country_options():
        country_payload: dict[str, dict[str, Any]] = {}
        for preset_type in sorted(BRAND_PRESET_TYPES):
            entry: dict[str, Any] = {'platforms': default_platform_options_for_preset(country_code, preset_type)}
            if include_mapping:
                mapping_config = default_task_mapping_config(country_code, preset_type)
                entry['mapping_config'] = deepcopy(mapping_config)
                entry['mapping_visual_state'] = build_survey_mapping_visual_state(country_code, mapping_config=mapping_config)
            country_payload[preset_type] = entry
        payload[country_code] = country_payload
    return payload


def platform_display_options(platforms: list[str]) -> list[dict[str, str]]:
    return [
        {'value': str(platform), 'label': user_platform_display_label(str(platform))}
        for platform in platforms
    ]


COUNTRY_MAPPING_ABBREVIATIONS = {
    'japan': 'JP',
    'france': 'FR',
    'germany': 'DE',
    'italy': 'IT',
    'gb': 'UK',
    'us': 'US',
    'br': 'BR',
    'mx': 'MX',
    'es': 'ES',
}


COUNTRY_MAPPING_ENGLISH_NAMES = {
    'japan': 'Japan',
    'france': 'France',
    'germany': 'Germany',
    'italy': 'Italy',
    'gb': 'United Kingdom',
    'us': 'United States',
    'br': 'Brazil',
    'mx': 'Mexico',
    'es': 'Spain',
}


def mapping_country_title(country_code: str) -> dict[str, str]:
    config = get_country_config(country_code)
    normalized_code = normalize_country_request(country_code)
    full_name = COUNTRY_MAPPING_ENGLISH_NAMES.get(normalized_code) or str(config.get('label') or normalized_code).strip() or normalized_code.upper()
    abbreviation = COUNTRY_MAPPING_ABBREVIATIONS.get(normalized_code)
    if not abbreviation:
        abbreviation = str(config.get('google_news_gl') or normalized_code).strip().upper()
    return {'full_name': full_name, 'abbreviation': abbreviation, 'text': f'{full_name}({abbreviation})'}


def mapping_indicator_text_parts(text: str) -> list[dict[str, Any]]:
    parts: list[dict[str, Any]] = []
    for part in re.split(r'(\[平台\]|\[platform\]|\[Platform\])', str(text or '')):
        if not part:
            continue
        if part.lower() in {'[平台]', '[platform]'}:
            parts.append({'text': '[Platform]', 'is_platform': True})
        else:
            parts.append({'text': part, 'is_platform': False})
    return parts


def build_survey_mapping_visual_state(country_code: str = DEFAULT_COUNTRY_CODE, mapping_config: dict[str, Any] | None = None) -> dict[str, Any]:
    if mapping_config:
        extra_records = normalize_extra_mapping_records_payload(mapping_config.get('records') or [])
        disabled_ids = {
            normalized
            for value in (mapping_config.get('disabled_survey_question_ids') or [])
            if (normalized := xlsx_source_test.normalize_question_id(str(value or '')).lower())
        }
        custom_dimensions = [
            dimension
            for value in (mapping_config.get('custom_mapping_dimensions') or [])
            if (dimension := xlsx_source_test.normalize_survey_dimension(value))
        ]
        all_indicators = extra_records_to_survey_indicators(extra_records)
    else:
        try:
            default_indicators = load_default_survey_indicators(country_code)
        except Exception:
            default_indicators = []
        extra_records = read_extra_mapping_records(country_code)
        disabled_ids = disabled_survey_question_ids(country_code)
        custom_dimensions = custom_mapping_dimensions(country_code)
        all_indicators = ordered_survey_indicators_with_extra_records(default_indicators, extra_records)
    indicators = [
        item
        for item in all_indicators
        if xlsx_source_test.normalize_question_id(getattr(item, 'question_id', '') or '').lower() not in disabled_ids
    ]
    grouped = xlsx_source_test.group_survey_indicators_by_dimension(indicators)
    total_count = len(indicators)
    max_count = max((len(items) for items in grouped.values()), default=0)
    dimensions: list[dict[str, Any]] = []
    dimension_names = list(grouped)
    for dimension in custom_dimensions:
        if not mapping_config and dimension not in dimension_names:
            dimension_names.append(dimension)
    for dimension in dimension_names:
        items = grouped.get(dimension, [])
        indicator_items = []
        for item in items:
            prompt = str(getattr(item, 'prompt_en', '') or getattr(item, 'prompt_zh', '') or '').strip()
            question_id = str(getattr(item, 'question_id', '') or '').strip()
            if question_id or prompt:
                indicator_items.append({
                    'question_id': question_id,
                    'text': prompt,
                    'parts': mapping_indicator_text_parts(prompt),
                    'source': 'uploaded' if mapping_config else 'default',
                })
        dimensions.append(
            {
                'name': dimension,
                'count': len(items),
                'percent': int(round((len(items) / max_count) * 100)) if max_count else 0,
                'examples': indicator_items[:3],
                'indicators': indicator_items,
            }
        )
    return {
        'indicator_count': total_count,
        'dimension_count': len(dimensions),
        'dimensions': dimensions,
    }


def build_extra_mapping_template_excel() -> io.BytesIO:
    import zipfile
    import xml.etree.ElementTree as ET
    from xml.sax.saxutils import escape
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = 'mapping_template'
    headers = [
        '一级指标（选填）\nPrimary Metric (Optional)',
        '题号（选填）\nQuestion ID (Optional)',
        '二级指标（必填）\nSecondary Metric (Required)',
    ]
    worksheet.append(headers)
    worksheet.freeze_panes = 'A2'

    header_fill = PatternFill('solid', fgColor='D9DDE2')
    border_side = Side(style='thin', color='D9D9D9')
    cell_border = Border(left=border_side, right=border_side, top=border_side, bottom=border_side)
    for cell in worksheet[1]:
        cell.font = Font(bold=True, color='111111')
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
        cell.border = cell_border

    worksheet.column_dimensions['A'].width = 28
    worksheet.column_dimensions['B'].width = 24
    worksheet.column_dimensions['C'].width = 80
    for column_letter in ['H', 'I', 'J', 'K', 'L', 'M', 'N']:
        worksheet.column_dimensions[column_letter].width = 14
    worksheet.row_dimensions[1].height = 42

    output = io.BytesIO()
    workbook.save(output)
    output.seek(0)

    note_items = [
        '1. 二级指标（必填），支持录入中、英、日、法、德、西等多语言指标描述。',
        '2. 填写完模板后 → 保存模板 → 回到网站 → 点击页面「上传映射模板」按钮 → 提交文件。',
        '3. 上传生效后，上传文件内的全部映射指标将作为本次任务的完整有效配置参与后续新闻核查流程。',
        '',
        '1. Secondary Metric (required) supports descriptions in Chinese, English, Japanese, French, German, Spanish, and other languages.',
        '2. After completing the template, save it, return to the website, click "Upload Template", and submit the file.',
        '3. After upload, all mapping indicators in the uploaded file will be used as the complete effective configuration for this task.',
    ]
    body_paragraphs = ''.join(
        '<a:p><a:r><a:rPr lang="zh-CN" sz="1200"><a:latin typeface="Microsoft YaHei"/></a:rPr>'
        f'<a:t>{escape(item)}</a:t></a:r></a:p>'
        for item in note_items
    )
    drawing_xml = f'''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<xdr:wsDr xmlns:xdr="http://schemas.openxmlformats.org/drawingml/2006/spreadsheetDrawing" xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">
  <xdr:twoCellAnchor editAs="oneCell">
    <xdr:from><xdr:col>6</xdr:col><xdr:colOff>0</xdr:colOff><xdr:row>3</xdr:row><xdr:rowOff>0</xdr:rowOff></xdr:from>
    <xdr:to><xdr:col>19</xdr:col><xdr:colOff>0</xdr:colOff><xdr:row>16</xdr:row><xdr:rowOff>0</xdr:rowOff></xdr:to>
    <xdr:sp macro="" textlink="">
      <xdr:nvSpPr><xdr:cNvPr id="2" name="备注文本框"/><xdr:cNvSpPr txBox="1"/></xdr:nvSpPr>
      <xdr:spPr>
        <a:prstGeom prst="rect"><a:avLst/></a:prstGeom>
        <a:solidFill><a:srgbClr val="F7FAFA"/></a:solidFill>
        <a:ln w="12700"><a:solidFill><a:srgbClr val="7FA39E"/></a:solidFill></a:ln>
      </xdr:spPr>
      <xdr:txBody>
        <a:bodyPr wrap="square" lIns="36576" tIns="36576" rIns="36576" bIns="36576"/>
        <a:lstStyle/>
        <a:p><a:pPr algn="ctr"/><a:r><a:rPr lang="zh-CN" b="1" sz="2400"><a:latin typeface="Microsoft YaHei"/></a:rPr><a:t>备注 / Notes</a:t></a:r></a:p>
        {body_paragraphs}
      </xdr:txBody>
    </xdr:sp>
    <xdr:clientData/>
  </xdr:twoCellAnchor>
</xdr:wsDr>'''

    spreadsheet_ns = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'
    relationships_ns = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
    content_types_ns = 'http://schemas.openxmlformats.org/package/2006/content-types'
    ET.register_namespace('', spreadsheet_ns)
    ET.register_namespace('r', relationships_ns)
    ET.register_namespace('ct', content_types_ns)

    patched = io.BytesIO()
    with zipfile.ZipFile(output, 'r') as source_zip, zipfile.ZipFile(patched, 'w', zipfile.ZIP_DEFLATED) as target_zip:
        for item in source_zip.infolist():
            data = source_zip.read(item.filename)
            if item.filename == 'xl/worksheets/sheet1.xml':
                root = ET.fromstring(data)
                ET.SubElement(root, f'{{{spreadsheet_ns}}}drawing', {f'{{{relationships_ns}}}id': 'rId1'})
                data = ET.tostring(root, encoding='utf-8', xml_declaration=True)
            elif item.filename == '[Content_Types].xml':
                root = ET.fromstring(data)
                ET.SubElement(root, f'{{{content_types_ns}}}Override', {
                    'PartName': '/xl/drawings/drawing1.xml',
                    'ContentType': 'application/vnd.openxmlformats-officedocument.drawing+xml',
                })
                data = ET.tostring(root, encoding='utf-8', xml_declaration=True)
            target_zip.writestr(item, data)
        target_zip.writestr('xl/worksheets/_rels/sheet1.xml.rels', '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/drawing" Target="../drawings/drawing1.xml"/>
</Relationships>''')
        target_zip.writestr('xl/drawings/drawing1.xml', drawing_xml)
    patched.seek(0)
    return patched


def parse_extra_mapping_template_upload(file_storage: Any) -> list[str]:
    file_storage.stream.seek(0)
    workbook = load_workbook(file_storage.stream, data_only=True)
    indicators: list[str] = []
    seen: set[str] = set()
    for worksheet in workbook.worksheets:
        for row_index in range(2, worksheet.max_row + 1):
            values = [
                xlsx_source_test.clean_text(worksheet.cell(row_index, column_index).value)
                for column_index in (1, 2, 3)
            ]
            text = values[2] or values[0]
            if not text or text in seen:
                continue
            seen.add(text)
            indicators.append(text)
    return indicators


def parse_full_mapping_template_upload(file_storage: Any) -> list[dict[str, str]]:
    file_storage.stream.seek(0)
    workbook = load_workbook(file_storage.stream, data_only=True)
    records: list[dict[str, str]] = []
    seen_rows: set[tuple[str, str, str]] = set()

    def normalized_header(value: Any) -> str:
        return re.sub(r'[\s_()（）:：\-]+', '', xlsx_source_test.clean_text(value).lower())

    def header_kind(value: Any) -> str:
        header = normalized_header(value)
        if not header:
            return ''
        if 'secondarymetric' in header or '二级指标' in header or '二級指標' in header:
            return 'text'
        if 'questionid' in header or '题号' in header or '題號' in header:
            return 'question_id'
        if 'primarymetric' in header or '一级指标' in header or '一級指標' in header:
            return 'dimension'
        return ''

    for worksheet in workbook.worksheets:
        header_map: dict[str, int] = {}
        for column_index in range(1, worksheet.max_column + 1):
            kind = header_kind(worksheet.cell(1, column_index).value)
            if kind and kind not in header_map:
                header_map[kind] = column_index
        if 'text' not in header_map:
            continue
        dimension_column = header_map.get('dimension')
        question_column = header_map.get('question_id')
        text_column = header_map['text']
        merged_dimension_values: dict[int, str] = {}
        if dimension_column:
            for merged_range in worksheet.merged_cells.ranges:
                if merged_range.min_col <= dimension_column <= merged_range.max_col:
                    top_value = xlsx_source_test.clean_text(worksheet.cell(merged_range.min_row, dimension_column).value)
                    if not top_value:
                        continue
                    for merged_row in range(max(2, merged_range.min_row), merged_range.max_row + 1):
                        merged_dimension_values[merged_row] = top_value
        for row_index in range(2, worksheet.max_row + 1):
            dimension = xlsx_source_test.clean_text(worksheet.cell(row_index, dimension_column).value) if dimension_column else ''
            if not dimension:
                dimension = merged_dimension_values.get(row_index, '')
            question_id = xlsx_source_test.clean_text(worksheet.cell(row_index, question_column).value) if question_column else ''
            text = xlsx_source_test.clean_text(worksheet.cell(row_index, text_column).value)
            if not any([dimension, question_id, text]):
                continue
            if not text:
                raise ValueError(f'Excel 第 {row_index} 行缺少二级指标。')
            question_key = question_id.strip().lower()
            row_key = (dimension.strip().lower(), question_key, text.strip().lower())
            if row_key in seen_rows:
                continue
            seen_rows.add(row_key)
            records.append({
                'dimension': dimension,
                'question_id': question_id,
                'text': text,
                'source': 'batch',
            })
    if not records:
        raise ValueError('未找到“二级指标 / Secondary Metric”表头或可解析数据。')
    return records


def task_mapping_config_from_complete_records(country_code: str, records: list[dict[str, str]]) -> dict[str, Any]:
    normalized_country = normalize_country_request(country_code)
    normalized_records = normalize_extra_mapping_records_payload(records)
    custom_dimensions = [
        dimension
        for record in normalized_records
        if (dimension := xlsx_source_test.normalize_survey_dimension(record.get('dimension') or ''))
    ]
    return task_mapping_config_from_records(normalized_country, normalized_records, [], custom_dimensions)


def default_mapping_records_from_indicators(country_code: str, indicators: list[xlsx_source_test.SurveyIndicator]) -> dict[str, Any]:
    records = [
        {
            'dimension': xlsx_source_test.normalize_survey_dimension(getattr(item, 'dimension', '') or ''),
            'question_id': xlsx_source_test.normalize_question_id(getattr(item, 'question_id', '') or ''),
            'text': xlsx_source_test.clean_text(getattr(item, 'prompt_en', '') or getattr(item, 'prompt_zh', '') or ''),
            'source': 'default',
        }
        for item in indicators
        if xlsx_source_test.clean_text(getattr(item, 'prompt_en', '') or getattr(item, 'prompt_zh', '') or '')
    ]
    return task_mapping_config_from_records(country_code, records, [], [])


def configured_preset_mapping_config(country_code: str, preset_type: str) -> dict[str, Any] | None:
    normalized_country = normalize_country_request(country_code)
    preset_payload = configured_preset_payload(normalized_country, preset_type)
    if not preset_payload:
        return None
    for records_key in ('default_mapping', 'mapping', 'records'):
        # An empty list means "no preset-specific mapping": fall through to the
        # survey-sheet defaults instead of handing the user an empty mapping.
        if preset_payload.get(records_key):
            return task_mapping_config_from_records(
                normalized_country,
                preset_payload.get(records_key) or [],
                preset_payload.get('disabled_survey_question_ids') or [],
                preset_payload.get('custom_mapping_dimensions') or [],
            )
    for path_key in ('mapping_xlsx_path', 'xlsx_path', 'source_survey_path'):
        raw_path = xlsx_source_test.clean_text(preset_payload.get(path_key) or '')
        if not raw_path:
            continue
        try:
            indicators = load_survey_indicators_cached(runtime_paths.runtime_project_path(raw_path, copy_from_template=True))
        except Exception:
            indicators = []
        return default_mapping_records_from_indicators(normalized_country, indicators)
    return None


def ecommerce_bht_mapping_xlsx_path(country_code: str) -> Path | None:
    normalized_country = normalize_country_request(country_code)
    config = get_country_config(normalized_country)
    for key in ('ecommerce_bht_xlsx_path', 'bht_xlsx_path'):
        raw_path = xlsx_source_test.clean_text(config.get(key) or '')
        if raw_path:
            return runtime_paths.runtime_project_path(raw_path, copy_from_template=True)
    candidate = runtime_paths.runtime_project_path(
        f'country_data/{normalized_country}/source_survey_bht.xlsx',
        copy_from_template=True,
    )
    return candidate if candidate.exists() else None


def default_task_mapping_config(country_code: str, preset_type: str = 'ecommerce_nps') -> dict[str, Any]:
    normalized_country = normalize_country_request(country_code)
    normalized_preset = normalize_brand_preset_type(preset_type)
    configured_mapping = configured_preset_mapping_config(normalized_country, normalized_preset)
    if configured_mapping is not None:
        return configured_mapping
    if normalized_preset == 'worldfirst':
        return task_mapping_config_from_records(normalized_country, [], [], [])
    if normalized_preset == 'ecommerce_bht':
        bht_path = ecommerce_bht_mapping_xlsx_path(normalized_country)
        if not bht_path:
            return task_mapping_config_from_records(normalized_country, [], [], [])
        try:
            return default_mapping_records_from_indicators(
                normalized_country,
                load_survey_indicators_cached(bht_path),
            )
        except Exception:
            return task_mapping_config_from_records(normalized_country, [], [], [])
    try:
        default_indicators = load_default_survey_indicators(normalized_country)
    except Exception:
        default_indicators = []
    return default_mapping_records_from_indicators(normalized_country, default_indicators)


def extra_mapping_records_path(country_code: str) -> Path:
    normalized = normalize_country_request(country_code)
    return EXTRA_MAPPING_DIR / f'{normalized}_extra_mapping_indicators.json'


def read_extra_mapping_records_from_path(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except Exception:
        return []
    records = data.get('items') if isinstance(data, dict) else data
    if not isinstance(records, list):
        return []
    normalized: list[dict[str, str]] = []
    seen_rows: set[tuple[str, str, str]] = set()
    for record in records:
        if not isinstance(record, dict):
            continue
        dimension = xlsx_source_test.clean_text(record.get('dimension'))
        question_id = xlsx_source_test.normalize_question_id(record.get('question_id') or '')
        text = xlsx_source_test.clean_text(record.get('text') or record.get('prompt_zh') or record.get('prompt_en'))
        if not text:
            continue
        row_key = (dimension.strip().lower(), question_id.strip().lower(), text.strip().lower())
        if row_key in seen_rows:
            continue
        seen_rows.add(row_key)
        raw_source = xlsx_source_test.clean_text(record.get('source') or record.get('origin') or '').lower()
        if raw_source in {'single', 'manual', 'web'}:
            source = 'single'
        elif raw_source in {'batch', 'template', 'upload'}:
            source = 'batch'
        elif raw_source in {'edited', 'edit', 'override'}:
            source = 'edited'
        else:
            source = ''
        item = {'dimension': dimension, 'question_id': question_id, 'text': text}
        if source:
            item['source'] = source
        after_question_id = xlsx_source_test.normalize_question_id(record.get('after_question_id') or '')
        after_dimension = xlsx_source_test.normalize_survey_dimension(record.get('after_dimension') or '')
        if after_question_id:
            item['after_question_id'] = after_question_id
        if after_dimension:
            item['after_dimension'] = after_dimension
        normalized.append(item)
    return normalized


def normalize_extra_mapping_records_payload(records: Any) -> list[dict[str, str]]:
    if not isinstance(records, list):
        return []
    normalized: list[dict[str, str]] = []
    seen_rows: set[tuple[str, str, str]] = set()
    for record in records:
        if not isinstance(record, dict):
            continue
        dimension = xlsx_source_test.clean_text(record.get('dimension'))
        question_id = xlsx_source_test.normalize_question_id(record.get('question_id') or '')
        text = xlsx_source_test.clean_text(record.get('text') or record.get('prompt_zh') or record.get('prompt_en'))
        if not text:
            continue
        row_key = (dimension.strip().lower(), question_id.strip().lower(), text.strip().lower())
        if row_key in seen_rows:
            continue
        seen_rows.add(row_key)
        item = {'dimension': dimension, 'question_id': question_id, 'text': text}
        for key in ('source', 'after_question_id', 'after_dimension'):
            value = xlsx_source_test.clean_text(record.get(key) or '')
            if value:
                item[key] = value
        normalized.append(item)
    return normalized


def task_mapping_config_from_records(country_code: str, records: Any, disabled_ids: Any = None, custom_dimensions: Any = None) -> dict[str, Any]:
    normalized_country = normalize_country_request(country_code)
    normalized_records = normalize_extra_mapping_records_payload(records)
    disabled = sorted({
        question_id
        for value in (disabled_ids or [])
        if (question_id := xlsx_source_test.normalize_question_id(str(value or '')).lower())
    })
    raw_dimensions = custom_dimensions if custom_dimensions is not None else custom_mapping_dimensions(normalized_country)
    dimensions = [
        dimension
        for value in (raw_dimensions or [])
        if (dimension := xlsx_source_test.normalize_survey_dimension(value))
    ]
    return {
        'country_code': normalized_country,
        'records': normalized_records,
        'disabled_survey_question_ids': disabled,
        'custom_mapping_dimensions': dimensions,
    }


def normalize_task_mapping_config(value: Any, country_code: str = '') -> dict[str, Any] | None:
    if not isinstance(value, dict):
        return None
    normalized_country = normalize_country_request(value.get('country_code') or country_code)
    records = normalize_extra_mapping_records_payload(value.get('records') or [])
    disabled_ids = {
        question_id
        for raw_id in (value.get('disabled_survey_question_ids') or [])
        if (question_id := xlsx_source_test.normalize_question_id(str(raw_id or '')).lower())
    }
    raw_dimensions = value.get('custom_mapping_dimensions') if 'custom_mapping_dimensions' in value else custom_mapping_dimensions(normalized_country)
    dimensions = [
        dimension
        for raw_dimension in (raw_dimensions or [])
        if (dimension := xlsx_source_test.normalize_survey_dimension(raw_dimension))
    ]
    if not records and not disabled_ids and not dimensions:
        return None
    return task_mapping_config_from_records(normalized_country, records, disabled_ids, dimensions)


def task_mapping_config_from_form(form: Any, country_code: str = '') -> dict[str, Any] | None:
    raw = (form.get('task_mapping_config_json') or '').strip() if hasattr(form, 'get') else ''
    if not raw:
        return None
    try:
        payload = json.loads(raw)
    except Exception:
        return None
    return normalize_task_mapping_config(payload, country_code)


def read_task_mapping_config_for_request(country_code: str, *, form: Any | None = None) -> dict[str, Any] | None:
    normalized_country = normalize_country_request(country_code)
    if form is not None:
        mapping_config = task_mapping_config_from_form(form, normalized_country)
        if mapping_config:
            return mapping_config
    raw_arg = (request.args.get('task_mapping_config_json') or '').strip() if has_request_context() else ''
    if raw_arg:
        try:
            return normalize_task_mapping_config(json.loads(raw_arg), normalized_country)
        except Exception:
            return None
    return None


def current_task_mapping_records(country_code: str, mapping_config: dict[str, Any] | None) -> list[dict[str, str]]:
    if mapping_config:
        return normalize_extra_mapping_records_payload(mapping_config.get('records') or [])
    return read_extra_mapping_records(country_code)


def country_template_filename_abbr(country_code: str) -> str:
    normalized = normalize_country_request(country_code or DEFAULT_COUNTRY_CODE)
    try:
        google_gl = news_crawler.clean_text(get_country_config(normalized).get('google_news_gl')).upper()
        if re.fullmatch(r'[A-Z]{2}', google_gl):
            return google_gl
    except Exception:
        pass
    explicit = {
        'japan': 'JP',
        'france': 'FR',
        'germany': 'DE',
        'italy': 'IT',
        'es': 'ES',
        'gb': 'GB',
        'us': 'US',
        'br': 'BR',
        'mx': 'MX',
    }
    if normalized in explicit:
        return explicit[normalized]
    letters = re.sub(r'[^A-Za-z]', '', normalized).upper()
    return (letters[:2] or 'XX').ljust(2, 'X')


def current_user_mapping_key() -> str:
    if not has_request_context():
        return ''
    return app_settings_user_key(current_user_storage_key())


def read_extra_mapping_records(country_code: str) -> list[dict[str, str]]:
    normalized_country = normalize_country_request(country_code)
    user_key = current_user_mapping_key()
    if user_key:
        payload = read_app_settings()
        user_records = payload.get('user_extra_mapping_records_by_country')
        if isinstance(user_records, dict):
            country_records = user_records.get(user_key)
            if isinstance(country_records, dict) and normalized_country in country_records:
                return normalize_extra_mapping_records_payload(country_records.get(normalized_country))
    return read_extra_mapping_records_from_path(extra_mapping_records_path(normalized_country))


def write_extra_mapping_records(country_code: str, records: list[dict[str, str]]) -> None:
    user_key = current_user_mapping_key()
    if user_key:
        payload = read_app_settings()
        user_records = payload.get('user_extra_mapping_records_by_country')
        if not isinstance(user_records, dict):
            user_records = {}
        country_records = user_records.get(user_key)
        if not isinstance(country_records, dict):
            country_records = template_extra_mapping_records_by_country()
        country_records[normalize_country_request(country_code)] = normalize_extra_mapping_records_payload(records)
        user_records[user_key] = country_records
        payload['user_extra_mapping_records_by_country'] = user_records
        bump_user_config_version(payload)
        write_app_settings(payload)
        return
    path = extra_mapping_records_path(country_code)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        'country_code': normalize_country_request(country_code),
        'updated_at': datetime.now().isoformat(timespec='seconds'),
        'items': records,
    }
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8')


def clear_extra_mapping_records(country_code: str) -> None:
    user_key = current_user_mapping_key()
    if user_key:
        payload = read_app_settings()
        user_records = payload.get('user_extra_mapping_records_by_country')
        if isinstance(user_records, dict):
            country_records = user_records.get(user_key)
            if isinstance(country_records, dict):
                country_records[normalize_country_request(country_code)] = []
                user_records[user_key] = country_records
                payload['user_extra_mapping_records_by_country'] = user_records
                bump_user_config_version(payload)
                write_app_settings(payload)
        return
    path = extra_mapping_records_path(country_code)
    if path.exists():
        path.unlink()


def reset_mapping_configuration(country_code: str) -> None:
    clear_extra_mapping_records(country_code)
    user_key = current_user_mapping_key()
    if user_key:
        save_user_mapping_settings(country_code, set(), [])
        return
    save_country_config_patch(country_code, {
        'disabled_survey_question_ids': [],
        'custom_mapping_dimensions': [],
    })


def reset_all_mapping_configurations() -> None:
    country_codes = {DEFAULT_COUNTRY_CODE}
    for option in country_options():
        if isinstance(option, dict):
            country_codes.add(str(option.get('code') or ''))
        elif isinstance(option, (list, tuple)) and option:
            country_codes.add(str(option[0] or ''))
    country_codes.update(str(code or '') for code in COUNTRY_CONFIGS)
    for country_code in sorted(country_codes):
        normalized = normalize_country_request(country_code)
        if normalized:
            reset_mapping_configuration(normalized)


def read_user_mapping_settings(country_code: str) -> dict[str, Any] | None:
    user_key = current_user_mapping_key()
    if not user_key:
        return None
    normalized_country = normalize_country_request(country_code)
    payload = read_app_settings()
    user_settings = payload.get('user_mapping_settings_by_country')
    if not isinstance(user_settings, dict):
        return None
    country_settings = user_settings.get(user_key)
    if not isinstance(country_settings, dict) or normalized_country not in country_settings:
        return None
    settings = country_settings.get(normalized_country)
    return settings if isinstance(settings, dict) else {}


def save_user_mapping_settings(country_code: str, disabled_ids: set[str], custom_dimensions: Any) -> None:
    user_key = current_user_mapping_key()
    if not user_key:
        return
    normalized_country = normalize_country_request(country_code)
    payload = read_app_settings()
    user_settings = payload.get('user_mapping_settings_by_country')
    if not isinstance(user_settings, dict):
        user_settings = {}
    country_settings = user_settings.get(user_key)
    if not isinstance(country_settings, dict):
        country_settings = template_mapping_settings_by_country()
    normalized_dimensions = [
        dimension
        for value in (custom_dimensions if isinstance(custom_dimensions, list) else [])
        if (dimension := xlsx_source_test.normalize_survey_dimension(value))
    ]
    country_settings[normalized_country] = {
        'disabled_survey_question_ids': sorted(
            {
                normalized
                for question_id in disabled_ids
                if (normalized := xlsx_source_test.normalize_question_id(str(question_id or '')))
            },
            key=lambda value: value.lower(),
        ),
        'custom_mapping_dimensions': normalized_dimensions,
    }
    user_settings[user_key] = country_settings
    payload['user_mapping_settings_by_country'] = user_settings
    bump_user_config_version(payload)
    write_app_settings(payload)


def disabled_survey_question_ids(country_code: str) -> set[str]:
    user_settings = read_user_mapping_settings(country_code)
    if user_settings is not None:
        raw_values = user_settings.get('disabled_survey_question_ids') or []
        if not isinstance(raw_values, list):
            return set()
        return {
            normalized.lower()
            for value in raw_values
            if (normalized := xlsx_source_test.normalize_question_id(str(value or '')))
        }
    raw_values = get_country_config(country_code).get('disabled_survey_question_ids') or []
    if not isinstance(raw_values, list):
        return set()
    return {
        normalized.lower()
        for value in raw_values
        if (normalized := xlsx_source_test.normalize_question_id(str(value or '')))
    }


def save_disabled_survey_question_ids(country_code: str, question_ids: set[str]) -> None:
    normalized_ids = sorted(
        {
            normalized
            for question_id in question_ids
            if (normalized := xlsx_source_test.normalize_question_id(str(question_id or '')))
        },
        key=lambda value: value.lower(),
    )
    user_settings = read_user_mapping_settings(country_code)
    if user_settings is not None:
        save_user_mapping_settings(country_code, set(normalized_ids), user_settings.get('custom_mapping_dimensions') or [])
        return
    save_country_config_patch(country_code, {'disabled_survey_question_ids': normalized_ids})


def custom_mapping_dimensions(country_code: str) -> list[str]:
    user_settings = read_user_mapping_settings(country_code)
    if user_settings is not None:
        raw_values = user_settings.get('custom_mapping_dimensions') or []
        if not isinstance(raw_values, list):
            return []
        return [
            dimension
            for value in raw_values
            if (dimension := xlsx_source_test.normalize_survey_dimension(value))
        ]
    raw_values = get_country_config(country_code).get('custom_mapping_dimensions') or []
    if not isinstance(raw_values, list):
        return []
    dimensions: list[str] = []
    for value in raw_values:
        dimension = xlsx_source_test.normalize_survey_dimension(value)
        if dimension and dimension not in dimensions:
            dimensions.append(dimension)
    return dimensions


def next_extra_indicator_question_id_for_dimension(country_code: str, dimension: str) -> str:
    normalized_dimension = xlsx_source_test.normalize_survey_dimension(dimension)
    indicators = load_all_survey_indicators(country_code)
    prefix = ''
    max_number = 0
    fallback_index = 1
    for item in indicators:
        item_dimension = xlsx_source_test.normalize_survey_dimension(getattr(item, 'dimension', '') or '')
        question_id = xlsx_source_test.normalize_question_id(getattr(item, 'question_id', '') or '')
        if item_dimension != normalized_dimension:
            if not prefix:
                match_any = re.match(r'^([A-Za-z]\d+)_', question_id)
                if match_any:
                    fallback_index = max(fallback_index, int(re.sub(r'\D+', '', match_any.group(1)) or fallback_index) + 1)
            continue
        match = re.match(r'^([A-Za-z]\d+)_(\d+)', question_id)
        if not match:
            continue
        prefix = match.group(1)
        max_number = max(max_number, int(match.group(2)))
    if not prefix:
        prefix = f'X{fallback_index}'
    return f'{prefix}_{max_number + 1}'


_SURVEY_INDICATOR_CACHE: dict[str, tuple[tuple[int, int], list[xlsx_source_test.SurveyIndicator]]] = {}
_SURVEY_INDICATOR_CACHE_LOCK = threading.Lock()


def _file_signature(path: Path) -> tuple[int, int] | None:
    try:
        stat = path.stat()
    except OSError:
        return None
    return (stat.st_mtime_ns, stat.st_size)


def load_default_survey_indicators(country_code: str) -> list[xlsx_source_test.SurveyIndicator]:
    return load_survey_indicators_cached(Path(str(country_path(country_code, 'xlsx_path'))))


def load_survey_indicators_cached(path: Path) -> list[xlsx_source_test.SurveyIndicator]:
    # 首页一次要读二十多次问卷模板；模板很少变，按文件修改时间和大小缓存，文件被替换后自动重读
    path = Path(str(path))
    signature = _file_signature(path)
    key = str(path)
    if signature is not None:
        with _SURVEY_INDICATOR_CACHE_LOCK:
            cached = _SURVEY_INDICATOR_CACHE.get(key)
        if cached and cached[0] == signature:
            return [copy(item) for item in cached[1]]
    indicators = xlsx_source_test.load_survey_indicators_from_xlsx(str(path))
    if signature is not None:
        with _SURVEY_INDICATOR_CACHE_LOCK:
            _SURVEY_INDICATOR_CACHE[key] = (signature, [copy(item) for item in indicators])
    return indicators


def extra_records_to_survey_indicators(records: list[dict[str, str]]) -> list[xlsx_source_test.SurveyIndicator]:
    return [
        xlsx_source_test.SurveyIndicator(
            dimension=record['dimension'],
            question_id=record['question_id'],
            prompt_en=record['text'],
            prompt_zh=record['text'],
        )
        for record in records
        if record.get('text')
    ]


def ordered_survey_indicators_with_extra_records(
    default_indicators: list[xlsx_source_test.SurveyIndicator],
    extra_records: list[dict[str, str]],
) -> list[xlsx_source_test.SurveyIndicator]:
    indicators = list(default_indicators)
    index_by_key = {
        xlsx_source_test.normalize_question_id(getattr(item, 'question_id', '') or '').lower(): index
        for index, item in enumerate(indicators)
        if xlsx_source_test.normalize_question_id(getattr(item, 'question_id', '') or '')
    }
    for record in extra_records:
        question_id = xlsx_source_test.normalize_question_id(record.get('question_id') or '')
        question_key = question_id.lower()
        item = xlsx_source_test.SurveyIndicator(
            dimension=record['dimension'],
            question_id=question_id,
            prompt_en=record['text'],
            prompt_zh=record['text'],
        )
        if question_key and question_key in index_by_key:
            indicators[index_by_key[question_key]] = item
            continue

        insert_index: int | None = None
        after_question_id = xlsx_source_test.normalize_question_id(record.get('after_question_id') or '').lower()
        if after_question_id:
            for index, existing in enumerate(indicators):
                existing_key = xlsx_source_test.normalize_question_id(getattr(existing, 'question_id', '') or '').lower()
                if existing_key == after_question_id:
                    insert_index = index + 1
                    break
        if insert_index is None:
            after_dimension = xlsx_source_test.normalize_survey_dimension(record.get('after_dimension') or '')
            if after_dimension:
                for index in range(len(indicators) - 1, -1, -1):
                    existing_dimension = xlsx_source_test.normalize_survey_dimension(getattr(indicators[index], 'dimension', '') or '')
                    if existing_dimension == after_dimension:
                        insert_index = index + 1
                        break
        if insert_index is None:
            insert_index = len(indicators)
        indicators.insert(insert_index, item)
        index_by_key = {
            xlsx_source_test.normalize_question_id(getattr(existing, 'question_id', '') or '').lower(): index
            for index, existing in enumerate(indicators)
            if xlsx_source_test.normalize_question_id(getattr(existing, 'question_id', '') or '')
        }
    return indicators


def load_effective_survey_indicators(country_code: str, mapping_config: dict[str, Any] | None = None) -> list[xlsx_source_test.SurveyIndicator]:
    if mapping_config:
        disabled_ids = {
            normalized
            for value in (mapping_config.get('disabled_survey_question_ids') or [])
            if (normalized := xlsx_source_test.normalize_question_id(str(value or '')).lower())
        }
        return [
            item
            for item in extra_records_to_survey_indicators(normalize_extra_mapping_records_payload(mapping_config.get('records') or []))
            if xlsx_source_test.normalize_question_id(getattr(item, 'question_id', '') or '').lower() not in disabled_ids
        ]
    try:
        default_indicators = load_default_survey_indicators(country_code)
    except Exception:
        default_indicators = []
    disabled_ids = disabled_survey_question_ids(country_code)
    records = read_extra_mapping_records(country_code)
    indicators = ordered_survey_indicators_with_extra_records(default_indicators, records)
    return [
        item
        for item in indicators
        if xlsx_source_test.normalize_question_id(getattr(item, 'question_id', '') or '').lower() not in disabled_ids
    ]


def load_all_survey_indicators(country_code: str) -> list[xlsx_source_test.SurveyIndicator]:
    try:
        default_indicators = load_default_survey_indicators(country_code)
    except Exception:
        default_indicators = []
    return default_indicators + extra_records_to_survey_indicators(read_extra_mapping_records(country_code))


def build_effective_survey_xlsx(country_code: str, mapping_config: dict[str, Any] | None = None) -> Path:
    default_path = country_path(country_code, 'xlsx_path')
    records = normalize_extra_mapping_records_payload((mapping_config or {}).get('records') or []) if mapping_config else read_extra_mapping_records(country_code)
    disabled_ids = {
        normalized
        for value in ((mapping_config or {}).get('disabled_survey_question_ids') or [])
        if (normalized := xlsx_source_test.normalize_question_id(str(value or '')).lower())
    } if mapping_config else disabled_survey_question_ids(country_code)
    if not mapping_config and not records and not disabled_ids:
        return default_path
    target_dir = EXTRA_MAPPING_DIR / 'effective_xlsx'
    target_dir.mkdir(parents=True, exist_ok=True)
    template = Path(default_path).read_bytes()
    fingerprint = hashlib.sha256(template)
    fingerprint.update(json.dumps([mapping_config,records,sorted(disabled_ids)], ensure_ascii=False, sort_keys=True).encode('utf-8'))
    target_path = target_dir / f'{normalize_country_request(country_code)}_survey_indicators_effective_{fingerprint.hexdigest()[:24]}.xlsx'
    if target_path.is_file():
        return target_path
    workbook = load_workbook(io.BytesIO(template))
    worksheet = workbook.worksheets[0]
    section_row = None
    direct_header_row = None
    for row_index in range(1, worksheet.max_row + 1):
        first_cell = xlsx_source_test.clean_text(worksheet.cell(row_index, 1).value)
        second_cell = xlsx_source_test.clean_text(worksheet.cell(row_index, 2).value)
        third_cell = xlsx_source_test.clean_text(worksheet.cell(row_index, 3).value)
        fourth_cell = xlsx_source_test.clean_text(worksheet.cell(row_index, 4).value)
        if '资讯需映射到的指标' in first_cell:
            section_row = row_index
            break
        if '一级指标' in first_cell and '题号' in second_cell and 'EN' in third_cell.upper() and 'CN' in fourth_cell.upper():
            direct_header_row = row_index
    start_row = (direct_header_row + 1) if direct_header_row else ((section_row + 2) if section_row else (worksheet.max_row + 1))
    last_indicator_row = start_row - 1
    current_dimension = ''
    blank_streak = 0
    for scan_row in range(start_row, worksheet.max_row + 1):
        dimension = xlsx_source_test.normalize_survey_dimension(worksheet.cell(scan_row, 1).value)
        second_cell = xlsx_source_test.clean_text(worksheet.cell(scan_row, 2).value)
        third_cell = xlsx_source_test.clean_text(worksheet.cell(scan_row, 3).value)
        fourth_cell = xlsx_source_test.clean_text(worksheet.cell(scan_row, 4).value)
        fifth_cell = xlsx_source_test.clean_text(worksheet.cell(scan_row, 5).value)
        if direct_header_row:
            question_id = xlsx_source_test.normalize_question_id(second_cell)
            prompt_en = third_cell
            prompt_zh = fourth_cell
        elif xlsx_source_test.looks_like_question_id(third_cell):
            question_id = xlsx_source_test.normalize_question_id(third_cell)
            prompt_en = fourth_cell
            prompt_zh = fifth_cell
        else:
            question_id = xlsx_source_test.normalize_question_id(second_cell)
            prompt_en = third_cell
            prompt_zh = fourth_cell
        if not any([dimension, question_id, prompt_en, prompt_zh]):
            blank_streak += 1
            if last_indicator_row >= start_row and blank_streak >= 2:
                break
            continue
        blank_streak = 0
        if dimension:
            current_dimension = dimension
        if current_dimension and question_id and (prompt_en or prompt_zh):
            last_indicator_row = scan_row
    replace_default_indicators = mapping_config is not None
    if replace_default_indicators and last_indicator_row >= start_row:
        worksheet.delete_rows(start_row, last_indicator_row - start_row + 1)
        last_indicator_row = start_row - 1

    record_lookup = {
        xlsx_source_test.normalize_question_id(record.get('question_id') or '').lower(): record
        for record in records
        if record.get('question_id')
    }
    applied_record_keys: set[str] = set()
    if not replace_default_indicators and (disabled_ids or record_lookup):
        rows_to_delete: list[int] = []
        for scan_row in range(start_row, last_indicator_row + 1):
            second_cell = xlsx_source_test.clean_text(worksheet.cell(scan_row, 2).value)
            third_cell = xlsx_source_test.clean_text(worksheet.cell(scan_row, 3).value)
            question_id = ''
            if xlsx_source_test.looks_like_question_id(second_cell):
                question_id = xlsx_source_test.normalize_question_id(second_cell)
            elif xlsx_source_test.looks_like_question_id(third_cell):
                question_id = xlsx_source_test.normalize_question_id(third_cell)
            question_key = question_id.lower()
            if question_id and question_key in disabled_ids:
                rows_to_delete.append(scan_row)
            elif question_id and question_key in record_lookup:
                record = record_lookup[question_key]
                worksheet.cell(scan_row, 1).value = record['dimension']
                worksheet.cell(scan_row, 2).value = record['question_id']
                worksheet.cell(scan_row, 3).value = record['text']
                worksheet.cell(scan_row, 4).value = record['text']
                applied_record_keys.add(question_key)
        for delete_row in reversed(rows_to_delete):
            worksheet.delete_rows(delete_row, 1)
        last_indicator_row -= len(rows_to_delete)
    active_records = [
        record
        for record in records
        if (
            xlsx_source_test.normalize_question_id(record.get('question_id') or '').lower() not in disabled_ids
            and xlsx_source_test.normalize_question_id(record.get('question_id') or '').lower() not in applied_record_keys
        )
    ]
    def mapping_insert_row_for(record: dict[str, str]) -> int:
        after_question_id = xlsx_source_test.normalize_question_id(record.get('after_question_id') or '').lower()
        if after_question_id:
            for scan_row in range(start_row, last_indicator_row + 1):
                second_cell = xlsx_source_test.clean_text(worksheet.cell(scan_row, 2).value)
                third_cell = xlsx_source_test.clean_text(worksheet.cell(scan_row, 3).value)
                row_question_id = ''
                if xlsx_source_test.looks_like_question_id(second_cell):
                    row_question_id = xlsx_source_test.normalize_question_id(second_cell)
                elif xlsx_source_test.looks_like_question_id(third_cell):
                    row_question_id = xlsx_source_test.normalize_question_id(third_cell)
                if row_question_id.lower() == after_question_id:
                    return scan_row + 1
        after_dimension = xlsx_source_test.normalize_survey_dimension(record.get('after_dimension') or '')
        if after_dimension:
            current_row_dimension = ''
            insert_row = None
            for scan_row in range(start_row, last_indicator_row + 1):
                dimension_value = xlsx_source_test.normalize_survey_dimension(worksheet.cell(scan_row, 1).value)
                if dimension_value:
                    current_row_dimension = dimension_value
                if current_row_dimension == after_dimension:
                    insert_row = scan_row + 1
            if insert_row is not None:
                return insert_row
        return max(last_indicator_row + 1, start_row)

    for record in active_records:
        row_index = mapping_insert_row_for(record)
        worksheet.insert_rows(row_index, amount=1)
        worksheet.cell(row_index, 1).value = record['dimension']
        worksheet.cell(row_index, 2).value = record['question_id']
        worksheet.cell(row_index, 3).value = record['text']
        worksheet.cell(row_index, 4).value = record['text']
        last_indicator_row += 1
    # A second task may read the same mapping. Never publish a partially written workbook.
    with APP_SETTINGS_RW_LOCK:
        if not target_path.is_file():
            staging_path = target_path.with_suffix('.' + uuid.uuid4().hex + '.xlsx')
            workbook.save(staging_path)
            staging_path.replace(target_path)
    workbook.close()
    return target_path


def build_full_mapping_template_excel(country_code: str = DEFAULT_COUNTRY_CODE, mapping_config: dict[str, Any] | None = None) -> io.BytesIO:
    import zipfile
    import xml.etree.ElementTree as ET
    from xml.sax.saxutils import escape
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = 'full_mapping_template'
    headers = [
        '\u4e00\u7ea7\u6307\u6807\uff08\u9009\u586b\uff09\nPrimary Metric (Optional)',
        '\u9898\u53f7\uff08\u9009\u586b\uff09\nQuestion ID (Optional)',
        '\u4e8c\u7ea7\u6307\u6807\uff08\u5fc5\u586b\uff09\nSecondary Metric (Required)',
    ]
    worksheet.append(headers)
    worksheet.freeze_panes = 'A2'
    header_fill = PatternFill('solid', fgColor='D9DDE2')
    border_side = Side(style='thin', color='D9D9D9')
    cell_border = Border(left=border_side, right=border_side, top=border_side, bottom=border_side)
    for cell in worksheet[1]:
        cell.font = Font(bold=True, color='111111')
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
        cell.border = cell_border
    indicators = load_effective_survey_indicators(country_code, mapping_config=mapping_config)
    for item in indicators:
        worksheet.append([
            xlsx_source_test.normalize_survey_dimension(getattr(item, 'dimension', '') or ''),
            xlsx_source_test.normalize_question_id(getattr(item, 'question_id', '') or ''),
            xlsx_source_test.clean_text(getattr(item, 'prompt_en', '') or getattr(item, 'prompt_zh', '') or ''),
        ])
    merge_start_row = 2
    previous_dimension = ''
    for row_index in range(2, worksheet.max_row + 2):
        current_dimension = (
            xlsx_source_test.normalize_survey_dimension(worksheet.cell(row_index, 1).value)
            if row_index <= worksheet.max_row
            else ''
        )
        if row_index == 2:
            previous_dimension = current_dimension
            merge_start_row = row_index
            continue
        if current_dimension != previous_dimension:
            if previous_dimension and row_index - merge_start_row > 1:
                worksheet.merge_cells(start_row=merge_start_row, start_column=1, end_row=row_index - 1, end_column=1)
                merged_cell = worksheet.cell(merge_start_row, 1)
                merged_cell.alignment = Alignment(horizontal='left', vertical='center', wrap_text=True)
            merge_start_row = row_index
            previous_dimension = current_dimension
    worksheet.column_dimensions['A'].width = 30
    worksheet.column_dimensions['B'].width = 24
    worksheet.column_dimensions['C'].width = 90
    for column_letter in ['H', 'I', 'J', 'K', 'L', 'M', 'N']:
        worksheet.column_dimensions[column_letter].width = 14
    worksheet.row_dimensions[1].height = 42
    for row in worksheet.iter_rows():
        for cell in row:
            cell.alignment = Alignment(vertical='top', wrap_text=True)
            cell.border = cell_border
    for cell in worksheet[1]:
        cell.font = Font(bold=True, color='111111')
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
        cell.border = cell_border
    for merged_range in worksheet.merged_cells.ranges:
        if merged_range.min_col == 1 and merged_range.max_col == 1 and merged_range.min_row >= 2:
            worksheet.cell(merged_range.min_row, 1).alignment = Alignment(horizontal='left', vertical='center', wrap_text=True)
    output = io.BytesIO()
    workbook.save(output)
    output.seek(0)

    note_items = [
        '1. \u4e8c\u7ea7\u6307\u6807\uff08\u5fc5\u586b\uff09\uff0c\u652f\u6301\u5f55\u5165\u4e2d\u3001\u82f1\u3001\u65e5\u3001\u6cd5\u3001\u5fb7\u3001\u897f\u7b49\u591a\u8bed\u8a00\u6307\u6807\u63cf\u8ff0\u3002',
        '2. \u586b\u5199\u5b8c\u6a21\u677f\u540e -> \u4fdd\u5b58\u6a21\u677f -> \u56de\u5230\u7f51\u7ad9 -> \u70b9\u51fb\u9875\u9762\u300c\u4e0a\u4f20\u6620\u5c04\u6a21\u677f\u300d\u6309\u94ae -> \u63d0\u4ea4\u6587\u4ef6\u3002',
        '3. 上传生效后，上传文件内的全部映射指标将作为本次任务的完整有效配置参与后续新闻核查流程。',
        '',
        '1. Secondary Metric (required) supports descriptions in Chinese, English, Japanese, French, German, Spanish, and other languages.',
        '2. After completing the template, save it, return to the website, click "Upload Template", and submit the file.',
        '3. After upload, all mapping indicators in the uploaded file will be used as the complete effective configuration for this task.',
    ]
    body_paragraphs = ''.join(
        '<a:p><a:r><a:rPr lang="zh-CN" sz="1200"><a:latin typeface="Microsoft YaHei"/></a:rPr>'
        f'<a:t>{escape(item)}</a:t></a:r></a:p>'
        for item in note_items
    )
    drawing_xml = f'''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<xdr:wsDr xmlns:xdr="http://schemas.openxmlformats.org/drawingml/2006/spreadsheetDrawing" xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">
  <xdr:twoCellAnchor editAs="oneCell">
    <xdr:from><xdr:col>7</xdr:col><xdr:colOff>0</xdr:colOff><xdr:row>3</xdr:row><xdr:rowOff>0</xdr:rowOff></xdr:from>
    <xdr:to><xdr:col>19</xdr:col><xdr:colOff>0</xdr:colOff><xdr:row>16</xdr:row><xdr:rowOff>0</xdr:rowOff></xdr:to>
    <xdr:sp macro="" textlink="">
      <xdr:nvSpPr><xdr:cNvPr id="2" name="Notes Text Box"/><xdr:cNvSpPr txBox="1"/></xdr:nvSpPr>
      <xdr:spPr>
        <a:prstGeom prst="rect"><a:avLst/></a:prstGeom>
        <a:solidFill><a:srgbClr val="F7FAFA"/></a:solidFill>
        <a:ln w="12700"><a:solidFill><a:srgbClr val="7FA39E"/></a:solidFill></a:ln>
      </xdr:spPr>
      <xdr:txBody>
        <a:bodyPr wrap="square" lIns="36576" tIns="36576" rIns="36576" bIns="36576"/>
        <a:lstStyle/>
        <a:p><a:pPr algn="ctr"/><a:r><a:rPr lang="zh-CN" b="1" sz="2400"><a:latin typeface="Microsoft YaHei"/></a:rPr><a:t>\u5907\u6ce8 / Notes</a:t></a:r></a:p>
        {body_paragraphs}
      </xdr:txBody>
    </xdr:sp>
    <xdr:clientData/>
  </xdr:twoCellAnchor>
</xdr:wsDr>'''

    spreadsheet_ns = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'
    relationships_ns = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
    content_types_ns = 'http://schemas.openxmlformats.org/package/2006/content-types'
    ET.register_namespace('', spreadsheet_ns)
    ET.register_namespace('r', relationships_ns)
    ET.register_namespace('ct', content_types_ns)

    patched = io.BytesIO()
    with zipfile.ZipFile(output, 'r') as source_zip, zipfile.ZipFile(patched, 'w', zipfile.ZIP_DEFLATED) as target_zip:
        for item in source_zip.infolist():
            data = source_zip.read(item.filename)
            if item.filename == 'xl/worksheets/sheet1.xml':
                root = ET.fromstring(data)
                ET.SubElement(root, f'{{{spreadsheet_ns}}}drawing', {f'{{{relationships_ns}}}id': 'rId1'})
                data = ET.tostring(root, encoding='utf-8', xml_declaration=True)
            elif item.filename == '[Content_Types].xml':
                root = ET.fromstring(data)
                ET.SubElement(root, f'{{{content_types_ns}}}Override', {
                    'PartName': '/xl/drawings/drawing1.xml',
                    'ContentType': 'application/vnd.openxmlformats-officedocument.drawing+xml',
                })
                data = ET.tostring(root, encoding='utf-8', xml_declaration=True)
            target_zip.writestr(item, data)
        target_zip.writestr('xl/worksheets/_rels/sheet1.xml.rels', '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/drawing" Target="../drawings/drawing1.xml"/>
</Relationships>''')
        target_zip.writestr('xl/drawings/drawing1.xml', drawing_xml)
    patched.seek(0)
    return patched


def next_extra_indicator_question_ids(country_code: str, dimensions: list[str]) -> dict[str, str]:
    try:
        indicators = load_effective_survey_indicators(country_code)
    except Exception:
        indicators = []
    grouped = xlsx_source_test.group_survey_indicators_by_dimension(indicators)
    dimension_prefixes: dict[str, str] = {}
    dimension_max_numbers: dict[str, int] = {}
    for dimension, items in grouped.items():
        for item in items:
            match = re.match(r'^([A-Za-z]\d+)_(\d+)', xlsx_source_test.normalize_question_id(item.question_id))
            if not match:
                continue
            dimension_prefixes.setdefault(dimension, match.group(1))
            dimension_max_numbers[dimension] = max(dimension_max_numbers.get(dimension, 0), int(match.group(2)))
    used_counts: dict[str, int] = {}
    generated: dict[str, str] = {}
    fallback_index = 1
    for dimension in dimensions:
        prefix = dimension_prefixes.get(dimension)
        if not prefix:
            prefix = f'X{fallback_index}'
            fallback_index += 1
        used_counts[dimension] = used_counts.get(dimension, 0) + 1
        next_number = dimension_max_numbers.get(dimension, 0) + used_counts[dimension]
        generated[dimension] = f'{prefix}_{next_number}'
    return generated


def build_extra_mapping_classification_messages(
    country_code: str,
    uploaded_indicators: list[str],
    survey_indicators: list[xlsx_source_test.SurveyIndicator],
) -> list[dict[str, str]]:
    grouped = xlsx_source_test.group_survey_indicators_by_dimension(survey_indicators)
    dimensions = []
    for dimension, items in grouped.items():
        dimensions.append({
            'dimension': dimension,
            'examples': [
                {
                    'question_id': item.question_id,
                    'text': item.prompt_zh or item.prompt_en,
                }
                for item in items[:6]
            ],
        })
    return [
        {
            'role': 'system',
            'content': (
                '你是问卷指标分类助手。请把用户上传的新增二级指标，归类到最合适的既有一级指标维度。'
                '只能从 provided_dimensions 中选择 dimension，不能创造新维度。'
                '输出必须是 JSON object，格式为 {"items":[{"text":"原始二级指标","dimension":"一级指标"}]}。'
                '不要输出 markdown，不要解释。'
            ),
        },
        {
            'role': 'user',
            'content': json.dumps(
                {
                    'country_code': country_code,
                    'provided_dimensions': dimensions,
                    'uploaded_secondary_indicators': uploaded_indicators,
                },
                ensure_ascii=False,
            ),
        },
    ]


def normalize_extra_mapping_classification(
    payload: dict[str, Any],
    uploaded_indicators: list[str],
    allowed_dimensions: list[str],
) -> list[dict[str, str]]:
    dimension_lookup = {dimension.lower(): dimension for dimension in allowed_dimensions}
    raw_items = payload.get('items') or payload.get('indicators') or payload.get('results') or []
    normalized: list[dict[str, str]] = []
    used_texts: set[str] = set()
    if isinstance(raw_items, list):
        for raw_item in raw_items:
            if not isinstance(raw_item, dict):
                continue
            text = xlsx_source_test.clean_text(raw_item.get('text') or raw_item.get('indicator') or raw_item.get('secondary_indicator'))
            dimension_raw = xlsx_source_test.clean_text(raw_item.get('dimension') or raw_item.get('category') or raw_item.get('primary_indicator'))
            dimension = dimension_lookup.get(dimension_raw.lower(), '')
            if text and dimension:
                normalized.append({'text': text, 'dimension': dimension})
                used_texts.add(text)
    fallback_dimension = allowed_dimensions[0] if allowed_dimensions else ''
    for text in uploaded_indicators:
        if text not in used_texts and fallback_dimension:
            normalized.append({'text': text, 'dimension': fallback_dimension})
    return normalized


def enrich_article_browser_display_state(state: dict[str, Any]) -> dict[str, Any]:
    state['available_platform_options'] = platform_display_options(state.get('available_platforms') or [])
    for row in state.get('rows') or []:
        if isinstance(row, dict):
            row['platform_label_display'] = user_platform_display_label(
                str(row.get('platform_label') or row.get('platform') or '')
            )
    return state


def build_news_form_state(
    overrides: dict[str, Any] | None = None,
    *,
    country_code: str = DEFAULT_COUNTRY_CODE,
) -> dict[str, Any]:
    state = {
        'task_name': '',
        'paywall_mode': 'standard',
        'date_mode': 'days',
        'days': '7',
        'start_date': '',
        'end_date': '',
        'translate_to': 'zh-CN',
        'output_dir': 'outputs',
        'recall_mode': xlsx_source_test.DEFAULT_RECALL_MODE,
        'brand_preset': 'ecommerce_nps',
        'news_platforms_text': default_news_platforms_text(country_code),
        'news_sides': DEFAULT_NEWS_SIDES.copy(),
        'email_notify_success': False,
        'email_notify_failure': False,
        'task_notification_email': '',
        'email_notification_source': 'task_email',
    }
    persisted = read_current_user_country_settings(country_code).get('news_form_state')
    if isinstance(persisted, dict):
        persisted_state = dict(persisted)
        if persisted_state.get('brand_preset','ecommerce_nps')=='ecommerce_nps':
            names = parse_platform_text(str(persisted_state.get('news_platforms_text') or ''))
            if country_code=='gb' and 'Whatno' in names:
                names=['Whatnot' if x=='Whatno' else x for x in names]
                persisted_state['news_platforms_text']='\n'.join(dict.fromkeys(names+['Argos','Currys']))
            if country_code=='es' and set(names)==set(parse_platform_text(state['news_platforms_text']))-{'El Corte Inglés','Miravia','Vinted'}:
                persisted_state['news_platforms_text']=state['news_platforms_text']
            if country_code=='mx' and not names:
                persisted_state.pop('news_platforms_text',None)
                if (persisted_state.get('start_date'),persisted_state.get('end_date'))==('2026-06-01','2026-08-31'):
                    persisted_state.update(date_mode='days',days='7',start_date='',end_date='')
        for email_field in (
            'email_notify_success',
            'email_notify_failure',
            'task_notification_email',
            'email_notification_source',
        ):
            persisted_state.pop(email_field, None)
        state.update(persisted_state)
    if overrides:
        state.update(overrides)

    state['task_name'] = str(state.get('task_name') or '').strip()
    if state.get('paywall_mode') not in {'standard', 'paywall_exclusive'}:
        state['paywall_mode'] = 'standard'
    if state.get('date_mode') not in {'days', 'range'}:
        state['date_mode'] = 'days'
    try:
        state['days'] = str(max(1, int(str(state.get('days') or '7').strip() or '7')))
    except (TypeError, ValueError):
        state['days'] = '7'
    state['start_date'] = str(state.get('start_date') or '').strip()
    state['end_date'] = str(state.get('end_date') or '').strip()
    if state.get('translate_to') not in {'zh-CN', 'en'}:
        state['translate_to'] = 'zh-CN'
    state['output_dir'] = str(state.get('output_dir') or 'outputs').strip() or 'outputs'
    state['recall_mode'] = str(state.get('recall_mode') or '').lower()
    if state['recall_mode'] not in {'strict', 'balanced', 'global'}:
        state['recall_mode'] = xlsx_source_test.DEFAULT_RECALL_MODE
    state['brand_preset'] = normalize_brand_preset_type(state.get('brand_preset'))
    if state.get('news_platforms_text') is None:
        state['news_platforms_text'] = default_news_platforms_text(country_code)
    else:
        state['news_platforms_text'] = normalize_news_platforms_text_for_country(
            str(state.get('news_platforms_text') or ''),
            country_code,
        )

    normalized_sides = [
        item.strip()
        for item in (state.get('news_sides') or [])
        if str(item).strip() in {'media', 'buyer', 'seller'}
    ]
    state['news_sides'] = normalized_sides or DEFAULT_NEWS_SIDES.copy()
    state['email_notify_success'] = bool(state.get('email_notify_success'))
    state['email_notify_failure'] = bool(state.get('email_notify_failure'))
    state['task_notification_email'] = str(state.get('task_notification_email') or '').strip()
    email_source = str(state.get('email_notification_source') or '').strip()
    state['email_notification_source'] = email_source if email_source in {'task_email', 'scheduled_email', 'user_email'} else ''
    task_mapping_config = normalize_task_mapping_config(state.get('task_mapping_config'), country_code) if isinstance(state.get('task_mapping_config'), dict) else None
    if task_mapping_config:
        state['task_mapping_config'] = task_mapping_config
        state['mapping_source'] = str(state.get('mapping_source') or 'uploaded').strip() or 'uploaded'
        state['uploaded_mapping_filename'] = str(state.get('uploaded_mapping_filename') or '').strip()
        state['mapping_updated_at'] = str(state.get('mapping_updated_at') or '').strip()
    return state


COUNTRY_LANGUAGE_LABEL_OVERRIDES = {
    'japan': ['日语'],
    'france': ['法语'],
    'germany': ['德语'],
    'es': ['西班牙语'],
    'spain': ['西班牙语'],
    'italy': ['意大利语'],
    'gb': ['英语'],
    'uk': ['英语'],
    'us': ['英语'],
    'usa': ['英语'],
    'br': ['葡萄牙语'],
    'brazil': ['葡萄牙语'],
    'mx': ['西班牙语'],
    'mexico': ['西班牙语'],
}

LANGUAGE_CODE_LABELS = {
    'de': '德语',
    'en': '英语',
    'es': '西班牙语',
    'fr': '法语',
    'it': '意大利语',
    'ja': '日语',
    'pt': '葡萄牙语',
}


def country_language_preview_labels(country_code: str) -> list[str]:
    normalized = normalize_country_request(country_code)
    labels = list(COUNTRY_LANGUAGE_LABEL_OVERRIDES.get(normalized) or [])
    if not labels:
        config = get_country_config(normalized)
        for key in ('google_news_hl', 'bing_news_market', 'tiktok_newsroom_lang'):
            language_code = str(config.get(key) or '').split('-', 1)[0].split('_', 1)[0].lower()
            label = LANGUAGE_CODE_LABELS.get(language_code)
            if label and label not in labels:
                labels.append(label)
    if '英语' not in labels:
        labels.append('英语')
    return labels or ['英语']


def country_language_preview_map() -> dict[str, str]:
    return {
        code: '、'.join(country_language_preview_labels(code))
        for code, _label in country_options()
    }


def build_news_filter_state(
    overrides: dict[str, Any] | None = None,
    *,
    country_code: str = DEFAULT_COUNTRY_CODE,
    include_user_api_defaults: bool = True,
) -> dict[str, Any]:
    state = {
        'survey_filter_mode': USER_DEFAULT_SURVEY_FILTER_MODE,
        'survey_api_url': '',
        'survey_api_key': '',
        'survey_api_model': '',
        'survey_system_prompt': xlsx_source_test.default_survey_ai_system_prompt(country_code),
        'promo_search_enabled': True,
        'related_news_search_enabled': True,
        'report_ranking_search_enabled': False,
        'promo_search_engine': 'both',
        'promo_search_keywords': xlsx_source_test.default_promo_search_keywords_text(country_code),
        'related_news_search_keywords': xlsx_source_test.default_related_news_search_keywords_text(country_code),
        'report_search_keywords': xlsx_source_test.default_report_search_keywords_text(country_code),
    }
    persisted = read_current_user_country_settings(country_code).get('news_filter_state')
    if isinstance(persisted, dict):
        state.update(persisted)
    for api_field in SURVEY_API_SETTING_FIELDS:
        state[api_field] = ''
    if not overrides or 'survey_filter_mode' not in overrides:
        state['survey_filter_mode'] = USER_DEFAULT_SURVEY_FILTER_MODE
    if include_user_api_defaults:
        state.update(read_current_user_survey_api_settings())
    state = apply_overrides_preserving_blank_api_fields(
        state,
        overrides,
        preserved_fields=['survey_api_url', 'survey_api_key', 'survey_api_model'],
    )
    legacy_promo_enabled = bool(state.get('promo_search_enabled'))
    if legacy_promo_enabled and not bool(state.get('related_news_search_enabled')) and not bool(state.get('report_ranking_search_enabled')):
        state['related_news_search_enabled'] = True
        state['report_ranking_search_enabled'] = True
    if state.get('survey_filter_mode') not in {'keyword', 'ai', 'ai_keyword'}:
        state['survey_filter_mode'] = USER_DEFAULT_SURVEY_FILTER_MODE
    state['survey_system_prompt'] = xlsx_source_test.normalize_survey_system_prompt(state.get('survey_system_prompt'), country_code)
    state['survey_system_prompt_source'] = xlsx_source_test.survey_system_prompt_source(
        state.get('survey_system_prompt'),
        country_code,
    )
    state['survey_system_prompt_source_label'] = xlsx_source_test.survey_system_prompt_source_label(
        state.get('survey_system_prompt'),
        country_code,
    )
    state['related_news_search_enabled'] = bool(state.get('related_news_search_enabled'))
    state['report_ranking_search_enabled'] = bool(state.get('report_ranking_search_enabled'))
    state['promo_search_enabled'] = bool(state.get('related_news_search_enabled') or state.get('report_ranking_search_enabled'))
    if state.get('promo_search_engine') not in xlsx_source_test.PROMO_SEARCH_ENGINE_CHOICES:
        state['promo_search_engine'] = 'both'
    state['promo_search_keywords'] = xlsx_source_test.normalize_promo_search_keywords_text(
        state.get('promo_search_keywords'),
        country_code,
    )
    legacy_related_keywords = state.get('related_news_search_keywords')
    legacy_promo_keywords = state.get('promo_search_keywords')
    if (
        not xlsx_source_test.clean_text(legacy_related_keywords)
        and xlsx_source_test.clean_text(legacy_promo_keywords)
        and xlsx_source_test.clean_text(legacy_promo_keywords) != xlsx_source_test.clean_text(xlsx_source_test.default_promo_search_keywords_text(country_code))
    ):
        legacy_related_keywords = legacy_promo_keywords
    state['related_news_search_keywords'] = xlsx_source_test.normalize_related_news_search_keywords_text(
        legacy_related_keywords,
        country_code,
    )
    state['related_news_search_keywords'] = xlsx_source_test.normalize_keyword_blocks_for_storage(
        state['related_news_search_keywords']
    )
    state['report_search_keywords'] = xlsx_source_test.normalize_report_search_keywords_text(
        state.get('report_search_keywords'),
        country_code,
    )
    state['report_search_keywords'] = xlsx_source_test.normalize_keyword_blocks_for_storage(
        state['report_search_keywords']
    )
    return state


def load_source_manager_records(country_code: str = DEFAULT_COUNTRY_CODE) -> list[dict[str, Any]]:
    source_platform_to_known_label: dict[str, str] = {}
    for known_platform in xlsx_source_test.list_available_platform_labels(country_code):
        _, source_platforms, _ = xlsx_source_test.resolve_requested_platforms([known_platform], country_code)
        for source_platform in source_platforms:
            source_platform_to_known_label.setdefault(str(source_platform), known_platform)

    records = source_manager.load_source_registry(str(country_path(country_code, 'extra_sources_path')))
    for row in records:
        raw_selector_label = xlsx_source_test.display_platform_label(str(row.get('platform') or ''), country_code)
        row['platform_selector_label'] = raw_selector_label
        row['platform_selector_display_label'] = user_platform_display_label(raw_selector_label)
        row['platform_filter_label'] = source_platform_to_known_label.get(str(row.get('platform') or ''), '')
        row['platform_filter_display_label'] = user_platform_display_label(row['platform_filter_label'])
        if str(row.get('side') or '').strip() == 'media':
            row['platform_display'] = user_platform_display_label(
                source_manager.display_platform(row.get('platform', ''), row.get('side', ''))
            )
        else:
            row['platform_display'] = user_platform_display_label(
                xlsx_source_test.display_platform_label(str(row.get('platform') or ''), country_code)
            )
    records.sort(key=lambda row: (row['platform'], row['side'], row['source_url']))
    return records


PROJECT_SOURCE_COUNTRY_CODES = {
    'jp': 'japan',
    'fr': 'france',
    'de': 'germany',
    'es': 'es',
    'it': 'italy',
    'gb': 'gb',
    'us': 'us',
    'br': 'br',
    'mx': 'mx',
    'nl': 'nl',
    'pl': 'pl',
    'my': 'my',
    'sg': 'sg',
    'vn': 'vn',
    'kr': 'kr',
    'au': 'au',
    'tr': 'tr',
    'cn': 'cn',
    'id': 'id',
    'th': 'th',
    'ph': 'ph',
}


def normalize_project_source_item_payload(item: Any) -> dict[str, Any] | None:
    if isinstance(item, str):
      raw_url = item
      raw_description = ''
      raw_item: dict[str, Any] = {}
    elif isinstance(item, dict):
      raw_item = item
      raw_url = str(item.get('url') or item.get('source_url') or '').strip()
      raw_description = str(item.get('description') or '').strip()
    else:
      return None
    source_url = source_manager.normalize_source_url(raw_url)
    if not source_url:
      return None
    normalized_item: dict[str, Any] = {
      'url': source_url,
      'description': raw_description,
    }
    for key in ['country', 'brand', 'source_type', 'favicon', 'created_time', 'created_by', 'website_name', 'domain']:
        value = raw_item.get(key)
        if value is not None:
            normalized_item[key] = str(value).strip()
    normalized_item['domain'] = urlparse(source_url).netloc.lower()
    return normalized_item


def normalize_project_source_payload(payload: Any) -> dict[str, list[dict[str, Any]]]:
    if not isinstance(payload, dict):
        return {}
    normalized: dict[str, list[dict[str, Any]]] = {}
    for ui_code in PROJECT_SOURCE_COUNTRY_CODES:
        raw_items = payload.get(ui_code)
        if not isinstance(raw_items, list):
            normalized[ui_code] = []
            continue
        items: list[dict[str, Any]] = []
        for raw_item in raw_items:
            item = normalize_project_source_item_payload(raw_item)
            if not item:
                continue
            items.append(item)
        normalized[ui_code] = items
    return normalized


def default_project_source_description_by_country() -> dict[str, dict[str, str]]:
    defaults = build_project_source_urls_by_country(include_user_saved=False)
    return {
        country_code: {
            source_manager.normalize_source_url(str(item.get('url') or '')): str(item.get('description') or '').strip()
            for item in items
            if isinstance(item, dict) and str(item.get('url') or '').strip()
        }
        for country_code, items in defaults.items()
    }


def normalize_project_source_payload_for_save(payload: Any, *, default_descriptions: dict[str, dict[str, str]] | None = None) -> dict[str, list[dict[str, Any]]]:
    normalized = normalize_project_source_payload(payload)
    for ui_code, items in normalized.items():
        for item in items:
            source_url = str(item.get('url') or '').strip()
            metadata = infer_project_source_metadata(source_url)
            item['description'] = metadata['description']
            item['brand'] = metadata['brand']
            item['source_type'] = metadata['source_type']
            item['website_name'] = metadata['website_name']
            item['domain'] = metadata['domain']
            if not str(item.get('favicon') or '').strip():
                item['favicon'] = metadata['favicon']
    return normalized


def refresh_project_source_descriptions(payload: Any) -> dict[str, list[dict[str, Any]]]:
    normalized = normalize_project_source_payload(payload)
    for items in normalized.values():
        for item in items:
            source_url = str(item.get('url') or '').strip()
            metadata = infer_project_source_metadata(source_url)
            item['description'] = metadata['description']
            item['brand'] = metadata['brand']
            item['source_type'] = metadata['source_type']
            item['website_name'] = metadata['website_name']
            item['domain'] = metadata['domain']
            if not str(item.get('favicon') or '').strip():
                item['favicon'] = metadata['favicon']
    return normalized


def dedupe_project_source_payload(payload: Any) -> dict[str, list[dict[str, Any]]]:
    normalized = normalize_project_source_payload(payload)
    for ui_code, items in normalized.items():
        seen_urls: set[str] = set()
        deduped: list[dict[str, Any]] = []
        for item in items:
            source_url = source_manager.normalize_source_url(str(item.get('url') or '').strip())
            if not source_url or source_url in seen_urls:
                continue
            seen_urls.add(source_url)
            item['url'] = source_url
            deduped.append(item)
        normalized[ui_code] = deduped
    return normalized


_PROJECT_SOURCE_DISPLAY_CACHE: OrderedDict[bytes, bytes] = OrderedDict()
_PROJECT_SOURCE_DISPLAY_CACHE_LOCK = threading.Lock()
_PROJECT_SOURCE_DISPLAY_CACHE_LIMIT = 64


def normalize_project_sources_for_display(payload: Any) -> dict[str, list[dict[str, Any]]]:
    # 结果只取决于传进来的网址列表；首页一次要把同样几份列表整理六遍，每遍几十毫秒。
    # 按内容摘要缓存，每次返回独立副本。
    try:
        key = hashlib.blake2b(marshal.dumps(payload), digest_size=16).digest()
    except (TypeError, ValueError):
        return refresh_project_source_descriptions(dedupe_project_source_payload(payload))
    with _PROJECT_SOURCE_DISPLAY_CACHE_LOCK:
        cached = _PROJECT_SOURCE_DISPLAY_CACHE.get(key)
        if cached is not None:
            _PROJECT_SOURCE_DISPLAY_CACHE.move_to_end(key)
    if cached is not None:
        return marshal.loads(cached)
    result = refresh_project_source_descriptions(dedupe_project_source_payload(payload))
    try:
        blob = marshal.dumps(result)
    except (TypeError, ValueError):
        return result
    with _PROJECT_SOURCE_DISPLAY_CACHE_LOCK:
        _PROJECT_SOURCE_DISPLAY_CACHE[key] = blob
        while len(_PROJECT_SOURCE_DISPLAY_CACHE) > _PROJECT_SOURCE_DISPLAY_CACHE_LIMIT:
            _PROJECT_SOURCE_DISPLAY_CACHE.popitem(last=False)
    return result


def refresh_project_source_descriptions_in_settings(payload: dict[str, Any]) -> bool:
    changed = False
    template_sources = payload.get(DEFAULT_PROJECT_SOURCE_TEMPLATE_KEY)
    if isinstance(template_sources, dict):
        refreshed = normalize_project_sources_for_display(template_sources)
        if refreshed != template_sources:
            payload[DEFAULT_PROJECT_SOURCE_TEMPLATE_KEY] = refreshed
            changed = True
    all_user_sources = payload.get('user_project_source_urls_by_country')
    if isinstance(all_user_sources, dict):
        for user_key, user_sources in list(all_user_sources.items()):
            if not isinstance(user_sources, dict):
                continue
            refreshed = normalize_project_sources_for_display(user_sources)
            if refreshed != user_sources:
                all_user_sources[user_key] = refreshed
                changed = True
        payload['user_project_source_urls_by_country'] = all_user_sources
    return changed


def read_current_user_project_sources() -> dict[str, list[dict[str, Any]]] | None:
    user_key = app_settings_user_key(current_user_storage_key())
    if not user_key:
        return None
    payload = read_app_settings()
    all_user_sources = payload.get('user_project_source_urls_by_country')
    if not isinstance(all_user_sources, dict):
        return None
    user_payload = all_user_sources.get(user_key)
    if not isinstance(user_payload, dict):
        return None
    normalized_payload = normalize_project_sources_for_display(user_payload)
    if not project_source_payload_has_urls(normalized_payload):
        return None
    return normalized_payload


def read_or_initialize_current_user_project_sources() -> dict[str, list[dict[str, Any]]] | None:
    sources = read_current_user_project_sources()
    if sources is not None:
        return sources
    user_key = app_settings_user_key(current_user_storage_key())
    if not user_key:
        return None
    payload = read_app_settings()
    default_sources = template_user_project_sources(payload)
    if not project_source_payload_has_urls(default_sources):
        return None
    all_user_sources = payload.get('user_project_source_urls_by_country')
    if not isinstance(all_user_sources, dict):
        all_user_sources = {}
    all_user_sources[user_key] = deepcopy(default_sources)
    payload['user_project_source_urls_by_country'] = all_user_sources
    write_app_settings(payload)
    return normalize_project_sources_for_display(default_sources)


def persist_current_user_project_sources(sources_by_country: dict[str, list[dict[str, Any]]]) -> None:
    user_key = app_settings_user_key(current_user_storage_key())
    payload = read_app_settings()
    all_user_sources = payload.get('user_project_source_urls_by_country')
    if not isinstance(all_user_sources, dict):
        all_user_sources = {}
    all_user_sources[user_key] = normalize_project_sources_for_display(normalize_project_source_payload_for_save(sources_by_country))
    payload['user_project_source_urls_by_country'] = all_user_sources
    bump_user_config_version(payload)
    write_app_settings(payload)


def persist_current_user_project_sources_for_country(ui_country: str, sources: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    ui_country = str(ui_country or '').strip().lower()
    current_sources = read_current_user_project_sources()
    if current_sources is None:
        current_sources = build_project_source_urls_by_country(include_user_saved=False)
    current_sources[ui_country] = sources
    persist_current_user_project_sources(current_sources)
    return read_current_user_project_sources() or current_sources


def project_source_description(platform: str, side: str) -> str:
    platform_label = user_platform_display_label(str(platform or '').strip()) or '目标网站'
    side_key = str(side or '').strip()
    description_parts = {
        'buyer': ('消费者平台', '购物活动与平台资讯'),
        'seller': ('卖家中心', '卖家政策与运营信息'),
        'media': ('官方资讯', '企业新闻与业务动态'),
    }
    site_type, focus = description_parts.get(side_key, ('目标来源', '搜索配置与站点动态'))
    return f'{platform_label} | {site_type}（{focus}）'


def project_source_ui_country_label(ui_code: str) -> str:
    labels = {
        'jp': '日本',
        'fr': '法国',
        'de': '德国',
        'es': '西班牙',
        'it': '意大利',
        'gb': '英国',
        'us': '美国',
        'br': '巴西',
        'mx': '墨西哥',
        'nl': '荷兰',
        'pl': '波兰',
        'my': '马来西亚',
        'sg': '新加坡',
        'vn': '越南',
        'kr': '韩国',
        'au': '澳大利亚',
        'tr': '土耳其',
        'cn': '中国',
        'id': '印度尼西亚',
        'th': '泰国',
        'ph': '菲律宾',
    }
    return labels.get(ui_code, ui_code)


def project_source_normalize_add_url(raw_url: str) -> str:
    text = str(raw_url or '').strip()
    if not text:
        return ''
    if not re.match(r'^https?://', text, flags=re.I):
        text = f'https://{text}'
    elif text.lower().startswith('http://'):
        text = f'https://{text[7:]}'
    parsed = urlparse(text)
    if parsed.scheme not in {'http', 'https'} or not parsed.netloc or '.' not in parsed.netloc:
        return ''
    return source_manager.normalize_source_url(text)


def project_source_favicon_url(source_url: str) -> str:
    parsed = urlparse(source_url)
    if not parsed.scheme or not parsed.netloc:
        return ''
    return f'{parsed.scheme}://{parsed.netloc}/favicon.ico'


def project_source_brand_from_domain(domain: str) -> str:
    lowered = domain.lower()
    brand_rules = [
        ('amazon', 'Amazon'),
        ('rakuten', 'Rakuten Ichiba'),
        ('qoo10', 'Qoo10'),
        ('temu', 'TEMU'),
        ('shein', 'SHEIN'),
        ('tiktok', 'TikTok'),
        ('forbes', 'Forbes'),
        ('nbcnews', 'NBC News'),
        ('reuters', 'Reuters'),
        ('bloomberg', 'Bloomberg'),
        ('cnn', 'CNN'),
        ('nikkei', 'Nikkei'),
        ('prtimes', 'PR TIMES'),
        ('yahoo', 'Yahoo! Japan News'),
        ('fashionsnap', 'FashionSnap'),
        ('wsj', 'WSJ'),
        ('handelsblatt', 'Handelsblatt'),
        ('heise', 'Heise'),
        ('wiwo', 'WirtschaftsWoche'),
        ('faz', 'FAZ'),
        ('ecommercegermany', 'Ecommerce Germany News'),
        ('ohn.haendlerbund', 'OnlinehändlerNews'),
        ('haendlerbund', 'OnlinehändlerNews'),
        ('presseportal', 'Presseportal'),
        ('wortfilter', 'Wortfilter'),
        ('computerbild', 'Computer Bild'),
        ('supermarktblog', 'Supermarktblog'),
        ('ecommercenews.eu', 'Ecommerce News Europe'),
        ('t3n.de', 't3n'),
        ('netzwelt', 'Netzwelt'),
        ('otto.de', 'Otto'),
        ('zalando', 'Zalando'),
        ('ebay', 'eBay'),
        ('mediamarkt', 'MediaMarkt / Saturn'),
        ('saturn.de', 'MediaMarkt / Saturn'),
        ('amz123', 'AMZ123'),
        ('pai.com.cn', '派代'),
    ]
    for token, label in brand_rules:
        if token in lowered:
            return label
    parts = [part for part in domain.split('.') if part and part not in {'www', 'co', 'com', 'net', 'org'}]
    return parts[0].capitalize() if parts else '目标网站'


def project_source_description_from_parts(subject: str, site_name: str, content_type: str) -> str:
    clean_subject = news_crawler.clean_text(subject) or '目标网站'
    clean_site = news_crawler.clean_text(site_name) or clean_subject
    clean_content = news_crawler.clean_text(content_type) or '搜索配置与站点动态'
    return f'{clean_subject} | {clean_site}（{clean_content}）'


def project_source_specific_match(domain: str, path: str) -> tuple[str, str, str, str] | None:
    haystack = f'{domain}{path}'.lower()
    rules: list[tuple[tuple[str, ...], tuple[str, str, str, str]]] = [
        (('sellercentral.amazon.',), ('Amazon', 'Seller Central Japan', '卖家中心/卖家政策与运营信息', 'seller')),
        (('amazon.co.jp/gp/help', 'amazon.com/gp/help', 'amazon.co.uk/gp/help', 'amazon.de/gp/help', 'amazon.fr/gp/help', 'amazon.es/gp/help', 'amazon.it/gp/help'), ('Amazon', 'Amazon Help Center', '帮助中心/购物说明与服务支持', 'help')),
        (('sell.amazon.', 'sell.amazon.com', 'sell.amazon.co'), ('Amazon', 'Sell on Amazon', '卖家招募/开店政策与运营信息', 'seller')),
        (('aboutamazon.', 'aboutamazon.com'), ('Amazon', 'About Amazon', '官方资讯/企业新闻与业务动态', 'official')),
        (('amazon.co.jp',), ('Amazon', 'Amazon Japan', '消费者平台/购物及平台资讯', 'buyer')),
        (('amazon.com', 'amazon.co.uk', 'amazon.de', 'amazon.fr', 'amazon.es', 'amazon.it', 'amazon.com.br', 'amazon.com.mx'), ('Amazon', 'Amazon Marketplace', '消费者平台/购物活动与平台资讯', 'buyer')),
        (('rakuten.co.jp/info', 'corp.rakuten', 'global.rakuten.com/corp', 'rakuten.com/corp'), ('Rakuten Ichiba', 'Rakuten News', '官方资讯/平台业务动态', 'official')),
        (('rakuten.co.jp', 'rakuten.com'), ('Rakuten Ichiba', 'Rakuten Ichiba', '消费者平台/购物活动与平台资讯', 'buyer')),
        (('seller.qoo10', 'qsm.qoo10', 'qoo10.jp/gmkt.inc/seller'), ('Qoo10', 'Qoo10 Seller', '卖家中心/卖家政策与运营信息', 'seller')),
        (('qoo10.jp/gmkt.inc/cs/nhelp', 'qoo10.jp/gmkt.inc/cs', 'qoo10.com/gmkt.inc/cs'), ('Qoo10', 'Qoo10 Help Center', '帮助中心/购物说明与服务支持', 'help')),
        (('qoo10.jp', 'qoo10.com'), ('Qoo10', 'Qoo10 Japan', '消费者平台/购物活动与平台资讯', 'buyer')),
        (('seller.tiktok', 'shop.tiktok.com/business', 'tiktok.com/business'), ('TikTok', 'TikTok Shop Seller Center', '卖家中心/卖家政策与运营信息', 'seller')),
        (('newsroom.tiktok',), ('TikTok', 'TikTok Newsroom', '官方资讯/平台动态与业务公告', 'official')),
        (('netshop.impress.co.jp', 'netshop.watch.impress.co.jp'), ('TikTok', 'NetShop Watch', '电商趋势/平台动态', 'media')),
        (('tiktok.com',), ('TikTok', 'TikTok Shop', '社交电商平台/购物内容与平台资讯', 'buyer')),
        (('seller.temu', 'partner.temu'), ('TEMU', 'TEMU Seller Center', '卖家中心/卖家政策与运营信息', 'seller')),
        (('temu.com',), ('TEMU', 'TEMU', '消费者平台/购物活动与平台资讯', 'buyer')),
        (('seller.shein', 'sheinbusiness', 'shein.com/seller'), ('SHEIN', 'SHEIN Seller', '卖家中心/卖家政策与运营信息', 'seller')),
        (('shein.com',), ('SHEIN', 'SHEIN', '消费者平台/时尚购物与平台资讯', 'buyer')),
        (('prtimes.jp',), ('PR TIMES', '日本最大新闻稿与企业公告平台', '企业新闻/品牌动态', 'media')),
        (('nikkei.com',), ('Nikkei', '日本经济新闻', '经济/监管/行业权威媒体', 'media')),
        (('news.yahoo.co.jp', 'finance.yahoo.co.jp'), ('Yahoo! Japan News', '日本大型新闻聚合平台', '商业/消费/社会资讯', 'media')),
        (('forbes.com',), ('Forbes', '全球商业趋势与跨境电商分析媒体', '商业/行业趋势', 'media')),
        (('nbcnews.com/business',), ('NBC News', 'Business', '全球商业/供应链/电商趋势媒体', 'media')),
        (('reuters.com/business',), ('Reuters', 'Business', '全球商业/跨境/监管快速新闻源', 'media')),
        (('bloomberg.com',), ('Bloomberg', 'Business', '全球财经/供应链/电商趋势媒体', 'media')),
        (('cnn.com/business',), ('CNN', 'Business', '国际商业科技与零售趋势媒体', 'media')),
        (('fashionsnap.com',), ('FashionSnap', 'FashionSnap', '日本时尚×EC行业媒体/消费趋势', 'media')),
        (('wsj.com',), ('WSJ', 'Business', '电商巨头战略与市场洞察', 'media')),
        (('handelsblatt.com',), ('Handelsblatt', 'Handelsblatt', '德国商业/零售与监管资讯', 'media')),
        (('heise.de',), ('Heise', 'Heise', '科技商业/平台技术与监管资讯', 'media')),
        (('wiwo.de',), ('WirtschaftsWoche', 'WirtschaftsWoche', '德国经济/商业趋势媒体', 'media')),
        (('faz.net',), ('FAZ', 'Frankfurter Allgemeine Zeitung', '德国经济/监管/行业资讯', 'media')),
        (('ecommercegermany',), ('Ecommerce Germany News', 'Ecommerce Germany News', '德国电商行业趋势与平台动态', 'media')),
        (('ohn.haendlerbund.de', 'haendlerbund.de'), ('OnlinehändlerNews', 'OnlinehändlerNews', '德国头部电商卖家门户/平台政策与物流动态', 'media')),
        (('presseportal.de',), ('Presseportal', 'Presseportal Deutschland', '德国权威企业新闻稿发布站/零售与电商动态', 'media')),
        (('wortfilter.de',), ('Wortfilter', 'Wortfilter', '德国电商市场与卖家生态深度专栏', 'media')),
        (('computerbild.de',), ('Computer Bild', 'Computer Bild', '德国消费数码与网购平台资讯', 'media')),
        (('supermarktblog.com',), ('Supermarktblog', 'Supermarktblog', '德国在线零售与即时配送行业专栏', 'media')),
        (('ecommercenews.eu',), ('Ecommerce News Europe', 'Ecommerce News Europe', '欧洲及德国跨境电商与平台监管媒体', 'media')),
        (('t3n.de',), ('t3n', 't3n E-Commerce', '德国数字经济与电商科技媒体', 'media')),
        (('netzwelt.de',), ('Netzwelt', 'Netzwelt', '德国科技与线上消费资讯门户', 'media')),
        (('otto.de/unternehmen', 'ottogroup.com'), ('Otto', 'OTTO Newsroom', '官方资讯/企业新闻与平台动态', 'official')),
        (('otto.de',), ('Otto', 'OTTO', '消费者平台/本土综合零售电商', 'buyer')),
        (('corporate.zalando.com',), ('Zalando', 'Zalando Corporate Newsroom', '官方资讯/企业新闻与业务动态', 'official')),
        (('zalando.de', 'zalando.com'), ('Zalando', 'Zalando', '消费者平台/时尚电商平台资讯', 'buyer')),
        (('ebayinc.com/stories/news', 'ebayinc.com'), ('eBay', 'eBay Newsroom', '官方资讯/平台动态与企业新闻', 'official')),
        (('ebay.de',), ('eBay', 'eBay Deutschland', '消费者平台/本土电商交易平台', 'buyer')),
        (('mediamarktsaturn.com', 'mediamarkt.de', 'saturn.de'), ('MediaMarkt / Saturn', 'MediaMarktSaturn', '消费者平台/德国电子零售巨头资讯', 'buyer')),
        (('amz123.com',), ('AMZ123', 'AMZ123', '跨境电商/卖家运营与平台动态', 'media')),
        (('pai.com.cn',), ('派代', '派代网', '中国电商行业/品牌与平台动态', 'media')),
    ]
    for tokens, result in rules:
        if any(token in haystack for token in tokens):
            return result
    return None


def project_source_generic_site_name(domain: str, path: str, brand: str) -> tuple[str, str, str]:
    haystack = f'{domain}{path}'.lower()
    if any(token in haystack for token in ['seller', 'sellercentral', 'merchant', 'qsm', 'rms', 'sell-on', '/sell']):
        return brand, f'{brand} Seller Center', '卖家中心/卖家政策与运营信息'
    if any(token in haystack for token in ['help', 'support', 'faq', 'nhelp']):
        return brand, f'{brand} Help Center', '帮助中心/使用说明与服务支持'
    if any(token in haystack for token in ['newsroom', 'press', 'about', 'corp', 'corporate', 'news']):
        return brand, f'{brand} Newsroom', '官方资讯/企业新闻与业务动态'
    media_domains = ['news', 'forbes', 'reuters', 'bloomberg', 'cnn', 'nikkei', 'prtimes', 'yahoo', 'wsj', 'handelsblatt', 'heise', 'wiwo', 'faz']
    if any(token in domain for token in media_domains):
        return brand, brand, '行业媒体/商业资讯与平台动态'
    return brand, brand, '目标网站/搜索配置与站点动态'


def infer_project_source_metadata(source_url: str) -> dict[str, str]:
    # 只看网址本身推断，首页一次要推断两千多遍：按网址缓存，返回副本
    if isinstance(source_url, str):
        return dict(_infer_project_source_metadata_cached(source_url))
    return _infer_project_source_metadata_uncached(source_url)


@lru_cache(maxsize=8192)
def _infer_project_source_metadata_cached(source_url: str) -> dict[str, str]:
    return _infer_project_source_metadata_uncached(source_url)


def _infer_project_source_metadata_uncached(source_url: str) -> dict[str, str]:
    parsed = urlparse(source_url)
    domain = parsed.netloc.lower()
    path = parsed.path.lower()
    specific = project_source_specific_match(domain, path)
    if specific:
        brand, website_name, content_type, source_type = specific
    else:
        brand = project_source_brand_from_domain(domain)
        brand, website_name, content_type = project_source_generic_site_name(domain, path, brand)
        if '卖家中心' in content_type:
            source_type = 'seller'
        elif '帮助中心' in content_type:
            source_type = 'help'
        elif '官方资讯' in content_type:
            source_type = 'official'
        elif '媒体' in content_type:
            source_type = 'media'
        else:
            source_type = 'pending'
    if brand == '目标网站':
        website_name = domain
    return {
        'domain': domain,
        'brand': brand,
        'source_type': source_type,
        'website_name': website_name,
        'description': project_source_description_from_parts(brand, website_name, content_type),
        'favicon': project_source_favicon_url(source_url),
    }


def check_project_source_reachable(source_url: str) -> bool:
    headers = {'User-Agent': 'Mozilla/5.0 (compatible; MarketNewsCrawler/1.0)'}
    try:
        response = requests.get(source_url, headers=headers, timeout=8, allow_redirects=True, stream=True)
        try:
            return response.status_code < 500
        finally:
            response.close()
    except requests.exceptions.RequestException:
        return False


def split_project_source_urls(raw_text: str) -> list[str]:
    parts = re.split(r'[\n,，]+', str(raw_text or ''))
    return [part.strip() for part in parts if part and part.strip()]


def build_project_source_item(source_url: str, ui_country: str, created_by: str) -> dict[str, str]:
    metadata = infer_project_source_metadata(source_url)
    return {
        'url': source_url,
        'country': project_source_ui_country_label(ui_country),
        'brand': metadata['brand'],
        'source_type': metadata['source_type'],
        'description': metadata['description'],
        'favicon': metadata['favicon'],
        'website_name': metadata['website_name'],
        'domain': metadata['domain'],
        'created_time': datetime.now().isoformat(timespec='seconds'),
        'created_by': created_by,
    }


def build_project_source_urls_by_country(*, include_user_saved: bool = True) -> dict[str, list[dict[str, str]]]:
    def build_default_sources() -> dict[str, list[dict[str, str]]]:
        payload: dict[str, list[dict[str, str]]] = {}
        for ui_code, country_code in PROJECT_SOURCE_COUNTRY_CODES.items():
            try:
                country_config = get_country_config(country_code)
                ensure_country_support_files(country_config)
                records = source_manager.load_source_registry(str(country_path(country_code, 'extra_sources_path')))
                if not records:
                    template_extra_sources_path = BASE_DIR / str(country_config.get('extra_sources_path') or '')
                    records = source_manager.load_source_registry(str(template_extra_sources_path))
            except Exception:
                records = []
            source_items: list[dict[str, str]] = []
            for record in records:
                if not bool(record.get('active', True)):
                    continue
                source_url = str(record.get('source_url') or '').strip()
                if not source_url:
                    continue
                metadata = infer_project_source_metadata(source_url)
                description = metadata['description']
                source_items.append({'url': source_url, 'description': description or '目标搜索网址'})
            payload[ui_code] = source_items
        return normalize_project_sources_for_display(payload)

    default_sources = build_default_sources()
    if include_user_saved:
        saved_sources = read_or_initialize_current_user_project_sources()
        if saved_sources is not None:
            for ui_code, default_items in default_sources.items():
                if not saved_sources.get(ui_code) and default_items:
                    saved_sources[ui_code] = default_items
            return normalize_project_sources_for_display(saved_sources)

    return normalize_project_sources_for_display(default_sources)


def request_json_object() -> dict[str, Any]:
    """请求体按 JSON 对象读。数组、字符串、坏 JSON 都当空对象，免得后面 .get() 报 500。"""
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}


def parse_bool_arg(value: Any) -> bool:
    normalized = str(value or '').strip().lower()
    return normalized in {'1', 'true', 'yes', 'on'}


def clamp_int(value: float, minimum: int, maximum: int) -> int:
    return max(minimum, min(maximum, int(round(value))))


def clamp_float(value: float, minimum: float, maximum: float) -> float:
    return max(minimum, min(maximum, float(value)))


def round_progress_percent(value: float) -> float:
    return round(clamp_float(value, 0.0, 100.0), 2)


def format_seconds(total_seconds: int | float | None) -> str:
    if total_seconds is None:
        return '00:00'
    seconds = max(0, int(round(float(total_seconds))))
    hours, remainder = divmod(seconds, 3600)
    minutes, remain = divmod(remainder, 60)
    if hours:
        return f'{hours:02d}:{minutes:02d}:{remain:02d}'
    return f'{minutes:02d}:{remain:02d}'

def read_job_timing_history() -> dict[str, list[dict[str, Any]]]:
    if not JOB_TIMING_HISTORY_PATH.exists():
        return {'news_runs': [], 'source_runs': []}
    try:
        payload = json.loads(JOB_TIMING_HISTORY_PATH.read_text(encoding='utf-8'))
    except Exception:
        return {'news_runs': [], 'source_runs': []}
    if not isinstance(payload, dict):
        return {'news_runs': [], 'source_runs': []}
    return {
        'news_runs': payload.get('news_runs') if isinstance(payload.get('news_runs'), list) else [],
        'source_runs': payload.get('source_runs') if isinstance(payload.get('source_runs'), list) else [],
    }


def write_job_timing_history(payload: dict[str, list[dict[str, Any]]]) -> None:
    JOB_TIMING_HISTORY_PATH.write_text(
        json.dumps(
            {
                'version': 1,
                'updated_at': int(time.time()),
                'news_runs': payload.get('news_runs', [])[-TIMING_HISTORY_LIMIT:],
                'source_runs': payload.get('source_runs', [])[-TIMING_HISTORY_LIMIT:],
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding='utf-8',
    )


def weighted_average(values: list[tuple[float, float]]) -> float | None:
    total_weight = 0.0
    weighted_total = 0.0
    for value, weight in values:
        if value <= 0 or weight <= 0:
            continue
        total_weight += weight
        weighted_total += value * weight
    if total_weight <= 0:
        return None
    return weighted_total / total_weight


def news_history_weight(record: dict[str, Any], *, total_sites: int, promo_enabled: bool, ai_enabled: bool) -> float:
    weight = 1.0
    if bool(record.get('promo_search_enabled')) == promo_enabled:
        weight += 1.2
    if bool(record.get('ai_filter_enabled')) == ai_enabled:
        weight += 1.2
    record_sites = max(1, int(record.get('total_sites') or 0))
    if total_sites > 0:
        site_ratio = min(record_sites, total_sites) / max(record_sites, total_sites)
        weight += site_ratio
    return weight


def source_history_weight(record: dict[str, Any], *, action: str, skip_api: bool) -> float:
    weight = 1.0
    if str(record.get('action') or '') == action:
        weight += 1.5
    if bool(record.get('skip_api')) == skip_api:
        weight += 0.8
    return weight


def average_news_stage_seconds(
    records: list[dict[str, Any]],
    stage_name: str,
    *,
    total_sites: int,
    promo_enabled: bool,
    ai_enabled: bool,
) -> float | None:
    return weighted_average(
        [
            (
                float((record.get('stage_timings') or {}).get(stage_name) or 0),
                news_history_weight(record, total_sites=total_sites, promo_enabled=promo_enabled, ai_enabled=ai_enabled),
            )
            for record in records
        ]
    )


def average_news_crawl_per_site_seconds(
    records: list[dict[str, Any]],
    *,
    total_sites: int,
    promo_enabled: bool,
    ai_enabled: bool,
) -> float | None:
    values: list[tuple[float, float]] = []
    for record in records:
        stage_timings = record.get('stage_timings') or {}
        record_sites = max(1, int(record.get('total_sites') or 0))
        crawl_seconds = float(stage_timings.get('crawl_site') or 0)
        if crawl_seconds <= 0:
            continue
        values.append(
            (
                crawl_seconds / record_sites,
                news_history_weight(record, total_sites=total_sites, promo_enabled=promo_enabled, ai_enabled=ai_enabled),
            )
        )
    return weighted_average(values)


def average_news_promo_per_task_seconds(
    records: list[dict[str, Any]],
    *,
    total_sites: int,
    promo_enabled: bool,
    ai_enabled: bool,
) -> float | None:
    values: list[tuple[float, float]] = []
    for record in records:
        task_count = max(1, int(record.get('promo_task_count') or 0))
        promo_seconds = float((record.get('stage_timings') or {}).get('promo_search') or 0)
        if promo_seconds <= 0:
            continue
        values.append(
            (
                promo_seconds / task_count,
                news_history_weight(record, total_sites=total_sites, promo_enabled=promo_enabled, ai_enabled=ai_enabled),
            )
        )
    return weighted_average(values)


def average_news_capability_refresh_per_site_seconds(
    records: list[dict[str, Any]],
    *,
    total_sites: int,
    promo_enabled: bool,
    ai_enabled: bool,
) -> float | None:
    values: list[tuple[float, float]] = []
    for record in records:
        record_sites = max(1, int(record.get('total_sites') or 0))
        refresh_seconds = float((record.get('stage_timings') or {}).get('capability_refresh') or 0)
        if refresh_seconds <= 0:
            continue
        values.append(
            (
                refresh_seconds / record_sites,
                news_history_weight(record, total_sites=total_sites, promo_enabled=promo_enabled, ai_enabled=ai_enabled),
            )
        )
    return weighted_average(values)


def average_source_stage_seconds(records: list[dict[str, Any]], stage_name: str, *, action: str, skip_api: bool) -> float | None:
    return weighted_average(
        [
            (
                float((record.get('stage_timings') or {}).get(stage_name) or 0),
                source_history_weight(record, action=action, skip_api=skip_api),
            )
            for record in records
        ]
    )


def build_news_timing_profile(argv: list[str]) -> dict[str, Any]:
    args = xlsx_source_test.parse_args(argv)
    total_sites, _, _, selected_platform_count = estimate_news_site_counts(argv)
    promo_enabled = bool(getattr(args, 'promo_search', False) or getattr(args, 'search_related_news', False) or getattr(args, 'search_report_ranking', False))
    ai_enabled = getattr(args, 'survey_filter_mode', USER_DEFAULT_SURVEY_FILTER_MODE) in {'ai', 'ai_keyword'}
    promo_task_count = len(
        xlsx_source_test.build_promo_search_tasks(
            args.platforms,
            args.promo_search_engine,
            getattr(args, 'promo_search_keywords', ''),
            survey_indicators=xlsx_source_test.load_survey_indicators_from_xlsx(args.xlsx),
            related_news_enabled=bool(getattr(args, 'search_related_news', False)),
            related_news_keywords_text=getattr(args, 'related_news_search_keywords', ''),
            report_ranking_enabled=bool(getattr(args, 'search_report_ranking', False)),
            report_keywords_text=getattr(args, 'report_search_keywords', ''),
            country_code=args.country,
        )
    ) if promo_enabled else 0

    history = read_job_timing_history().get('news_runs', [])
    fallback_setup = 5
    fallback_crawl = max(10, total_sites * 6)
    fallback_promo = 0 if not promo_enabled else max(10, 8 + promo_task_count * 2)
    fallback_finalize = max(
        28,
        24 + total_sites + (52 if ai_enabled else 18) + (12 if promo_enabled else 0) + max(0, promo_task_count // 3),
    )
    fallback_refresh = max(8, min(60, total_sites * 2))

    setup_avg = average_news_stage_seconds(history, 'setup', total_sites=total_sites, promo_enabled=promo_enabled, ai_enabled=ai_enabled)
    crawl_per_site_avg = average_news_crawl_per_site_seconds(history, total_sites=total_sites, promo_enabled=promo_enabled, ai_enabled=ai_enabled)
    promo_per_task_avg = average_news_promo_per_task_seconds(history, total_sites=total_sites, promo_enabled=promo_enabled, ai_enabled=ai_enabled)
    finalize_avg = average_news_stage_seconds(history, 'finalize', total_sites=total_sites, promo_enabled=promo_enabled, ai_enabled=ai_enabled)
    translation_avg = average_news_stage_seconds(history, 'translation', total_sites=total_sites, promo_enabled=promo_enabled, ai_enabled=ai_enabled)
    survey_filter_avg = average_news_stage_seconds(history, 'survey_filter', total_sites=total_sites, promo_enabled=promo_enabled, ai_enabled=ai_enabled)
    ai_dedupe_avg = average_news_stage_seconds(history, 'ai_dedupe', total_sites=total_sites, promo_enabled=promo_enabled, ai_enabled=ai_enabled)
    finalize_output_avg = average_news_stage_seconds(history, 'finalize_output', total_sites=total_sites, promo_enabled=promo_enabled, ai_enabled=ai_enabled)
    refresh_per_site_avg = average_news_capability_refresh_per_site_seconds(history, total_sites=total_sites, promo_enabled=promo_enabled, ai_enabled=ai_enabled)

    setup_seconds = int(round(((setup_avg or fallback_setup) * 0.7) + (fallback_setup * 0.3)))
    crawl_seconds = int(round((((crawl_per_site_avg or (fallback_crawl / max(total_sites, 1))) * total_sites) * 0.75) + (fallback_crawl * 0.25)))
    promo_seconds = 0 if not promo_enabled else int(round((((promo_per_task_avg or (fallback_promo / max(promo_task_count, 1))) * promo_task_count) * 0.75) + (fallback_promo * 0.25)))
    finalize_seconds = int(round(((finalize_avg or fallback_finalize) * 0.7) + (fallback_finalize * 0.3)))
    refresh_seconds = int(round((((refresh_per_site_avg or (fallback_refresh / max(total_sites, 1))) * total_sites) * 0.65) + (fallback_refresh * 0.35)))

    if crawl_seconds > 0:
        crawl_seconds = min(crawl_seconds, max(10, 4 + total_sites * 5))
    if promo_enabled and promo_seconds > 0:
        promo_seconds = min(promo_seconds, max(10, 6 + promo_task_count * 2))
        finalize_seconds = max(finalize_seconds, promo_seconds + (36 if ai_enabled else 18))

    postprocess_total_seconds = max(12, finalize_seconds)
    if ai_enabled:
        fallback_translation_seconds = max(8, int(round(postprocess_total_seconds * 0.08)))
        fallback_survey_filter_seconds = max(18, int(round(postprocess_total_seconds * 0.84)))
        fallback_ai_dedupe_seconds = max(8, int(round(postprocess_total_seconds * 0.06)))
    else:
        fallback_translation_seconds = max(8, int(round(postprocess_total_seconds * 0.18)))
        fallback_survey_filter_seconds = max(12, int(round(postprocess_total_seconds * 0.58)))
        fallback_ai_dedupe_seconds = max(6, int(round(postprocess_total_seconds * 0.08)))
    fallback_output_seconds = max(2, postprocess_total_seconds - fallback_translation_seconds - fallback_survey_filter_seconds - fallback_ai_dedupe_seconds)

    def blend_stage_seconds(stage_avg: float | None, fallback_seconds: int, *, minimum: int) -> int:
        if stage_avg and stage_avg > 0:
            return max(minimum, int(round((stage_avg * 0.8) + (fallback_seconds * 0.2))))
        return max(minimum, fallback_seconds)

    translation_seconds = blend_stage_seconds(translation_avg, fallback_translation_seconds, minimum=8)
    survey_filter_seconds = blend_stage_seconds(survey_filter_avg, fallback_survey_filter_seconds, minimum=12 if not ai_enabled else 18)
    ai_dedupe_seconds = blend_stage_seconds(ai_dedupe_avg, fallback_ai_dedupe_seconds, minimum=4 if not ai_enabled else 6)
    finalize_output_seconds = blend_stage_seconds(finalize_output_avg, fallback_output_seconds, minimum=2)

    stages = {
        'setup': max(3, setup_seconds),
        'crawl_site': max(8, crawl_seconds),
        'promo_search': 0 if not promo_enabled else max(12, promo_seconds),
        'translation': translation_seconds,
        'survey_filter': survey_filter_seconds,
        'ai_dedupe': ai_dedupe_seconds,
        'finalize_output': finalize_output_seconds,
        'capability_refresh': max(4, refresh_seconds),
    }
    total_seconds = sum(seconds for seconds in stages.values() if seconds > 0)
    return {
        'task_kind': 'news',
        'order': NEWS_STAGE_ORDER,
        'stages': stages,
        'total_seconds': max(30, total_seconds),
        'total_sites': total_sites,
        'selected_platform_count': selected_platform_count,
        'promo_enabled': promo_enabled,
        'promo_task_count': promo_task_count,
        'ai_enabled': ai_enabled,
    }


def build_source_manager_timing_profile(source_state: dict[str, Any]) -> dict[str, Any]:
    action = str(source_state.get('source_action') or 'list')
    skip_api = bool(source_state.get('skip_api'))
    history = read_job_timing_history().get('source_runs', [])

    fallback_setup = 3
    if action == 'add':
        fallback_run = 8 if skip_api else 28
    elif action in {'remove', 'reactivate'}:
        fallback_run = 5
    else:
        fallback_run = 4

    setup_avg = average_source_stage_seconds(history, 'setup', action=action, skip_api=skip_api)
    run_avg = average_source_stage_seconds(history, 'run', action=action, skip_api=skip_api)
    setup_seconds = int(round(((setup_avg or fallback_setup) * 0.7) + (fallback_setup * 0.3)))
    run_seconds = int(round(((run_avg or fallback_run) * 0.7) + (fallback_run * 0.3)))

    stages = {
        'setup': max(2, setup_seconds),
        'run': max(2, run_seconds),
    }
    return {
        'task_kind': 'sources',
        'order': SOURCE_STAGE_ORDER,
        'stages': stages,
        'total_seconds': max(4, sum(stages.values())),
        'action': action,
        'skip_api': skip_api,
    }


def stage_expected_seconds(job: dict[str, Any], stage_name: str) -> int:
    timing_profile = job.get('timing_profile') or {}
    stage_map = timing_profile.get('stages') if isinstance(timing_profile, dict) else {}
    if isinstance(stage_map, dict):
        try:
            return max(1, int(stage_map.get(stage_name) or 0))
        except (TypeError, ValueError):
            return 1
    return 1


def stage_sequence(job: dict[str, Any]) -> list[str]:
    timing_profile = job.get('timing_profile') or {}
    order = timing_profile.get('order') if isinstance(timing_profile, dict) else None
    if isinstance(order, list) and order:
        return [str(item) for item in order]
    return NEWS_STAGE_ORDER if job.get('task_kind') == 'news' else SOURCE_STAGE_ORDER


def extract_progress_counts(text: str) -> tuple[int, int]:
    if not text:
        return 0, 0
    match = re.search(r'(\d+)\s*/\s*(\d+)', text)
    if not match:
        return 0, 0
    return int(match.group(1)), int(match.group(2))


def progress_signature(job: dict[str, Any]) -> str:
    stage = str(job.get('stage') or '')
    total_sites = int(job.get('total_sites') or 0)
    completed_sites = int(job.get('completed_sites') or 0)
    progress_message = str(job.get('progress_message') or '')
    current_site = str(job.get('current_site') or '')
    completed_units, total_units = extract_progress_counts(' '.join(part for part in [current_site, progress_message] if part))
    return '||'.join(
        [
            stage,
            str(completed_sites),
            str(total_sites),
            str(completed_units),
            str(total_units),
        ]
    )


def current_stage_elapsed_seconds(job: dict[str, Any], *, now_ts: float | None = None) -> int:
    current_time = now_ts or time.time()
    stage_started_at = float(job.get('stage_started_at') or job.get('started_at') or current_time)
    return max(0, int(current_time - stage_started_at))


def close_current_stage_timing(job: dict[str, Any], *, now_ts: float | None = None) -> None:
    stage_name = str(job.get('stage') or '')
    if not stage_name or stage_name in {'queued', 'done'}:
        return
    current_time = now_ts or time.time()
    stage_started_at = float(job.get('stage_started_at') or job.get('started_at') or current_time)
    elapsed = max(0, int(round(current_time - stage_started_at)))
    if elapsed <= 0:
        return
    stage_timings = job.setdefault('stage_timings', {})
    stage_timings[stage_name] = int(stage_timings.get(stage_name) or 0) + elapsed
    job['stage_started_at'] = current_time


def build_timing_summary_lines(summary: dict[str, Any]) -> list[str]:
    lines = ['[Timing]']
    total_seconds = int(summary.get('total_seconds') or 0)
    if total_seconds > 0:
        lines.append(f'Total elapsed: {format_seconds(total_seconds)}')
    stage_timings = summary.get('stage_timings') or {}
    order = NEWS_STAGE_ORDER if summary.get('task_kind') == 'news' else SOURCE_STAGE_ORDER
    stage_labels = {
        'setup': 'Setup',
        'crawl_site': 'Site crawl',
        'run': 'Run',
        'promo': 'Supplemental search',
        'translate': 'Translate',
        'survey_filter': 'Survey filter',
        'ai_dedupe': 'AI dedupe',
        'write_outputs': 'Write outputs',
        'capability_refresh': 'Capability refresh',
        'finalize': 'Finalize',
    }
    for stage_name in order:
        seconds = int(stage_timings.get(stage_name) or 0)
        if seconds <= 0:
            continue
        lines.append(f'- {stage_labels.get(stage_name, stage_name)}: {format_seconds(seconds)}')
    return lines

def append_job_timing_history(summary: dict[str, Any]) -> None:
    history = read_job_timing_history()
    if summary.get('task_kind') == 'news':
        history['news_runs'].append(summary)
    else:
        history['source_runs'].append(summary)
    write_job_timing_history(history)


def summarize_completed_job(job: dict[str, Any]) -> dict[str, Any]:
    total_seconds = max(1, int(round(float(job.get('finished_at') or time.time()) - float(job.get('started_at') or time.time()))))
    stage_timings = {
        str(key): int(value)
        for key, value in (job.get('stage_timings') or {}).items()
        if value
    }
    if job.get('task_kind') == 'news':
        args = xlsx_source_test.parse_args(job.get('argv') or [])
        timing_profile = job.get('timing_profile') or {}
        return {
            'task_kind': 'news',
            'completed_at': int(job.get('finished_at') or time.time()),
            'total_seconds': total_seconds,
            'total_sites': int(job.get('total_sites') or 0),
            'selected_platform_count': int(job.get('selected_platform_count') or 0),
            'promo_search_enabled': bool(getattr(args, 'promo_search', False)),
            'promo_task_count': int(timing_profile.get('promo_task_count') or 0),
            'ai_filter_enabled': getattr(args, 'survey_filter_mode', USER_DEFAULT_SURVEY_FILTER_MODE) in {'ai', 'ai_keyword'},
            'stage_timings': stage_timings,
        }
    form_state = job.get('form_state') or {}
    return {
        'task_kind': 'sources',
        'completed_at': int(job.get('finished_at') or time.time()),
        'total_seconds': total_seconds,
        'action': str(form_state.get('source_action') or 'list'),
        'skip_api': bool(form_state.get('skip_api')),
        'stage_timings': stage_timings,
    }


def parse_float_value(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except Exception:
        return default


def parse_int_value(value: Any, default: int = 0) -> int:
    try:
        return int(float(value))
    except Exception:
        return default


def normalize_owner_key(value: Any) -> str:
    return news_crawler.clean_text(value).strip().lower()


def current_task_owner_key() -> str:
    return normalize_owner_key(current_user_storage_key())


def output_metadata_matches_owner(metadata: dict[str, Any], owner_key: str) -> bool:
    if not owner_key:
        return True
    metadata_owner = normalize_owner_key(
        metadata.get('owner_key')
        or metadata.get('owner_username')
        or metadata.get('created_by')
        or metadata.get('account_username')
    )
    return bool(metadata_owner and metadata_owner == owner_key)


def read_output_dir_metadata(output_path: Path) -> dict[str, Any]:
    output_path = Path(output_path)
    metadata: dict[str, Any] = {}
    metadata_path = output_path / 'metadata.json'
    if metadata_path.exists() and metadata_path.is_file():
        try:
            payload = json.loads(metadata_path.read_text(encoding='utf-8'))
        except Exception:
            payload = {}
        if isinstance(payload, dict):
            metadata.update(payload)
    try:
        file_metadata = read_output_metadata_for_file(output_path / 'after.csv')
    except Exception:
        file_metadata = {}
    if isinstance(file_metadata, dict):
        for key, value in file_metadata.items():
            existing_value = metadata.get(key)
            if key not in metadata or existing_value is None or existing_value == '' or existing_value == [] or existing_value == {}:
                metadata[key] = value
    return metadata


def job_matches_owner(job: dict[str, Any], owner_key: str) -> bool:
    if not owner_key:
        return True
    job_owner = normalize_owner_key(job.get('owner_key') or job.get('owner_username') or job.get('created_by'))
    return bool(job_owner and job_owner == owner_key)


def write_output_owner_metadata(output_path: Path, owner_key: str) -> None:
    if not owner_key:
        return
    metadata_path = output_path / 'metadata.json'
    if not metadata_path.exists() or not metadata_path.is_file():
        return
    try:
        payload = json.loads(metadata_path.read_text(encoding='utf-8'))
    except Exception:
        return
    if not isinstance(payload, dict):
        return
    existing_owner = normalize_owner_key(
        payload.get('owner_key')
        or payload.get('owner_username')
        or payload.get('created_by')
        or payload.get('account_username')
    )
    if existing_owner == owner_key:
        return
    if existing_owner:
        return
    payload['owner_key'] = owner_key
    payload['owner_username'] = owner_key
    try:
        metadata_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8')
    except Exception:
        pass


def write_output_execution_metadata(output_path: Path, execution_info: dict[str, Any], form_state: dict[str, Any] | None = None) -> None:
    if not execution_info:
        return
    metadata_path = output_path / 'metadata.json'
    if not metadata_path.exists() or not metadata_path.is_file():
        return
    try:
        payload = json.loads(metadata_path.read_text(encoding='utf-8'))
    except Exception:
        return
    if not isinstance(payload, dict):
        return
    payload['task_id'] = execution_info.get('task_id') or payload.get('task_id') or ''
    payload['execution_info'] = execution_info
    payload['execution_time'] = execution_info.get('execution_time') or ''
    payload['execution_seconds'] = int(execution_info.get('execution_seconds') or 0)
    payload['ai_model'] = execution_info.get('model') or ''
    payload['ai_model_label'] = execution_info.get('model_label') or ''
    payload['token_usage'] = normalize_token_usage(execution_info.get('token_usage'))
    completed_ts = parse_float_value(execution_info.get('end_time')) or time.time()
    payload['completed_at'] = int(completed_ts)
    payload['completed_at_display'] = datetime.fromtimestamp(completed_ts).strftime('%Y-%m-%d %H:%M:%S')
    if isinstance(form_state, dict):
        date_mode = news_crawler.clean_text(form_state.get('date_mode')) or 'days'
        payload['date_mode'] = 'range' if date_mode == 'range' else 'days'
        payload['days'] = news_crawler.clean_text(form_state.get('days')) or payload.get('days') or ''
        payload['task_name'] = news_crawler.clean_text(form_state.get('task_name')) or payload.get('task_name') or ''
        existing_country_code = normalize_country_request(
            execution_info.get('country_code')
            or payload.get('country_code')
            or infer_completed_output_country_code(output_path)
            or ''
        )
        form_country_code = normalize_country_request(form_state.get('country_code'))
        effective_country_code = existing_country_code or form_country_code
        if effective_country_code:
            payload['country_code'] = effective_country_code
            try:
                country_config = get_country_config(effective_country_code)
                payload['country_label'] = news_crawler.clean_text(country_config.get('label')) or payload.get('country_label') or ''
                payload['country_market_label'] = news_crawler.clean_text(country_config.get('market_label')) or payload.get('country_market_label') or ''
            except Exception:
                pass
        task_mapping_config = normalize_task_mapping_config(form_state.get('task_mapping_config'), effective_country_code or payload.get('country_code') or '')
        if task_mapping_config:
            payload['task_mapping_config'] = task_mapping_config
            payload['mapping_source'] = news_crawler.clean_text(form_state.get('mapping_source')) or 'uploaded'
            payload['uploaded_mapping_filename'] = news_crawler.clean_text(form_state.get('uploaded_mapping_filename'))
            payload['mapping_updated_at'] = news_crawler.clean_text(form_state.get('mapping_updated_at'))
            payload['form_state'] = {
                **(payload.get('form_state') if isinstance(payload.get('form_state'), dict) else {}),
                'task_mapping_config': task_mapping_config,
                'mapping_source': payload['mapping_source'],
                'uploaded_mapping_filename': payload['uploaded_mapping_filename'],
                'mapping_updated_at': payload['mapping_updated_at'],
            }
    try:
        metadata_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8')
    except Exception:
        pass


def latest_generated_download_url(country_code_value: str, kind: str, reference_ts: float = 0, task_id: str = '') -> str:
    normalized_country = normalize_country_request(country_code_value or DEFAULT_COUNTRY_CODE)
    if kind == 'briefing':
        directory = BRIEFING_TABLE_OUTPUT_DIR
        prefix = f'briefing_table_{normalized_country}_'
        endpoint = 'api_download_generated_briefing_table'
    else:
        directory = NEWS_SUMMARY_OUTPUT_DIR
        prefix = f'news_summary_{normalized_country}_'
        endpoint = 'api_download_generated_news_summary'
    if not directory.exists() or not directory.is_dir():
        return ''
    candidates: list[Path] = []
    threshold = max(0, float(reference_ts or 0) - 60)
    suffix = '.xlsx' if kind == 'briefing' else '.docx'
    for path in directory.glob(f'{prefix}*{suffix}'):
        if not path.is_file() or not account_scope.can_download(path.name,task_id):
            continue
        try:
            if threshold and path.stat().st_mtime < threshold:
                continue
        except OSError:
            continue
        candidates.append(path)
    if not candidates:
        return ''
    candidates.sort(key=lambda item: item.stat().st_mtime, reverse=True)
    return url_for(endpoint, filename=candidates[0].name, task_id=task_id) if task_id else url_for(endpoint, filename=candidates[0].name)


_latest_owned_download_url = latest_generated_download_url


def completed_export_artifacts_ready(artifacts: Any) -> dict[str, Any]:
    if not isinstance(artifacts, dict):
        return {}
    briefing_filename = Path(str(artifacts.get('briefing_filename') or '')).name
    summary_excel_filename = Path(str(artifacts.get('summary_excel_filename') or '')).name
    if not briefing_filename or not summary_excel_filename:
        return {}
    briefing_path = BRIEFING_TABLE_OUTPUT_DIR / briefing_filename
    summary_path = NEWS_SUMMARY_OUTPUT_DIR / summary_excel_filename
    try:
        files_ready = (
            briefing_path.exists()
            and summary_path.exists()
            and briefing_path.is_file()
            and summary_path.is_file()
            and briefing_path.stat().st_size > 0
            and summary_path.stat().st_size > 0
        )
    except OSError:
        files_ready = False
    if not files_ready:
        return {}
    return {
        **artifacts,
        'ok': True,
        'briefing_filename': briefing_filename,
        'summary_excel_filename': summary_excel_filename,
    }


def export_download_urls_from_artifacts(artifacts: Any, task_id: str = '') -> tuple[str, str]:
    ready_artifacts = completed_export_artifacts_ready(artifacts)
    if not ready_artifacts:
        return '', ''
    if not has_request_context():
        return '', ''
    normalized_task_id = news_crawler.clean_text(task_id)
    briefing_filename = ready_artifacts['briefing_filename']
    summary_filename = ready_artifacts['summary_excel_filename']
    return (
        url_for('api_download_generated_briefing_table', filename=briefing_filename, task_id=normalized_task_id) if briefing_filename else '',
        url_for('api_download_generated_news_summary', filename=summary_filename, task_id=normalized_task_id) if summary_filename else '',
    )


def latest_source_yield_lookup(country_code: str = DEFAULT_COUNTRY_CODE) -> dict[str, dict[str, Any]]:
    for row in list_recent_output_dirs(limit=12, country_code=country_code):
        output_path = Path(str(row.get('path') or ''))
        sources_csv = output_path / 'sources.csv'
        if not sources_csv.exists() or not sources_csv.is_file():
            continue
        lookup: dict[str, dict[str, Any]] = {}
        try:
            with sources_csv.open('r', encoding='utf-8-sig', newline='') as handle:
                reader = csv.DictReader(handle)
                for source_row in reader:
                    source_url = str(source_row.get('source_url') or '').strip()
                    if not source_url:
                        continue
                    cache_key = source_manager.capability_cache_key(source_url)
                    lookup[cache_key] = {
                        'last_run_id': output_path.name,
                        'last_source_status': str(source_row.get('status') or '').strip(),
                        'last_recent_article_count': parse_int_value(source_row.get('recent_article_count')),
                        'last_candidate_count': parse_int_value(source_row.get('candidate_count')),
                        'last_matched_brand_count': parse_int_value(source_row.get('matched_brand_count')),
                        'last_elapsed_seconds': parse_float_value(source_row.get('elapsed_seconds')),
                        'last_recent_yield': str(source_row.get('recent_yield') or '').strip(),
                        'last_zero_yield_reason': str(source_row.get('zero_yield_reason') or '').strip(),
                        'last_source_recommendation': str(source_row.get('source_recommendation') or '').strip(),
                        'last_search_endpoint_status': str(source_row.get('search_endpoint_status') or '').strip(),
                        'last_selector_match_count': parse_int_value(source_row.get('selector_match_count')),
                        'last_parsed_date_count': parse_int_value(source_row.get('parsed_date_count')),
                    }
        except Exception:
            continue
        if lookup:
            return lookup
    return {}


def news_summary_count_from_stats(stats: Any) -> int:
    if not isinstance(stats, dict):
        return 0
    explicit_count = parse_int_value(stats.get('summary_count'))
    if explicit_count > 0:
        return explicit_count
    completed_count = parse_int_value(stats.get('ai_completed_row_count'))
    fallback_count = parse_int_value(stats.get('fallback_row_count'))
    return max(0, completed_count + fallback_count)


def completed_task_news_summary_count(task: dict[str, Any]) -> int:
    export_artifacts = task.get('export_artifacts') if isinstance(task.get('export_artifacts'), dict) else {}
    count = news_summary_count_from_stats(export_artifacts.get('summary_stats'))
    if count:
        return count
    return news_summary_count_from_stats(task.get('summary_stats'))


def task_sort_timestamp(value: Any) -> float:
    timestamp = parse_float_value(value)
    if timestamp:
        return timestamp
    text = news_crawler.clean_text(str(value) if value is not None else '')
    if not text:
        return 0
    try:
        return datetime.fromisoformat(text.replace('Z', '+00:00')).timestamp()
    except Exception:
        return 0


def task_created_sort_ts(
    *,
    job: dict[str, Any] | None = None,
    metadata: dict[str, Any] | None = None,
    fallback_ts: float = 0,
) -> float:
    job_payload = job if isinstance(job, dict) else {}
    metadata_payload = metadata if isinstance(metadata, dict) else {}
    execution_info = metadata_payload.get('execution_info') if isinstance(metadata_payload.get('execution_info'), dict) else {}
    return (
        task_sort_timestamp(job_payload.get('created_at'))
        or task_sort_timestamp(job_payload.get('started_at'))
        or task_sort_timestamp(execution_info.get('start_time'))
        or task_sort_timestamp(execution_info.get('started_at'))
        or task_sort_timestamp(metadata_payload.get('created_at'))
        or task_sort_timestamp(metadata_payload.get('started_at'))
        or task_sort_timestamp(metadata_payload.get('task_created_at'))
        or task_sort_timestamp(metadata_payload.get('task_started_at'))
        or task_sort_timestamp(fallback_ts)
    )


def task_country_context_for_code(country_code_value: str, fallback_label: str = '') -> tuple[str, str, str]:
    country_flag_lookup = {
        'australia': 'au',
        'br': 'br',
        'brazil': 'br',
        'es': 'es',
        'france': 'fr',
        'gb': 'gb',
        'germany': 'de',
        'india': 'in',
        'italy': 'it',
        'japan': 'jp',
        'korea': 'kr',
        'mx': 'mx',
        'spain': 'es',
        'uk': 'gb',
        'united_kingdom': 'gb',
        'us': 'us',
        'usa': 'us',
        'united_states': 'us',
    }
    normalized_country = normalize_country_request(country_code_value or DEFAULT_COUNTRY_CODE)
    country_ctx = get_country_config(normalized_country)
    label = str(country_ctx.get('label') or fallback_label or normalized_country)
    flag_code = country_flag_lookup.get(normalized_country) or str(country_ctx.get('google_news_gl') or '').strip().lower()
    if len(flag_code) != 2 or not flag_code.isalpha():
        flag_code = ''
    return normalized_country, label, flag_code


def task_range_days(start_value: str, end_value: str) -> int | None:
    try:
        start_dt = datetime.strptime(str(start_value or '')[:10], '%Y-%m-%d').date()
        end_dt = datetime.strptime(str(end_value or '')[:10], '%Y-%m-%d').date()
    except Exception:
        return None
    return max(1, (end_dt - start_dt).days + 1)


def form_state_date_range(form_state: dict[str, Any]) -> tuple[str, str, int | None]:
    mode = str(form_state.get('date_mode') or 'days').strip()
    if mode == 'range':
        start_value = str(form_state.get('start_date') or '').strip()
        end_value = str(form_state.get('end_date') or '').strip()
        return start_value, end_value, task_range_days(start_value, end_value)
    days_value = parse_int_value(form_state.get('days')) or 7
    end_dt = datetime.now().date()
    start_dt = end_dt - timedelta(days=max(1, days_value) - 1)
    return start_dt.isoformat(), end_dt.isoformat(), max(1, days_value)


def configured_range_label(*sources: dict[str, Any] | None, days_count: int | None = None, start_value: str = '', end_value: str = '') -> str:
    for source in sources:
        if not isinstance(source, dict):
            continue
        mode = str(source.get('date_mode') or '').strip()
        days_value = parse_int_value(source.get('days') or source.get('range_days') or source.get('days_count'))
        range_value = news_crawler.clean_text(source.get('range_value') or source.get('range_label'))
        if mode == 'range' and start_value and end_value:
            return f'{start_value[:10]} ~ {end_value[:10]}'
        if mode != 'range' and days_value:
            return '最近24小时' if days_value == 1 else f'最近{days_value}天'
        if range_value:
            return range_value
    if days_count:
        return '最近24小时' if int(days_count) == 1 else f'最近{int(days_count)}天'
    if start_value or end_value:
        return f'{start_value[:10] or "-"} ~ {end_value[:10] or "-"}'
    return '请选择时间范围'


def format_compact_date(value: str) -> str:
    text = news_crawler.clean_text(value)[:10]
    if not text:
        return ''
    for fmt in ('%Y-%m-%d', '%Y%m%d'):
        try:
            return datetime.strptime(text.replace('.', '-'), fmt).strftime('%Y.%m.%d')
        except Exception:
            pass
    return text.replace('-', '.')


def date_range_from_article_source(article_source: str) -> tuple[str, str]:
    match = re.search(r'range_(\d{8})_(\d{8})', str(article_source or ''))
    if not match:
        return '', ''
    return format_compact_date(match.group(1)), format_compact_date(match.group(2))


def result_library_date_range_label(
    *,
    range_label: str,
    start_value: str = '',
    end_value: str = '',
    article_source: str = '',
    created_ts: float = 0,
    days_count: int | None = None,
) -> str:
    start_label = format_compact_date(start_value)
    end_label = format_compact_date(end_value)
    if not start_label or not end_label:
        source_start, source_end = date_range_from_article_source(article_source)
        start_label = start_label or source_start
        end_label = end_label or source_end
    if (not start_label or not end_label) and created_ts and days_count:
        end_dt = datetime.fromtimestamp(float(created_ts)).date()
        start_dt = end_dt - timedelta(days=max(1, int(days_count)) - 1)
        start_label = start_label or start_dt.strftime('%Y.%m.%d')
        end_label = end_label or end_dt.strftime('%Y.%m.%d')
    is_custom_range = bool(start_value or end_value) and not days_count
    label = '自定义' if is_custom_range else (news_crawler.clean_text(range_label) or '时间范围')
    if start_label and end_label:
        return f'{label}（{start_label}~{end_label}）'
    return label


def planned_model_usage(selected_model: Any) -> dict[str, Any]:
    """Models a run will call for the picked model (screening + report), as token_usage-shaped models.

    Used for drafts and runs still in progress, so the label shows the whole pair from
    the start instead of growing from '5.4 Mini' to '5.4 Mini + 5.5' when the report
    step begins. The 1-token placeholder only marks the model as present.
    """
    selected = news_crawler.clean_text(selected_model)
    if not selected:
        return {}
    try:
        pair = xlsx_source_test.resolve_model_pair(selected)
    except Exception:
        pair = (selected,)
    return {'models': {model: {'total_tokens': 1} for model in dict.fromkeys(pair) if model}}


def task_ai_model_label_for_values(
    api_settings: dict[str, Any] | None = None,
    execution_info: dict[str, Any] | None = None,
    planned: bool = False,
) -> str:
    """Label for the task's models.

    planned=False (finished runs): the models that actually recorded tokens.
    planned=True (drafts, queued, running): the models the picked option will use,
    plus anything already recorded.
    """
    settings = api_settings if isinstance(api_settings, dict) else {}
    info = execution_info if isinstance(execution_info, dict) else {}
    selected = news_crawler.clean_text(info.get('model') or settings.get('survey_api_model') or settings.get('api_model'))
    base = (
        news_crawler.clean_text(info.get('model_label'))
        or news_crawler.clean_text(settings.get('ai_model_label'))
        or (ai_model_display_name(selected) if selected else '')
    )
    usage = normalize_token_usage(info.get('token_usage') or settings.get('token_usage'))
    if planned:
        usage['models'] = {**planned_model_usage(selected).get('models', {}), **usage['models']}
    return model_label_with_usage(base, usage, selected)


def result_library_copy_config(
    *,
    title: str,
    country_code_value: str,
    country_label_value: str,
    form_state: dict[str, Any],
    start_date: str,
    end_date: str,
    days_count: int | None,
) -> dict[str, Any]:
    platforms_text = str(form_state.get('news_platforms_text') or '')
    normalized_country = normalize_country_request(country_code_value or DEFAULT_COUNTRY_CODE)
    brand_preset = normalize_brand_preset_type(form_state.get('brand_preset') or form_state.get('preset_type'))
    default_platforms, added_platforms = split_news_platforms_for_country(platforms_text, normalized_country)
    days_text = str(form_state.get('days') or days_count or '').strip()
    return {
        'title': str(title or '').strip(),
        'country_code': normalized_country,
        'country_label': str(country_label_value or '').strip(),
        'brand_preset': brand_preset,
        'preset_type': brand_preset,
        'date_mode': 'range' if str(form_state.get('date_mode') or '').strip() == 'range' else 'days',
        'days': days_text,
        'range_value': ('最近24小时' if days_text == '1' else f'最近{days_text}天') if days_text else '',
        'range_note': '',
        'start_date': str(start_date or '')[:10],
        'end_date': str(end_date or '')[:10],
        'platforms': parse_platform_text(platforms_text),
        'default_platforms': default_platforms,
        'added_platforms': added_platforms,
        'survey_api_url': str(form_state.get('survey_api_url') or '').strip(),
        'survey_api_key': '',
        'survey_api_model': str(form_state.get('survey_api_model') or '').strip(),
        'schedule_enabled': bool(form_state.get('schedule_enabled')),
        'schedule_frequency': str(form_state.get('schedule_frequency') or '').strip(),
        'schedule_time': str(form_state.get('schedule_time') or '').strip(),
        'schedule_email': str(form_state.get('schedule_email') or '').strip(),
        'task_notification_email': str(form_state.get('task_notification_email') or '').strip(),
        'email_notification_source': str(form_state.get('email_notification_source') or '').strip(),
        'email_notify_success': bool(form_state.get('email_notify_success')),
        'email_notify_failure': bool(form_state.get('email_notify_failure')),
        'mapping_country_code': normalized_country,
        'task_mapping_config': normalize_task_mapping_config(form_state.get('task_mapping_config'), normalized_country) if isinstance(form_state.get('task_mapping_config'), dict) else None,
        'mapping_source': str(form_state.get('mapping_source') or '').strip(),
        'uploaded_mapping_filename': str(form_state.get('uploaded_mapping_filename') or '').strip(),
        'mapping_updated_at': str(form_state.get('mapping_updated_at') or '').strip(),
    }


def result_library_owner_scope() -> str | None:
    """管理员看全部（''）；普通账号只看自己的；拿不到账号时返回 None（什么都不给）。"""
    if current_user_role() == 'admin':
        return ''
    return current_task_owner_key() or None


def _result_jobs(owner_key, limit):
    """Merge persisted web jobs with explicitly owned standalone runs only."""
    jobs=list(list_persisted_jobs(owner_key=owner_key,limit=limit))
    if not owner_key:
        return jobs
    seen={j.get('article_source') for j in jobs if isinstance(j,dict)}
    fields=('owner_key','owner_username','created_by','account_username','task_id',
            'selected_platforms','range_start','range_end','task_name')
    for row in db_store.list_runs(metadata_fields=fields):
        if not row.get('after_count') or not account_scope.matches_run(row,owner_key):
            continue
        meta=json.loads(row.get('metadata_json') or '{}')
        if meta.get('task_id'):
            continue  # A web worker is tracked by its own job, including cancellations.
        rid=row['run_id']
        src=db_article_source_value(rid,'after')
        if src in seen:
            continue
        seen.add(src)
        code=row['country_code']
        state=dict(country_code=code,start_date=str(meta.get('range_start') or '')[:10],
                   end_date=str(meta.get('range_end') or '')[:10],date_mode='range',
                   news_platforms_text='\n'.join(map(str,meta.get('selected_platforms') or [])))
        jobs.append(dict(job_id='cli_'+hashlib.sha256(rid.encode()).hexdigest()[:24],
                         task_kind='news',task_name=meta.get('task_name') or 'CLI · '+rid,
                         country_code=code,owner_key=owner_key,article_source=src,
                         status='completed',exit_code=0,article_count=row['after_count'],
                         started_at=row.get('updated_at'),finished_at=row.get('updated_at'),form_state=state))
    return sorted(jobs,key=lambda j:float(j.get('started_at') or j.get('created_at') or 0),reverse=True)[:limit]


def build_result_library_rows(limit: int = 10000, owner_key: str | None = '') -> list[dict[str, Any]]:
    rows_by_task_id: dict[str, dict[str, Any]] = {}
    if owner_key is None:
        return []
    for raw_job in _result_jobs(owner_key,limit):
        if not isinstance(raw_job, dict) or str(raw_job.get('task_kind') or '') != 'news':
            continue
        if owner_key and not job_matches_owner(raw_job, owner_key):
            continue
        normalized_status = str(raw_job.get('status') or '').strip().lower()
        if normalized_status not in {'completed', 'success'}:
            continue
        task_id = news_crawler.clean_text(raw_job.get('job_id') or raw_job.get('task_id'))
        if not task_id or task_id in rows_by_task_id:
            continue
        job = job_status_payload(dict(raw_job))
        if str(job.get('status') or '').strip().lower() != 'completed':
            continue
        form_state = job.get('form_state') if isinstance(job.get('form_state'), dict) else {}
        country_code_value, country_label_value, country_flag_code = task_country_context_for_code(
            job.get('country_code') or form_state.get('country_code') or DEFAULT_COUNTRY_CODE
        )
        start_value, end_value, days_count = form_state_date_range(form_state)
        execution_info = job.get('execution_info') if isinstance(job.get('execution_info'), dict) else task_execution_info(raw_job)
        task_name = news_crawler.clean_text(job.get('task_name') or form_state.get('task_name')) or '未命名任务'
        selected_brands = parse_platform_text(str(form_state.get('news_platforms_text') or job.get('news_platforms_text') or ''))
        if not selected_brands:
            copy_source = result_library_copy_config(
                title=task_name,
                country_code_value=country_code_value,
                country_label_value=country_label_value,
                form_state=form_state,
                start_date=start_value,
                end_date=end_value,
                days_count=days_count,
            )
            selected_brands = [
                str(item).strip()
                for item in (copy_source.get('platforms') or copy_source.get('default_platforms') or [])
                if str(item).strip()
            ]
        selected_brands_label = '、'.join(selected_brands) if selected_brands else '-'
        selected_brand_overflow_count = max(0, len(selected_brands) - 3)
        created_ts = task_created_sort_ts(job=raw_job)
        created_label = datetime.fromtimestamp(created_ts).strftime('%Y-%m-%d %H:%M:%S') if created_ts else '-'
        range_label = configured_range_label(form_state, raw_job, days_count=days_count, start_value=start_value, end_value=end_value)
        article_source = str(job.get('article_source') or '')
        explicit_start_value = start_value if str(form_state.get('date_mode') or '').strip() == 'range' else ''
        explicit_end_value = end_value if str(form_state.get('date_mode') or '').strip() == 'range' else ''
        display_range_label = result_library_date_range_label(
            range_label=range_label,
            start_value=explicit_start_value,
            end_value=explicit_end_value,
            article_source=article_source,
            created_ts=created_ts,
            days_count=None if str(form_state.get('date_mode') or '').strip() == 'range' else days_count,
        )
        briefing_url = str(job.get('briefing_download_url') or '')
        summary_url = str(job.get('summary_excel_download_url') or '')
        rows_by_task_id[task_id] = {
            'task_id': task_id,
            'user_id': news_crawler.clean_text(raw_job.get('owner_key') or raw_job.get('owner_username') or raw_job.get('created_by')),
            'task_name': task_name,
            'country_code': country_code_value,
            'country_label': country_label_value,
            'country_flag_code': country_flag_code,
            'date_range': display_range_label,
            'ai_model': task_ai_model_label_for_values(form_state, execution_info),
            'selected_brands': selected_brands,
            'selected_brands_label': selected_brands_label,
            'selected_brand_preview': selected_brands[:3],
            'selected_brand_overflow_count': selected_brand_overflow_count,
            'created_at': created_label,
            'sort_ts': created_ts,
            'article_source': article_source,
            'article_count': max(0, parse_int_value(job.get('article_count'))),
            'briefing_download_url': briefing_url,
            'summary_excel_download_url': summary_url,
            'copy_config': result_library_copy_config(
                title=task_name,
                country_code_value=country_code_value,
                country_label_value=country_label_value,
                form_state=form_state,
                start_date=start_value,
                end_date=end_value,
                days_count=days_count,
            ),
            'search_text': f'{task_name} {country_label_value} {task_ai_model_label_for_values(form_state, execution_info)} {display_range_label} {selected_brands_label}'.lower(),
        }
    return sorted(rows_by_task_id.values(), key=lambda row: float(row.get('sort_ts') or 0), reverse=True)


def build_user_home_state(country_code: str = DEFAULT_COUNTRY_CODE) -> dict[str, Any]:
    normalize_persisted_draft_storage()
    recent_outputs = list_recent_output_dirs(limit=24, country_code=None)
    owner_key = current_task_owner_key()
    user_recent_outputs: list[dict[str, Any]] = []
    active_jobs: list[dict[str, Any]] = []
    live_job_rows: list[dict[str, Any]] = []
    output_metadata_by_path: dict[str, dict[str, Any]] = {}
    completed_output_task_ids: set[str] = set()

    for output_row in recent_outputs:
        output_path = Path(str(output_row.get('path') or ''))
        metadata = read_output_dir_metadata(output_path)
        output_metadata_by_path[str(output_path)] = metadata
        if not output_metadata_matches_owner(metadata, owner_key):
            continue
        output_task_id = news_crawler.clean_text(metadata.get('task_id'))
        if output_task_id:
            completed_output_task_ids.add(output_task_id)
    job_rows = list_persisted_jobs(owner_key=owner_key, limit=10000)
    job_rows_by_id = {
        news_crawler.clean_text(job.get('job_id')): job
        for job in job_rows
        if news_crawler.clean_text(job.get('job_id'))
    }
    for job in sorted(job_rows, key=lambda item: float(item.get('started_at') or 0), reverse=True):
        if not job_matches_owner(job, owner_key):
            continue
        if str(job.get('task_kind') or '') != 'news':
            continue
        status = str(job.get('status') or '')
        completed_output = completed_output_for_job(job)
        if completed_output:
            ready_artifacts = completed_export_artifacts_ready(job.get('export_artifacts'))
            briefing_url, summary_url = export_download_urls_from_artifacts(ready_artifacts, job.get('job_id') or '')
            export_ready = bool(ready_artifacts and briefing_url and summary_url)
            completed_article_count = int(completed_output.get('article_count') or job.get('article_count') or 0)
            if export_ready:
                status = 'completed'
            elif status in {'queued', 'running'}:
                status = 'running'
                job = {
                    **job,
                    'status': 'running',
                    'stage': 'export_prebuild',
                    'progress_percent': min(99.8, max(0.0, parse_float_value(job.get('progress_percent')) or 88.0)),
                    'display_progress_percent': min(99.8, max(0.0, parse_float_value(job.get('display_progress_percent')) or 88.0)),
                    'progress_message': job.get('progress_message') or '抓取已完成，正在准备资讯表和新闻总结下载文件...',
                    'article_source': completed_output.get('article_source') or job.get('article_source') or '',
                    'article_count': completed_article_count,
                    'finished_at': None,
                }
        if status in {'queued', 'running'}:
            if delete_stale_active_job(job):
                continue
            active_jobs.append(job_status_payload(job))
        if status in {'queued', 'running', 'completed', 'failed', 'cancelled'}:
            live_job_rows.append(job_status_payload(job))
    total_articles = 0
    recent_tasks: list[dict[str, Any]] = []
    country_config = get_country_config(country_code)
    country_flag_lookup = {
        'australia': 'au',
        'br': 'br',
        'brazil': 'br',
        'es': 'es',
        'france': 'fr',
        'gb': 'gb',
        'germany': 'de',
        'india': 'in',
        'italy': 'it',
        'japan': 'jp',
        'korea': 'kr',
        'mx': 'mx',
        'spain': 'es',
        'uk': 'gb',
        'united_kingdom': 'gb',
        'us': 'us',
        'usa': 'us',
        'united_states': 'us',
    }
    country_flag_code = country_flag_lookup.get(country_code)
    if not country_flag_code:
        google_news_gl = str(country_config.get('google_news_gl') or '').strip().lower()
        country_flag_code = google_news_gl if len(google_news_gl) == 2 and google_news_gl.isalpha() else ''
    country_label = str(country_config['label'])
    task_title = f'{country_label}电商平台新闻监测'
    selected_platform_count = len(get_country_config(country_code).get('platforms') or [])

    def task_country_context(country_code_value: str, fallback_label: str = '') -> tuple[str, str, str]:
        normalized_country = normalize_country_request(country_code_value or country_code)
        country_ctx = get_country_config(normalized_country)
        label = str(country_ctx.get('label') or fallback_label or normalized_country)
        flag_code = country_flag_lookup.get(normalized_country) or str(country_ctx.get('google_news_gl') or '').strip().lower()
        if len(flag_code) != 2 or not flag_code.isalpha():
            flag_code = ''
        return normalized_country, label, flag_code

    def task_range_days(start_value: str, end_value: str) -> int | None:
        try:
            start_dt = datetime.strptime(str(start_value or '')[:10], '%Y-%m-%d').date()
            end_dt = datetime.strptime(str(end_value or '')[:10], '%Y-%m-%d').date()
        except Exception:
            return None
        return max(1, (end_dt - start_dt).days + 1)

    def configured_days_count(*sources: dict[str, Any] | None, start_value: str = '', end_value: str = '') -> int | None:
        for source in sources:
            if not isinstance(source, dict):
                continue
            mode = str(source.get('date_mode') or '').strip()
            days_value = parse_int_value(source.get('days') or source.get('range_days') or source.get('days_count'))
            if mode != 'range' and days_value:
                return max(1, days_value)
        return task_range_days(start_value, end_value)

    def configured_range_label(*sources: dict[str, Any] | None, days_count: int | None = None, start_value: str = '', end_value: str = '') -> str:
        for source in sources:
            if not isinstance(source, dict):
                continue
            mode = str(source.get('date_mode') or '').strip()
            days_value = parse_int_value(source.get('days') or source.get('range_days') or source.get('days_count'))
            range_value = news_crawler.clean_text(source.get('range_value') or source.get('range_label'))
            if mode == 'range' and start_value and end_value:
                return f'{start_value[:10]} ~ {end_value[:10]}'
            if mode != 'range' and days_value:
                return '最近24小时' if days_value == 1 else f'最近{days_value}天'
            if range_value:
                return range_value
        if days_count:
            return '最近24小时' if int(days_count) == 1 else f'最近{int(days_count)}天'
        if start_value or end_value:
            return f'{start_value[:10] or "-"} ~ {end_value[:10] or "-"}'
        return '请选择时间范围'

    def configured_range_note(range_label: str, range_status: str) -> str:
        label = news_crawler.clean_text(range_label)
        status = news_crawler.clean_text(range_status)
        if label and label != '请选择时间范围':
            return f'{label} · {status}' if status else label
        return status

    def form_state_date_range(form_state: dict[str, Any]) -> tuple[str, str, int | None]:
        mode = str(form_state.get('date_mode') or 'days').strip()
        if mode == 'range':
            start_value = str(form_state.get('start_date') or '').strip()
            end_value = str(form_state.get('end_date') or '').strip()
            return start_value, end_value, task_range_days(start_value, end_value)
        days_value = parse_int_value(form_state.get('days')) or 7
        end_dt = datetime.now().date()
        start_dt = end_dt - timedelta(days=max(1, days_value) - 1)
        return start_dt.isoformat(), end_dt.isoformat(), max(1, days_value)

    def task_visual_status(status: str, progress_percent: int | None = None) -> tuple[str, str, str, str]:
        normalized_status = str(status or '').strip().lower()
        percent = clamp_int(progress_percent or 0, 0, 100)
        if normalized_status == 'cancelled':
            return '已停止', 'gray', 'gray', '已停止'
        if normalized_status == 'failed':
            return '失败', 'red', '失败', '抓取失败'
        if normalized_status == 'completed' or percent >= 100:
            return '已完成', 'green', '已完成', '已完成'
        if normalized_status in {'queued', 'running'} or percent > 0:
            return '抓取中', 'blue', 'orange', '自动抓取'
        return '草稿', 'gray', 'gray', '草稿待启动'

    def task_progress_tone(status: str, progress_percent: int, row_index: int) -> str:
        normalized_status = str(status or '').strip().lower()
        percent = clamp_float(progress_percent or 0, 0.0, 100.0)
        if normalized_status == 'failed':
            return 'red'
        if normalized_status == 'completed' or percent >= 100:
            return 'green'
        if normalized_status not in {'queued', 'running', 'completed'} and percent <= 0:
            return 'gray'
        return 'blue' if percent >= 50 else 'orange'

    def task_progress_note(row: dict[str, Any], range_status: str) -> str:
        status = str(row.get('status') or '').strip().lower()
        if status == 'completed':
            return '已完成'
        if status == 'failed':
            return '抓取失败'
        if status == 'cancelled':
            return '已停止'
        if status in {'queued', 'running'}:
            remaining_seconds = int(row.get('remaining_seconds') or 0)
            if remaining_seconds > 0:
                minutes = max(1, int((remaining_seconds + 59) // 60))
                if minutes >= 60:
                    return f'预计剩余 {minutes // 60}小时{minutes % 60}分'
                return f'预计剩余 {minutes}分钟'
            return '正在抓取'
        return range_status

    def platform_initials(platforms_text: str, limit: int = 5) -> list[str]:
        labels = parse_platform_text(platforms_text or '')
        return [str(item).strip()[:1].upper() for item in labels[:limit] if str(item).strip()]

    def platform_logo_names(platforms_text: str, limit: int = 5) -> list[str]:
        return [
            user_platform_display_label(str(item).strip())
            for item in parse_platform_text(platforms_text or '')[:limit]
            if str(item).strip()
        ]

    def task_country_model_label(country_label_value: str, api_settings: dict[str, Any] | None = None, execution_info: dict[str, Any] | None = None, planned: bool = False) -> str:
        label = str(country_label_value or '').strip()
        model_label = task_ai_model_label(api_settings, execution_info, planned)
        return f'{label}（{model_label}）' if label and model_label else label

    def task_ai_model_label(api_settings: dict[str, Any] | None = None, execution_info: dict[str, Any] | None = None, planned: bool = False) -> str:
        return task_ai_model_label_for_values(api_settings, execution_info, planned)

    def metadata_platforms_text(metadata: dict[str, Any]) -> str:
        platforms = metadata.get('selected_platforms') or metadata.get('platforms') or []
        if isinstance(platforms, list):
            return '\n'.join(str(item).strip() for item in platforms if str(item).strip())
        return str(metadata.get('news_platforms_text') or '').strip()

    def latest_generated_download_url(country_code_value: str, kind: str, reference_ts: float = 0, task_id: str = '') -> str:
        return _latest_owned_download_url(country_code_value or country_code, kind, reference_ts, task_id)

    def task_copy_config(
        *,
        title: str,
        country_code_value: str,
        country_label_value: str,
        date_mode: str,
        days: int | str | None,
        start_date: str,
        end_date: str,
        platforms_text: str,
        api_settings: dict[str, Any] | None = None,
        mapping_config: dict[str, Any] | None = None,
        mapping_source: str = '',
        uploaded_mapping_filename: str = '',
        mapping_updated_at: str = '',
    ) -> dict[str, Any]:
        api_settings = api_settings if isinstance(api_settings, dict) else {}
        normalized_country = normalize_country_request(country_code_value or country_code)
        brand_preset = normalize_brand_preset_type(api_settings.get('brand_preset') or api_settings.get('preset_type'))
        default_platforms, added_platforms = split_news_platforms_for_country(platforms_text or '', normalized_country)
        days_text = str(days or '').strip()
        return {
            'title': str(title or '').strip(),
            'country_code': normalized_country,
            'country_label': str(country_label_value or '').strip(),
            'brand_preset': brand_preset,
            'preset_type': brand_preset,
            'paywall_mode': str(api_settings.get('paywall_mode') or 'standard'),
            'date_mode': 'range' if str(date_mode or '').strip() == 'range' else 'days',
            'days': days_text,
            'range_value': ('最近24小时' if days_text == '1' else f'最近{days_text}天') if days_text else '',
            'range_note': '',
            'start_date': str(start_date or '')[:10],
            'end_date': str(end_date or '')[:10],
            'platforms': parse_platform_text(platforms_text or ''),
            'default_platforms': default_platforms,
            'added_platforms': added_platforms,
            'survey_api_url': str(api_settings.get('survey_api_url') or '').strip(),
            'survey_api_key': '',
            'survey_api_model': str(api_settings.get('survey_api_model') or '').strip(),
            'schedule_enabled': bool(api_settings.get('schedule_enabled')),
            'schedule_frequency': str(api_settings.get('schedule_frequency') or '').strip(),
            'schedule_time': str(api_settings.get('schedule_time') or '').strip(),
            'schedule_email': str(api_settings.get('schedule_email') or '').strip(),
            'task_notification_email': str(api_settings.get('task_notification_email') or '').strip(),
            'email_notification_source': str(api_settings.get('email_notification_source') or '').strip(),
            'email_notify_success': bool(api_settings.get('email_notify_success')),
            'email_notify_failure': bool(api_settings.get('email_notify_failure')),
            'mapping_country_code': normalized_country,
            'task_mapping_config': normalize_task_mapping_config(mapping_config, normalized_country) if mapping_config else None,
            'mapping_source': str(mapping_source or '').strip(),
            'uploaded_mapping_filename': str(uploaded_mapping_filename or '').strip(),
            'mapping_updated_at': str(mapping_updated_at or '').strip(),
        }

    def format_average_duration(seconds_value: float | int | None) -> str:
        seconds = int(round(float(seconds_value or 0)))
        if seconds <= 0:
            return '00:00'
        minutes = seconds // 60
        remaining_seconds = seconds % 60
        return f'{minutes:02d}:{remaining_seconds:02d}'

    task_table_rows: list[dict[str, Any]] = []
    completed_duration_seconds: list[float] = []
    draft_entries: list[dict[str, Any]] = []
    for saved_country_code, saved_country_settings in read_current_user_all_country_settings().items():
        raw_draft_tasks = saved_country_settings.get('draft_tasks')
        if isinstance(raw_draft_tasks, list):
            for item in raw_draft_tasks:
                if not isinstance(item, dict):
                    continue
                draft_entries.append({
                    **item,
                    'country_code': item.get('country_code') or saved_country_code,
                })
        else:
            saved_draft_form_state = saved_country_settings.get('news_form_state')
            saved_draft_filter_state = saved_country_settings.get('news_filter_state')
            if isinstance(saved_draft_form_state, dict) and bool(saved_draft_form_state.get('draft_saved')):
                draft_entries.append({
                    'id': saved_country_code,
                    'country_code': saved_country_code,
                    'news_form_state': saved_draft_form_state,
                    'news_filter_state': saved_draft_filter_state if isinstance(saved_draft_filter_state, dict) else {},
                })

    for draft_entry in draft_entries:
        draft_task_id = sanitize_draft_task_id(draft_entry.get('id'))
        if not draft_task_id:
            continue
        saved_draft_form_state = draft_entry.get('news_form_state') if isinstance(draft_entry.get('news_form_state'), dict) else {}
        saved_draft_filter_state = draft_entry.get('news_filter_state') if isinstance(draft_entry.get('news_filter_state'), dict) else {}
        if not bool(saved_draft_form_state.get('draft_saved')):
            continue
        draft_country_code, draft_country_label, draft_country_flag_code = task_country_context(
            saved_draft_form_state.get('country_code') or draft_entry.get('country_code') or country_code
        )
        draft_form_state = build_news_form_state(saved_draft_form_state, country_code=draft_country_code)
        draft_mapping_config = (
            draft_entry.get('task_mapping_config')
            if isinstance(draft_entry.get('task_mapping_config'), dict)
            else draft_form_state.get('task_mapping_config') if isinstance(draft_form_state.get('task_mapping_config'), dict) else None
        )
        draft_mapping_source = str(draft_entry.get('mapping_source') or draft_form_state.get('mapping_source') or '')
        draft_uploaded_mapping_filename = str(draft_entry.get('uploaded_mapping_filename') or draft_form_state.get('uploaded_mapping_filename') or '')
        draft_mapping_updated_at = str(draft_entry.get('mapping_updated_at') or draft_form_state.get('mapping_updated_at') or '')
        draft_filter_state = build_news_filter_state(
            saved_draft_filter_state if isinstance(saved_draft_filter_state, dict) else None,
            country_code=draft_country_code,
            include_user_api_defaults=False,
        )
        draft_platforms_text = str(draft_form_state.get('news_platforms_text') or '')
        draft_title = str(draft_form_state.get('task_name') or '').strip() or f'{draft_country_label}电商新闻抓取'
        draft_start, draft_end, draft_days = form_state_date_range(draft_form_state)
        draft_api_settings = {
            **draft_form_state,
            'survey_api_url': draft_form_state.get('survey_api_url') or draft_filter_state.get('survey_api_url') or '',
            'survey_api_key': '',
            'survey_api_model': draft_form_state.get('survey_api_model') or draft_filter_state.get('survey_api_model') or '',
        }
        task_table_rows.append({
            'sort_ts': task_sort_timestamp(draft_entry.get('updated_at')),
            'delete_kind': 'draft',
            'delete_id': draft_task_id,
            'task_id': draft_task_id,
            'show_view_action': False,
            'show_copy_action': False,
            'allow_delete_action': True,
            'title': draft_title,
            'desc': f'监测{draft_country_label}电商平台与品牌新闻',
            'country_label': draft_country_label,
            'country_model_label': task_country_model_label(draft_country_label, draft_api_settings, planned=True),
            'ai_model_label': task_ai_model_label(draft_api_settings, planned=True),
            'country_flag_code': draft_country_flag_code,
            'country_code': draft_country_code,
            'start_date': draft_start[:10],
            'end_date': draft_end[:10],
            'days_count': draft_days,
            'range_status': '未开始',
            'platform_count': len(parse_platform_text(draft_platforms_text)),
            'platform_initials': platform_initials(draft_platforms_text),
            'platform_logo_names': platform_logo_names(draft_platforms_text),
            'progress_percent': 0,
            'progress_kind': 'gray',
            'progress_note': '未开始',
            'created_label': '-',
            'status_label': '草稿',
            'badge_kind': 'gray',
            'copy_config': task_copy_config(
                title=str(draft_form_state.get('task_name') or '').strip(),
                country_code_value=draft_country_code,
                country_label_value=draft_country_label,
                date_mode=str(draft_form_state.get('date_mode') or 'days'),
                days=draft_form_state.get('days') or draft_days,
                start_date=draft_start,
                end_date=draft_end,
                platforms_text=draft_platforms_text,
                api_settings=draft_api_settings,
                mapping_config=draft_mapping_config,
                mapping_source=draft_mapping_source,
                uploaded_mapping_filename=draft_uploaded_mapping_filename,
                mapping_updated_at=draft_mapping_updated_at,
            ),
        })
    for active_index, active_job in enumerate(live_job_rows):
        form_state = active_job.get('form_state') if isinstance(active_job.get('form_state'), dict) else {}
        job_country_code, job_country_label, job_flag_code = task_country_context(
            active_job.get('country_code') or form_state.get('country_code') or country_code
        )
        start_value, end_value, days_count = form_state_date_range(form_state)
        row_execution_info = active_job.get('execution_info') if isinstance(active_job.get('execution_info'), dict) else task_execution_info(active_job)
        row_elapsed_seconds = int(row_execution_info.get('execution_seconds') or 0)
        row_estimate_seconds, _, _ = estimate_dynamic_timing(active_job, row_elapsed_seconds)
        progress_percent = calculate_smooth_progress_percent(active_job, row_elapsed_seconds, row_estimate_seconds)
        export_artifacts = active_job.get('export_artifacts') if isinstance(active_job.get('export_artifacts'), dict) else {}
        ready_artifacts = completed_export_artifacts_ready(export_artifacts)
        briefing_url, summary_url = export_download_urls_from_artifacts(ready_artifacts, active_job.get('job_id') or '')
        final_outputs_ready = bool(ready_artifacts and briefing_url and summary_url)
        active_status = str(active_job.get('status') or '').strip().lower()
        visual_status = active_status
        visual_progress = progress_percent
        if active_status == 'completed':
            visual_progress = 100
        if active_status == 'failed' and failed_job_article_source_path(active_job) is not None:
            # The crawl finished and only the file step failed: show where it actually stopped.
            visual_progress = max(visual_progress, failed_job_stopped_percent())
        if active_status == 'completed' and final_outputs_ready:
            elapsed_seconds = parse_float_value(active_job.get('elapsed_seconds'))
            if elapsed_seconds and elapsed_seconds > 0:
                completed_duration_seconds.append(float(elapsed_seconds))
        elif visual_status in {'queued', 'running'}:
            pass
        status_label, badge_kind, progress_kind, range_status = task_visual_status(visual_status or 'queued', visual_progress)
        platforms_text = str(form_state.get('news_platforms_text') or active_job.get('news_platforms_text') or '')
        platform_count = len(parse_platform_text(platforms_text)) or int(active_job.get('selected_platform_count') or 0)
        row_title = str(active_job.get('task_name') or form_state.get('task_name') or '').strip()
        row_title = row_title or f'{job_country_label}电商新闻抓取'
        task_table_rows.append({
            'sort_ts': task_created_sort_ts(job=active_job),
            'delete_kind': 'job',
            'delete_id': str(active_job.get('job_id') or ''),
            'task_id': str(active_job.get('job_id') or ''),
            'show_view_action': visual_status != 'completed' or visual_progress < 100 or bool(active_job.get('empty_selection') or active_job.get('exports_deferred')),
            'show_copy_action': status_label in {'抓取中', '已完成'} or active_status == 'failed',
            'allow_delete_action': status_label != '已完成',
            'failure_reason': job_failure_reason(active_job),
            'can_rebuild_exports': failed_job_article_source_path(active_job) is not None,
            'anomaly_run_url': anomaly_run_link(form_state, job_country_code_for_link(active_job, form_state)),
            'title': row_title,
            'desc': f'监测{job_country_label}电商平台与品牌新闻',
            'country_label': job_country_label,
            'country_model_label': task_country_model_label(job_country_label, form_state, row_execution_info, planned=active_status in {'queued', 'running'}),
            'ai_model_label': task_ai_model_label(form_state, row_execution_info, planned=active_status in {'queued', 'running'}),
            'country_flag_code': job_flag_code,
            'start_date': start_value[:10],
            'end_date': end_value[:10],
            'days_count': days_count,
            'range_label': configured_range_label(form_state, active_job, days_count=days_count, start_value=start_value, end_value=end_value),
            'range_status': range_status,
            'platform_count': platform_count,
            'platform_initials': platform_initials(platforms_text),
            'platform_logo_names': platform_logo_names(platforms_text),
            'article_count': max(0, parse_int_value(active_job.get('article_count'))),
            'article_source': str(active_job.get('article_source') or ''),
            'briefing_download_url': briefing_url,
            'summary_excel_download_url': summary_url,
            'country_code': job_country_code,
            'progress_percent': visual_progress,
            'progress_kind': task_progress_tone(visual_status or 'queued', visual_progress, active_index),
            'progress_note': task_progress_note({**active_job, 'status': visual_status}, range_status),
            'created_label': datetime.fromtimestamp(float(active_job.get('created_at') or active_job.get('started_at') or time.time())).strftime('%Y-%m-%d %H:%M:%S'),
            'status_label': status_label,
            'badge_kind': badge_kind,
            'execution_info': row_execution_info,
            'copy_config': task_copy_config(
                title=row_title,
                country_code_value=job_country_code,
                country_label_value=job_country_label,
                date_mode=str(form_state.get('date_mode') or 'days'),
                days=form_state.get('days') or days_count,
                start_date=start_value,
                end_date=end_value,
                platforms_text=platforms_text,
                api_settings=form_state,
                mapping_config=form_state.get('task_mapping_config') if isinstance(form_state.get('task_mapping_config'), dict) else None,
                mapping_source=str(form_state.get('mapping_source') or ''),
                uploaded_mapping_filename=str(form_state.get('uploaded_mapping_filename') or ''),
                mapping_updated_at=str(form_state.get('mapping_updated_at') or ''),
            ),
        })
    for row in recent_outputs:
        output_path = Path(str(row.get('path') or ''))
        metadata = output_metadata_by_path.get(str(output_path)) or read_output_dir_metadata(output_path)
        if not output_metadata_matches_owner(metadata, owner_key):
            continue
        output_task_id = news_crawler.clean_text(metadata.get('task_id'))
        user_recent_outputs.append(row)
        article_count = 0
        for filename in ('articles.csv', 'filtered_articles.csv', 'briefing_articles.csv'):
            csv_path = output_path / filename
            if not csv_path.exists() or not csv_path.is_file():
                continue
            try:
                with csv_path.open('r', encoding='utf-8-sig', newline='') as handle:
                    article_count = max(0, sum(1 for _ in csv.DictReader(handle)))
            except Exception:
                article_count = 0
            if article_count:
                break
        updated_at = float(row.get('updated_at') or 0)
        elapsed_seconds = parse_float_value(metadata.get('elapsed_seconds')) or parse_float_value(metadata.get('source_elapsed_seconds_total'))
        if elapsed_seconds and elapsed_seconds > 0:
            completed_duration_seconds.append(float(elapsed_seconds))
        matched_job = job_rows_by_id.get(output_task_id) or {}
        summary_count = completed_task_news_summary_count(matched_job)
        if not summary_count:
            summary_count = article_count
        if not summary_count:
            summary_count = parse_int_value(metadata.get('article_count') or metadata.get('final_article_count'))
        total_articles += summary_count
        recent_tasks.append(
            {
                'name': str(row.get('name') or ''),
                'title': task_title,
                'country_label': country_label,
                'country_flag_code': country_flag_code,
                'article_count': article_count,
                'platform_count': selected_platform_count,
                'updated_label': datetime.fromtimestamp(updated_at).strftime('%Y-%m-%d %H:%M') if updated_at else '-',
            }
        )
    failed_count = sum(1 for row in live_job_rows if str(row.get('status') or '') == 'failed')
    draft_count = sum(1 for row in task_table_rows if row.get('delete_kind') == 'draft')
    pending_count = failed_count + draft_count
    average_duration_seconds = (
        sum(completed_duration_seconds) / len(completed_duration_seconds)
        if completed_duration_seconds
        else 0
    )
    return {
        'active_count': len(active_jobs),
        'completed_count': len(user_recent_outputs),
        'failed_count': failed_count,
        'draft_count': draft_count,
        'pending_count': pending_count,
        'average_duration_label': format_average_duration(average_duration_seconds),
        'today_count': sum(
            1
            for row in user_recent_outputs
            if datetime.fromtimestamp(float(row.get('updated_at') or 0)).date() == datetime.now().date()
        ),
        'total_articles': total_articles,
        'active_jobs': active_jobs[:4],
        'recent_tasks': recent_tasks[:5],
        'task_table_rows': sorted(
            task_table_rows,
            key=lambda row: float(row.get('sort_ts') or 0),
            reverse=True,
        ),
        'result_library_rows': build_result_library_rows(owner_key=result_library_owner_scope()),
    }


def build_source_record_cards(
    *,
    country_code: str = DEFAULT_COUNTRY_CODE,
    show_inactive: bool = False,
    platform: str = '',
    side: str = '',
    source_url: str = '',
) -> list[dict[str, Any]]:
    records = source_manager.list_sources(
        str(country_path(country_code, 'extra_sources_path')),
        show_inactive,
        source_url=source_url or None,
        platform=platform or None,
        side=side or None,
    )
    capability_cache = source_manager.read_capability_cache(str(country_path(country_code, 'source_capability_cache_path')))
    source_yield_lookup = latest_source_yield_lookup(country_code)
    cards: list[dict[str, Any]] = []
    for record in records:
        card = dict(record)
        if str(record.get('side') or '').strip() == 'media':
            card['platform_display'] = user_platform_display_label(
                source_manager.display_platform(record.get('platform', ''), record.get('side', ''))
            )
        else:
            card['platform_display'] = user_platform_display_label(
                xlsx_source_test.display_platform_label(str(record.get('platform') or ''), country_code)
            )
        cache_key = source_manager.capability_cache_key(record['source_url'])
        merged_card = source_manager.merge_capability_snapshot(
            card,
            capability_cache.get(cache_key),
            adapter_configs_path=str(country_path(country_code, 'adapter_configs_path')),
        )
        merged_card.update(source_yield_lookup.get(cache_key, {}))
        cards.append(merged_card)
    return cards


def refresh_source_capability_cache_for_news(produced: dict[str, Any], country_code: str) -> int:
    """Use the current task's own public results. Never inspect a second time on the web path."""
    if not produced.get("task_id") or not produced.get("output_path"):
        return 0
    folder = Path(produced["output_path"]).resolve()
    if not folder.is_relative_to(runtime_paths.outputs_dir().resolve()):
        return 0
    metadata = read_output_dir_metadata(folder)
    if (metadata.get("task_id") != produced["task_id"] or not produced.get("owner_key")
            or not output_metadata_matches_owner(metadata, produced["owner_key"])
            or metadata.get("only_extra_sources") or metadata.get("site_credential_count")):
        return 0
    rows = json.loads((folder/"sources.json").read_text(encoding="utf-8-sig"))
    return source_manager.record_crawl_observations(
        rows, cache_path=str(country_path(country_code,"source_capability_cache_path")),
        adapter_configs_path=str(country_path(country_code,"adapter_configs_path")))


def build_source_record_payload(
    *,
    country_code: str = DEFAULT_COUNTRY_CODE,
    show_inactive: bool = False,
    platform: str = '',
    side: str = '',
    source_url: str = '',
) -> dict[str, Any]:
    return {
        'records': [row for row in load_source_manager_records(country_code) if show_inactive or row.get('active',True)],
        'cards': build_source_record_cards(
            country_code=country_code,
            show_inactive=show_inactive,
            platform=platform,
            side=side,
            source_url=source_url,
        ),
    }


def build_platform_alias_state(country_code: str = DEFAULT_COUNTRY_CODE) -> dict[str, Any]:
    platforms = xlsx_source_test.list_available_platform_labels(country_code)
    alias_map: dict[str, list[str]] = {}
    for platform in platforms:
        aliases = xlsx_source_test.platform_search_terms(platform, country_code)
        alias_map[platform] = aliases or [platform]
    return {
        'text': format_platform_alias_text(alias_map, platforms),
        'platform_count': len(alias_map),
    }


def backup_platform_aliases_previous_value(country_code: str, next_text: str) -> None:
    current_text = str(build_platform_alias_state(country_code).get('text') or '').strip()
    if current_text and text_config_changed(current_text, next_text):
        set_country_previous_config_value(country_code, PLATFORM_ALIASES_PREVIOUS_FIELD, current_text)


def clean_alias_map_for_platforms(alias_map: dict[str, Any], platforms: list[str]) -> dict[str, list[str]]:
    cleaned: dict[str, list[str]] = {}
    for platform in platforms:
        aliases = alias_map.get(platform)
        if not isinstance(aliases, list):
            aliases = []
        cleaned[platform] = [
            alias
            for alias in unique_texts([str(item or '').strip() for item in aliases])
            if alias and not contains_cjk(alias)
        ] or [platform]
    return cleaned


def build_generated_platform_alias_map(country_code: str = DEFAULT_COUNTRY_CODE) -> dict[str, list[str]]:
    country_config = get_country_config(country_code)
    market_terms = [str(item) for item in country_config.get('market_terms', []) if str(item).strip()]
    return {
        platform: generate_platform_aliases(
            platform,
            country_code=country_code,
            country_label=str(country_config.get('label') or ''),
            google_gl=str(country_config.get('google_news_gl') or '').upper(),
            market_terms=market_terms,
        )
        for platform in xlsx_source_test.list_available_platform_labels(country_code)
    }


def build_default_platform_alias_map(country_code: str = DEFAULT_COUNTRY_CODE) -> dict[str, list[str]]:
    platforms = xlsx_source_test.list_available_platform_labels(country_code)
    default_overrides = country_dict_setting(country_code, 'default_platform_search_term_overrides')
    if default_overrides:
        return clean_alias_map_for_platforms(default_overrides, platforms)

    configured_overrides = country_dict_setting(country_code, 'platform_search_term_overrides')
    if configured_overrides:
        alias_map = {platform: xlsx_source_test.platform_search_terms(platform, country_code) for platform in platforms}
        return clean_alias_map_for_platforms(alias_map, platforms)

    return build_generated_platform_alias_map(country_code)


def canonicalize_platform_alias_map(alias_map: dict[str, list[str]], country_code: str) -> dict[str, list[str]]:
    known_platforms = set(xlsx_source_test.list_available_platform_labels(country_code))
    canonical: dict[str, list[str]] = {}
    for raw_platform, raw_aliases in alias_map.items():
        platform = str(raw_platform or '').strip()
        aliases = [
            alias
            for alias in unique_texts([str(alias or '').strip() for alias in raw_aliases])
            if not contains_cjk(alias)
        ]
        if platform not in known_platforms:
            matched_known = next((alias for alias in aliases if alias in known_platforms), '')
            if matched_known:
                aliases = unique_texts([platform, *[alias for alias in aliases if alias != matched_known]])
                platform = matched_known
        canonical[platform] = unique_texts([platform, *canonical.get(platform, []), *aliases])
    return canonical


def save_user_added_platforms(country_code: str, platforms: list[str]) -> list[str]:
    normalized_platforms = unique_texts([xlsx_source_test.clean_text(platform) for platform in platforms if xlsx_source_test.clean_text(platform)])
    if not normalized_platforms:
        return []
    current_platforms = xlsx_source_test.list_available_platform_labels(country_code)
    next_platforms = unique_texts([*current_platforms, *normalized_platforms])
    alias_map = {
        platform: xlsx_source_test.platform_search_terms(platform, country_code) or [platform]
        for platform in current_platforms
    }
    country_config = get_country_config(country_code)
    market_terms = [str(item) for item in country_config.get('market_terms', []) if str(item).strip()]
    for platform in normalized_platforms:
        alias_map[platform] = unique_texts([
            platform,
            *alias_map.get(platform, []),
            *generate_platform_aliases(
                platform,
                country_code=country_code,
                country_label=str(country_config.get('label') or ''),
                google_gl=str(country_config.get('google_news_gl') or '').upper(),
                market_terms=market_terms,
            ),
        ])
    normalized_alias_map = {
        platform: unique_texts([
            platform,
            *[
                alias
                for alias in unique_texts([str(alias or '').strip() for alias in aliases])
                if alias and not contains_cjk(alias)
            ],
        ])
        for platform, aliases in alias_map.items()
        if platform.strip()
    }
    save_country_config_patch(country_code, {
        'available_platform_labels': next_platforms,
        'platform_search_term_overrides': normalized_alias_map,
    })
    return normalized_platforms


def delete_user_added_platforms(country_code: str, platforms: list[str]) -> list[str]:
    normalized_platforms = unique_texts([xlsx_source_test.clean_text(platform) for platform in platforms if xlsx_source_test.clean_text(platform)])
    if not normalized_platforms:
        return []
    remove_keys = {platform.lower() for platform in normalized_platforms}
    current_platforms = xlsx_source_test.list_available_platform_labels(country_code)
    next_platforms = [platform for platform in current_platforms if platform.lower() not in remove_keys]
    alias_map = {
        platform: xlsx_source_test.platform_search_terms(platform, country_code) or [platform]
        for platform in current_platforms
        if platform.lower() not in remove_keys
    }
    cleaned_alias_map = {
        platform: unique_texts([
            platform,
            *[
                alias
                for alias in unique_texts([str(alias or '').strip() for alias in aliases])
                if alias and not contains_cjk(alias)
            ],
        ])
        for platform, aliases in alias_map.items()
        if platform.strip()
    }
    save_country_config_patch(country_code, {
        'available_platform_labels': next_platforms,
        'platform_search_term_overrides': cleaned_alias_map,
    })
    return normalized_platforms


def build_source_manager_state(overrides: dict[str, Any] | None = None) -> dict[str, Any]:
    state = {
        'source_action': 'list',
        'sm_side': '',
        'sm_platform_text': '',
        'sm_url_text': '',
        'sm_platform_select': '',
        'sm_url_select': '',
        'show_inactive': False,
        'skip_api': False,
        'force_api': False,
        'api_url': '',
        'api_key': '',
        'api_model': '',
    }
    persisted = read_app_settings().get('source_state')
    if isinstance(persisted, dict):
        state.update(persisted)
    state = apply_overrides_preserving_blank_api_fields(
        state,
        overrides,
        preserved_fields=['api_url', 'api_key', 'api_model'],
    )
    return state


def build_news_crawler_argv(form) -> tuple[list[str], dict[str, Any], dict[str, Any]]:
    country_code = normalize_country_request(form.get('country_code'))
    country_config = get_country_config(country_code)
    ensure_country_support_files(country_config)
    # 付费墙专读只对日本生效；其他国家在这里就落成标准全网，界面、任务记录和爬虫三处保持一致。
    paywall_mode = xlsx_source_test.effective_paywall_mode(form.get('paywall_mode'), country_code)
    mode = (form.get('date_mode') or 'days').strip()
    days = (form.get('days') or '7').strip()
    start_date = (form.get('start_date') or '').strip()
    end_date = (form.get('end_date') or '').strip()
    translate_to = (form.get('translate_to') or 'zh-CN').strip()
    output_dir = (form.get('output_dir') or 'outputs').strip()
    recall_mode = str(form.get('recall_mode') or xlsx_source_test.DEFAULT_RECALL_MODE).lower()
    if recall_mode not in {'strict', 'balanced', 'global'}:
        recall_mode = xlsx_source_test.DEFAULT_RECALL_MODE
    task_mapping_config = read_task_mapping_config_for_request(country_code, form=form)
    effective_xlsx_path = build_effective_survey_xlsx(country_code, mapping_config=task_mapping_config)
    argv: list[str] = [
        '--country', country_code,
        '--xlsx', str(effective_xlsx_path),
        '--extra-sources', str(country_path(country_code, 'extra_sources_path')),
        '--adapter-configs', str(country_path(country_code, 'adapter_configs_path')),
        '--site-credentials', str(country_path(country_code, 'site_credentials_path')),
    ]
    if has_request_context() and (account_scope.web_login() or current_user_role() != 'admin'):
        argv.append('--public-only')
    if mode == 'range':
        # 页面会拦下顺序填反的日期；直接调用接口时在这里兑底，避免抓取窗口为空。
        if start_date and end_date and start_date > end_date:
            start_date, end_date = end_date, start_date
        if start_date:
            argv += ['--start-date', start_date]
        if end_date:
            argv += ['--end-date', end_date]
    else:
        argv += ['--days', days]

    selected_known_platforms = [
        item.strip()
        for item in form.getlist('news_builtin_platforms')
        if item.strip()
    ]
    custom_platforms_text = (form.get('news_custom_platforms') or '').strip()
    normalized_known, normalized_custom = split_news_platforms_for_country(
        '\n'.join([*selected_known_platforms, *parse_platform_text(custom_platforms_text)]),
        country_code,
    )
    selected_platforms = []
    for platform in normalized_known + normalized_custom:
        if platform not in selected_platforms:
            selected_platforms.append(platform)
    for platform in selected_platforms:
        argv += ['--platform', platform]

    selected_sides = [
        item.strip()
        for item in form.getlist('news_sides')
        if item.strip() in {'media', 'buyer', 'seller'}
    ] or DEFAULT_NEWS_SIDES.copy()
    argv += ['--sides', *selected_sides]
    news_form_state = build_news_form_state(
        {
            'task_name': form.get('task_name') or '',
            'paywall_mode': paywall_mode,
            'date_mode': mode,
            'days': days,
            'start_date': start_date,
            'end_date': end_date,
            'translate_to': translate_to,
            'output_dir': output_dir,
            'recall_mode': recall_mode,
            'brand_preset': form.get('brand_preset') or form.get('preset_type') or 'ecommerce_nps',
            'news_platforms_text': '\n'.join(selected_platforms),
            'news_sides': selected_sides,
            'schedule_enabled': bool(form.get('schedule_enabled')),
            'schedule_frequency': (form.get('schedule_frequency') or '').strip(),
            'schedule_time': (form.get('schedule_time') or '').strip(),
            'schedule_email': (form.get('schedule_email') or '').strip(),
            'task_notification_email': (form.get('task_notification_email') or '').strip(),
            'email_notification_source': (form.get('email_notification_source') or '').strip(),
            'email_notify_success': bool(form.get('email_notify_success')),
            'email_notify_failure': bool(form.get('email_notify_failure')),
            'draft_saved': False,
            'draft_saved_at': '',
        },
        country_code=country_code,
    )

    survey_filter_mode = (form.get('survey_filter_mode') or USER_DEFAULT_SURVEY_FILTER_MODE).strip().lower()
    survey_api_url = (form.get('survey_api_url') or '').strip()
    survey_api_model = (form.get('survey_api_model') or '').strip()
    survey_api_key = ''
    survey_system_prompt = (form.get('survey_system_prompt') or '').strip()
    related_news_search_enabled = True
    report_ranking_search_enabled = False
    promo_search_enabled = related_news_search_enabled or report_ranking_search_enabled
    promo_search_engine = (form.get('promo_search_engine') or 'both').strip().lower()
    promo_search_keywords = (form.get('promo_search_keywords') or '').strip()
    related_news_search_keywords = (form.get('related_news_search_keywords') or '').strip()
    # 在“指标异动解释”页启用了搜索词时，异动方向的检索块单独传给爬虫：不经过普通关键词的拆行和压平，
    # 也不受召回模式影响，每块只配指标变动的平台检索。
    anomaly_search_blocks = anomaly_plan_blocks(active_anomaly_search_plan(country_code))
    report_search_keywords = (form.get('report_search_keywords') or '').strip()
    news_filter_state = build_news_filter_state(
        {
            'survey_filter_mode': survey_filter_mode,
            'survey_api_url': survey_api_url,
            'survey_api_key': survey_api_key,
            'survey_api_model': survey_api_model,
            'survey_system_prompt': survey_system_prompt,
            'promo_search_enabled': promo_search_enabled,
            'related_news_search_enabled': related_news_search_enabled,
            'report_ranking_search_enabled': report_ranking_search_enabled,
            'promo_search_engine': promo_search_engine,
            'promo_search_keywords': promo_search_keywords,
            'related_news_search_keywords': related_news_search_keywords,
            'report_search_keywords': report_search_keywords,
        },
        country_code=country_code,
    )

    argv += ['--translate-to', news_form_state['translate_to'], '--output-dir', resolve_output_dir_for_run(news_form_state['output_dir'])]
    argv += ['--recall-mode', news_form_state['recall_mode']]
    argv += ['--survey-filter-mode', news_filter_state['survey_filter_mode']]
    argv += ['--paywall-mode', paywall_mode]
    if news_filter_state['survey_filter_mode'] in {'ai', 'ai_keyword'}:
        if news_filter_state.get('survey_api_url'):
            argv += ['--survey-api-url', news_filter_state['survey_api_url']]
        if news_filter_state.get('survey_api_model'):
            argv += ['--survey-api-model', news_filter_state['survey_api_model']]
        if news_filter_state['survey_system_prompt'] and news_filter_state['survey_system_prompt'] != xlsx_source_test.default_survey_ai_system_prompt(country_code):
            argv += ['--survey-system-prompt', news_filter_state['survey_system_prompt']]

    if news_filter_state['promo_search_enabled']:
        argv += ['--promo-search-engine', news_filter_state['promo_search_engine']]
        if news_filter_state['related_news_search_enabled']:
            argv.append('--search-related-news')
        if news_filter_state['report_ranking_search_enabled']:
            argv.append('--search-report-ranking')
        if news_filter_state['related_news_search_keywords'] and news_filter_state['related_news_search_keywords'] != xlsx_source_test.default_related_news_search_keywords_text(country_code):
            argv += ['--related-news-search-keywords', news_filter_state['related_news_search_keywords']]
        if news_filter_state['report_search_keywords'] and news_filter_state['report_search_keywords'] != xlsx_source_test.default_report_search_keywords_text(country_code):
            argv += ['--report-search-keywords', news_filter_state['report_search_keywords']]
    if anomaly_search_blocks:
        argv += ['--anomaly-search-blocks', json.dumps(anomaly_search_blocks, ensure_ascii=False)]

    return argv, news_form_state, news_filter_state


def build_source_manager_argv(form) -> tuple[list[str], dict[str, Any]]:
    action = (form.get('source_action') or 'list').strip()
    side = (form.get('sm_side') or '').strip()
    if action == 'add' and not side:
        side = 'media'
    if action == 'add' and side == 'all':
        side = 'media'

    source_state = {
        'source_action': action,
        'sm_side': side,
        'sm_platform_text': (form.get('sm_platform_text') or '').strip(),
        'sm_url_text': (form.get('sm_url_text') or '').strip(),
        'sm_platform_select': (form.get('sm_platform_select') or '').strip(),
        'sm_url_select': (form.get('sm_url_select') or '').strip(),
        'show_inactive': bool(form.get('show_inactive')),
        'skip_api': bool(form.get('skip_api')),
        'force_api': bool(form.get('force_api')),
        'api_url': (form.get('api_url') or '').strip(),
        'api_key': (form.get('api_key') or '').strip(),
        'api_model': (form.get('api_model') or '').strip(),
    }

    argv: list[str] = []
    platform_select = source_state['sm_platform_select']
    url_select = source_state['sm_url_select']
    platform_text = source_state['sm_platform_text']
    url_text = source_state['sm_url_text']

    if action == 'list':
        argv.append('--list')
        if url_select:
            argv.insert(0, url_select)
        if platform_select:
            argv += ['--platform', platform_select]
        if side:
            argv += ['--side', side]
        if source_state['show_inactive']:
            argv.append('--show-inactive')
    elif action == 'add':
        if not url_text:
            raise ValueError('Source URL is required.')
        platform = platform_text
        if side == 'media':
            platform = source_manager.GENERAL_MEDIA_PLATFORM
        elif not platform:
            raise ValueError('Platform is required for buyer/seller sources.')
        argv.insert(0, url_text)
        argv += ['--platform', platform]
        if side:
            argv += ['--side', side]
        if source_state['skip_api']:
            argv.append('--skip-api')
        else:
            api_url = str(source_state.get('api_url') or '').strip()
            api_key = str(source_state.get('api_key') or '').strip()
            api_model = str(source_state.get('api_model') or '').strip()
            if api_url:
                argv += ['--api-url', api_url]
            if api_key:
                argv += ['--api-key', api_key]
            if api_model:
                argv += ['--api-model', api_model]
            if source_state['force_api']:
                argv.append('--force-api')
    elif action == 'reactivate':
        argv.append('--reactivate')
        if url_select:
            argv.insert(0, url_select)
        if platform_select:
            argv += ['--platform', platform_select]
        if side:
            argv += ['--side', side]
    elif action == 'remove':
        argv.append('--remove')
        if url_select:
            argv.insert(0, url_select)
        if platform_select:
            argv += ['--platform', platform_select]
        if side:
            argv += ['--side', side]
    return argv, source_state

def estimate_news_seconds(argv: list[str]) -> int:
    return int(build_news_timing_profile(argv).get('total_seconds') or 30)


def estimate_news_site_counts(argv: list[str]) -> tuple[int, int, int, int]:
    args = xlsx_source_test.parse_args(argv)
    country_config = get_country_config(args.country)
    source_groups = [xlsx_source_test.load_extra_sources(args.extra_sources)]
    if bool(country_config.get('include_xlsx_sources')):
        source_groups.insert(0, xlsx_source_test.load_sources_from_xlsx(args.xlsx))
    sources = xlsx_source_test.select_sources_for_run(
        xlsx_source_test.merge_source_entries(*source_groups),
        args.platforms,
        args.sides,
        args.country,
    )
    selected_display_platforms, _, custom_platforms = xlsx_source_test.resolve_requested_platforms(args.platforms, args.country)
    total_sites = len(sources)
    selected_platform_count = len(selected_display_platforms) + len(custom_platforms)
    return total_sites, 0, 0, selected_platform_count


def estimate_source_manager_seconds(source_state: dict[str, Any]) -> int:
    return int(build_source_manager_timing_profile(source_state).get('total_seconds') or 8)


def estimate_source_manager_site_counts(source_state: dict[str, Any]) -> tuple[int, int, int, int]:
    action = source_state.get('source_action')
    if action == 'list':
        return 0, 0, 0, 0
    return 1, 0, 1, 1


def create_job(
    *,
    active_tab: str,
    argv: list[str],
    estimate_seconds: int,
    country_code: str = DEFAULT_COUNTRY_CODE,
    form_state: dict[str, Any] | None = None,
    task_kind: str | None = None,
    timing_profile: dict[str, Any] | None = None,
) -> str:
    job_id = uuid.uuid4().hex
    now_ts = time.time()
    state = form_state if isinstance(form_state, dict) else {}
    ai_model = news_crawler.clean_text(state.get('survey_api_model'))
    task_name = news_crawler.clean_text(state.get('task_name'))
    with JOB_STORE_LOCK:
        JOB_CANCEL_REQUESTS.discard(job_id)
        JOB_STORE[job_id] = {
            'job_id': job_id,
            'active_run_id': job_id,
            'run_id': job_id,
            'status': 'queued',
            'stage': 'queued',
            'active_tab': active_tab,
            'country_code': country_code,
            'task_kind': task_kind or active_tab,
            'task_name': task_name,
            'owner_key': current_task_owner_key(),
            'owner_username': current_user_storage_key(),
            'owner_email': news_crawler.clean_text((current_auth_user() or {}).get('email')),
            'argv': redact_cli_args(argv),
            'output': '',
            'exit_code': None,
            'created_at': now_ts,
            'started_at': now_ts,
            'stage_started_at': now_ts,
            'finished_at': None,
            'initial_estimate_seconds': estimate_seconds,
            'estimate_seconds': estimate_seconds,
            'timing_profile': timing_profile or {},
            'form_state': db_store.job_public_data(state),
            'ai_model': ai_model,
            'ai_model_label': ai_model_display_name(ai_model),
            'total_sites': 0,
            'completed_sites': 0,
            'active_sites': 0,
            'current_site': '',
            'last_completed_site': '',
            'progress_message': '',
            'progress_percent': 0.00,
            'selected_platform_count': 0,
            'token_usage': {'input_tokens': 0, 'output_tokens': 0, 'total_tokens': 0, 'models': {}},
            'stage_timings': {},
        }
        job_snapshot = dict(JOB_STORE[job_id])
    persist_job_state(job_snapshot)
    return job_id


def update_job(job_id: str, **fields: Any) -> None:
    normalized_job_id = news_crawler.clean_text(job_id)
    if not normalized_job_id:
        return

    status_rank = {
        'draft': 0,
        'queued': 10,
        'running': 20,
        'export_prebuild': 30,
        'finalize': 40,
        'failed': 90,
        'cancelled': 90,
        'completed': 100,
    }
    stage_rank = {
        'initialize': 0,
        'setup': 5,
        'worker_queue': 5,
        'worker_start': 5,
        'discover': 10,
        'crawl_site': 20,
        'crawl': 20,
        'promo_search': 30,
        'translation': 40,
        'survey_filter': 50,
        'filter_dedupe': 50,
        'ai_process': 60,
        'ai_dedupe': 60,
        'translation_summary': 70,
        'briefing_sentiment': 75,
        'finalize_output': 80,
        'capability_refresh': 81,
        'info_export': 85,
        'summary_export': 88,
        'export_prebuild': 90,
        'file_validation': 95,
        'result_finalize': 98,
        'done': 100,
        'completed': 100,
    }
    terminal_statuses = {'completed', 'failed', 'cancelled'}
    ready_fields = {
        'info_file_ready',
        'summary_file_ready',
        'result_index_ready',
        'download_urls_ready',
        'final_outputs_ready',
    }
    non_empty_once_fields = {
        'briefing_download_url',
        'summary_excel_download_url',
        'info_file_url',
        'summary_file_url',
        'result_index_path',
        'article_source',
    }

    def merge_export_artifacts(current: Any, incoming: Any) -> Any:
        if not isinstance(incoming, dict):
            return current if isinstance(current, dict) else incoming
        merged = dict(current) if isinstance(current, dict) else {}
        for key, value in incoming.items():
            if key in ready_fields:
                merged[key] = bool(merged.get(key)) or bool(value)
            elif key in non_empty_once_fields or key in {'briefing_filename', 'summary_excel_filename'}:
                if value not in {None, ''}:
                    merged[key] = value
                elif not merged.get(key):
                    merged[key] = value
            else:
                merged[key] = value
        return merged

    with JOB_STORE_LOCK:
        if normalized_job_id in JOB_CANCEL_REQUESTS:
            return
        job = JOB_STORE.get(normalized_job_id)
        if not job:
            try:
                persisted_job = db_store.load_web_job(normalized_job_id)
            except Exception as exc:
                print(f'Failed to load job before update {normalized_job_id}: {exc}')
                persisted_job = None
            if not isinstance(persisted_job, dict):
                return
            if normalized_job_id in JOB_CANCEL_REQUESTS:
                return
            JOB_STORE[normalized_job_id] = persisted_job
            job = persisted_job
        incoming_run_id = news_crawler.clean_text(fields.get('run_id'))
        active_run_id = news_crawler.clean_text(job.get('active_run_id') or job.get('run_id') or normalized_job_id)
        if incoming_run_id and active_run_id and incoming_run_id != active_run_id:
            app.logger.warning(
                'Stale run update rejected task_id=%s active_run_id=%s incoming_run_id=%s',
                normalized_job_id,
                active_run_id,
                incoming_run_id,
            )
            return
        next_progress_percent = fields.get('progress_percent')
        old_progress_percent = job.get('progress_percent')
        if next_progress_percent is not None:
            try:
                next_progress_percent = round_progress_percent(float(next_progress_percent))
            except (TypeError, ValueError):
                next_progress_percent = None
            current_progress_percent = job.get('progress_percent')
            if next_progress_percent is not None and current_progress_percent is not None:
                try:
                    if next_progress_percent < float(current_progress_percent):
                        app.logger.warning(
                            'Progress regression detected task_id=%s old=%s new=%s stage=%s',
                            normalized_job_id,
                            current_progress_percent,
                            next_progress_percent,
                            fields.get('stage') or job.get('stage') or '',
                        )
                        next_progress_percent = round_progress_percent(float(current_progress_percent))
                    fields['progress_percent'] = next_progress_percent
                except (TypeError, ValueError):
                    fields['progress_percent'] = next_progress_percent
            else:
                fields['progress_percent'] = next_progress_percent
        current_status = str(job.get('status') or '').strip().lower()
        incoming_status = str(fields.get('status') or '').strip().lower()
        if incoming_status:
            if current_status in terminal_statuses and incoming_status != current_status:
                app.logger.warning(
                    'Terminal status overwrite rejected task_id=%s current=%s incoming=%s',
                    normalized_job_id,
                    current_status,
                    incoming_status,
                )
                fields.pop('status', None)
            elif status_rank.get(incoming_status, -1) < status_rank.get(current_status, -1):
                app.logger.warning(
                    'Status regression rejected task_id=%s current=%s incoming=%s',
                    normalized_job_id,
                    current_status,
                    incoming_status,
                )
                fields.pop('status', None)
        current_stage = str(job.get('stage') or '').strip().lower()
        incoming_stage = str(fields.get('stage') or '').strip().lower()
        if incoming_stage and stage_rank.get(incoming_stage, 0) < stage_rank.get(current_stage, 0):
            # 并行站点回报旧阶段很常见，属于正常丢弃，记 debug 即可，不刷屏
            app.logger.debug(
                'Stage regression rejected task_id=%s current=%s incoming=%s',
                normalized_job_id,
                current_stage,
                incoming_stage,
            )
            fields.pop('stage', None)
        for key in ready_fields:
            if key in fields:
                fields[key] = bool(job.get(key)) or bool(fields.get(key))
        for key in non_empty_once_fields:
            if key in fields and fields.get(key) in {None, ''} and job.get(key) not in {None, ''}:
                fields.pop(key, None)
        if 'export_artifacts' in fields:
            fields['export_artifacts'] = merge_export_artifacts(job.get('export_artifacts'), fields.get('export_artifacts'))
        if current_status == 'completed':
            fields['progress_percent'] = 100
            fields['display_progress_percent'] = 100
            fields['status'] = 'completed'
            fields['stage'] = job.get('stage') or 'done'
        fields['last_heartbeat_at'] = time.time()
        next_stage = fields.get('stage')
        if next_stage and next_stage != job.get('stage'):
            transition_time = time.time()
            close_current_stage_timing(job, now_ts=transition_time)
            fields['stage_started_at'] = transition_time
        job.update(fields)
        job_snapshot = dict(job)
    if 'progress_percent' in fields:
        print(
            'Task progress update '
            f"task_id={normalized_job_id} pid={os.getpid()} thread={threading.get_ident()} "
            f"stage={fields.get('stage') or job_snapshot.get('stage') or ''} "
            f"old_progress={old_progress_percent} new_progress={job_snapshot.get('progress_percent')} "
            f"updated_at={int(fields['last_heartbeat_at'])}"
        )
    persist_job_state(job_snapshot)


def completed_job_article_source(country_code: str, started_at: float, owner_key: str = '', *, task_id: str = '') -> tuple[str, int]:
    try:
        for run in db_store.list_runs(country_code, limit=12):
            metadata = run.get('metadata') if isinstance(run.get('metadata'), dict) else json.loads(run.get('metadata_json') or '{}')
            if task_id and metadata.get('task_id')!=task_id:
                continue
            if owner_key and not output_metadata_matches_owner(metadata if isinstance(metadata, dict) else {}, owner_key):
                continue
            updated_at = parse_float_value(run.get('updated_at')) or 0
            after_count = int(run.get('after_count') or 0)
            run_id = str(run.get('run_id') or '').strip()
            if run_id and (not started_at or updated_at >= started_at - 120):
                return db_article_source_value(run_id, 'after'), after_count
    except Exception:
        pass
    try:
        for row in list_recent_output_dirs(limit=12, country_code=country_code):
            updated_at = parse_float_value(row.get('updated_at')) or 0
            output_path = Path(str(row.get('path') or ''))
            metadata = read_output_metadata_for_file(output_path / 'after.csv')
            if task_id and metadata.get('task_id')!=task_id:
                continue
            if owner_key and not output_metadata_matches_owner(metadata, owner_key):
                continue
            csv_path = output_path / 'after.csv'
            if not csv_path.exists() or not csv_path.is_file():
                continue
            if started_at and updated_at < started_at - 120:
                continue
            with csv_path.open('r', encoding='utf-8-sig', newline='') as handle:
                article_count = max(0, sum(1 for _ in csv.DictReader(handle)))
            return article_source_value(csv_path), article_count
    except Exception:
        pass
    return '', 0


def completed_output_for_job(job: dict[str, Any]) -> dict[str, Any]:
    if str(job.get('task_kind') or '') != 'news':
        return {}
    # 首页一次渲染会为同一任务调用多次，而每次都要扫描输出目录。
    if not has_request_context():
        return _find_completed_output_for_job(job)
    cache = g.__dict__.setdefault('_completed_output_for_job_cache', {})
    cache_key = news_crawler.clean_text(job.get('job_id'))
    if not cache_key:
        return _find_completed_output_for_job(job)
    if cache_key not in cache:
        cache[cache_key] = _find_completed_output_for_job(job)
    return cache[cache_key]


_OUTPUT_FILE_CACHE: dict[tuple[str, str], tuple[tuple[int, int], Any]] = {}
_OUTPUT_FILE_CACHE_LOCK = threading.Lock()


def _cached_by_file(kind: str, path: Path, loader):
    # 输出文件夹里的 metadata.json 和 after.csv 写完基本不再变：按修改时间和大小缓存，变了就重读
    signature = _file_signature(path)
    if signature is None:
        return loader()
    key = (kind, str(path))
    with _OUTPUT_FILE_CACHE_LOCK:
        cached = _OUTPUT_FILE_CACHE.get(key)
    if cached and cached[0] == signature:
        return deepcopy(cached[1])
    value = loader()
    with _OUTPUT_FILE_CACHE_LOCK:
        if len(_OUTPUT_FILE_CACHE) > 4000:
            _OUTPUT_FILE_CACHE.clear()
        _OUTPUT_FILE_CACHE[key] = (signature, deepcopy(value))
    return value


_OUTPUT_MATCH_FIELDS = ('task_id', 'days', 'task_name', 'owner_key', 'owner_username', 'created_by', 'account_username')


def _cached_output_match_fields(output_path: Path) -> dict[str, Any]:
    # metadata.json 每份几百 KB（大多是检索诊断），匹配任务只用到这几个字段：只缓存这几项
    def load() -> dict[str, Any]:
        metadata = read_output_metadata_for_file(output_path / 'after.csv')
        return {key: metadata[key] for key in _OUTPUT_MATCH_FIELDS if key in metadata}
    return _cached_by_file('match_fields', output_path / 'metadata.json', load)


def _count_csv_rows(csv_path: Path) -> int:
    try:
        with csv_path.open('r', encoding='utf-8-sig', newline='') as handle:
            return max(0, sum(1 for _ in csv.DictReader(handle)))
    except Exception:
        return 0


def _recent_output_dirs_for_completed_jobs(country_code: str) -> list[dict[str, Any]]:
    # 同一次页面渲染里每个任务都要找输出文件夹：每个国家只列一次
    if not has_request_context():
        return list_recent_output_dirs(limit=16, country_code=country_code)
    cache = g.__dict__.setdefault('_recent_output_dirs_cache', {})
    if country_code not in cache:
        cache[country_code] = list_recent_output_dirs(limit=16, country_code=country_code)
    return cache[country_code]


def _find_completed_output_for_job(job: dict[str, Any]) -> dict[str, Any]:
    country_code = normalize_country_request(job.get('country_code') or DEFAULT_COUNTRY_CODE)
    job_id = news_crawler.clean_text(job.get('job_id'))
    owner_key = str(job.get('owner_key') or '').strip()
    started_at = float(job.get('started_at') or 0)
    form_state = job.get('form_state') if isinstance(job.get('form_state'), dict) else {}
    job_days = news_crawler.clean_text(form_state.get('days'))
    job_task_name = news_crawler.clean_text(form_state.get('task_name'))
    for row in _recent_output_dirs_for_completed_jobs(country_code):
        output_path = Path(str(row.get('path') or ''))
        updated_at = parse_float_value(row.get('updated_at')) or 0
        if started_at and updated_at < started_at - 120:
            continue
        metadata = _cached_output_match_fields(output_path)
        if owner_key and not output_metadata_matches_owner(metadata, owner_key):
            continue
        metadata_task_id = news_crawler.clean_text(metadata.get('task_id'))
        metadata_days = news_crawler.clean_text(metadata.get('days'))
        metadata_task_name = news_crawler.clean_text(metadata.get('task_name'))
        direct_match = bool(job_id and metadata_task_id == job_id)
        fallback_match = bool(
            not metadata_task_id
            and started_at
            and updated_at >= started_at - 120
            and (not job_days or not metadata_days or job_days == metadata_days)
            and (not job_task_name or not metadata_task_name or job_task_name == metadata_task_name)
        )
        if not direct_match and not fallback_match:
            continue
        csv_path = output_path / 'after.csv'
        if not csv_path.exists() or not csv_path.is_file():
            continue
        article_count = _cached_by_file('csv_rows', csv_path, lambda: _count_csv_rows(csv_path))
        return {
            'path': str(output_path),
            'updated_at': updated_at,
            # 只有匹配上的这一份才读完整 metadata，调用方拿到的是独立副本
            'metadata': read_output_metadata_for_file(csv_path),
            'article_source': article_source_value(csv_path),
            'article_count': article_count,
        }
    return {}


def load_rows_for_article_source(article_source: str, country_code: str) -> list[dict[str, Any]]:
    if is_db_article_source(article_source):
        rows, _, _, _, _ = load_article_rows_from_db_source(
            article_source,
            limit=None,
            hydrate_remote_summary=False,
        )
        return rows
    csv_path = resolve_article_csv_path(article_source, country_code=country_code)
    rows, _, _, _, _ = load_article_rows(
        csv_path,
        limit=None,
        hydrate_remote_summary=False,
    )
    return rows


def export_cache_key(
    rows: list[dict[str, Any]],
    *,
    country_code: str,
    user_id: str = '',
    api_settings: dict[str, str] | None = None,
    task_form_state: dict[str, Any] | None = None,
) -> str:
    payload = {
        'version': 6,
        'owner': user_id,
        'report_range_label': news_summary_utils.summary_date_range_label(task_form_state),
        'model': (api_settings or {}).get('survey_api_model'),
        'endpoint': (api_settings or {}).get('survey_api_url'),
        'forced_urls': (task_form_state or {}).get('forced_article_urls') or (task_form_state or {}).get('force_article_urls') or [],
        'country_code': country_code,
        'rows': rows,
        'summary_title_range': {
            'date_mode': str((task_form_state or {}).get('date_mode') or ''),
            'days': str((task_form_state or {}).get('days') or ''),
            'start_date': str((task_form_state or {}).get('start_date') or '')[:10],
            'end_date': str((task_form_state or {}).get('end_date') or '')[:10],
        },
    }
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(',', ':'), default=str)
    return hashlib.sha256(raw.encode('utf-8')).hexdigest()


def read_export_cache_payload() -> dict[str, Any]:
    try:
        if EXPORT_CACHE_PATH.exists():
            payload = json.loads(EXPORT_CACHE_PATH.read_text(encoding='utf-8'))
            if isinstance(payload, dict):
                return payload
    except Exception:
        pass
    return {'version': 1, 'entries': {}}


def read_export_cache_entry(cache_key: str) -> dict[str, Any] | None:
    with EXPORT_CACHE_LOCK:
        payload = read_export_cache_payload()
        entries = payload.get('entries') if isinstance(payload.get('entries'), dict) else {}
        entry = entries.get(cache_key)
    if not isinstance(entry, dict):
        return None
    briefing_filename = str(entry.get('briefing_filename') or '')
    summary_excel_filename = str(entry.get('summary_excel_filename') or '')
    if not briefing_filename or not summary_excel_filename:
        return None
    if Path(summary_excel_filename).suffix.lower() != '.docx':
        return None
    if not (BRIEFING_TABLE_OUTPUT_DIR / Path(briefing_filename).name).exists():
        return None
    if not (NEWS_SUMMARY_OUTPUT_DIR / Path(summary_excel_filename).name).exists():
        return None
    return dict(entry)


def write_export_cache_entry(cache_key: str, artifacts: dict[str, Any]) -> None:
    for name in ('briefing_stats', 'summary_stats'):
        stats = artifacts.get(name) or {}
        if stats.get('failed_row_count') or stats.get('failed_batch_count'):
            return  # Allow another export to retry transient model failures.
    entry = {
        'ok': True,
        'article_count': int(artifacts.get('article_count') or 0),
        'briefing_filename': str(artifacts.get('briefing_filename') or ''),
        'briefing_stats': artifacts.get('briefing_stats') or {},
        'summary_excel_filename': str(artifacts.get('summary_excel_filename') or ''),
        'summary_stats': artifacts.get('summary_stats') or {},
        'cache_key': cache_key,
        'created_at': datetime.now().isoformat(timespec='seconds'),
    }
    if not entry['briefing_filename'] or not entry['summary_excel_filename']:
        return
    with EXPORT_CACHE_LOCK:
        payload = read_export_cache_payload()
        entries = payload.get('entries') if isinstance(payload.get('entries'), dict) else {}
        entries[cache_key] = entry
        payload = {'version': 1, 'entries': entries}
        EXPORT_CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
        EXPORT_CACHE_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8')


def prebuild_completed_job_exports(
    *,
    country_code: str,
    article_source: str,
    api_settings: dict[str, str],
    task_id: str = '',
    user_id: str = '',
    task_form_state: dict[str, Any] | None = None,
    progress_callback=None,
) -> dict[str, Any]:
    artifacts: dict[str, Any] = {'ok': False}
    timings: list[dict[str, Any]] = []
    progress_ranges = getattr(xlsx_source_test, 'PROGRESS_STAGE_RANGES', {})
    info_start, info_end = progress_ranges.get('info_export', (88.00, 92.00))
    summary_start, summary_end = progress_ranges.get('summary_export', (92.00, 97.00))
    validation_start, validation_end = progress_ranges.get('file_validation', (97.00, 99.00))
    finalize_start, finalize_end = progress_ranges.get('result_finalize', (99.00, 99.80))

    def emit_export_progress(percent: float, message: str, current_site: str = 'Export prebuild') -> None:
        if progress_callback is None:
            return
        progress_callback({
            'stage': 'export_prebuild',
            'total_sites': 5,
            'completed_sites': max(0, min(5, int(percent // 20))),
            'active_sites': 0,
            'current_site': current_site,
            'message': message,
            'progress_percent': round_progress_percent(percent),
        })

    def emit_export_subprogress(payload: dict[str, Any], *, current_site: str = 'Export prebuild') -> None:
        phase = str(payload.get('phase') or '')
        completed = max(0.0, parse_float_value(payload.get('completed')))
        total = max(1.0, parse_float_value(payload.get('total'), 1.0))
        ratio = max(0.0, min(1.0, completed / total))
        ranges = {
            'briefing_prepare': (info_start, info_start + ((info_end - info_start) * 0.10)),
            'briefing_write_rows': (info_start + ((info_end - info_start) * 0.10), info_start + ((info_end - info_start) * 0.90)),
            'briefing_save': (info_start + ((info_end - info_start) * 0.90), info_end),
            'summary_prepare': (summary_start, summary_start + ((summary_end - summary_start) * 0.01)),
            'summary_hydrate': (summary_start + ((summary_end - summary_start) * 0.01), summary_start + ((summary_end - summary_start) * 0.08)),
            'summary_ai': (summary_start + ((summary_end - summary_start) * 0.08), summary_start + ((summary_end - summary_start) * 0.92)),
            'summary_retry': (summary_start + ((summary_end - summary_start) * 0.92), summary_start + ((summary_end - summary_start) * 0.95)),
            'summary_format': (summary_start + ((summary_end - summary_start) * 0.95), summary_start + ((summary_end - summary_start) * 0.97)),
            'summary_txt_write': (summary_start + ((summary_end - summary_start) * 0.97), summary_start + ((summary_end - summary_start) * 0.98)),
            'summary_word_write': (summary_start + ((summary_end - summary_start) * 0.98), summary_start + ((summary_end - summary_start) * 0.995)),
            'summary_word_package': (summary_start + ((summary_end - summary_start) * 0.995), summary_end),
        }
        start, end = ranges.get(phase, (summary_start, summary_end))
        percent = start + ((end - start) * ratio)
        emit_export_progress(percent, str(payload.get('message') or '正在处理导出文件...'), current_site=current_site)

    def time_block(stage: str, started_at: float, **extra: Any) -> None:
        duration = time.time() - started_at
        record = {
            'stage': stage,
            'task_id': task_id,
            'user_id': user_id,
            'country_code': country_code,
            'started_at': datetime.fromtimestamp(started_at).isoformat(timespec='seconds'),
            'ended_at': datetime.now().isoformat(timespec='seconds'),
            'duration_seconds': round(duration, 3),
            'thread': threading.current_thread().name,
            **extra,
        }
        timings.append(record)
        if duration >= 10:
            app.logger.warning('[export_prebuild] slow stage %s', json.dumps(record, ensure_ascii=False))

    started = time.time()
    emit_export_progress(info_start, '正在读取已完成的新闻数据...')
    rows = load_rows_for_article_source(article_source, country_code)
    time_block('load_after_data', started, record_count=len(rows), article_source=article_source)
    if not rows:
        artifacts['error'] = '当前任务没有可导出的新闻。'
        artifacts['timings'] = timings
        return artifacts

    started = time.time()
    emit_export_progress(info_start + ((info_end - info_start) * 0.025), '正在整理导出数据...')
    export_rows = [dict(row) for row in rows]
    time_block('normalize_export_data', started, record_count=len(export_rows))

    started = time.time()
    emit_export_progress(info_start + ((info_end - info_start) * 0.05), '正在检查导出缓存...')
    cache_key = export_cache_key(export_rows, country_code=country_code, user_id=user_id, api_settings=api_settings, task_form_state=task_form_state)
    if task_id and user_id:
        # A later repeat of identical news has its own lifecycle (including deletion).
        cache_key = hashlib.sha256(f'{cache_key}/{task_id}'.encode()).hexdigest()
    cached = read_export_cache_entry(cache_key)
    time_block('read_export_cache', started, cache_hit=bool(cached))
    if cached:
        emit_export_progress(finalize_start + ((finalize_end - finalize_start) * 0.25), '导出缓存已命中，正在校验导出文件...')
        cached['cache_hit'] = True
        cached['timings'] = timings
        ready_artifacts = completed_export_artifacts_ready(cached)
        cached['final_outputs_ready'] = bool(ready_artifacts)
        if cached['final_outputs_ready'] and user_id:
            cached['final_outputs_ready'] = all(account_scope.can_download(cached[key],task_id,owner=user_id)
                                                  for key in ('briefing_filename','summary_excel_filename'))
        if cached['final_outputs_ready']:
            emit_export_progress(finalize_end, '导出结果已全部就绪，正在写入任务完成状态...')
            return cached

    briefing_stats: dict[str, int] = {}
    summary_stats: dict[str, int] = {}
    raw_export_url = str(api_settings.get('survey_api_url') or '')
    raw_export_model = str(api_settings.get('survey_api_model') or '')
    excel_export_model = xlsx_source_test.resolve_flagship_excel_model(raw_export_url, raw_export_model)
    word_export_model = xlsx_source_test.resolve_word_summary_model(raw_export_url, raw_export_model)
    briefing_api_settings = {
        **api_settings,
        'survey_api_model': excel_export_model,
        'survey_api_url': xlsx_source_test.canonical_chat_completions_url(raw_export_url, excel_export_model) if raw_export_url else raw_export_url,
    }
    summary_api_settings = {
        **api_settings,
        'survey_api_model': word_export_model,
        'survey_api_url': xlsx_source_test.canonical_chat_completions_url(raw_export_url, word_export_model) if raw_export_url else raw_export_url,
    }
    xlsx_source_test._FALLBACK_API_MODEL_CONTEXT.set('')
    with xlsx_source_test.TOKEN_USAGE_LOCK:
        xlsx_source_test.current_token_usage_totals()

    client_rows: list[dict[str, Any]] = []

    def build_briefing() -> Path:
        return build_article_briefing_table(
            export_rows,
            country_code=country_code,
            api_settings=briefing_api_settings,
            ai_stats=briefing_stats,
            client_rows=client_rows,
            use_ai=True,
            progress_callback=emit_export_subprogress,
        )

    def build_summary() -> Any:
        news_summary_utils.NEWS_SUMMARY_OUTPUT_DIR = NEWS_SUMMARY_OUTPUT_DIR
        return news_summary_utils.generate_news_summary(
            client_rows,
            country_code=country_code,
            api_settings=summary_api_settings,
            stats=summary_stats,
            hydrate_article_body=True,
            use_ai=True,
            task_form_state=task_form_state,
            progress_callback=emit_export_subprogress,
        )

    started = time.time()
    emit_export_progress(info_start + ((info_end - info_start) * 0.075), '正在生成资讯表...')
    briefing_path = build_briefing()
    emit_export_progress(summary_start, f'资讯表已生成，正在为入选的 {len(client_rows)} 条新闻整理总结...')
    summary_result = build_summary()
    summary_excel_path = getattr(summary_result, 'word_output_path', None) or getattr(summary_result, 'excel_output_path', None)
    time_block(
        'create_export_files',
        started,
        record_count=len(export_rows),
        briefing_filename=briefing_path.name if isinstance(briefing_path, Path) else '',
        briefing_file_size=briefing_path.stat().st_size if isinstance(briefing_path, Path) and briefing_path.exists() else 0,
        summary_excel_filename=summary_excel_path.name if isinstance(summary_excel_path, Path) else '',
        summary_excel_file_size=summary_excel_path.stat().st_size if isinstance(summary_excel_path, Path) and summary_excel_path.exists() else 0,
    )

    started = time.time()
    emit_export_progress(validation_start + ((validation_end - validation_start) * 0.05), '正在校验资讯表文件...')
    briefing_ready = isinstance(briefing_path, Path) and briefing_path.exists() and briefing_path.stat().st_size > 0
    emit_export_progress(validation_start + ((validation_end - validation_start) * 0.35), '正在校验新闻总结文件...')
    summary_ready = isinstance(summary_excel_path, Path) and summary_excel_path.exists() and summary_excel_path.stat().st_size > 0
    time_block('validate_export_files', started, briefing_ready=briefing_ready, summary_ready=summary_ready)
    if not briefing_ready or not summary_ready:
        artifacts['error'] = '导出文件生成失败，请检查输出目录。'
        artifacts['timings'] = timings
        return artifacts
    account_scope.register_exports(user_id,briefing_path,summary_excel_path,
        getattr(summary_result,'html_output_path',None),getattr(summary_result,'excel_output_path',None),
        getattr(summary_result,'output_path',None),task=task_id)
    emit_export_progress(validation_end, '导出文件校验完成')

    artifacts.update({
        'ok': True,
        'article_count': len(export_rows),
        'briefing_filename': briefing_path.name if briefing_path.exists() else '',
        'briefing_stats': briefing_stats,
        'summary_excel_filename': summary_excel_path.name if isinstance(summary_excel_path, Path) else '',
        'summary_stats': getattr(summary_result, 'stats', summary_stats),
        'cache_key': cache_key,
        'cache_hit': False,
        'timings': timings,
    })
    started = time.time()
    emit_export_progress(finalize_start + ((finalize_end - finalize_start) * 0.25), '正在保存导出缓存...')
    ready_artifacts = completed_export_artifacts_ready(artifacts)
    artifacts['final_outputs_ready'] = bool(ready_artifacts)
    emit_export_progress(finalize_start + ((finalize_end - finalize_start) * 0.75), '导出文件已确认可下载')
    write_export_cache_entry(cache_key, artifacts)
    time_block('write_export_cache', started)
    if artifacts['final_outputs_ready']:
        emit_export_progress(finalize_end, '导出结果已全部就绪，正在写入任务完成状态...')
    return artifacts


def resolve_task_notification_recipient(
    form_state: dict[str, Any] | None,
    *,
    user_email: str = '',
) -> tuple[str, str]:
    state = form_state if isinstance(form_state, dict) else {}
    task_email = news_crawler.clean_text(state.get('task_notification_email'))
    schedule_email = news_crawler.clean_text(state.get('schedule_email'))
    account_email = news_crawler.clean_text(user_email)
    requested_source = news_crawler.clean_text(state.get('email_notification_source'))
    if requested_source == 'task_email' and task_email:
        return task_email, 'task_email'
    if requested_source == 'scheduled_email' and schedule_email:
        return schedule_email, 'scheduled_email'
    if requested_source == 'user_email' and account_email:
        return account_email, 'user_email'
    if task_email:
        return task_email, 'task_email'
    if schedule_email:
        return schedule_email, 'scheduled_email'
    if account_email:
        return account_email, 'user_email'
    return '', ''


def should_send_task_email(form_state: dict[str, Any] | None, status: str) -> bool:
    state = form_state if isinstance(form_state, dict) else {}
    if status == 'success':
        return bool(state.get('email_notify_success'))
    if status == 'failed':
        return bool(state.get('email_notify_failure'))
    return False


def notify_job_completion(
    *,
    job_id: str,
    status: str,
    error_message: str = '',
) -> None:
    job = dict(load_persisted_job(job_id) or {})
    if not job or job.get('task_kind') != 'news':
        return
    form_state = job.get('form_state') if isinstance(job.get('form_state'), dict) else {}
    if not should_send_task_email(form_state, status):
        return
    receiver, email_source = resolve_task_notification_recipient(form_state, user_email=news_crawler.clean_text(job.get('owner_email')))
    if not receiver:
        return
    scheduled = bool(form_state.get('schedule_enabled'))
    template_key = 'task_failed' if status == 'failed' else ('scheduled_task' if scheduled else 'task_complete')
    completed_at = datetime.fromtimestamp(float(job.get('finished_at') or time.time())).strftime('%Y-%m-%d %H:%M:%S')
    export_artifacts = job.get('export_artifacts') if isinstance(job.get('export_artifacts'), dict) else {}
    summary_filename = news_crawler.clean_text(export_artifacts.get('summary_excel_filename'))
    briefing_filename = news_crawler.clean_text(export_artifacts.get('briefing_filename'))
    download_url = '/'
    if summary_filename:
        download_url = f'/api/articles/news-summary/download/{summary_filename}'
    elif briefing_filename:
        download_url = f'/api/articles/briefing-table/download/{briefing_filename}'
    notification_event = {
        'job_id': job_id,
        'task_id': job_id,
        'task_name': news_crawler.clean_text(form_state.get('task_name')) or news_crawler.clean_text(job.get('owner_username')) or 'News Crawl Task',
        'country': news_crawler.clean_text(job.get('country_code')),
        'status': '失败' if status == 'failed' else '已完成',
        'error_message': error_message or news_crawler.clean_text(job.get('output')),
        'completed_at': completed_at,
        'news_count': int(job.get('article_count') or 0),
        'download_url': download_url,
        'schedule_enabled': bool(form_state.get('schedule_enabled')),
        'schedule_frequency': news_crawler.clean_text(form_state.get('schedule_frequency')),
        'schedule_time': news_crawler.clean_text(form_state.get('schedule_time')),
        'schedule_info': resolve_notification_schedule_info({}, {}, form_state, {}),
        'email_source': email_source,
    }
    try:
        send_logged_template_email(
            template_key,
            receiver,
            notification_event,
            username=news_crawler.clean_text(job.get('owner_username')),
            email_source=email_source,
        )
    except Exception as exc:
        print(f'Email notification failed for job {job_id}: {exc}')


def is_job_cancelled(job_id: str) -> bool:
    with JOB_STORE_LOCK:
        if job_id in JOB_CANCEL_REQUESTS:
            return True
    try:
        job = db_store.load_web_job(job_id)
        return not job or job.get("status") == "cancelled"
    except Exception:
        return False


def run_job_async(
    *,
    job_id: str,
    func,
    argv: list[str],
    active_tab: str,
    country_code: str = DEFAULT_COUNTRY_CODE,
    news_form_state: dict[str, Any] | None = None,
    news_platforms_text: str | None = None,
    news_sides: list[str] | None = None,
    news_filter_state: dict[str, Any] | None = None,
    source_state: dict[str, Any] | None = None,
) -> None:
    def worker() -> None:
        try:
            produced = {}
            run_started_at = time.time()
            with JOB_STORE_LOCK:
                job_run_id = news_crawler.clean_text((JOB_STORE.get(job_id) or {}).get('active_run_id') or (JOB_STORE.get(job_id) or {}).get('run_id') or job_id)
            update_job(job_id, run_id=job_run_id, status='running', started_at=run_started_at, stage_started_at=run_started_at)
            with JOB_STORE_LOCK:
                owner_username = str((JOB_STORE.get(job_id) or {}).get('owner_username') or (JOB_STORE.get(job_id) or {}).get('owner_key') or '').strip()
            runtime_argv = argv_with_resolved_survey_api_key(argv, owner_username) if func in {news_crawler.main, xlsx_source_test.main} else list(argv or [])
            if func in {news_crawler.main, xlsx_source_test.main}:
                def progress_callback(payload: dict[str, Any]) -> None:
                    if is_job_cancelled(job_id):
                        raise JobCancelled('任务已停止。')
                    progress_fields = {
                        'stage': {'queued':'worker_queue','initialize':'worker_start','done':'finalize_output'}.get(
                            payload.get('stage'), payload.get('stage', '')),
                        'total_sites': payload.get('total_sites', 0),
                        'completed_sites': payload.get('completed_sites', 0),
                        'active_sites': payload.get('active_sites', 0),
                        'current_site': payload.get('current_site', ''),
                        'last_completed_site': payload.get('last_completed_site', ''),
                        'progress_message': payload.get('message', ''),
                        'progress_percent': payload.get('progress_percent'),
                        'run_id': job_run_id,
                    }
                    if isinstance(payload.get('token_usage'), dict):
                        progress_fields['token_usage'] = normalize_token_usage(payload.get('token_usage'))
                    if isinstance(payload.get('acquisition'), dict):
                        progress_fields['acquisition'] = payload['acquisition']
                    update_job(job_id, **progress_fields)

                progress_callback.cancel_check = lambda: is_job_cancelled(job_id)
                with account_scope.worker(normalize_owner_key(owner_username),job_id) as produced:
                    result = run_cli(func,runtime_argv,progress_callback=progress_callback)
            else:
                update_job(job_id, stage='run')
                result = run_cli(func, runtime_argv)

            if is_job_cancelled(job_id):
                return

            if func in {news_crawler.main, xlsx_source_test.main} and int(result.get('exit_code') or 0) == 0:
                update_job(
                    job_id,
                    stage='capability_refresh',
                    progress_message='正在保存本次来源访问状态',
                    current_site='来源访问状态',
                    active_sites=0,
                    progress_percent=None,
                )
                try:
                    refresh_source_capability_cache_for_news(produced,country_code)
                except Exception as error:
                    app.logger.warning("Source status cache update skipped (%s)",type(error).__name__)
                    update_job(job_id,source_cache_warning='来源状态暂未更新，已保留本次新闻。')

            if is_job_cancelled(job_id):
                return

            export_artifacts: dict[str, Any] = {}
            article_source = ''
            article_count = 0
            if func in {news_crawler.main, xlsx_source_test.main} and int(result.get('exit_code') or 0) == 0:
                with JOB_STORE_LOCK:
                    current_job = JOB_STORE.get(job_id) or {}
                    started_at = float(current_job.get('started_at') or 0)
                    owner_key = str(current_job.get('owner_key') or current_job.get('owner_username') or '').strip()
                article_source = produced.get("article_source","")
                article_count = int(produced.get("article_count",0))
                if not article_source:
                    article_source, article_count = completed_job_article_source(
                        country_code,started_at,owner_key,task_id=job_id)
                if produced.get("acquisition"):
                    update_job(job_id,acquisition=produced["acquisition"])
                if article_source and article_count > 0 and not bool((news_form_state or {}).get('skip_export_prebuild')):
                    update_job(
                        job_id,
                        stage='export_prebuild',
                        progress_message='正在预生成资讯表和新闻总结...',
                        current_site='Export prebuild',
                        active_sites=0,
                        progress_percent=getattr(xlsx_source_test, 'PROGRESS_STAGE_RANGES', {}).get('info_export', (88.00, 92.00))[0],
                    )
                    try:
                        api_settings = saved_survey_api_settings_for_country(country_code)
                        if news_filter_state:
                            api_settings = {**api_settings, **extract_survey_api_settings(news_filter_state)}
                        api_settings['survey_api_url'] = xlsx_source_test.normalize_chat_completions_url(api_settings.get('survey_api_url') or '')
                        api_settings['survey_api_key'] = resolve_user_api_key_for_model(
                            owner_key,
                            api_settings.get('survey_api_url') or '',
                            api_settings.get('survey_api_model') or '',
                        )
                        export_artifacts = prebuild_completed_job_exports(
                            country_code=country_code,
                            article_source=article_source,
                            api_settings=api_settings,
                            task_id=job_id,
                            user_id=owner_key,
                            task_form_state=news_form_state,
                            progress_callback=progress_callback,
                        )
                    except Exception as export_exc:
                        export_artifacts = {'ok': False, 'error': str(export_exc) or export_exc.__class__.__name__}

            if is_job_cancelled(job_id):
                return

            run_succeeded = int(result.get('exit_code') or 0) == 0
            is_news_job = func in {news_crawler.main, xlsx_source_test.main}
            # NPS 归因的自动抓取不预生成资讯表和新闻总结（归因稿只用抓到的新闻），抓取成功就是完成；要下载时在任务页再生成
            exports_deferred = bool(is_news_job and run_succeeded and (news_form_state or {}).get('skip_export_prebuild'))
            export_ready_artifacts = completed_export_artifacts_ready(export_artifacts)
            export_ready = bool(
                run_succeeded
                and article_source
                and isinstance(export_artifacts, dict)
                and export_artifacts.get('ok')
                and export_artifacts.get('final_outputs_ready')
                and export_ready_artifacts
            )
            empty_selection = bool(is_news_job and run_succeeded and article_source and article_count == 0
                                   and isinstance(produced.get('acquisition'), dict)
                                   and produced['acquisition'].get('selected') == 0)
            if is_news_job and (empty_selection or exports_deferred) and not export_ready:
                final_status = 'completed'
                final_stage = 'done'
                final_progress = 100
                final_message = public_pipeline.empty_result_note(produced.get('acquisition')) if empty_selection or not article_source else ''
            elif is_news_job:
                final_status = 'completed' if export_ready else 'failed'
                final_stage = 'done' if export_ready else (str((JOB_STORE.get(job_id) or {}).get('stage') or 'export_prebuild'))
                final_progress = 100 if export_ready else round_progress_percent(parse_float_value((JOB_STORE.get(job_id) or {}).get('progress_percent')) or 0)
                final_message = '' if export_ready else (
                    '任务执行失败，请查看日志。'
                    if not run_succeeded
                    else str(export_artifacts.get('error') or '导出文件生成失败，资讯表和新闻总结尚未全部就绪。')
                )
            else:
                final_status = 'completed' if run_succeeded else 'failed'
                final_stage = 'done'
                final_progress = 100 if run_succeeded else round_progress_percent(parse_float_value((JOB_STORE.get(job_id) or {}).get('progress_percent')) or 0)
                final_message = '' if run_succeeded else '任务执行失败，请查看日志。'
            finished_at = time.time()
            token_usage = normalize_token_usage(xlsx_source_test.token_usage_snapshot() if hasattr(xlsx_source_test, 'token_usage_snapshot') else {})
            update_job(
                job_id,
                status=final_status,
                stage=final_stage,
                progress_message=final_message,
                output=result['output'],
                exit_code=result['exit_code'],
                argv=result['argv'],
                finished_at=finished_at,
                result=result,
                news_platforms_text=(news_form_state or {}).get('news_platforms_text', news_platforms_text),
                news_sides=(news_form_state or {}).get('news_sides', news_sides),
                news_filter_state=build_news_filter_state(news_filter_state, country_code=country_code),
                source_state=build_source_manager_state(source_state),
                active_tab=active_tab,
                country_code=country_code,
                active_sites=0,
                current_site='',
                last_completed_site='',
                progress_percent=final_progress,
                token_usage=token_usage,
                article_source=article_source,
                article_count=article_count,
                export_artifacts=export_artifacts,
                exports_deferred=bool(exports_deferred and not empty_selection and not export_ready),
                empty_selection=empty_selection,
                acquisition_note=final_message if empty_selection else '',
            )
            if is_job_cancelled(job_id):
                return
            with JOB_STORE_LOCK:
                final_job = JOB_STORE.get(job_id) or {}
                final_job['execution_info'] = task_execution_info(final_job)
                execution_info = dict(final_job.get('execution_info') or {})
                final_started_at = float(final_job.get('started_at') or 0)
                final_owner_key = str(final_job.get('owner_key') or '').strip()
            if final_status == 'completed' and int(result.get('exit_code') or 0) == 0 and func in {news_crawler.main, xlsx_source_test.main}:
                record_job_token_usage(final_job)
            if execution_info and func in {news_crawler.main, xlsx_source_test.main}:
                if produced.get("output_path"):
                    output_path=Path(produced["output_path"])
                    metadata=read_output_dir_metadata(output_path)
                    if metadata.get('task_id')==job_id and output_metadata_matches_owner(metadata,final_owner_key):
                        write_output_execution_metadata(output_path,execution_info,final_job.get('form_state') or news_form_state)
            with JOB_STORE_LOCK:
                job_snapshot = dict(JOB_STORE.get(job_id) or {})
                job_snapshot['stage_timings'] = dict((JOB_STORE.get(job_id) or {}).get('stage_timings') or {})
                job_snapshot['timing_profile'] = dict((JOB_STORE.get(job_id) or {}).get('timing_profile') or {})
            timing_summary = summarize_completed_job(job_snapshot)
            timing_lines = build_timing_summary_lines(timing_summary)
            if int(result.get('exit_code') or 0) == 0:
                append_job_timing_history(timing_summary)
            final_output = str(result.get('output') or '').rstrip()
            if timing_lines:
                final_output = f"{final_output}\n\n" + "\n".join(timing_lines) if final_output else "\n".join(timing_lines)
                update_job(job_id, output=final_output)
                result['output'] = final_output
            notify_job_completion(
                job_id=job_id,
                status='success' if final_status == 'completed' else 'failed',
                error_message='' if final_status == 'completed' else (final_message or '任务执行失败'),
            )
            remember_view_state(
                owner_key=owner_username,
                result=result,
                active_tab=active_tab,
                country_code=country_code,
                news_form_state=news_form_state,
                news_platforms_text=news_platforms_text,
                news_sides=news_sides,
                news_filter_state=news_filter_state,
                source_state=source_state,
            )
        except Exception as exc:
            if is_job_cancelled(job_id):
                return
            finished_at = time.time()
            with JOB_STORE_LOCK:
                failed_progress = round_progress_percent(parse_float_value((JOB_STORE.get(job_id) or {}).get('progress_percent')) or 0.0)
            update_job(
                job_id,
                status='failed',
                stage='done',
                output=f'Job failed: {exc}',
                exit_code=1,
                finished_at=finished_at,
                token_usage=normalize_token_usage(xlsx_source_test.token_usage_snapshot() if hasattr(xlsx_source_test, 'token_usage_snapshot') else {}),
                active_sites=0,
                current_site='',
                progress_percent=failed_progress,
            )
            with JOB_STORE_LOCK:
                failed_job = JOB_STORE.get(job_id) or {}
                failed_job['execution_info'] = task_execution_info(failed_job)
            notify_job_completion(job_id=job_id, status='failed', error_message=str(exc) or exc.__class__.__name__)

    threading.Thread(target=worker, daemon=True).start()


def failed_job_article_source_path(job: dict[str, Any]) -> Path | None:
    """after.csv of a failed news task whose crawl finished, or None.

    A task can fail after the crawl when only building the Excel / Word files
    fails. Its news is already on disk, so it can rebuild the files without crawling again.
    """
    status = str(job.get('status') or '').strip().lower() if isinstance(job, dict) else ''
    # NPS 自动抓取完成时没生成资讯表和新闻总结（exports_deferred），和“抓完但文件失败”一样可以只补生成文件
    if status != 'failed' and not (status == 'completed' and job.get('exports_deferred')):
        return None
    if str(job.get('task_kind') or 'news') != 'news':
        return None
    article_source = news_crawler.clean_text(job.get('article_source'))
    if not article_source or parse_int_value(job.get('article_count')) <= 0:
        return None
    path = Path(article_source)
    if not path.is_absolute():
        path = Path(__file__).resolve().parent / path
    try:
        return path if path.is_file() and path.stat().st_size > 0 else None
    except OSError:
        return None


def job_country_code_for_link(job: dict[str, Any], form_state: dict[str, Any]) -> str:
    return normalize_country_request((job or {}).get('country_code') or (form_state or {}).get('country_code') or DEFAULT_COUNTRY_CODE)


def anomaly_run_link(form_state: dict[str, Any], country_code: str) -> str:
    """NPS 归因发起的抓取任务：链接回那次分析（NPS 页面认 ?anomaly_run=）。"""
    run_id = re.sub(r'[^0-9A-Za-z_]', '', str((form_state or {}).get('anomaly_run_id') or ''))
    if not run_id:
        return ''
    return url_for('index', country_code=country_code, anomaly_run=run_id) + '#user-anomaly-section'


def failed_job_stopped_percent() -> float:
    """Progress at which the file step starts; a task that failed there got at least this far."""
    return round_progress_percent(getattr(xlsx_source_test, 'PROGRESS_STAGE_RANGES', {}).get('info_export', (88.00, 92.00))[0])


def job_failure_reason(job: dict[str, Any]) -> str:
    """Plain reason for a failed task, as shown on its page."""
    if str((job or {}).get('status') or '').strip().lower() != 'failed':
        return ''
    artifacts = job.get('export_artifacts') if isinstance(job.get('export_artifacts'), dict) else {}
    reason = (
        news_crawler.clean_text(job.get('progress_message'))
        or news_crawler.clean_text(artifacts.get('error'))
    )
    if not reason:
        output = str(job.get('output') or '')
        match = re.search(r'Job failed:\s*(.+)', output)
        reason = news_crawler.clean_text(match.group(1)) if match else ''
    # Empty when nothing was recorded; the page shows its own translated 'no reason recorded' text.
    return reason


def start_failed_job_export_rebuild(job_id: str) -> tuple[bool, str]:
    """Rebuild 资讯表 / 新闻总结 for a failed task whose crawl already finished.

    Only the file step runs again; no crawling. Returns (started, error message).
    """
    normalized_job_id = news_crawler.clean_text(job_id)
    job = load_persisted_job(normalized_job_id)
    if not isinstance(job, dict):
        return False, '任务不存在或已被删除。'
    source_path = failed_job_article_source_path(job)
    if source_path is None:
        return False, '这个任务没有已抓取的新闻，无法只重新生成结果文件，请复制任务重新创建。'
    country_code = normalize_country_request(job.get('country_code') or DEFAULT_COUNTRY_CODE)
    owner_key = str(job.get('owner_key') or job.get('owner_username') or '').strip()
    form_state = job.get('form_state') if isinstance(job.get('form_state'), dict) else {}
    filter_state = job.get('news_filter_state') if isinstance(job.get('news_filter_state'), dict) else {}
    info_start = getattr(xlsx_source_test, 'PROGRESS_STAGE_RANGES', {}).get('info_export', (88.00, 92.00))[0]
    previous_run_id = str(job.get('active_run_id') or job.get('run_id') or normalized_job_id)
    retry_run_id = uuid.uuid4().hex
    now = time.time()
    snapshot = {
        **job,
        'active_run_id': retry_run_id,
        'run_id': retry_run_id,
        'status': 'running',
        'stage': 'export_prebuild',
        'progress_message': '正在重新生成资讯表和新闻总结…',
        'progress_percent': float(info_start),
        'display_progress_percent': float(info_start),
        'export_artifacts': {},
        'output': '',
        'finished_at': None,
        'stage_started_at': now,
        'last_heartbeat_at': now,
        'export_rebuild_started_at': now,
        'exit_code': None,
    }
    with JOB_STORE_LOCK:
        if normalized_job_id in JOB_CANCEL_REQUESTS or not db_store.save_web_job(snapshot, retry_failed_run=previous_run_id):
            return False, '任务状态已经变化，请刷新后查看。'
        JOB_STORE[normalized_job_id] = snapshot
    clear_dashboard_stat_cache()

    def progress_callback(payload: dict[str, Any]) -> None:
        update_job(
            normalized_job_id,
            run_id=retry_run_id,
            stage='export_prebuild',
            progress_message=str(payload.get('message') or ''),
            current_site=str(payload.get('current_site') or ''),
            progress_percent=payload.get('progress_percent'),
        )

    def worker() -> None:
        try:
            api_settings = saved_survey_api_settings_for_country(country_code)
            if filter_state:
                api_settings = {**api_settings, **extract_survey_api_settings(filter_state)}
            api_settings['survey_api_url'] = xlsx_source_test.normalize_chat_completions_url(api_settings.get('survey_api_url') or '')
            api_settings['survey_api_key'] = resolve_user_api_key_for_model(
                owner_key,
                api_settings.get('survey_api_url') or '',
                api_settings.get('survey_api_model') or '',
            )
            artifacts = prebuild_completed_job_exports(
                country_code=country_code,
                article_source=str(job.get('article_source') or source_path),
                api_settings=api_settings,
                task_id=normalized_job_id,
                user_id=owner_key,
                task_form_state=form_state,
                progress_callback=progress_callback,
            )
        except Exception as exc:
            artifacts = {'ok': False, 'error': str(exc) or exc.__class__.__name__}
        ready = bool(
            isinstance(artifacts, dict)
            and artifacts.get('ok')
            and artifacts.get('final_outputs_ready')
            and completed_export_artifacts_ready(artifacts)
        )
        with JOB_STORE_LOCK:
            live = JOB_STORE.get(normalized_job_id) or {}
            if live.get('active_run_id') != retry_run_id or normalized_job_id in JOB_CANCEL_REQUESTS:
                return
            live.update({
                'status': 'completed' if ready else 'failed',
                'stage': 'done',
                'progress_message': '' if ready else str((artifacts or {}).get('error') or '重新生成结果文件仍然失败。'),
                'progress_percent': 100 if ready else round_progress_percent(info_start),
                'export_artifacts': artifacts if isinstance(artifacts, dict) else {},
                'finished_at': time.time(),
                'exit_code': 0 if ready else 1,
                'last_heartbeat_at': time.time(),
            })
            live['execution_info'] = task_execution_info(live)
            JOB_STORE[normalized_job_id] = live
            final_snapshot = dict(live)
        persist_job_state(final_snapshot)
        if ready:
            record_job_token_usage(final_snapshot)

    threading.Thread(target=worker, daemon=True).start()
    return True, ''


def estimate_finalization_seconds(job: dict[str, Any], baseline_estimate_seconds: int) -> int:
    expected_finalize = sum(
        stage_expected_seconds(job, stage_name)
        for stage_name in ['translation', 'survey_filter', 'ai_dedupe', 'finalize_output']
    )
    if expected_finalize > 1:
        return expected_finalize
    total_sites = int(job.get('total_sites') or 0)
    return max(18, min(180, baseline_estimate_seconds // 3 + total_sites))


def estimate_current_stage_remaining(job: dict[str, Any], *, elapsed_seconds: int) -> int:
    stage = str(job.get('stage') or '')
    stage_elapsed = current_stage_elapsed_seconds(job)
    expected_stage_seconds = stage_expected_seconds(job, stage)
    total_sites = int(job.get('total_sites') or 0)
    completed_sites = int(job.get('completed_sites') or 0)
    active_sites = int(job.get('active_sites') or 0)
    current_site = str(job.get('current_site') or '')
    progress_message = str(job.get('progress_message') or '')
    combined_text = ' '.join(part for part in [current_site, progress_message] if part)
    baseline_remaining = max(0, expected_stage_seconds - stage_elapsed)

    if stage == 'crawl_site' and total_sites > 0:
        remaining_sites = max(0, total_sites - completed_sites)
        if remaining_sites <= 0:
            return 0
        progress_remaining = expected_stage_seconds * (remaining_sites / max(total_sites, 1))
        if completed_sites > 0 and stage_elapsed > 0:
            observed_per_site = stage_elapsed / max(completed_sites, 1)
            observed_remaining = observed_per_site * remaining_sites
            progress_remaining = min(observed_remaining, progress_remaining * 1.25)
        remaining = (baseline_remaining * 0.6) + (progress_remaining * 0.4)
        if active_sites > 0:
            remaining *= 0.92
        return max(1, int(round(remaining)))


    def _should_run_schedule_now(schedule_time: str, last_run_ts: float | None) -> bool:
        try:
            schedule_time_text = (schedule_time or '09:00').strip()
            parts = schedule_time_text.split(':')
            hour = int(parts[0]) if parts and parts[0].isdigit() else 9
            minute = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 0
            now = datetime.now()
            scheduled_dt = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
            # allow a small window (±90s) and prevent duplicate runs within the same day
            delta = abs((now - scheduled_dt).total_seconds())
            if delta <= 90:
                if last_run_ts is None:
                    return True
                last_run_dt = datetime.fromtimestamp(last_run_ts)
                return last_run_dt.date() != now.date()
            return False
        except Exception:
            return False


    def _start_schedule_poller() -> None:
        global SCHEDULE_POLLER_RUNNING
        if SCHEDULE_POLLER_RUNNING:
            return
        SCHEDULE_POLLER_RUNNING = True

        def _poller() -> None:
            while True:
                try:
                    for country_code, _label in country_options():
                        try:
                            country_settings = read_country_settings(country_code)
                            news_form_state = country_settings.get('news_form_state') or {}
                            if not bool(news_form_state.get('schedule_enabled')):
                                continue
                            schedule_time = str(news_form_state.get('schedule_time') or '09:00')
                            last_run = SCHEDULE_LAST_RUN.get(country_code)
                            if not _should_run_schedule_now(schedule_time, last_run):
                                continue

                            # build a form-like object from persisted settings
                            form_payload = _DictFormWrapper()
                            form_payload['country_code'] = country_code
                            for k, v in (news_form_state or {}).items():
                                form_payload[k] = v
                            # merge saved news_filter_state if present
                            filter_state = (country_settings.get('news_filter_state') or {})
                            for k, v in filter_state.items():
                                form_payload[k] = v

                            argv, built_news_form_state, built_news_filter_state = build_news_crawler_argv(form_payload)
                            job_form_state = {
                                **(built_news_form_state or {}),
                                'survey_api_url': built_news_filter_state.get('survey_api_url') or '',
                                'survey_api_key': '',
                                'survey_api_model': built_news_filter_state.get('survey_api_model') or '',
                            }
                            timing_profile = build_news_timing_profile(argv)
                            job_id = create_job(
                                active_tab='news',
                                argv=argv,
                                estimate_seconds=int(timing_profile.get('total_seconds') or estimate_news_seconds(argv)),
                                country_code=country_code,
                                form_state=job_form_state,
                                task_kind='news',
                                timing_profile=timing_profile,
                            )
                            update_job(
                                job_id,
                                stage='setup',
                                total_sites=int(job_form_state.get('total_sites') or 0),
                                completed_sites=0,
                                active_sites=0,
                                current_site='Scheduled run',
                                progress_message='Scheduled task starting',
                                selected_platform_count=int(job_form_state.get('selected_platform_count') or 0),
                            )
                            run_job_async(
                                job_id=job_id,
                                func=xlsx_source_test.main,
                                argv=argv,
                                active_tab='news',
                                country_code=country_code,
                                news_form_state=built_news_form_state,
                                news_platforms_text=built_news_form_state.get('news_platforms_text'),
                                news_sides=built_news_form_state.get('news_sides'),
                                news_filter_state=built_news_filter_state,
                            )
                            SCHEDULE_LAST_RUN[country_code] = time.time()
                        except Exception as exc:
                            print(f"Schedule poller error for {country_code}: {exc}")
                except Exception as exc:
                    print(f"Schedule poller main loop error: {exc}")
                time.sleep(60)

        threading.Thread(target=_poller, daemon=True).start()


    if stage == 'promo_search':
        completed_units, total_units = extract_progress_counts(combined_text)
        if total_units > 0 and completed_units > 0 and total_units >= completed_units:
            remaining_units = max(0, total_units - completed_units)
            progress_remaining = expected_stage_seconds * (remaining_units / max(total_units, 1))
            observed_per_unit = stage_elapsed / max(completed_units, 1)
            observed_remaining = observed_per_unit * remaining_units
            progress_remaining = min(observed_remaining, progress_remaining * 1.1)
            remaining = (baseline_remaining * 0.3) + (progress_remaining * 0.7)
            return max(1, int(round(remaining)))

    if stage in {'translation', 'survey_filter', 'ai_dedupe'}:
        completed_units, total_units = extract_progress_counts(combined_text)
        if total_units > 0 and completed_units > 0 and total_units >= completed_units:
            remaining_units = max(0, total_units - completed_units)
            progress_remaining = expected_stage_seconds * (remaining_units / max(total_units, 1))
            observed_per_unit = stage_elapsed / max(completed_units, 1)
            observed_remaining = observed_per_unit * remaining_units
            progress_remaining = min(observed_remaining, progress_remaining * 1.2)
            remaining = (baseline_remaining * 0.65) + (progress_remaining * 0.35)
            return max(1, int(round(remaining)))

    if stage == 'finalize_output':
        return max(1, baseline_remaining)

    if stage == 'capability_refresh' and total_sites > 0:
        return max(1, baseline_remaining)

    return max(1, baseline_remaining)


def stabilize_remaining_seconds(job: dict[str, Any], remaining_seconds: int, *, now_ts: float) -> int:
    signature = progress_signature(job)
    last_signature = str(job.get('eta_signature') or '')
    last_remaining = job.get('eta_remaining_seconds')
    last_recorded_at = float(job.get('eta_recorded_at') or now_ts)
    countdown_remaining: int | None = None

    if last_remaining is not None:
        countdown_elapsed = max(0, int(now_ts - last_recorded_at))
        countdown_remaining = max(0, int(last_remaining) - countdown_elapsed)
    if countdown_remaining is not None:
        if last_signature == signature:
            remaining_seconds = min(int(remaining_seconds), countdown_remaining)
        else:
            remaining_seconds = min(int(remaining_seconds), countdown_remaining + 3)

    job['eta_signature'] = signature
    job['eta_remaining_seconds'] = max(0, int(remaining_seconds))
    job['eta_recorded_at'] = now_ts
    return max(0, int(remaining_seconds))


def estimate_dynamic_timing(job: dict[str, Any], elapsed_seconds: int) -> tuple[int, int | None, bool]:
    if job.get('status') == 'completed':
        return max(1, elapsed_seconds), 0, False
    baseline_estimate_seconds = max(1, int(job.get('initial_estimate_seconds') or job.get('estimate_seconds') or 1))
    current_stage = str(job.get('stage') or '')
    order = stage_sequence(job)

    try:
        stage_index = order.index(current_stage)
    except ValueError:
        stage_index = 0

    future_stage_seconds = 0
    for next_stage in order[stage_index + 1:]:
        if next_stage == 'done':
            continue
        future_stage_seconds += stage_expected_seconds(job, next_stage)

    current_remaining = estimate_current_stage_remaining(job, elapsed_seconds=elapsed_seconds)
    dynamic_remaining_seconds = max(0, current_remaining + future_stage_seconds)
    dynamic_remaining_seconds = stabilize_remaining_seconds(job, dynamic_remaining_seconds, now_ts=time.time())
    dynamic_estimate_seconds = max(elapsed_seconds + 1, elapsed_seconds + dynamic_remaining_seconds)
    dynamic_estimate_seconds = max(dynamic_estimate_seconds, min(baseline_estimate_seconds, elapsed_seconds + dynamic_remaining_seconds + 1))
    remaining_seconds = max(0, dynamic_estimate_seconds - elapsed_seconds)
    is_overdue = elapsed_seconds > baseline_estimate_seconds and remaining_seconds > 0
    return dynamic_estimate_seconds, remaining_seconds, is_overdue


def calculate_progress_percent(job: dict[str, Any], elapsed_seconds: int, estimate_seconds: int) -> float:
    if job.get('status') == 'completed':
        return 100

    backend_progress = parse_float_value(job.get('progress_percent'), -1.0)
    if backend_progress >= 0:
        return round_progress_percent(clamp_float(backend_progress, 0.0, 99.99))

    stage = str(job.get('stage') or '')
    order = stage_sequence(job)
    stage_names = [name for name in order if name != 'done']
    total_expected_seconds = sum(stage_expected_seconds(job, name) for name in stage_names)
    if total_expected_seconds <= 0:
        raw_ratio = elapsed_seconds / max(estimate_seconds, 1)
        return round_progress_percent(clamp_float(raw_ratio * 100, 0.0, 99.99))

    if stage not in stage_names:
        raw_ratio = elapsed_seconds / max(estimate_seconds, 1)
        return round_progress_percent(clamp_float(raw_ratio * 100, 0.0, 99.99))

    completed_stage_seconds = 0
    for name in stage_names:
        if name == stage:
            break
        completed_stage_seconds += stage_expected_seconds(job, name)

    current_stage_expected_seconds = stage_expected_seconds(job, stage)
    current_stage_remaining_seconds = estimate_current_stage_remaining(job, elapsed_seconds=elapsed_seconds)
    current_stage_remaining_seconds = max(0, min(current_stage_expected_seconds, current_stage_remaining_seconds))
    current_stage_completed_seconds = max(0, current_stage_expected_seconds - current_stage_remaining_seconds)

    percent = ((completed_stage_seconds + current_stage_completed_seconds) / max(total_expected_seconds, 1)) * 100
    return round_progress_percent(clamp_float(percent, 0.0, 99.99))


def calculate_smooth_progress_percent(job: dict[str, Any], elapsed_seconds: int, estimate_seconds: int) -> float:
    if job.get('status') == 'completed':
        return 100

    # A progress bar labelled as crawl progress must reflect completed work,
    # not elapsed time versus an estimate.  The crawler reports real progress
    # for source crawling, article batches, AI processing, export and file
    # validation; the UI only smooths the transition between those values.
    backend_progress = parse_float_value(job.get('progress_percent'), 0.0)
    if str(job.get('task_kind') or '') == 'news':
        # User-facing weighting: the crawl/filter/dedupe pipeline is 60% of
        # the task.  The remaining 40% follows real summary-generation units
        # and final file writes.  Nothing here advances from elapsed time.
        progress_ranges = getattr(xlsx_source_test, 'PROGRESS_STAGE_RANGES', {})
        crawl_end = max(1.0, parse_float_value(getattr(xlsx_source_test, 'NEWS_PROGRESS_MAIN_COMPLETE', 88.0), 88.0))
        info_end = parse_float_value(progress_ranges.get('info_export', (88.0, 92.0))[1], 92.0)
        summary_end = parse_float_value(progress_ranges.get('summary_export', (92.0, 97.0))[1], 97.0)
        validation_end = parse_float_value(progress_ranges.get('file_validation', (97.0, 99.0))[1], 99.0)
        finalize_end = parse_float_value(progress_ranges.get('result_finalize', (99.0, 99.8))[1], 99.8)

        def map_range(value: float, source_start: float, source_end: float, display_start: float, display_end: float) -> float:
            ratio = (value - source_start) / max(0.01, source_end - source_start)
            return display_start + (clamp_float(ratio, 0.0, 1.0) * (display_end - display_start))

        if backend_progress <= crawl_end:
            display_progress = map_range(backend_progress, 0.0, crawl_end, 0.0, 60.0)
        elif backend_progress <= info_end:
            display_progress = 60.0
        elif backend_progress <= summary_end:
            display_progress = map_range(backend_progress, info_end, summary_end, 60.0, 99.0)
        elif backend_progress <= validation_end:
            display_progress = map_range(backend_progress, summary_end, validation_end, 99.0, 99.5)
        else:
            display_progress = map_range(backend_progress, validation_end, finalize_end, 99.5, 99.9)
        return round_progress_percent(clamp_float(display_progress, 0.0, 99.9))
    return round_progress_percent(clamp_float(backend_progress, 0.0, 99.99))


def stabilize_progress_percent(job: dict[str, Any], progress_percent: float) -> float:
    stabilized = clamp_float(progress_percent, 0.0, 100.0)
    if job.get('status') == 'completed':
        stabilized = 100
    stabilized = round_progress_percent(stabilized)
    job['display_progress_percent'] = stabilized
    return stabilized


def build_progress_label(
    job: dict[str, Any],
    *,
    stage: str,
    total_sites: int,
    completed_sites: int,
    elapsed_seconds: int,
    estimate_seconds: int,
    remaining_seconds: int | None,
) -> str:
    progress_message = str(job.get('progress_message') or '').strip()
    stage_labels = {
        'queued': 'Queued',
        'worker_queue': '等待空闲采集进程',
        'worker_start': '正在启动采集进程',
        'setup': 'Preparing',
        'crawl_site': 'Crawling sources',
        'run': 'Running',
        'promo': 'Supplemental search',
        'translate': 'Translating',
        'survey_filter': 'AI filtering',
        'ai_dedupe': 'AI dedupe',
        'finalize_output': 'Writing outputs',
        'capability_refresh': 'Refreshing source cache',
        'export_prebuild': 'Preparing exports',
        'finalize': 'Finalizing',
        'done': 'Done',
    }
    if job.get('status') == 'completed':
        return 'Completed'
    if job.get('status') == 'failed':
        return 'Failed'
    label = progress_message or stage_labels.get(stage, stage or 'Running')
    if total_sites > 0:
        label = f'{label} ({completed_sites}/{total_sites})'
    if remaining_seconds is None:
        return f'{label} · elapsed {format_seconds(elapsed_seconds)}'
    return f'{label} · elapsed {format_seconds(elapsed_seconds)} · remaining {format_seconds(remaining_seconds)}'

def job_status_payload(job: dict[str, Any]) -> dict[str, Any]:
    completed_output = completed_output_for_job(job)
    export_artifacts: dict[str, Any] = {}
    export_ready = False
    if completed_output and str(job.get('status') or '') in {'queued', 'running', 'completed'}:
        export_artifacts = completed_export_artifacts_ready(job.get('export_artifacts')) or (
            job.get('export_artifacts') if isinstance(job.get('export_artifacts'), dict) else {}
        )
        ready_artifacts = completed_export_artifacts_ready(export_artifacts)
        briefing_url, summary_url = export_download_urls_from_artifacts(ready_artifacts, job.get('job_id') or '')
        export_ready = bool(ready_artifacts and briefing_url and summary_url and export_artifacts.get('final_outputs_ready'))
        export_artifacts = ready_artifacts or export_artifacts
    started_at = float(job.get('started_at') or time.time())
    finished_at = job.get('finished_at')
    elapsed_seconds = int((finished_at or time.time()) - started_at)
    job_status = str(job.get('status') or '').strip().lower()
    execution_info = (
        task_execution_info(job)
        if job_status in {'queued', 'running'}
        else (job.get('execution_info') if isinstance(job.get('execution_info'), dict) else task_execution_info(job))
    )
    elapsed_seconds = int(execution_info.get('execution_seconds') or elapsed_seconds)
    estimate_seconds, remaining_seconds, is_overdue = estimate_dynamic_timing(job, elapsed_seconds)
    total_sites = int(job.get('total_sites') or 0)
    completed_sites = int(job.get('completed_sites') or 0)
    stage = str(job.get('stage') or '')

    if job.get('status') == 'completed':
        progress_percent = 100
        progress_label = str(job.get('progress_message') or 'Completed')
        remaining_seconds = 0
    elif job_status in {'failed', 'cancelled'}:
        progress_percent = calculate_smooth_progress_percent(job, elapsed_seconds, estimate_seconds)
        progress_label = str(job.get('progress_message') or ('Stopped' if job_status == 'cancelled' else 'Failed'))
        remaining_seconds = 0
    else:
        progress_percent = calculate_smooth_progress_percent(job, elapsed_seconds, estimate_seconds)
        progress_label = build_progress_label(
            job,
            stage=stage,
            total_sites=total_sites,
            completed_sites=completed_sites,
            elapsed_seconds=elapsed_seconds,
            estimate_seconds=estimate_seconds,
            remaining_seconds=remaining_seconds,
        )

    article_source = str(job.get('article_source') or '')
    article_count = int(job.get('article_count') or 0)
    if (
        str(job.get('task_kind') or '') == 'news'
        and job.get('status') == 'completed'
        and int(job.get('exit_code') or 0) == 0
        and not article_source
    ):
        country_code = normalize_country_request(job.get('country_code') or DEFAULT_COUNTRY_CODE)
        started_at = float(job.get('started_at') or 0)
        article_source, article_count = completed_job_article_source(country_code, started_at, str(job.get('owner_key') or ''),task_id=job.get('job_id') or '')
    export_artifacts = job.get('export_artifacts') if isinstance(job.get('export_artifacts'), dict) else {}
    briefing_download_url, summary_excel_download_url = export_download_urls_from_artifacts(export_artifacts, job.get('job_id') or '')
    final_outputs_ready = bool(briefing_download_url and summary_excel_download_url and completed_export_artifacts_ready(export_artifacts))
    form_state = job.get('form_state') if isinstance(job.get('form_state'), dict) else {}
    ai_model = news_crawler.clean_text(execution_info.get('model') or job.get('ai_model') or '')
    token_usage = normalize_token_usage(execution_info.get('token_usage') or job.get('token_usage'))
    ai_model_label = task_ai_model_label_for_values(
        {'ai_model_label': job.get('ai_model_label'), 'survey_api_model': ai_model, 'token_usage': token_usage},
        {**execution_info, 'model': ai_model, 'token_usage': token_usage},
        planned=job_status in {'queued', 'running'},
    )
    can_rebuild_exports = failed_job_article_source_path(job) is not None
    if can_rebuild_exports:
        progress_percent = max(float(progress_percent or 0), failed_job_stopped_percent())

    return {
        'job_id': job['job_id'],
        'status': job['status'],
        'stage': stage,
        'active_tab': job.get('active_tab') or 'home',
        'country_code': normalize_country_request(job.get('country_code') or DEFAULT_COUNTRY_CODE),
        'acquisition': job.get('acquisition') or {},
        'acquisition_note': job.get('acquisition_note') or '',
        'empty_selection': bool(job.get('empty_selection')),
        'exports_deferred': bool(job.get('exports_deferred')),
        'argv': redact_cli_args(job.get('argv') or []),
        'output': job.get('output') or '',
        'exit_code': job.get('exit_code'),
        'progress_percent': progress_percent,
        'progress_version': int(job.get('progress_version') or 0),
        'state_version': int(job.get('progress_version') or 0),
        'progress_label': progress_label,
        'elapsed_seconds': elapsed_seconds,
        'started_at': started_at,
        'finished_at': finished_at,
        'execution_info': execution_info,
        'remaining_seconds': remaining_seconds,
        'estimate_seconds': estimate_seconds,
        'initial_estimate_seconds': int(job.get('initial_estimate_seconds') or estimate_seconds),
        'is_overdue': is_overdue,
        'total_sites': total_sites,
        'completed_sites': completed_sites,
        'active_sites': int(job.get('active_sites') or 0),
        'current_site': job.get('current_site') or '',
        'last_completed_site': job.get('last_completed_site') or '',
        'selected_platform_count': int(job.get('selected_platform_count') or 0),
        'news_platforms_text': job.get('news_platforms_text'),
        'task_name': news_crawler.clean_text(job.get('task_name') or form_state.get('task_name')),
        'form_state': db_store.job_public_data(form_state),
        'source_state': job.get('source_state'),
        'ai_model': ai_model,
        'ai_model_label': ai_model_label,
        'failure_reason': job_failure_reason(job),
        'can_rebuild_exports': can_rebuild_exports,
        'token_usage': token_usage,
        'article_source': article_source,
        'article_count': article_count,
        'export_artifacts': export_artifacts,
        'briefing_download_url': briefing_download_url,
        # 历史字段名写成了 excel，实际是新闻总结 Word（.docx）；新代码用 summary_download_url，旧字段保留兼容
        'summary_excel_download_url': summary_excel_download_url,
        'summary_download_url': summary_excel_download_url,
        'summary_download_format': 'docx' if summary_excel_download_url else '',
        'final_outputs_ready': final_outputs_ready,
    }

def render_index_page(
    *,
    result: dict[str, Any] | None,
    active_tab: str,
    country_code: str = DEFAULT_COUNTRY_CODE,
    news_form_state: dict[str, Any] | None = None,
    news_platforms_text: str | None = None,
    news_sides: list[str] | None = None,
    news_filter_state: dict[str, Any] | None = None,
    source_state: dict[str, Any] | None = None,
    article_browser_state: dict[str, Any] | None = None,
):
    all_country_options = country_options()
    custom_country_options = [
        (code, label)
        for code, label in all_country_options
        if code not in COUNTRY_CONFIGS
    ]
    normalized_source_state = build_source_manager_state(source_state)
    normalized_news_form_state = build_news_form_state(
        news_form_state or {
            'news_platforms_text': news_platforms_text,
            'news_sides': news_sides,
        },
        country_code=country_code,
    )
    normalized_news_filter_state = build_news_filter_state(news_filter_state, country_code=country_code)
    country_config = get_country_config(country_code)
    if article_browser_state is None:
        if active_tab == 'articles':
            article_browser_state = build_article_browser_state(country_code=country_code)
        else:
            article_browser_state = build_article_browser_stub_state(country_code=country_code)
    news_platform_ui = build_news_platform_ui_state(normalized_news_form_state['news_platforms_text'], country_code)
    source_manager_known_platforms = xlsx_source_test.list_available_platform_labels(country_code)
    role = current_user_role()
    client_news_filter_state = news_filter_state_for_client(normalized_news_filter_state, role=role)
    client_provider_api_keys = provider_api_keys_for_client(read_current_user_provider_api_keys(), role=role)
    return render_template(
        'index.html',
        app_title=country_config['app_title'],
        selected_country_code=country_code,
        selected_country_label=country_config['label'],
        country_language_preview_map=country_language_preview_map(),
        country_options=all_country_options,
        custom_country_options=custom_country_options,
        sides=SIDES,
        news_form_state=normalized_news_form_state,
        news_platforms_text=normalized_news_form_state['news_platforms_text'],
        news_platform_ui=news_platform_ui,
        platform_display_labels=user_platform_display_labels(news_platform_ui['known_platforms']),
        selected_news_sides=normalized_news_form_state['news_sides'],
        news_filter_state=client_news_filter_state,
        provider_api_keys=client_provider_api_keys,
        default_promo_search_keywords_text=xlsx_source_test.default_promo_search_keywords_text(country_code),
        default_related_news_search_keywords_text=xlsx_source_test.default_related_news_search_keywords_text(country_code),
        default_report_search_keywords_text=xlsx_source_test.default_report_search_keywords_text(country_code),
        default_survey_ai_system_prompt=xlsx_source_test.default_survey_ai_system_prompt(country_code),
        recent_outputs=list_recent_output_dirs(country_code=country_code),
        result=result,
        active_tab=active_tab,
        source_records=load_source_manager_records(country_code),
        source_manager_known_platforms=source_manager_known_platforms,
        source_manager_platform_display_labels=user_platform_display_labels(source_manager_known_platforms),
        source_state=normalized_source_state,
        source_record_cards=[],
        article_browser_state=article_browser_state,
        platform_alias_state=build_platform_alias_state(country_code),
        default_country_ai_prompt=default_country_ai_prompt_text(),
        country_ai_prompt=read_country_ai_prompt_setting() or default_country_ai_prompt_text(),
    )


def remember_view_state(
    *,
    result: dict[str, Any] | None,
    owner_key: str = '',
    active_tab: str,
    country_code: str = DEFAULT_COUNTRY_CODE,
    news_form_state: dict[str, Any] | None = None,
    news_platforms_text: str | None = None,
    news_sides: list[str] | None = None,
    news_filter_state: dict[str, Any] | None = None,
    source_state: dict[str, Any] | None = None,
) -> None:
    view_state = (USER_WEB_VIEW_STATES.setdefault(app_settings_user_key(owner_key), default_web_view_state())
                  if owner_key else current_user_web_view_state())
    view_state['result'] = result
    view_state['active_tab'] = active_tab
    view_state['country_code'] = country_code
    normalized_news_form_state = build_news_form_state(
        news_form_state or {
            'news_platforms_text': news_platforms_text,
            'news_sides': news_sides,
        },
        country_code=country_code,
    )
    view_state['news_form_state'] = normalized_news_form_state
    view_state['news_platforms_text'] = normalized_news_form_state['news_platforms_text']
    view_state['news_sides'] = list(normalized_news_form_state['news_sides'])
    view_state['news_filter_state'] = build_news_filter_state(news_filter_state, country_code=country_code)
    view_state['source_state'] = build_source_manager_state(source_state)


def current_user_web_view_state() -> dict[str, Any]:
    user_key = current_user_country_settings_key()
    if not user_key:
        return WEB_VIEW_STATE
    state = USER_WEB_VIEW_STATES.get(user_key)
    if not isinstance(state, dict):
        state = {**default_web_view_state(), 'country_code':read_last_country_code()}
        USER_WEB_VIEW_STATES[user_key] = state
    return state


def current_view_state() -> dict[str, Any]:
    persisted_country_code = read_last_country_code()
    view_state = current_user_web_view_state()
    return {
        'result': view_state.get('result'),
        'active_tab': view_state.get('active_tab') or 'home',
        'country_code': normalize_country_request(view_state.get('country_code') or persisted_country_code),
        'news_form_state': view_state.get('news_form_state'),
        'news_platforms_text': view_state.get('news_platforms_text'),
        'news_sides': view_state.get('news_sides') or DEFAULT_NEWS_SIDES.copy(),
        'news_filter_state': view_state.get('news_filter_state'),
        'source_state': view_state.get('source_state'),
    }


def safe_next_url(value: str | None, fallback: str = '/') -> str:
    normalized = str(value or '').strip()
    if '\\' in normalized or '\r' in normalized or '\n' in normalized or 'auth_session=' in normalized:
        return fallback
    if not normalized or not normalized.startswith('/') or normalized.startswith('//'):
        return fallback
    if normalized.startswith('/login') or normalized.startswith('/setup-admin'):
        return fallback
    return normalized


@app.route('/api/auth/email-code', methods=['POST'])
def api_send_auth_email_code():
    email = (request.form.get('email') or '').strip()
    if not email:
        return jsonify({'ok': False, 'error': '请先输入电子邮箱地址。'}), 400
    if auth_identity_exists(email):
        return jsonify({'ok': False, 'error': '该电子邮箱地址已注册，请直接登录。'}), 400
    code = generate_email_code()
    try:
        send_verification_email(email, code)
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc) or exc.__class__.__name__}), 500
    store_email_verification_code(email, code)
    return jsonify({'ok': True, 'message': '验证码已发送，请查收邮箱。'})


@app.route('/setup-admin', methods=['GET', 'POST'])
def setup_admin():
    next_url = safe_next_url(request.values.get('next'), '/')
    admin_create_user_flow = current_user_role() == 'admin'
    existing_auth_token = current_auth_session_id() if admin_create_user_flow else ''
    error = ''
    email = (request.form.get('email') or '').strip()
    email_code = (request.form.get('email_code') or '').strip()
    username = (request.form.get('username') or '').strip()
    if request.method == 'POST':
        password = request.form.get('password') or ''
        if not username:
            error = '请输入用户名。'
        elif email and auth_identity_exists(email):
            error = '该电子邮箱地址已注册，请直接登录。'
        elif auth_identity_exists(username):
            error = '该用户名已注册，请换一个用户名。'
        elif email and not re.fullmatch(r'\d{6}', email_code):
            error = '请输入邮箱收到的 6 位数验证码。'
        elif email and not verify_email_code(email, email_code):
            error = '邮箱验证码不正确或已过期，请重新获取。'
        elif len(password) < 6:
            error = '密码至少需要 6 位。'
        else:
            try:
                save_user_account(username, password, email)
            except ValueError as exc:
                return render_template('auth.html', mode='setup', app_title='观讯引擎',
                                       email=email, username=username, error=str(exc), next_url=next_url), 409
            session.pop(AUTH_EMAIL_CODE_SESSION_KEY, None)
            if admin_create_user_flow:
                redirect_target = next_url or f"{url_for('index')}#user-system-settings-section"
                return redirect(url_with_auth_session(redirect_target, existing_auth_token))
            auth_token = mark_logged_in(username, password)
            if auth_token:
                return redirect(url_with_auth_session(next_url or url_for('index'), auth_token))
            error = '登录状态创建失败，请刷新页面后重试。'
    return render_template(
        'auth.html',
        mode='setup',
        app_title='观讯引擎',
        email=email,
        username=username,
        error=error,
        next_url=next_url,
        auth_session_arg=AUTH_REQUEST_ARG,
        auth_session_token=existing_auth_token or request_auth_session_token(),
        account_management_url=url_with_auth_session(
            url_for('index', _anchor='user-system-settings-section'),
            existing_auth_token or request_auth_session_token(),
        ),
    )


@app.route('/login', methods=['GET', 'POST'])
def login():
    next_url = safe_next_url(request.values.get('next'), '/')
    error = ''
    error_title = ''
    username = (request.form.get('username') or '').strip()
    if request.method == 'GET' and request.args.get('error') == 'disabled':
        error_title = '账户状态异常'
        error = '该账号已被禁用，详情请联系管理员！'
    if request.method == 'POST':
        password = request.form.get('password') or ''
        user_entry = find_auth_user_with_index(username)
        if user_entry and auth_user_is_disabled(user_entry[1], user_entry[0]):
            error_title = '账户状态异常'
            error = '该账号已被禁用，详情请联系管理员！'
        else:
            user = verify_user_credentials(username, password)
            if user:
                auth_token = mark_logged_in(str(user.get('username') or username).strip(), password)
                if auth_token:
                    return redirect(url_with_auth_session(next_url or url_for('index'), auth_token))
                error = '登录状态创建失败，请刷新页面后重试。'
            else:
                error = '密码或用户名或电子邮箱地址错误，请重试。'
    return render_template(
        'auth.html',
        mode='login',
        app_title='观讯引擎',
        username=username,
        error=error,
        error_title=error_title,
        next_url=next_url,
    )

@app.route('/logout', methods=['GET'])
def logout():
    clear_current_request_auth_session()
    session.clear()
    redirect_target = url_for('login')
    return Response(
        f"""<!doctype html>
<html>
<head>
  <meta charset="utf-8">
  <meta http-equiv="refresh" content="0;url={redirect_target}">
</head>
<body>
  <script>
    try {{
    window.sessionStorage.removeItem('marketNewsAuthSessionToken');
      window.localStorage.removeItem({json.dumps(USER_API_TEST_SUCCESS_CACHE_KEY)});
      Object.keys(window.localStorage).forEach(function (key) {{
        if (/^(marketNewsCrawlerUser|marketNewsUserActiveModuleV2|marketNewsForceTaskHomeOnNextLoad|marketNewsPermissionDenied)/.test(key)) {{
          window.localStorage.removeItem(key);
        }}
      }});
    }} catch (error) {{}}
    window.location.replace({json.dumps(redirect_target)});
  </script>
</body>
</html>""",
        mimetype='text/html; charset=utf-8',
    )


@app.route('/api/auth/session-status', methods=['GET'])
def api_auth_session_status():
    return jsonify({'ok': True})


@app.route('/', methods=['GET'])
def index():
    view_state = current_view_state()
    previous_country = normalize_country_request(view_state.get('country_code') or DEFAULT_COUNTRY_CODE)
    requested_draft_id = sanitize_draft_task_id(request.args.get('draft_task_id') or '')
    draft_country_code, requested_draft = find_current_user_draft_task(requested_draft_id)
    requested_country = normalize_country_request(
        draft_country_code
        or request.args.get('country_code')
        or previous_country
    )
    ensure_country_support_files(get_country_config(requested_country))
    if read_last_country_code() != requested_country:
        persist_app_settings(country_code=requested_country)
    draft_form_state = requested_draft.get('news_form_state') if isinstance(requested_draft, dict) and isinstance(requested_draft.get('news_form_state'), dict) else None
    draft_filter_state = requested_draft.get('news_filter_state') if isinstance(requested_draft, dict) and isinstance(requested_draft.get('news_filter_state'), dict) else None
    draft_mapping_config = normalize_task_mapping_config(
        requested_draft.get('task_mapping_config')
        or (draft_form_state.get('task_mapping_config') if isinstance(draft_form_state, dict) else None),
        requested_country,
    ) if isinstance(requested_draft, dict) and (
        isinstance(requested_draft.get('task_mapping_config'), dict)
        or isinstance((draft_form_state or {}).get('task_mapping_config') if isinstance(draft_form_state, dict) else None, dict)
    ) else None
    draft_mapping_upload_meta = {
        'source': news_crawler.clean_text(requested_draft.get('mapping_source') or (draft_form_state or {}).get('mapping_source')) if isinstance(requested_draft, dict) else '',
        'filename': news_crawler.clean_text(requested_draft.get('uploaded_mapping_filename') or (draft_form_state or {}).get('uploaded_mapping_filename')) if isinstance(requested_draft, dict) else '',
        'updated_at': news_crawler.clean_text(requested_draft.get('mapping_updated_at') or (draft_form_state or {}).get('mapping_updated_at')) if isinstance(requested_draft, dict) else '',
    }
    news_form_state = build_news_form_state(
        draft_form_state if draft_form_state is not None else (view_state.get('news_form_state') if requested_country == previous_country else None),
        country_code=requested_country,
    )
    news_filter_state = build_news_filter_state(
        draft_filter_state if draft_filter_state is not None else (view_state.get('news_filter_state') if requested_country == previous_country else None),
        country_code=requested_country,
    )
    article_browser_state = build_article_browser_state(
        request.args,
        country_code=requested_country,
        user_friendly_sources=True,
        lightweight=True,
    )
    remember_view_state(
        result=view_state.get('result'),
        active_tab='home',
        country_code=requested_country,
        news_form_state=news_form_state,
        news_filter_state=news_filter_state,
        source_state=view_state.get('source_state'),
    )
    country_config = get_country_config(requested_country)
    news_platform_ui = build_news_platform_ui_state(
        news_form_state['news_platforms_text'],
        requested_country,
        include_added_platforms=False,
        include_custom_platforms=False,
    )
    run_mode_banner_state = user_run_mode_banner_state(news_filter_state)
    auth_user = current_auth_user() or {}
    current_user_name = str(auth_user.get('username') or configured_username() or '').strip()
    current_user_email = str(auth_user.get('email') or '').strip()
    role = current_user_role()
    settings_payload = read_app_settings()
    if refresh_project_source_descriptions_in_settings(settings_payload):
        write_app_settings(settings_payload)
    can_view_account_dashboard = role in {'admin', 'power_user'}
    system_account_rows = build_system_account_rows() if role == 'admin' else []
    dashboard_account_rows = system_account_rows if role == 'admin' else build_system_account_rows() if can_view_account_dashboard else []
    # Keep the landing page fast after login. Dashboard aggregates scan historic
    # jobs and output folders, so they are loaded by the existing async dashboard
    # APIs after the task management page is visible.
    system_account_summary = {
        'user_count': len(dashboard_account_rows),
        'today_token_by_provider': {},
        'total_token_by_provider': {},
        'department_call_counts': {},
        'department_user_counts': {},
        'department_completed_task_counts': {},
        'user_call_counts': {},
        'user_completed_task_counts': {},
        'user_completed_task_median_seconds': {},
        'user_token_totals': {},
    } if can_view_account_dashboard else {'user_count': 0}
    admin_dashboard_summary = {
        'loading': True,
        'total_users': len(dashboard_account_rows) if can_view_account_dashboard else 0,
        'completed_tasks': 0,
        'today_tokens': 0,
        'total_tokens': 0,
        'average_task_duration_seconds': 0,
    } if can_view_account_dashboard else {
        'total_users': 0,
        'completed_tasks': 0,
        'today_tokens': 0,
        'total_tokens': 0,
        'average_task_duration_seconds': 0,
    }
    system_model_usage_ranking = []
    if can_view_account_dashboard:
        user_completed_task_counts = system_account_summary.get('user_completed_task_counts') or {}
        user_completed_task_median_seconds = system_account_summary.get('user_completed_task_median_seconds') or {}
        for account_row in dashboard_account_rows:
            if not isinstance(account_row, dict):
                continue
            owner_key = normalize_owner_key(account_row.get('username'))
            account_row['completed_task_count'] = int(user_completed_task_counts.get(owner_key) or 0)
            account_row['completed_task_median_seconds'] = int(user_completed_task_median_seconds.get(owner_key) or 0)
    system_dashboard_user_rows = []
    client_news_filter_state = news_filter_state_for_client(news_filter_state, role=role)
    client_provider_api_keys = provider_api_keys_for_client(read_current_user_provider_api_keys(), role=role)
    client_user_model_settings = user_model_settings_for_client(current_user_model_settings(), role=role)
    return render_template(
        'user_app.html',
        app_title=country_config['app_title'],
        selected_country_code=requested_country,
        selected_country_label=country_config['label'],
        country_language_preview_map=country_language_preview_map(),
        country_options=country_options(),
        paywall_mode_countries=countries_supporting_fetch_mode(xlsx_source_test.PAYWALL_MODE_EXCLUSIVE),
        create_task_country_platforms=create_task_country_platforms_payload(),
        create_task_country_preset_defaults=create_task_country_preset_defaults_payload(include_mapping=False),
        news_form_state=news_form_state,
        news_platform_ui=news_platform_ui,
        user_platform_display_labels=user_platform_display_labels(news_platform_ui['known_platforms']),
        user_home_state=build_user_home_state(requested_country),
        mapping_country_title=mapping_country_title(requested_country),
        current_mapping_upload_meta=draft_mapping_upload_meta,
        survey_mapping_visual_state=build_survey_mapping_visual_state(
            requested_country,
            mapping_config=draft_mapping_config or read_task_mapping_config_for_request(requested_country) or default_task_mapping_config(
                requested_country,
                preset_type=(
                    request.args.get('preset_type')
                    or request.args.get('brand_preset')
                    or news_form_state.get('brand_preset')
                    or 'ecommerce_nps'
                ),
            ),
        ),
        news_filter_state=client_news_filter_state,
        news_filter_model_display_name=ai_model_display_name(str(news_filter_state.get('survey_api_model') or '').strip()),
        provider_api_keys=client_provider_api_keys,
        user_model_settings=client_user_model_settings,
        ai_configured=survey_api_configured_for_user(current_user_storage_key(), news_filter_state),
        run_mode_banner_state=run_mode_banner_state,
        article_browser_state=article_browser_state,
        can_access_developer=user_can_access_developer(),
        current_user_name=current_user_name,
        current_user_email=current_user_email,
        current_user_id=auth_user_stable_id(auth_user) if auth_user else '',
        current_session_id=current_auth_session_id(),
        cookie_login=account_scope.web_login(),
        current_user_config_version=current_user_config_version(),
        current_user_role=role,
        can_view_account_dashboard=can_view_account_dashboard,
        current_user_status=current_user_status(),
        current_api_key_details=build_api_key_details(current_user_name),
        ui_language=read_ui_language(),
        project_source_urls_by_country=build_project_source_urls_by_country(),
        email_settings=public_email_settings() if role == 'admin' else {},
        email_templates=read_email_templates() if role == 'admin' else {},
        system_account_rows=system_account_rows,
        system_account_summary=system_account_summary,
        admin_dashboard_summary=admin_dashboard_summary,
        system_dashboard_user_rows=system_dashboard_user_rows,
        system_model_usage_ranking=system_model_usage_ranking,
    )


@app.route('/account-management', methods=['GET'])
@require_account_dashboard_access
def account_management_page():
    return redirect('/#user-system-settings-section')


@app.route('/api/dashboard/completed-task-trend', methods=['GET'])
@require_account_dashboard_access
def api_dashboard_completed_task_trend():
    refresh_dashboard_stats_if_requested()
    days = parse_int_value(request.args.get('days')) or 14
    start_date = (request.args.get('start_date') or '').strip()
    end_date = (request.args.get('end_date') or '').strip()
    user_id = normalize_owner_key(request.args.get('user_id') or '')
    trend = build_completed_task_trend(days, start_date, end_date, user_id)
    active_by_date = build_active_user_trend(days, start_date, end_date, user_id)
    for row in trend:
        date_key = str(row.get('date') or '')
        row['active_users'] = int(active_by_date.get(date_key) or 0)
    return jsonify({'ok': True, 'days': max(1, min(360, int(days))), 'trend': trend})


@app.route('/api/dashboard/token-usage-trend', methods=['GET'])
@require_account_dashboard_access
def api_dashboard_token_usage_trend():
    refresh_dashboard_stats_if_requested()
    days = parse_int_value(request.args.get('days')) or 14
    start_date = (request.args.get('start_date') or '').strip()
    end_date = (request.args.get('end_date') or '').strip()
    user_id = normalize_owner_key(request.args.get('user_id') or '')
    return jsonify({'ok': True, 'days': max(1, min(360, int(days))), 'trend': build_token_usage_trend(days, start_date, end_date, user_id)})


@app.route('/api/dashboard/system-account-summary', methods=['GET'])
@require_account_dashboard_access
def api_dashboard_system_account_summary():
    refresh_dashboard_stats_if_requested()
    account_rows = build_system_account_rows()
    start_date = (request.args.get('start_date') or '').strip()
    end_date = (request.args.get('end_date') or '').strip()
    user_id = normalize_owner_key(request.args.get('user_id') or '')
    summary = build_system_account_summary(account_rows, start_date, end_date, user_id)
    summary['dashboard_user_rows'] = build_system_dashboard_user_rows(account_rows, summary)
    return jsonify({'ok': True, 'summary': summary})


@app.route('/api/dashboard/user-filter-options', methods=['GET'])
@require_account_dashboard_access
def api_dashboard_user_filter_options():
    refresh_dashboard_stats_if_requested()
    users = []
    for row in build_system_account_identity_rows():
        if not isinstance(row, dict):
            continue
        username = news_crawler.clean_text(row.get('username'))
        owner_key = normalize_owner_key(username)
        if not username or not owner_key:
            continue
        users.append(
            {
                'user_id': owner_key,
                'username': username,
                'department': news_crawler.clean_text(row.get('department')) or '未分配部门',
                'email': news_crawler.clean_text(row.get('email')) if row.get('email') != '-' else '',
            }
        )
    users.sort(key=lambda item: str(item.get('username') or '').lower())
    return jsonify({'ok': True, 'users': users})


@app.route('/api/admin/dashboard-summary', methods=['GET'])
@require_account_dashboard_access
def api_admin_dashboard_summary():
    refresh_dashboard_stats_if_requested()
    start_date = (request.args.get('start_date') or '').strip()
    end_date = (request.args.get('end_date') or '').strip()
    user_id = normalize_owner_key(request.args.get('user_id') or '')
    return jsonify({'ok': True, **build_admin_dashboard_summary(start_date, end_date, user_id)})


@app.route('/api/dashboard/completed-country-distribution', methods=['GET'])
@require_account_dashboard_access
def api_dashboard_completed_country_distribution():
    refresh_dashboard_stats_if_requested()
    days = parse_int_value(request.args.get('days')) or 14
    start_date = (request.args.get('start_date') or '').strip()
    end_date = (request.args.get('end_date') or '').strip()
    user_id = normalize_owner_key(request.args.get('user_id') or '')
    all_time = str(request.args.get('all_time') or '1').strip().lower() not in {'0', 'false', 'no'}
    return jsonify({'ok': True, 'distribution': build_completed_country_distribution(days, start_date, end_date, all_time=all_time, user_id=user_id)})


@app.route('/api/dashboard/completed-time-range-distribution', methods=['GET'])
@require_account_dashboard_access
def api_dashboard_completed_time_range_distribution():
    refresh_dashboard_stats_if_requested()
    days = parse_int_value(request.args.get('days')) or 14
    start_date = (request.args.get('start_date') or '').strip()
    end_date = (request.args.get('end_date') or '').strip()
    user_id = normalize_owner_key(request.args.get('user_id') or '')
    all_time = str(request.args.get('all_time') or '0').strip().lower() in {'1', 'true', 'yes'}
    return jsonify({'ok': True, 'distribution': build_completed_time_range_distribution(days, start_date, end_date, all_time=all_time, user_id=user_id)})


@app.route('/api/dashboard/completed-department-distribution', methods=['GET'])
@require_account_dashboard_access
def api_dashboard_completed_department_distribution():
    refresh_dashboard_stats_if_requested()
    days = parse_int_value(request.args.get('days')) or 14
    start_date = (request.args.get('start_date') or '').strip()
    end_date = (request.args.get('end_date') or '').strip()
    user_id = normalize_owner_key(request.args.get('user_id') or '')
    return jsonify({'ok': True, 'distribution': build_completed_department_distribution(days, start_date, end_date, user_id)})


@app.route('/api/dashboard/completed-brand-distribution', methods=['GET'])
@require_account_dashboard_access
def api_dashboard_completed_brand_distribution():
    refresh_dashboard_stats_if_requested()
    days = parse_int_value(request.args.get('days')) or 14
    start_date = (request.args.get('start_date') or '').strip()
    end_date = (request.args.get('end_date') or '').strip()
    user_id = normalize_owner_key(request.args.get('user_id') or '')
    return jsonify({'ok': True, 'distribution': build_completed_brand_distribution(days, start_date, end_date, user_id)})


@app.route('/api/dashboard/completed-model-usage-ranking', methods=['GET'])
@require_account_dashboard_access
def api_dashboard_completed_model_usage_ranking():
    refresh_dashboard_stats_if_requested()
    days = parse_int_value(request.args.get('days')) or 14
    start_date = (request.args.get('start_date') or '').strip()
    end_date = (request.args.get('end_date') or '').strip()
    user_id = normalize_owner_key(request.args.get('user_id') or '')
    return jsonify({'ok': True, 'ranking': build_completed_model_usage_ranking(days, start_date, end_date, user_id)})


@app.route('/api/dashboard/export-excel', methods=['GET'])
@require_account_dashboard_access
def api_dashboard_export_excel():
    days = parse_int_value(request.args.get('days')) or 30
    start_date = (request.args.get('start_date') or '').strip()
    end_date = (request.args.get('end_date') or '').strip()
    user_id = normalize_owner_key(request.args.get('user_id') or '')
    role_filter = (request.args.get('role') or request.args.get('account_role') or '').strip()
    status_filter = (request.args.get('status') or request.args.get('account_status') or '').strip()
    output = build_account_dashboard_excel_report(days, start_date, end_date, user_id, role_filter, status_filter)
    start_date_obj, end_date_obj, _safe_days = dashboard_trend_date_range(days, start_date, end_date)
    filename = f'账号管理报表_{datetime.now().strftime("%Y%m%d")}.xlsx'
    return send_file(
        output,
        as_attachment=True,
        download_name=filename,
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )


@app.route('/email-management', methods=['GET'])
@require_admin
def email_management_page():
    return redirect('/#user-home-section')


@app.route('/api/auth/me', methods=['GET'])
def api_auth_me():
    user_entry = current_auth_user_with_index()
    if not user_entry:
        return jsonify({'ok': False, 'error': 'auth_required'}), 401
    index, user = user_entry
    status = 'enabled' if is_fixed_admin_account(user, index) else normalize_account_status(user)
    if status == 'disabled':
        if request_auth_session_token():
            clear_current_request_auth_session()
        else:
            session.clear()
        return jsonify({'ok': False, 'error': '该账号已被禁用，详情请联系管理员！'}), 403
    role = normalize_account_role(user, index)
    return jsonify({
        'ok': True,
        'user_id': auth_user_stable_id(user),
        'session_id': current_auth_session_id(),
        'username': news_crawler.clean_text(user.get('username')),
        'email': news_crawler.clean_text(user.get('email')),
        'role': role,
        'status': status,
        'login_at': session.get(AUTH_SESSION_LOGIN_AT_KEY),
        'expires_at': session.get(AUTH_SESSION_EXPIRES_AT_KEY),
    })


@app.route('/locales/<path:filename>', methods=['GET'])
def locale_file(filename: str) -> Response:
    return send_from_directory(BASE_DIR / 'locales', filename, mimetype='application/json')


@app.route('/help', methods=['GET'])
def help_page():
    return redirect('/#user-help-section')


@app.route('/api/ui-language', methods=['POST'])
def api_save_ui_language():
    payload = request_json_object()
    language = persist_ui_language(request.form.get('language') or payload.get('language'))
    return jsonify({'ok': True, 'language': language})


@app.route('/developer', methods=['GET'])
def developer():
    if not user_can_access_developer():
        return redirect(url_for('index'))
    view_state = current_view_state()
    previous_country = normalize_country_request(view_state.get('country_code') or DEFAULT_COUNTRY_CODE)
    requested_tab = (request.args.get('tab') or '').strip()
    if requested_tab in {'home', 'news', 'sources', 'articles', 'countries'}:
        view_state['active_tab'] = requested_tab
    requested_country = normalize_country_request(request.args.get('country_code') or previous_country)
    ensure_country_support_files(get_country_config(requested_country))
    view_state['country_code'] = requested_country
    if read_last_country_code() != requested_country:
        persist_app_settings(country_code=requested_country)
    news_form_overrides = view_state.get('news_form_state') if requested_country == previous_country else None
    news_filter_overrides = view_state.get('news_filter_state') if requested_country == previous_country else None
    view_state['news_form_state'] = build_news_form_state(news_form_overrides, country_code=requested_country)
    view_state['news_filter_state'] = build_news_filter_state(news_filter_overrides, country_code=requested_country)
    if view_state['active_tab'] == 'articles':
        view_state['article_browser_state'] = build_article_browser_state(request.args, country_code=requested_country)
    else:
        view_state['article_browser_state'] = build_article_browser_stub_state(request.args, country_code=requested_country)
    remember_view_state(
        result=view_state.get('result'),
        active_tab=view_state['active_tab'],
        country_code=requested_country,
        news_form_state=view_state['news_form_state'],
        news_filter_state=view_state['news_filter_state'],
        source_state=view_state.get('source_state'),
    )
    return render_index_page(**view_state)


@app.route('/api/countries', methods=['POST'])
def api_create_country():
    country_code, config, errors = build_country_config_from_form(request.form)
    known_country_codes = {code for code, _ in country_options()}
    if country_code and country_code in known_country_codes:
        errors.append('该国家代码已存在，请换一个代码。')
    if errors:
        return jsonify({'ok': False, 'errors': errors}), 400

    try:
        ensure_country_support_files(config)
        save_custom_country_config(country_code, config)
        persist_app_settings(country_code=country_code)
    except Exception as exc:
        return jsonify({'ok': False, 'errors': [str(exc) or exc.__class__.__name__]}), 500

    return jsonify(
        {
            'ok': True,
            'country_code': country_code,
            'country_label': config['label'],
            'redirect_url': url_for('developer', country_code=country_code, tab='news'),
            'files': {
                key: config[key]
                for key in [
                    'extra_sources_path',
                    'adapter_configs_path',
                    'site_credentials_path',
                    'source_capability_cache_path',
                ]
            },
        }
    )


@app.route('/api/countries/delete', methods=['POST'])
def api_delete_country():
    raw_country_code = (request.form.get('country_code') or '').strip()
    country_code = normalize_new_country_code(raw_country_code)
    if not country_code:
        return jsonify({'ok': False, 'error': '请选择要删除的国家。'}), 400

    known_country_codes = {code for code, _ in country_options()}
    if country_code not in known_country_codes:
        return jsonify({'ok': False, 'error': '该国家不存在。'}), 404
    if country_code in COUNTRY_CONFIGS:
        return jsonify({'ok': False, 'error': '内置国家不能删除。'}), 400

    try:
        removed_config = delete_custom_country_config(country_code)
        cleanup_custom_country_generated_files(country_code, removed_config)
        remove_country_settings(country_code)
        if read_last_country_code() == country_code:
            persist_app_settings(country_code=DEFAULT_COUNTRY_CODE)
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc) or exc.__class__.__name__}), 500

    return jsonify(
        {
            'ok': True,
            'country_code': country_code,
            'redirect_url': url_for('developer', country_code=DEFAULT_COUNTRY_CODE, tab='countries'),
        }
    )

@app.route('/api/countries/suggest', methods=['POST'])
def api_suggest_country():
    try:
        fields = suggest_country_form_fields_with_ai(request.form)
    except Exception as exc:
        detail = extract_api_error_detail(exc)
        message = str(exc) or exc.__class__.__name__
        if detail and detail not in message:
            message = f'{message}: {detail}'
        return jsonify({'ok': False, 'error': message}), 400
    return jsonify({'ok': True, 'fields': fields})


@app.route('/api/countries/aliases', methods=['POST'])
def api_save_country_aliases():
    country_code = normalize_country_request(request.form.get('country_code'))
    alias_map = parse_platform_alias_text(request.form.get('platform_aliases_text') or '')
    if not alias_map:
        return jsonify({'ok': False, 'error': '请至少填写一组品牌搜索别名。'}), 400
    normalized_alias_map = {
        platform: unique_texts([platform, *aliases])
        for platform, aliases in alias_map.items()
        if platform.strip()
    }
    normalized_alias_map = canonicalize_platform_alias_map(normalized_alias_map, country_code)
    next_text = format_platform_alias_text(normalized_alias_map, xlsx_source_test.list_available_platform_labels(country_code))
    try:
        backup_platform_aliases_previous_value(country_code, next_text)
        save_country_config_patch(country_code, {'platform_search_term_overrides': normalized_alias_map})
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc) or exc.__class__.__name__}), 500
    return jsonify({'ok': True, 'country_code': country_code, 'platform_count': len(normalized_alias_map), 'text': next_text})


@app.route('/api/countries/aliases/default', methods=['POST'])
def api_restore_country_aliases():
    country_code = normalize_country_request(request.form.get('country_code'))
    alias_map = build_default_platform_alias_map(country_code)
    return jsonify(
        {
            'ok': True,
            'country_code': country_code,
            'platform_count': len(alias_map),
            'text': format_platform_alias_text(alias_map, xlsx_source_test.list_available_platform_labels(country_code)),
            'saved': False,
        }
    )


@app.route('/api/countries/aliases/previous', methods=['POST'])
def api_restore_previous_country_aliases():
    country_code = normalize_country_request(request.form.get('country_code'))
    previous_text = read_country_previous_config_value(country_code, PLATFORM_ALIASES_PREVIOUS_FIELD)
    if not previous_text:
        return jsonify({'ok': False, 'error': '暂无上一版可恢复。'}), 404
    alias_map = parse_platform_alias_text(previous_text)
    return jsonify({'ok': True, 'country_code': country_code, 'platform_count': len(alias_map), 'text': previous_text, 'saved': False})


@app.route('/api/countries/aliases/suggest', methods=['POST'])
def api_suggest_country_aliases():
    try:
        result = suggest_platform_aliases_with_ai(request.form)
    except Exception as exc:
        detail = extract_api_error_detail(exc)
        message = str(exc) or exc.__class__.__name__
        if detail and detail not in message:
            message = f'{message}: {detail}'
        return jsonify({'ok': False, 'error': message}), 400
    return jsonify({'ok': True, **result})


@app.route('/api/brands/match', methods=['POST'])
def api_match_brands():
    country_code = normalize_country_request(request.form.get('country_code'))
    raw_text = request.form.get('brands_text') or ''
    input_brands = parse_platform_text(raw_text)
    if not input_brands:
        return jsonify({'ok': False, 'error': '请先输入品牌名称。'}), 400
    try:
        api_settings = require_survey_api_settings_from_form(request.form)
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc) or exc.__class__.__name__}), 400
    api_url = api_settings.get('survey_api_url') or ''
    api_key = api_settings.get('survey_api_key') or ''
    api_model = api_settings.get('survey_api_model') or ''

    current_platforms = [
        item.strip()
        for item in request.form.getlist('current_brands')
        if item.strip()
    ]
    existing_brands = unique_texts([*xlsx_source_test.list_available_platform_labels(country_code), *current_platforms])
    local_matches = local_brand_alias_matches(input_brands, existing_brands)
    try:
        payload = xlsx_source_test.call_survey_filter_api(
            brand_match_messages(
                country_code=country_code,
                input_brands=input_brands,
                existing_brands=existing_brands,
            ),
            api_url,
            api_key,
            api_model,
        )
        persist_current_user_survey_model_selection(api_settings)
    except Exception as exc:
        detail = extract_api_error_detail(exc)
        message = str(exc) or exc.__class__.__name__
        if detail and detail not in message:
            message = f'{message}: {detail}'
        return jsonify({'ok': False, 'error': message}), 500

    if not isinstance(payload, dict):
        return jsonify({'ok': False, 'error': 'AI 返回格式无效。'}), 500
    items = normalize_brand_match_payload(payload, input_brands)
    for item in items:
        local_item = local_matches.get(str(item.get('input') or '').lower())
        if local_item:
            item.update(local_item)
    return jsonify({
        'ok': True,
        'country_code': country_code,
        'items': items,
    })


@app.route('/api/brands/add', methods=['POST'])
def api_add_brands():
    country_code = normalize_country_request(request.form.get('country_code'))
    brands = parse_platform_text(request.form.get('brands_text') or '')
    if not brands:
        return jsonify({'ok': False, 'error': '请先输入品牌名称。'}), 400
    try:
        saved_brands = save_user_added_platforms(country_code, brands)
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc) or exc.__class__.__name__}), 500
    return jsonify({
        'ok': True,
        'country_code': country_code,
        'brands': saved_brands,
        'platform_count': len(xlsx_source_test.list_available_platform_labels(country_code)),
        'alias_text': build_platform_alias_state(country_code).get('text') or '',
    })


@app.route('/api/brands/delete', methods=['POST'])
def api_delete_brands():
    country_code = normalize_country_request(request.form.get('country_code'))
    brands = parse_platform_text(request.form.get('brands_text') or '')
    if not brands:
        return jsonify({'ok': False, 'error': '请先选择要删除的品牌。'}), 400
    try:
        removed_brands = delete_user_added_platforms(country_code, brands)
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc) or exc.__class__.__name__}), 500
    return jsonify({
        'ok': True,
        'country_code': country_code,
        'brands': removed_brands,
        'platform_count': len(xlsx_source_test.list_available_platform_labels(country_code)),
        'alias_text': build_platform_alias_state(country_code).get('text') or '',
    })


@app.route('/api/news-filter/keywords', methods=['POST'])
def api_save_news_filter_keywords():
    country_code = normalize_country_request(request.form.get('country_code'))
    existing_state = read_current_user_country_settings(country_code).get('news_filter_state')
    news_filter_state = build_news_filter_state(existing_state if isinstance(existing_state, dict) else None, country_code=country_code)
    previous_related = news_filter_state.get('related_news_search_keywords') or ''
    previous_report = news_filter_state.get('report_search_keywords') or ''
    news_filter_state['related_news_search_keywords'] = request.form.get('related_news_search_keywords') or ''
    news_filter_state['report_search_keywords'] = request.form.get('report_search_keywords') or ''
    related_auto_split_count = xlsx_source_test.keyword_auto_split_count(news_filter_state['related_news_search_keywords'])
    report_auto_split_count = xlsx_source_test.keyword_auto_split_count(news_filter_state['report_search_keywords'])
    news_filter_state = build_news_filter_state(news_filter_state, country_code=country_code)
    if previous_related != news_filter_state['related_news_search_keywords']:
        set_country_previous_config_value(country_code, 'related_news_search_keywords_previous', previous_related)
    if previous_report != news_filter_state['report_search_keywords']:
        set_country_previous_config_value(country_code, 'report_search_keywords_previous', previous_report)
    persist_app_settings(country_code=country_code, news_filter_state=news_filter_state)
    related_block_count = len(
        xlsx_source_test.normalize_related_news_search_keyword_blocks(
            news_filter_state['related_news_search_keywords'],
            country_code,
            xlsx_source_test.DEFAULT_RECALL_MODE,
        )
    )
    default_related_block_count = len(
        xlsx_source_test.normalize_related_news_search_keyword_blocks('', country_code, xlsx_source_test.DEFAULT_RECALL_MODE)
    )
    keyword_warning = ''
    if related_block_count < max(1, default_related_block_count // 2):
        keyword_warning = '关键词块较少，可能影响新闻入池数量。'
    return jsonify(
        {
            'ok': True,
            'country_code': country_code,
            'related_news_search_keywords': news_filter_state['related_news_search_keywords'],
            'report_search_keywords': news_filter_state['report_search_keywords'],
            'related_news_keyword_auto_split_count': related_auto_split_count,
            'report_keyword_auto_split_count': report_auto_split_count,
            'related_news_search_keyword_block_count': related_block_count,
            'keyword_warning': keyword_warning,
        }
    )


@app.route('/api/news-filter/keywords/default', methods=['POST'])
def api_restore_news_filter_keywords():
    country_code = normalize_country_request(request.form.get('country_code'))
    return jsonify(
        {
            'ok': True,
            'country_code': country_code,
            'related_news_search_keywords': xlsx_source_test.default_related_news_search_keywords_text(country_code),
            'report_search_keywords': xlsx_source_test.default_report_search_keywords_text(country_code),
            'saved': False,
        }
    )


@app.route('/api/news-filter/keywords/previous', methods=['POST'])
def api_restore_previous_news_filter_keywords():
    country_code = normalize_country_request(request.form.get('country_code'))
    previous_related = read_country_previous_config_value(country_code, 'related_news_search_keywords_previous')
    previous_report = read_country_previous_config_value(country_code, 'report_search_keywords_previous')
    if not previous_related and not previous_report:
        return jsonify({'ok': False, 'error': '暂无上一版可恢复。'}), 404
    current_state = build_news_filter_state(None, country_code=country_code)
    return jsonify(
        {
            'ok': True,
            'country_code': country_code,
            'related_news_search_keywords': previous_related or current_state['related_news_search_keywords'],
            'report_search_keywords': previous_report or current_state['report_search_keywords'],
            'saved': False,
        }
    )


@app.route('/api/news-filter/keywords/suggest', methods=['POST'])
def api_suggest_news_filter_keywords():
    try:
        result = suggest_news_filter_keywords_with_ai(request.form)
    except Exception as exc:
        detail = extract_api_error_detail(exc)
        message = str(exc) or exc.__class__.__name__
        if detail and detail not in message:
            message = f'{message}: {detail}'
        return jsonify({'ok': False, 'error': message}), 400
    return jsonify({'ok': True, **result})


@app.route('/api/news-filter/survey-prompt', methods=['POST'])
def api_save_news_filter_survey_prompt():
    country_code = normalize_country_request(request.form.get('country_code'))
    existing_state = read_current_user_country_settings(country_code).get('news_filter_state')
    news_filter_state = build_news_filter_state(existing_state if isinstance(existing_state, dict) else None, country_code=country_code)
    previous_prompt = news_filter_state.get('survey_system_prompt') or ''
    news_filter_state['survey_system_prompt'] = request.form.get('survey_system_prompt') or ''
    news_filter_state = build_news_filter_state(news_filter_state, country_code=country_code)
    if previous_prompt != news_filter_state['survey_system_prompt']:
        set_country_previous_config_value(country_code, 'survey_system_prompt_previous', previous_prompt)
    persist_app_settings(country_code=country_code, news_filter_state=news_filter_state)
    return jsonify(
        {
            'ok': True,
            'country_code': country_code,
            'survey_system_prompt': news_filter_state['survey_system_prompt'],
            'survey_system_prompt_source': news_filter_state['survey_system_prompt_source'],
            'survey_system_prompt_source_label': news_filter_state['survey_system_prompt_source_label'],
        }
    )


@app.route('/api/news-filter/survey-prompt/default', methods=['POST'])
def api_restore_news_filter_survey_prompt():
    country_code = normalize_country_request(request.form.get('country_code'))
    return jsonify(
        {
            'ok': True,
            'country_code': country_code,
            'survey_system_prompt': xlsx_source_test.default_survey_ai_system_prompt(country_code),
            'survey_system_prompt_source': 'system_default',
            'survey_system_prompt_source_label': xlsx_source_test.survey_system_prompt_source_label('', country_code),
            'saved': False,
        }
    )


@app.route('/api/news-filter/survey-prompt/previous', methods=['POST'])
def api_restore_previous_news_filter_survey_prompt():
    country_code = normalize_country_request(request.form.get('country_code'))
    previous_prompt = read_country_previous_config_value(country_code, 'survey_system_prompt_previous')
    if not previous_prompt:
        return jsonify({'ok': False, 'error': '暂无上一版可恢复。'}), 404
    return jsonify(
        {
            'ok': True,
            'country_code': country_code,
            'survey_system_prompt': previous_prompt,
            'survey_system_prompt_source': xlsx_source_test.survey_system_prompt_source(previous_prompt, country_code),
            'survey_system_prompt_source_label': xlsx_source_test.survey_system_prompt_source_label(previous_prompt, country_code),
            'saved': False,
        }
    )


@app.route('/api/news-filter/survey-prompt/suggest', methods=['POST'])
def api_suggest_news_filter_survey_prompt():
    try:
        result = suggest_news_filter_survey_prompt_with_ai(request.form)
    except Exception as exc:
        detail = extract_api_error_detail(exc)
        message = str(exc) or exc.__class__.__name__
        if detail and detail not in message:
            message = f'{message}: {detail}'
        return jsonify({'ok': False, 'error': message}), 400
    return jsonify({'ok': True, **result})


@app.route('/api/countries/ai-prompt', methods=['POST'])
def api_save_country_ai_prompt():
    prompt = request.form.get('country_ai_prompt') or ''
    persist_country_ai_prompt_setting(prompt)
    return jsonify({'ok': True, 'country_ai_prompt': read_country_ai_prompt_setting() or default_country_ai_prompt_text()})


@app.route('/api/countries/ai-prompt/default', methods=['POST'])
def api_restore_country_ai_prompt():
    return jsonify({'ok': True, 'country_ai_prompt': default_country_ai_prompt_text(), 'saved': False})

@app.route('/api/news-form-state', methods=['POST'])
def api_save_news_form_state():
    raw_country_code = news_crawler.clean_text(request.form.get('country_code'))
    if not raw_country_code:
        return jsonify({'ok': True, 'skipped': True, 'reason': 'missing_country_code'})
    country_code = normalize_country_request(raw_country_code)
    task_mapping_config = read_task_mapping_config_for_request(country_code, form=request.form)
    selected_known_platforms = [
        item.strip()
        for item in request.form.getlist('news_builtin_platforms')
        if item.strip()
    ]
    custom_platforms_text = (request.form.get('news_custom_platforms') or '').strip()
    normalized_known, normalized_custom = split_news_platforms_for_country(
        '\n'.join([*selected_known_platforms, *parse_platform_text(custom_platforms_text)]),
        country_code,
    )
    selected_platforms: list[str] = []
    for platform in normalized_known + normalized_custom:
        if platform not in selected_platforms:
            selected_platforms.append(platform)
    selected_sides = [
        item.strip()
        for item in request.form.getlist('news_sides')
        if item.strip() in {'media', 'buyer', 'seller'}
    ] or DEFAULT_NEWS_SIDES.copy()

    news_form_state = build_news_form_state(
        {
            'task_name': request.form.get('task_name') or '',
            'paywall_mode': request.form.get('paywall_mode') or 'standard',
            'survey_api_model': request.form.get('survey_api_model') or '',
            'survey_api_url': request.form.get('survey_api_url') or '',
            'date_mode': request.form.get('date_mode') or 'days',
            'days': request.form.get('days') or '7',
            'start_date': request.form.get('start_date') or '',
            'end_date': request.form.get('end_date') or '',
            'translate_to': request.form.get('translate_to') or 'zh-CN',
            'output_dir': request.form.get('output_dir') or 'outputs',
            'recall_mode': request.form.get('recall_mode') or xlsx_source_test.DEFAULT_RECALL_MODE,
            'brand_preset': request.form.get('brand_preset') or request.form.get('preset_type') or 'ecommerce_nps',
            'news_platforms_text': '\n'.join(selected_platforms),
            'news_sides': selected_sides,
            'schedule_enabled': bool(request.form.get('schedule_enabled')),
            'schedule_frequency': (request.form.get('schedule_frequency') or '').strip(),
            'schedule_time': (request.form.get('schedule_time') or '').strip(),
            'schedule_email': (request.form.get('schedule_email') or '').strip(),
            'task_notification_email': (request.form.get('task_notification_email') or '').strip(),
            'email_notification_source': (request.form.get('email_notification_source') or '').strip(),
            'email_notify_success': bool(request.form.get('email_notify_success')),
            'email_notify_failure': bool(request.form.get('email_notify_failure')),
            'draft_saved': True,
            'draft_saved_at': datetime.now().isoformat(timespec='seconds'),
        },
        country_code=country_code,
    )
    persisted_news_form_state = task_flow_persisted_news_form_state(
        news_form_state,
        country_code=country_code,
        normal_user_mode=bool(request.form.get('normal_user_mode')),
    )

    filter_overrides: dict[str, Any] = {
        'survey_filter_mode': request.form.get('survey_filter_mode') or USER_DEFAULT_SURVEY_FILTER_MODE,
        'related_news_search_enabled': True,
        'report_ranking_search_enabled': False,
    }
    for field_name in ('survey_api_url', 'survey_api_model', 'promo_search_engine'):
        if field_name in request.form:
            filter_overrides[field_name] = request.form.get(field_name) or ''
    filter_overrides['survey_api_key'] = ''

    news_filter_state = build_news_filter_state(filter_overrides, country_code=country_code)
    with APP_SETTINGS_RW_LOCK:
        if request.form.get('survey_api_model') and request.form.get('survey_api_url'):
            survey_api_settings_for_request(country_code, request.form)
        persist_app_settings(
            country_code=country_code,
            news_form_state=persisted_news_form_state,
            news_filter_state=strip_survey_api_settings(news_filter_state),
            include_survey_api_settings=False,
        )
        persist_draft_task(
            country_code=country_code,
            draft_id=request.form.get('draft_task_id') or '',
            news_form_state=persisted_news_form_state,
            news_filter_state=strip_survey_api_settings(news_filter_state),
            include_survey_api_settings=False,
            task_mapping_config=task_mapping_config,
            mapping_source=request.form.get('mapping_source') or ('uploaded' if task_mapping_config else 'default'),
            uploaded_mapping_filename=request.form.get('uploaded_mapping_filename') or '',
            mapping_updated_at=request.form.get('mapping_updated_at') or '',
        )
        view_state = current_user_web_view_state()
        remember_view_state(
            result=view_state.get('result'),
            active_tab='news',
            country_code=country_code,
            news_form_state=news_form_state,
            news_platforms_text=news_form_state['news_platforms_text'],
            news_sides=news_form_state['news_sides'],
            news_filter_state=news_filter_state,
            source_state=view_state.get('source_state'),
        )
    return jsonify(
        {
            'ok': True,
            'country_code': country_code,
            'config_version': current_user_config_version(),
            'news_form_state': news_form_state,
            'news_filter_state': {
                key: value
                for key, value in news_filter_state.items()
                if key not in {
                    'survey_api_key',
                    'survey_system_prompt',
                    'promo_search_keywords',
                    'related_news_search_keywords',
                    'report_search_keywords',
                }
            },
        }
    )


@app.route('/api/user/config-version', methods=['GET'])
def api_user_config_version():
    payload = read_app_settings()
    return jsonify(
        {
            'ok': True,
            'user': current_user_storage_key(),
            'config_version': user_config_version_from_payload(payload),
            'server_time': int(time.time()),
        }
    )


@app.route('/api/survey-api-settings', methods=['POST'])
def api_save_survey_api_settings():
    country_code = normalize_country_request(request.form.get('country_code'))
    api_settings = extract_survey_api_settings_from_form(request.form)

    provider_api_keys = provider_api_keys_from_form(request.form)
    selected_api_key = api_settings.get('survey_api_key') or ''
    api_url = api_settings.get('survey_api_url') or ''
    api_model = api_settings.get('survey_api_model') or ''
    api_url = xlsx_source_test.canonical_chat_completions_url(api_url, api_model) if api_url and api_model else api_url
    api_settings['survey_api_url'] = api_url
    selected_provider = ai_provider_key_for_model(api_url, api_model) or 'custom'
    selected_api_key = str(provider_api_keys.get(selected_provider) or '').strip() if selected_provider else ''
    if not selected_api_key:
        selected_api_key = resolve_current_user_api_key_for_model(api_url, api_model, '')
    api_settings['survey_api_key'] = ''
    if selected_provider:
        provider_api_keys[selected_provider] = selected_api_key
    provider_api_keys['custom_api_url'] = str(request.form.get('custom_api_url') or '').strip()
    provider_api_keys['custom_api_model'] = str(request.form.get('custom_api_model') or '').strip()

    persist_current_user_survey_model_selection(api_settings)
    persist_current_user_provider_api_keys(provider_api_keys)
    news_filter_state = build_news_filter_state(api_settings, country_code=country_code)
    persist_app_settings(
        country_code=country_code,
        news_filter_state=strip_survey_api_settings(news_filter_state),
        include_survey_api_settings=False,
    )
    view_state = current_user_web_view_state()
    remember_view_state(
        result=view_state.get('result'),
        active_tab='news',
        country_code=country_code,
        news_form_state=view_state.get('news_form_state'),
        news_platforms_text=view_state.get('news_platforms_text'),
        news_sides=view_state.get('news_sides'),
        news_filter_state=news_filter_state,
        source_state=view_state.get('source_state'),
    )

    saved_provider_names = [
        provider
        for provider in ('gemini', 'azure', 'deepseek', 'custom')
        if str(provider_api_keys.get(provider) or '').strip()
    ]
    return jsonify(
        {
            'ok': True,
            'country_code': country_code,
            'provider': selected_provider,
            'saved_providers': saved_provider_names,
            'saved_provider_labels': [
                {'gemini': 'Gemini', 'azure': 'Chat GPT（Azure）', 'deepseek': 'DeepSeek', 'custom': 'Custom Model'}.get(provider, provider)
                for provider in saved_provider_names
            ],
            'api_url': api_url,
            'api_model': api_model,
            'config_version': current_user_config_version(),
        }
    )


@app.route('/api/system/users/status', methods=['POST'])
@require_admin
def api_update_system_user_status():
    username = news_crawler.clean_text(request.form.get('username'))
    next_status = news_crawler.clean_text(request.form.get('status')).lower()
    if not username:
        return jsonify({'ok': False, 'error': '缺少用户名'}), 400
    if next_status not in {'enabled', 'disabled'}:
        return jsonify({'ok': False, 'error': '状态值无效'}), 400
    current_user_entry = find_auth_user_with_index(username)
    if current_user_entry and is_fixed_admin_account(current_user_entry[1], current_user_entry[0]):
        return jsonify({'ok': False, 'error': '该管理员账号状态固定为启用'}), 400
    updated_user = update_auth_user_fields(username, {'status': next_status})
    if updated_user is None:
        return jsonify({'ok': False, 'error': '未找到该账号'}), 404
    status = normalize_account_status(updated_user)
    return jsonify(
        {
            'ok': True,
            'username': news_crawler.clean_text(updated_user.get('username')) or username,
            'status': status,
            'status_label': account_status_label(status),
        }
    )


@app.route('/api/system/users/role', methods=['POST'])
@require_admin
def api_update_system_user_role():
    username = news_crawler.clean_text(request.form.get('username'))
    next_role = news_crawler.clean_text(request.form.get('role')).lower()
    if not username:
        return jsonify({'ok': False, 'error': '缺少用户名'}), 400
    if next_role not in {'admin', 'power_user', 'user'}:
        return jsonify({'ok': False, 'error': '角色值无效'}), 400
    current_user_entry = find_auth_user_with_index(username)
    if current_user_entry and is_fixed_admin_account(current_user_entry[1], current_user_entry[0]):
        return jsonify({'ok': False, 'error': '该管理员账号角色不可更改'}), 400
    updated_user = update_auth_user_fields(username, {'role': next_role})
    if updated_user is None:
        return jsonify({'ok': False, 'error': '未找到该账号'}), 404
    role = normalize_account_role(updated_user, 1)
    return jsonify(
        {
            'ok': True,
            'username': news_crawler.clean_text(updated_user.get('username')) or username,
            'role': role,
            'role_label': account_role_label(role),
        }
    )


@app.route('/api/system/users/email', methods=['POST'])
@require_admin
def api_update_system_user_email():
    username = news_crawler.clean_text(request.form.get('username'))
    email = news_crawler.clean_text(request.form.get('email'))
    if not username:
        return jsonify({'ok': False, 'error': '缺少用户名'}), 400
    if email:
        existing_user = find_auth_user(email)
        existing_username = news_crawler.clean_text(existing_user.get('username')).lower() if existing_user else ''
        if existing_user and existing_username != username.lower():
            return jsonify({'ok': False, 'error': '该邮箱已被其他账号使用'}), 400
    updated_user = update_auth_user_fields(username, {'email': email})
    if updated_user is None:
        return jsonify({'ok': False, 'error': '未找到该账号'}), 404
    saved_email = news_crawler.clean_text(updated_user.get('email'))
    return jsonify(
        {
            'ok': True,
            'username': news_crawler.clean_text(updated_user.get('username')) or username,
            'email': saved_email,
            'email_label': saved_email or '-',
        }
    )


@app.route('/api/system/users/department', methods=['POST'])
@require_admin
def api_update_system_user_department():
    username = news_crawler.clean_text(request.form.get('username'))
    department = news_crawler.clean_text(request.form.get('department'))
    if not username:
        return jsonify({'ok': False, 'error': '缺少用户名'}), 400
    updated_user = update_auth_user_fields(username, {'department': department})
    if updated_user is None:
        return jsonify({'ok': False, 'error': '未找到该账号'}), 404
    saved_department = news_crawler.clean_text(updated_user.get('department'))
    return jsonify(
        {
            'ok': True,
            'username': news_crawler.clean_text(updated_user.get('username')) or username,
            'department': saved_department,
            'department_label': saved_department or '-',
        }
    )


@app.route('/api/system/email-settings', methods=['GET', 'POST'])
@require_admin
def api_system_email_settings():
    if request.method == 'GET':
        settings = public_email_settings()
        return jsonify({'ok': True, 'settings': settings})

    settings, detected, error = build_email_settings_from_request()
    if error:
        return jsonify({'ok': False, 'error': error}), 400
    persist_email_settings(settings)
    return jsonify({'ok': True, 'settings': public_email_settings(), 'detected': detected})


@app.route('/api/system/email-settings/detect', methods=['POST'])
@require_admin
def api_detect_system_email_settings():
    email_address = request.form.get('email') or request.form.get('from_address') or ''
    detected = detect_email_provider_config(email_address)
    if detected is None:
        return jsonify({'ok': False, 'error': UNSUPPORTED_EMAIL_PROVIDER_MESSAGE}), 400
    return jsonify({
        'ok': True,
        'provider': detected['provider_label'],
        'smtp_server': detected['smtp_server'],
        'port': detected['port'],
        'encryption': detected['encryption'],
        'settings': detected,
    })


@app.route('/api/system/email-settings/test', methods=['POST'])
@require_admin
def api_test_system_email_settings():
    settings, detected, error = build_email_settings_from_request()
    if error:
        return jsonify({'ok': False, 'error': error}), 400
    recipient = news_crawler.clean_text(request.form.get('recipient'))
    if not recipient:
        auth_user = current_auth_user() or {}
        recipient = news_crawler.clean_text(auth_user.get('email')) or news_crawler.clean_text(settings.get('from_address'))
    if not recipient:
        return jsonify({'ok': False, 'error': '请先填写当前用户邮箱或发件人邮箱，用于接收测试邮件'}), 400
    log_id = db_store.create_email_log(
        'smtp_test',
        recipient,
        SMTP_TEST_SUBJECT,
        body_text=SMTP_TEST_BODY,
        template_id='smtp_test',
        template_version='v1.0',
        language='中文',
        smtp_provider=smtp_provider_label_from_settings(settings),
        email_source='smtp_test',
    )
    try:
        send_email_message(
            recipient,
            SMTP_TEST_SUBJECT,
            SMTP_TEST_BODY,
            settings,
        )
    except Exception as exc:
        error_text = str(exc)
        db_store.update_email_log_status(log_id, 'failed', error_code=exc.__class__.__name__, error_message=error_text)
        if isinstance(exc, smtplib.SMTPAuthenticationError) or 'authentication' in error_text.lower() or 'auth' in error_text.lower():
            return jsonify({'ok': False, 'error': '授权码错误，请重新填写。'}), 400
        return jsonify({'ok': False, 'error': '邮箱连接失败，请检查邮箱密码/授权码是否正确。'}), 400
    db_store.update_email_log_status(log_id, 'success')
    return jsonify({'ok': True, 'recipient': recipient, 'message': f'测试邮件已发送到 {recipient}', 'detected': detected})


@app.route('/api/system/email-logs', methods=['GET'])
@require_admin
def api_system_email_logs():
    if not email_service_configured():
        return jsonify({'ok': True, 'logs': [], 'total': 0, 'email_configured': False})
    try:
        limit = int(request.args.get('limit') or 20)
    except ValueError:
        limit = 20
    rows = db_store.list_email_logs(limit=limit)
    return jsonify({'ok': True, 'logs': [serialize_email_log(row) for row in rows], 'total': len(rows)})


@app.route('/api/system/email-logs/<int:log_id>', methods=['GET'])
@require_admin
def api_system_email_log_detail(log_id: int):
    if not email_service_configured():
        return jsonify({'ok': False, 'error': '邮箱服务尚未配置'}), 400
    row = db_store.get_email_log(log_id)
    if not row:
        return jsonify({'ok': False, 'error': '未找到邮件发送记录'}), 404
    return jsonify({'ok': True, 'log': serialize_email_log_detail(row)})


@app.route('/api/system/email-logs/<int:log_id>/resend', methods=['POST'])
@require_admin
def api_system_email_log_resend(log_id: int):
    if not email_service_configured():
        return jsonify({'ok': False, 'error': '邮箱服务尚未配置，无法重新发送'}), 400
    row = db_store.get_email_log(log_id)
    if not row:
        return jsonify({'ok': False, 'error': '未找到邮件发送记录'}), 404
    subject = str(row.get('subject') or '')
    body_text = str(row.get('body_text') or '')
    body_html = str(row.get('body_html') or '')
    receiver = news_crawler.clean_text(row.get('receiver_email'))
    if not receiver or not subject or not (body_text or body_html):
        return jsonify({'ok': False, 'error': '该历史记录缺少最终邮件内容，无法重新发送'}), 400
    new_log_id = db_store.create_email_log(
        news_crawler.clean_text(row.get('template_type')),
        receiver,
        subject,
        body_text=body_text,
        body_html=body_html,
        template_id=news_crawler.clean_text(row.get('template_id')),
        template_version=news_crawler.clean_text(row.get('template_version')),
        language=news_crawler.clean_text(row.get('language')),
        smtp_provider=current_smtp_provider_label(),
        email_source='resend',
        task_id=news_crawler.clean_text(row.get('task_id')),
        task_name=news_crawler.clean_text(row.get('task_name')),
    )
    try:
        send_email_message(receiver, subject, body_text or html.unescape(re.sub(r'<[^>]+>', '', body_html)), html_body=body_html or None)
    except Exception as exc:
        db_store.update_email_log_status(new_log_id, 'failed', error_code=exc.__class__.__name__, error_message=str(exc))
        return jsonify({'ok': False, 'error': str(exc) or exc.__class__.__name__, 'log_id': new_log_id}), 400
    db_store.update_email_log_status(new_log_id, 'success')
    return jsonify({'ok': True, 'log_id': new_log_id, 'message': '邮件已重新发送'})


@app.route('/api/system/email-templates/<template_key>', methods=['POST'])
@require_admin
def api_save_system_email_template(template_key: str):
    variables_payload = request.form.get('variables') or '[]'
    try:
        variables = json.loads(variables_payload)
    except Exception:
        variables = []
    if not isinstance(variables, list):
        variables = []
    enabled_value = (request.form.get('enabled') or request.form.get('status') or '1').strip().lower()
    template = {
        'template_id': template_key,
        'enabled': enabled_value not in {'0', 'false', 'no', 'disabled', '禁用'},
        'name': request.form.get('name') or '',
        'subject': request.form.get('subject') or '',
        'body': request.form.get('body') or request.form.get('content') or '',
        'content': request.form.get('content') or request.form.get('body') or '',
        'variables': [str(item) for item in variables if item],
        'status': request.form.get('status') or ('enabled' if enabled_value not in {'0', 'false', 'no', 'disabled', '禁用'} else 'disabled'),
    }
    if not news_crawler.clean_text(template['name']):
        return jsonify({'ok': False, 'error': '请填写模板名称'}), 400
    validation_error = validate_email_template_payload(template_key, template['subject'], template['body'])
    if validation_error:
        return jsonify({'ok': False, 'error': validation_error}), 400
    saved_template = persist_email_template(template_key, template)
    return jsonify({'ok': True, 'template': saved_template})


@app.route('/api/system/email-templates/<template_key>/test', methods=['POST'])
@require_admin
def api_test_system_email_template(template_key: str):
    recipient = news_crawler.clean_text(request.form.get('recipient'))
    if not recipient:
        auth_user = current_auth_user() or {}
        recipient = news_crawler.clean_text(auth_user.get('email'))
    if not recipient:
        return jsonify({'ok': False, 'error': '请输入测试邮箱地址'}), 400
    template = {
        'name': request.form.get('name') or '邮件模板',
        'subject': request.form.get('subject') or '',
        'body': request.form.get('body') or '',
    }
    current_user = current_auth_user() or {}
    mock_completed_at = (
        news_crawler.clean_text(request.form.get('completed_at'))
        or f"{request.form.get('date') or '2026-07-26'} {request.form.get('time') or '19:15:30'}"
    )
    variables = resolve_email_template_variables(
        recipient,
        {
            'task_id': request.form.get('task_id') or '',
            'job_id': request.form.get('job_id') or '',
            'schedule_task_id': request.form.get('schedule_task_id') or '',
            'failed_task_id': request.form.get('failed_task_id') or '',
            'task_name': request.form.get('task_name') or '日本电商新闻监控',
            'download_url': request.form.get('download_url') or 'https://example.com/task/result/demo',
            'brand_count': request.form.get('brand_count') or '5',
            'brands': request.form.get('brands') or ['Amazon', 'TikTok Shop', 'Rakuten', 'Qoo10', 'SHEIN'],
            'news_count': request.form.get('news_count') or '128',
            'country': request.form.get('country') or '日本',
            'status': request.form.get('status') or '已完成',
            'error_message': request.form.get('error_message') or 'API Key 配置异常，请检查密钥权限与额度。',
            'completed_at': mock_completed_at,
            'date_range': request.form.get('date_range') or '2026-06-01 至 2026-07-01',
            'schedule_enabled': request.form.get('schedule_enabled') or '1',
            'schedule_frequency': request.form.get('schedule_frequency') or '',
            'schedule_time': request.form.get('schedule_time') or '09:00',
            'schedule_info': request.form.get('schedule_info') or '每天 09:00 自动执行',
            'schedule_manage_url': request.form.get('schedule_manage_url') or 'https://example.com/#user-home-section',
            'failure_detail_url': request.form.get('failure_detail_url') or 'https://example.com/tasks/demo/failure',
        },
        username=news_crawler.clean_text(current_user.get('username')),
    )
    rendered_subject = render_email_template_text(str(template.get('subject') or '邮件模板测试'), variables)
    rendered_body = render_email_template_text(str(template.get('body') or ''), variables)
    rendered_html = render_email_template_html(str(template.get('body') or ''), variables)
    log_type = EMAIL_TEMPLATE_KEY_TO_LOG_TYPE.get(template_key, template_key)
    log_id = create_email_log(
        log_type,
        recipient,
        rendered_subject,
        {
            'task_id': request.form.get('task_id') or '',
            'job_id': request.form.get('job_id') or '',
            'schedule_task_id': request.form.get('schedule_task_id') or '',
            'failed_task_id': request.form.get('failed_task_id') or '',
            'task_name': request.form.get('task_name') or '日本电商新闻监控',
        },
        body_text=rendered_body,
        body_html=rendered_html,
        template_id=template_key,
        email_source='template_test',
    )
    try:
        send_email_message(
            recipient,
            rendered_subject,
            rendered_body,
            html_body=rendered_html,
        )
    except Exception as exc:
        db_store.update_email_log_status(log_id, 'failed', error_code=exc.__class__.__name__, error_message=str(exc))
        return jsonify({'ok': False, 'error': str(exc) or exc.__class__.__name__}), 400
    db_store.update_email_log_status(log_id, 'success')
    return jsonify({'ok': True, 'recipient': recipient, 'message': f'测试邮件已发送到 {recipient}'})


@app.route('/api/system/users/password', methods=['POST'])
@require_admin
def api_update_system_user_password():
    username = news_crawler.clean_text(request.form.get('username'))
    password = str(request.form.get('password') or '')
    if not username:
        return jsonify({'ok': False, 'error': '缺少用户名'}), 400
    if len(password) < 6:
        return jsonify({'ok': False, 'error': '密码至少需要 6 位'}), 400
    salt_hex, password_hash = hash_admin_password(password)
    session_user = current_auth_user()
    session_username = news_crawler.clean_text(session_user.get('username')).lower() if session_user else ''
    updated_user = update_auth_user_fields(
        username,
        {
            'admin_password_salt': salt_hex,
            'admin_password_hash': password_hash,
            # The old readable copy (kept by earlier versions) no longer matches; drop it.
            'password_plaintext': '',
            'password_updated_at': datetime.now().isoformat(timespec='seconds'),
        },
    )
    if updated_user is None:
        return jsonify({'ok': False, 'error': '未找到该账号'}), 404
    saved_username = news_crawler.clean_text(updated_user.get('username')) or username
    should_relogin = bool(session_username and session_username == saved_username.lower())
    return jsonify(
        {
            'ok': True,
            'username': saved_username,
            'password_set': True,
            'should_relogin': should_relogin,
            'redirect_url': url_for('login') if should_relogin else '',
        }
    )


@app.route('/api/system/users/api-key', methods=['POST'])
@require_admin
def api_update_system_user_api_key():
    username = news_crawler.clean_text(request.form.get('username'))
    provider = news_crawler.clean_text(request.form.get('provider')).lower()
    api_key = str(request.form.get('api_key') or '').strip()
    allowed_providers = {'gemini', 'azure', 'deepseek'}
    if not username:
        return jsonify({'ok': False, 'error': '缺少用户名'}), 400
    if provider not in allowed_providers:
        return jsonify({'ok': False, 'error': '模型类型无效'}), 400
    if find_auth_user(username) is None:
        return jsonify({'ok': False, 'error': '未找到该账号'}), 404
    _sync_web_settings_paths()
    payload = read_app_settings()
    user_model_settings = payload.get('user_model_settings')
    if not isinstance(user_model_settings, dict):
        user_model_settings = {}
    user_key = web_settings_utils.normalize_user_model_settings_key(username)
    user_payload = user_model_settings.get(user_key)
    if not isinstance(user_payload, dict):
        user_payload = {}
    provider_keys = user_payload.get('provider_api_keys')
    if not isinstance(provider_keys, dict):
        provider_keys = {}
    if api_key:
        provider_keys[provider] = api_key
    else:
        provider_keys.pop(provider, None)
    user_payload['provider_api_keys'] = provider_keys
    user_model_settings[user_key] = user_payload
    payload['user_model_settings'] = user_model_settings
    bump_user_config_version(payload, app_settings_user_key(username))
    write_app_settings(payload)
    details = build_api_key_details(username)
    overview = build_api_key_overview(username)
    detail = next((item for item in details if item.get('key') == provider), None)
    return jsonify(
        {
            'ok': True,
            'provider': provider,
            'api_key': '' if provider in PROTECTED_PROVIDER_API_KEYS else api_key,
            'api_key_label': display_api_key(api_key),
            'config_version': user_config_version_from_payload(read_app_settings(), app_settings_user_key(username)),
            'detail': detail,
            'overview': overview,
        }
    )


@app.route('/api/system/users/token-daily-limit', methods=['POST'])
@require_admin
def api_update_system_user_token_daily_limit():
    username = news_crawler.clean_text(request.form.get('username'))
    provider = news_crawler.clean_text(request.form.get('provider')).lower()
    token_limit = parse_token_limit_value(request.form.get('token_daily_limit'))
    allowed_providers = {'gemini', 'azure', 'deepseek'}
    if not username:
        return jsonify({'ok': False, 'error': '缺少用户名'}), 400
    if provider not in allowed_providers:
        return jsonify({'ok': False, 'error': '模型类型无效'}), 400
    if find_auth_user(username) is None:
        return jsonify({'ok': False, 'error': '未找到该账号'}), 404
    _sync_web_settings_paths()
    payload = read_app_settings()
    user_model_settings = payload.get('user_model_settings')
    if not isinstance(user_model_settings, dict):
        user_model_settings = {}
    user_key = web_settings_utils.normalize_user_model_settings_key(username)
    user_payload = user_model_settings.get(user_key)
    if not isinstance(user_payload, dict):
        user_payload = {}
    token_daily_limits = user_payload.get('token_daily_limits')
    if not isinstance(token_daily_limits, dict):
        token_daily_limits = {}
    token_daily_limits[provider] = token_limit
    user_payload['token_daily_limits'] = token_daily_limits
    user_model_settings[user_key] = user_payload
    payload['user_model_settings'] = user_model_settings
    bump_user_config_version(payload, app_settings_user_key(username))
    write_app_settings(payload)
    detail = next((item for item in build_api_key_details(username) if item.get('key') == provider), None)
    return jsonify(
        {
            'ok': True,
            'provider': provider,
            'token_daily_limit': (detail or {}).get('token_daily_limit') or '-',
            'token_daily_limit_value': (detail or {}).get('token_daily_limit_value') or 0,
            'config_version': user_config_version_from_payload(read_app_settings(), app_settings_user_key(username)),
            'detail': detail,
        }
    )


@app.route('/api/project-sources', methods=['GET', 'POST'])
def api_save_project_sources():
    if request.method == 'GET':
        sources_by_country = build_project_source_urls_by_country()
        return jsonify(
            {
                'ok': True,
                'owner': current_user_storage_key(),
                'sources_by_country': sources_by_country,
                'country_counts': {country_code: len(items) for country_code, items in sources_by_country.items()},
                'config_version': current_user_config_version(),
            }
        )

    payload = request_json_object()
    ui_country = str(payload.get('country') or payload.get('country_code') or '').strip().lower()
    if ui_country:
        if ui_country not in PROJECT_SOURCE_COUNTRY_CODES:
            return jsonify({'ok': False, 'error': '请选择有效国家'}), 400
        raw_sources = payload.get('sources')
        if raw_sources is None:
            raw_sources = (payload.get('sources_by_country') or {}).get(ui_country) if isinstance(payload.get('sources_by_country'), dict) else []
        sources_by_country = persist_current_user_project_sources_for_country(
            ui_country,
            normalize_project_source_payload_for_save({ui_country: raw_sources}).get(ui_country, []),
        )
    else:
        sources_by_country = normalize_project_source_payload_for_save(payload.get('sources_by_country'))
        persist_current_user_project_sources(sources_by_country)
    return jsonify(
        {
            'ok': True,
            'owner': current_user_storage_key(),
            'sources_by_country': sources_by_country,
            'country_counts': {country_code: len(items) for country_code, items in sources_by_country.items()},
            'config_version': current_user_config_version(),
        }
    )


@app.route('/api/project-sources/defaults', methods=['POST'])
def api_reset_project_sources_to_defaults():
    payload = request_json_object()
    ui_country = str(payload.get('country') or payload.get('country_code') or '').strip().lower()
    settings_payload = read_app_settings()
    default_sources_by_country = normalize_project_sources_for_display(template_user_project_sources(settings_payload))
    if DEFAULT_PROJECT_SOURCE_TEMPLATE_KEY not in read_app_settings():
        write_app_settings(settings_payload)
    if ui_country:
        if ui_country not in PROJECT_SOURCE_COUNTRY_CODES:
            return jsonify({'ok': False, 'error': '请选择有效国家'}), 400
        sources_by_country = read_current_user_project_sources() or build_project_source_urls_by_country(include_user_saved=False)
        sources_by_country[ui_country] = default_sources_by_country.get(ui_country, [])
    else:
        sources_by_country = default_sources_by_country
    persist_current_user_project_sources(sources_by_country)
    sources_by_country = read_current_user_project_sources() or normalize_project_sources_for_display(sources_by_country)
    return jsonify(
        {
            'ok': True,
            'owner': current_user_storage_key(),
            'sources_by_country': sources_by_country,
            'country_counts': {country_code: len(items) for country_code, items in sources_by_country.items()},
            'config_version': current_user_config_version(),
        }
    )


@app.route('/api/project-sources/add', methods=['POST'])
def api_add_project_source():
    payload = request_json_object()
    raw_url = str(payload.get('url') or '').strip()
    ui_country = str(payload.get('country') or payload.get('country_code') or '').strip().lower()
    if not raw_url:
        return jsonify({'ok': False, 'error': '请输入网址'}), 400
    if ui_country not in PROJECT_SOURCE_COUNTRY_CODES:
        return jsonify({'ok': False, 'error': '请选择有效国家'}), 400
    source_url = project_source_normalize_add_url(raw_url)
    if not source_url:
        return jsonify({'ok': False, 'error': '请输入有效的网址'}), 400
    if not check_project_source_reachable(source_url):
        return jsonify({'ok': False, 'error': '该网址暂时无法访问，请检查后重试'}), 400

    sources_by_country = read_current_user_project_sources()
    if sources_by_country is None:
        sources_by_country = build_project_source_urls_by_country(include_user_saved=False)
    sources = sources_by_country.setdefault(ui_country, [])
    if any(str(item.get('url') or '').strip() == source_url for item in sources):
        return jsonify({'ok': False, 'error': '该网址已存在'}), 409

    source_item = build_project_source_item(source_url, ui_country, current_user_storage_key())
    sources.append(source_item)
    return jsonify(
        {
            'ok': True,
            'source': source_item,
            'sources_by_country': sources_by_country,
            'country_count': len(sources),
            'message': '网址添加成功',
        }
    )


@app.route('/api/project-sources/batch-add', methods=['POST'])
def api_batch_add_project_sources():
    payload = request_json_object()
    raw_text = str(payload.get('urls') or payload.get('text') or '').strip()
    ui_country = str(payload.get('country') or payload.get('country_code') or '').strip().lower()
    if not raw_text:
        return jsonify({'ok': False, 'error': '请输入网址'}), 400
    if ui_country not in PROJECT_SOURCE_COUNTRY_CODES:
        return jsonify({'ok': False, 'error': '请选择有效国家'}), 400

    raw_urls = split_project_source_urls(raw_text)
    normalized_urls: list[str] = []
    failures: list[dict[str, str]] = []
    seen_input: set[str] = set()
    for raw_url in raw_urls:
        source_url = project_source_normalize_add_url(raw_url)
        if not source_url:
            failures.append({'url': raw_url, 'reason': '请输入有效的网址'})
            continue
        if source_url in seen_input:
            continue
        seen_input.add(source_url)
        normalized_urls.append(source_url)

    sources_by_country = read_current_user_project_sources()
    if sources_by_country is None:
        sources_by_country = build_project_source_urls_by_country(include_user_saved=False)
    sources = sources_by_country.setdefault(ui_country, [])
    existing_urls = {str(item.get('url') or '').strip() for item in sources}
    existing = [source_url for source_url in normalized_urls if source_url in existing_urls]
    candidates = [source_url for source_url in normalized_urls if source_url not in existing_urls]

    reachable: list[str] = []
    if candidates:
        worker_count = min(8, max(1, len(candidates)))
        with ThreadPoolExecutor(max_workers=worker_count) as executor:
            checks = {executor.submit(check_project_source_reachable, source_url): source_url for source_url in candidates}
            for future, source_url in checks.items():
                try:
                    ok = future.result()
                except Exception:
                    ok = False
                if ok:
                    reachable.append(source_url)
                else:
                    failures.append({'url': source_url, 'reason': '网址无法访问'})

    created_by = current_user_storage_key()
    added_items = [build_project_source_item(source_url, ui_country, created_by) for source_url in reachable]
    if added_items:
        sources.extend(added_items)

    total_count = len(raw_urls)
    result = {
        'total': total_count,
        'added': len(added_items),
        'existing': len(existing),
        'failed': len(failures),
        'existing_urls': existing,
        'failures': failures,
    }
    return jsonify(
        {
            'ok': True,
            'result': result,
            'sources': added_items,
            'sources_by_country': sources_by_country,
            'message': f"网址处理完成：总数量 {total_count}，成功添加 {len(added_items)}，已存在 {len(existing)}，添加失败 {len(failures)}",
        }
    )


@app.route('/api/system/users/delete', methods=['POST'])
@require_admin
def api_delete_system_user():
    username = news_crawler.clean_text(request.form.get('username'))
    if not username:
        return jsonify({'ok': False, 'error': '缺少用户名'}), 400
    deleted_user = delete_auth_user(username)
    if deleted_user is None:
        return jsonify({'ok': False, 'error': '未找到该账号'}), 404
    return jsonify(
        {
            'ok': True,
            'username': news_crawler.clean_text(deleted_user.get('username')) or username,
            'redirect_url': '',
        }
    )


@app.route('/api/run/news-crawler', methods=['POST'])
def api_run_news_crawler():
    country_code = normalize_country_request(request.form.get('country_code'))
    form_data = request.form.copy()
    task_name = news_crawler.clean_text(form_data.get('task_name'))
    survey_api_model = news_crawler.clean_text(form_data.get('survey_api_model'))
    task_mapping_config = read_task_mapping_config_for_request(country_code, form=form_data)
    mapping_source = news_crawler.clean_text(form_data.get('mapping_source') or ('uploaded' if task_mapping_config else 'default'))
    uploaded_mapping_filename = news_crawler.clean_text(form_data.get('uploaded_mapping_filename') or '')
    mapping_updated_at = news_crawler.clean_text(form_data.get('mapping_updated_at') or '')
    draft_id = sanitize_draft_task_id(form_data.get('draft_task_id') or '')
    if draft_id and not task_mapping_config:
        _draft_country, draft_entry = find_current_user_draft_task(draft_id)
        if isinstance(draft_entry, dict):
            draft_form_state = draft_entry.get('news_form_state') if isinstance(draft_entry.get('news_form_state'), dict) else {}
            draft_mapping_config = normalize_task_mapping_config(
                draft_entry.get('task_mapping_config')
                or (draft_form_state.get('task_mapping_config') if isinstance(draft_form_state.get('task_mapping_config'), dict) else None),
                country_code,
            )
            if draft_mapping_config:
                task_mapping_config = draft_mapping_config
                form_data.set('task_mapping_config_json', json.dumps(task_mapping_config, ensure_ascii=False))
                mapping_source = news_crawler.clean_text(draft_entry.get('mapping_source') or draft_form_state.get('mapping_source') or mapping_source) or 'uploaded'
                uploaded_mapping_filename = news_crawler.clean_text(draft_entry.get('uploaded_mapping_filename') or draft_form_state.get('uploaded_mapping_filename') or uploaded_mapping_filename)
                mapping_updated_at = news_crawler.clean_text(draft_entry.get('mapping_updated_at') or draft_form_state.get('mapping_updated_at') or mapping_updated_at)
                form_data.set('mapping_source', mapping_source)
                form_data.set('uploaded_mapping_filename', uploaded_mapping_filename)
                form_data.set('mapping_updated_at', mapping_updated_at)
    if not task_mapping_config and (mapping_source == 'uploaded' or uploaded_mapping_filename):
        return jsonify({'ok': False, 'error': '当前草稿标记为已上传映射模板，但未找到可执行的映射配置，请重新打开草稿或重新上传模板后再创建任务。'}), 400
    preliminary_form_state = {
        'task_name': task_name,
        'country_code': country_code,
        'date_mode': (form_data.get('date_mode') or 'days').strip(),
        'days': (form_data.get('days') or '7').strip(),
        'start_date': (form_data.get('start_date') or '').strip(),
        'end_date': (form_data.get('end_date') or '').strip(),
        'survey_api_model': survey_api_model,
        'news_platforms_text': '\n'.join(item for item in form_data.getlist('news_builtin_platforms') if item),
        'news_sides': [item for item in form_data.getlist('news_sides') if item],
        'task_mapping_config': task_mapping_config,
        'mapping_source': mapping_source,
        'uploaded_mapping_filename': uploaded_mapping_filename,
        'mapping_updated_at': mapping_updated_at,
    }
    job_id = create_job(
        active_tab='news',
        argv=[],
        estimate_seconds=30,
        country_code=country_code,
        form_state=preliminary_form_state,
        task_kind='news',
        timing_profile={},
    )
    update_job(
        job_id,
        status='queued',
        stage='setup',
        current_site='Preparing task configuration',
        progress_message='正在准备任务配置…',
        progress_percent=1,
        active_sites=0,
    )

    @copy_current_request_context
    def prepare_and_start_news_job() -> None:
        try:
            bind_background_account()
            argv, news_form_state, news_filter_state = build_news_crawler_argv(form_data)
            assert_token_daily_limit_available(
                current_task_owner_key(),
                news_filter_state.get('survey_api_url') or '',
                news_filter_state.get('survey_api_model') or '',
            )
            persisted_news_form_state = task_flow_persisted_news_form_state(
                news_form_state,
                country_code=country_code,
                normal_user_mode=bool(form_data.get('normal_user_mode')),
            )
            persist_app_settings(country_code=country_code, news_form_state=persisted_news_form_state, news_filter_state=news_filter_state)
            delete_draft_task_by_id(form_data.get('draft_task_id') or '')
            job_form_state = {
                **news_form_state,
                'survey_api_url': news_filter_state.get('survey_api_url') or '',
                'survey_api_key': '',
                'survey_api_model': news_filter_state.get('survey_api_model') or '',
                'task_mapping_config': task_mapping_config,
                'mapping_source': mapping_source,
                'uploaded_mapping_filename': uploaded_mapping_filename,
                'mapping_updated_at': mapping_updated_at,
            }
            total_sites, completed_sites, active_sites, selected_platform_count = estimate_news_site_counts(argv)
            timing_profile = build_news_timing_profile(argv)
            update_job(
                job_id,
                argv=argv,
                form_state=job_form_state,
                news_filter_state=build_news_filter_state(news_filter_state, country_code=country_code),
                estimate_seconds=int(timing_profile.get('total_seconds') or estimate_news_seconds(argv)),
                initial_estimate_seconds=int(timing_profile.get('total_seconds') or estimate_news_seconds(argv)),
                timing_profile=timing_profile,
            )
            update_job(
                job_id,
                stage='setup',
                total_sites=total_sites,
                completed_sites=completed_sites,
                active_sites=active_sites,
                current_site='来源列表',
                progress_message='正在准备新闻来源',
                selected_platform_count=selected_platform_count,
                progress_percent=2,
            )
            run_job_async(
                job_id=job_id,
                func=xlsx_source_test.main,
                argv=argv,
                active_tab='news',
                country_code=country_code,
                news_form_state=news_form_state,
                news_platforms_text=news_form_state['news_platforms_text'],
                news_sides=news_form_state['news_sides'],
                news_filter_state=news_filter_state,
            )
        except Exception as exc:
            detail = f"任务准备失败（{type(exc).__name__}）"
            app.logger.warning("News task preparation failed: %s",type(exc).__name__)
            with JOB_STORE_LOCK:
                failed_progress = round_progress_percent(parse_float_value((JOB_STORE.get(job_id) or {}).get('progress_percent')) or 0.0)
            update_job(
                job_id,
                status='failed',
                stage='done',
                output=detail,
                exit_code=1,
                finished_at=time.time(),
                progress_percent=failed_progress,
                progress_message=str(exc)[:240] if isinstance(exc, (ValueError,RuntimeError)) else detail,
            )

    threading.Thread(target=prepare_and_start_news_job, daemon=True).start()
    job = load_persisted_job(job_id) or {}
    payload = job_status_payload(job)
    payload['config_version'] = current_user_config_version()
    return jsonify(payload)

@app.route('/run/news-crawler', methods=['POST'])
def run_news_crawler():
    country_code = normalize_country_request(request.form.get('country_code'))
    form_data = request.form.copy()
    task_mapping_config = read_task_mapping_config_for_request(country_code, form=form_data)
    mapping_source = news_crawler.clean_text(form_data.get('mapping_source') or ('uploaded' if task_mapping_config else 'default'))
    uploaded_mapping_filename = news_crawler.clean_text(form_data.get('uploaded_mapping_filename') or '')
    draft_id = sanitize_draft_task_id(form_data.get('draft_task_id') or '')
    if draft_id and not task_mapping_config:
        _draft_country, draft_entry = find_current_user_draft_task(draft_id)
        if isinstance(draft_entry, dict):
            draft_form_state = draft_entry.get('news_form_state') if isinstance(draft_entry.get('news_form_state'), dict) else {}
            draft_mapping_config = normalize_task_mapping_config(
                draft_entry.get('task_mapping_config')
                or (draft_form_state.get('task_mapping_config') if isinstance(draft_form_state.get('task_mapping_config'), dict) else None),
                country_code,
            )
            if draft_mapping_config:
                task_mapping_config = draft_mapping_config
                form_data.set('task_mapping_config_json', json.dumps(task_mapping_config, ensure_ascii=False))
                form_data.set('mapping_source', news_crawler.clean_text(draft_entry.get('mapping_source') or draft_form_state.get('mapping_source') or mapping_source) or 'uploaded')
                form_data.set('uploaded_mapping_filename', news_crawler.clean_text(draft_entry.get('uploaded_mapping_filename') or draft_form_state.get('uploaded_mapping_filename') or uploaded_mapping_filename))
    if not task_mapping_config and (mapping_source == 'uploaded' or uploaded_mapping_filename):
        return Response('当前草稿标记为已上传映射模板，但未找到可执行的映射配置，请重新打开草稿或重新上传模板后再创建任务。', status=400, mimetype='text/plain; charset=utf-8')
    argv, news_form_state, news_filter_state = build_news_crawler_argv(form_data)
    assert_token_daily_limit_available(
        current_task_owner_key(),
        news_filter_state.get('survey_api_url') or '',
        news_filter_state.get('survey_api_model') or '',
    )
    persisted_news_form_state = task_flow_persisted_news_form_state(
        news_form_state,
        country_code=country_code,
        normal_user_mode=bool(form_data.get('normal_user_mode')),
    )
    persist_app_settings(country_code=country_code, news_form_state=persisted_news_form_state, news_filter_state=news_filter_state)
    delete_draft_task_by_id(form_data.get('draft_task_id') or '')
    with account_scope.worker(current_task_owner_key(),uuid.uuid4().hex):
        result = run_cli(xlsx_source_test.main, argv, progress_callback=lambda data: None)
    remember_view_state(
        result=result,
        active_tab='news',
        country_code=country_code,
        news_form_state={**news_form_state, 'task_mapping_config': task_mapping_config},
        news_platforms_text=news_form_state['news_platforms_text'],
        news_sides=news_form_state['news_sides'],
        news_filter_state=news_filter_state,
    )
    return redirect(url_for('developer'))


@app.route('/api/run/source-manager', methods=['POST'])
def api_run_source_manager():
    try:
        country_code = normalize_country_request(request.form.get('country_code'))
        argv, source_state = build_source_manager_argv(request.form)
        persist_app_settings(country_code=country_code, source_state=source_state)
        total_sites, completed_sites, active_sites, selected_platform_count = estimate_source_manager_site_counts(source_state)
        timing_profile = build_source_manager_timing_profile(source_state)
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc), 'detail': traceback.format_exc()}), 400
    job_id = create_job(
        active_tab='sources',
        argv=argv,
        estimate_seconds=int(timing_profile.get('total_seconds') or estimate_source_manager_seconds(source_state)),
        country_code=country_code,
        form_state=source_state,
        task_kind='sources',
        timing_profile=timing_profile,
    )
    update_job(
        job_id,
        stage='setup',
        total_sites=total_sites,
        completed_sites=completed_sites,
        active_sites=active_sites,
        current_site='准备启动来源管理',
        progress_message='来源管理任务已启动',
        selected_platform_count=selected_platform_count,
    )
    run_job_async(
        job_id=job_id,
        func=source_manager.main,
        argv=argv,
        active_tab='sources',
        country_code=country_code,
        source_state=source_state,
    )
    job = load_persisted_job(job_id) or {}
    return jsonify(job_status_payload(job))


@app.route('/api/test/survey-api', methods=['POST'])
def api_test_survey_api():
    api_url = (request.form.get('survey_api_url') or '').strip()
    api_model = (request.form.get('survey_api_model') or '').strip()
    api_key = resolve_current_user_api_key_for_model(api_url, api_model, request.form.get('survey_api_key'))
    if api_url and api_model and not api_key:
        provider = ai_provider_key_for_model(api_url, api_model) or 'custom'
        provider_label = {'gemini': 'Gemini', 'azure': 'ChatGPT/Azure', 'deepseek': 'DeepSeek', 'custom': 'Custom Model'}.get(provider, provider)
        return jsonify(
            {
                'ok': False,
                'error': f'当前账号尚未配置 {provider_label} API Key。',
                'detail': f'当前账号尚未配置 {provider_label} API Key。',
                'api_url': xlsx_source_test.canonical_chat_completions_url(api_url, api_model),
                'api_model': api_model,
                'provider': provider,
            }
        ), 400
    try:
        assert_token_daily_limit_available_for_api_test(current_task_owner_key(), api_url, api_model)
        result = test_survey_api_connection(api_url=api_url, api_key=api_key, api_model=api_model)
    except Exception as exc:
        error_message = str(exc) or exc.__class__.__name__
        if 'Token' in error_message:
            error_message = API_TEST_TOKEN_LIMIT_MESSAGE
            detail = API_TEST_TOKEN_LIMIT_MESSAGE
        else:
            detail = extract_api_error_detail(exc)
        if api_key:
            detail = detail.replace(api_key, '[redacted]')
            error_message = error_message.replace(api_key, '[redacted]')
        return jsonify(
            {
                'ok': False,
                'error': error_message,
                'detail': detail,
                'api_url': xlsx_source_test.canonical_chat_completions_url(api_url, api_model),
                'api_model': api_model,
                'provider': normalize_token_provider_key(api_url, api_model),
            }
        ), 400
    provider = normalize_token_provider_key(result['api_url'], result['api_model'])
    if provider and api_key:
        try:
            provider_keys = read_current_user_provider_api_keys()
            provider_keys[provider] = api_key
            persist_current_user_provider_api_keys(provider_keys)
        except Exception:
            pass
    return jsonify(
        {
            'ok': True,
            'message': '模型组连接成功。' if len(result.get('checked_models', [])) > 1 else 'API 测试成功。',
            'checked_models': result.get('checked_models', [result['api_model']]),
            'api_url': result['api_url'],
            'api_model': result['api_model'],
            'provider': provider,
            'elapsed_ms': result['elapsed_ms'],
            'payload': result['payload'],
        }
    )

@app.route('/run/source-manager', methods=['POST'])
def run_source_manager():
    country_code = normalize_country_request(request.form.get('country_code'))
    try:
        argv, source_state = build_source_manager_argv(request.form)
    except Exception as exc:
        source_state = build_source_manager_state(
            {
                'source_action': request.form.get('source_action', 'list'),
                'sm_side': (request.form.get('sm_side') or '').strip(),
                'sm_platform_text': (request.form.get('sm_platform_text') or '').strip(),
                'sm_url_text': (request.form.get('sm_url_text') or '').strip(),
                'sm_platform_select': (request.form.get('sm_platform_select') or '').strip(),
                'sm_url_select': (request.form.get('sm_url_select') or '').strip(),
                'show_inactive': bool(request.form.get('show_inactive')),
                'skip_api': bool(request.form.get('skip_api')),
                'force_api': bool(request.form.get('force_api')),
                'api_url': (request.form.get('api_url') or '').strip(),
                'api_key': (request.form.get('api_key') or '').strip(),
                'api_model': (request.form.get('api_model') or '').strip(),
            }
        )
        remember_view_state(
            result={'exit_code': 1, 'output': str(exc)},
            active_tab='sources',
            country_code=country_code,
            source_state=source_state,
        )
        return redirect(url_for('developer'))
    persist_app_settings(country_code=country_code, source_state=source_state)
    result = run_cli(source_manager.main, argv)
    remember_view_state(
        result=result,
        active_tab='sources',
        country_code=country_code,
        source_state=source_state,
    )
    return redirect(url_for('developer'))


@app.route('/api/jobs/<job_id>', methods=['GET'])
def api_job_status(job_id: str):
    job = load_persisted_job(job_id)
    if not job or (current_user_role() != 'admin' and not task_owner_matches_recipient(job,current_task_owner_key())):
        return jsonify({'error': 'job_not_found'}), 404
    return jsonify(job_status_payload(job))


@app.route('/api/result-library', methods=['GET'])
def api_result_library():
    return jsonify({'ok': True, 'rows': build_result_library_rows(owner_key=result_library_owner_scope())})


@app.route('/tasks/<task_id>/result', methods=['GET'])
def task_result_page(task_id: str):
    normalized_task_id = news_crawler.clean_text(task_id)
    task = load_persisted_job(normalized_task_id)
    if not isinstance(task, dict) or (current_user_role() != 'admin' and not task_owner_matches_recipient(task,current_task_owner_key())):
        return redirect(url_for('index', task_error='not_found') + '#user-home-section')
    country_code = normalize_country_request(task.get('country_code') or DEFAULT_COUNTRY_CODE)
    return redirect(url_for('index', country_code=country_code, task_id=normalized_task_id, view='result'))


@app.route('/task/running', methods=['GET'])
def task_running_page():
    normalized_task_id = news_crawler.clean_text(request.args.get('task_id'))
    if not normalized_task_id:
        return redirect(url_for('index', task_error='not_found') + '#user-home-section')
    task = dict(load_persisted_job(normalized_task_id) or {})
    if not task or (current_user_role() != 'admin' and not task_owner_matches_recipient(task,current_task_owner_key())):
        return redirect(url_for('index', task_error='not_found') + '#user-home-section')
    country_code = normalize_country_request(task.get('country_code') or request.args.get('country_code') or DEFAULT_COUNTRY_CODE)
    return redirect(url_for('index', country_code=country_code, task_id=normalized_task_id, view='running') + '#user-create-running-section')


@app.route('/tasks/<task_id>/failure', methods=['GET'])
def task_failure_detail_page(task_id: str):
    normalized_task_id = news_crawler.clean_text(task_id)
    task = dict(load_persisted_job(normalized_task_id) or {})
    if not normalized_task_id or not task or not task_owner_matches_recipient(task, current_task_owner_key()):
        return redirect(url_for('index', task_error='not_found') + '#user-home-section')
    country_code = normalize_country_request(task.get('country_code') or DEFAULT_COUNTRY_CODE)
    status = news_crawler.clean_text(task.get('status')).lower()
    view = 'failure' if status in {'failed', 'failure', 'error'} else 'result'
    return redirect(url_for('index', country_code=country_code, task_id=normalized_task_id, view=view, panel='failure') + '#user-home-section')


def path_is_within_allowed_output_dir(path: Path) -> bool:
    target = path.resolve()
    allowed_roots = [root.resolve() for root in iter_output_dirs()]
    return any(target != root and target.is_relative_to(root) for root in allowed_roots)


def output_dir_for_article_source(article_source: str, country_code: str = DEFAULT_COUNTRY_CODE) -> Path | None:
    if not article_source or is_db_article_source(article_source):
        return None
    try:
        csv_path = resolve_article_csv_path(article_source, country_code=country_code).resolve()
    except Exception:
        return None
    if not csv_path.exists() or not csv_path.is_file():
        return None
    output_dir = csv_path.parent
    return output_dir if path_is_within_allowed_output_dir(output_dir) else None


def output_dirs_for_task_delete(task_id: str, task: dict[str, Any] | None = None) -> list[Path]:
    normalized_task_id = news_crawler.clean_text(task_id)
    task_payload = task if isinstance(task, dict) else {}
    country_code = normalize_country_request(task_payload.get('country_code') or DEFAULT_COUNTRY_CODE)
    paths: list[Path] = []

    article_source_dir = output_dir_for_article_source(news_crawler.clean_text(task_payload.get('article_source')), country_code)
    if article_source_dir:
        paths.append(article_source_dir)

    if normalized_task_id and not paths:
        try:
            for row in list_recent_output_dirs(limit=100000, country_code=None):
                output_path = Path(str(row.get('path') or '')).resolve()
                if not output_path.exists() or not output_path.is_dir() or not path_is_within_allowed_output_dir(output_path):
                    continue
                metadata = read_output_dir_metadata(output_path)
                metadata_task_id = news_crawler.clean_text(metadata.get('task_id'))
                if metadata_task_id == normalized_task_id:
                    paths.append(output_path)
        except Exception:
            pass

    deduped: list[Path] = []
    seen: set[str] = set()
    for path in paths:
        meta = read_output_dir_metadata(path)
        if has_request_context() and not account_scope.owns(meta,current_task_owner_key()):
            continue
        if meta.get('task_id') and meta['task_id']!=normalized_task_id:
            continue
        key = str(path.resolve())
        if key in seen:
            continue
        seen.add(key)
        deduped.append(path.resolve())
    return deduped


def delete_output_dirs(paths: list[Path]) -> tuple[int, list[str]]:
    deleted = 0
    errors: list[str] = []
    for target in paths:
        resolved = target.resolve()
        if not path_is_within_allowed_output_dir(resolved):
            errors.append(f'{resolved}: 无权删除该任务目录')
            continue
        if not resolved.exists():
            continue
        if not resolved.is_dir():
            errors.append(f'{resolved}: 不是任务目录')
            continue
        try:
            shutil.rmtree(resolved)
            deleted += 1
        except Exception as exc:
            errors.append(f'{resolved}: {exc}')
    return deleted, errors


def delete_generated_exports_for_task(task_id: str, country_code: str = '') -> int:
    normalized_task_id = news_crawler.clean_text(task_id)
    if not normalized_task_id:
        return 0
    deleted = 0
    normalized_country = normalize_country_request(country_code or DEFAULT_COUNTRY_CODE)
    for directory, kind in ((BRIEFING_TABLE_OUTPUT_DIR, 'briefing'), (NEWS_SUMMARY_OUTPUT_DIR, 'summary')):
        try:
            candidates = list(directory.glob('*'))
        except Exception:
            candidates = []
        for path in candidates:
            if not path.is_file():
                continue
            if not account_scope.owned_task_file(path.name,normalized_task_id,current_task_owner_key()):
                continue
            try:
                path.unlink()
                deleted += 1
            except FileNotFoundError:
                pass
    return deleted


@app.route('/api/tasks/<task_id>/rebuild-exports', methods=['POST'])
def api_rebuild_task_exports(task_id: str):
    normalized_task_id = news_crawler.clean_text(task_id)
    task = load_persisted_job(normalized_task_id)
    if not isinstance(task, dict):
        return jsonify({'ok': False, 'error': '任务不存在或已被删除。'}), 404
    if current_user_role() != 'admin' and not task_owner_matches_recipient(task, current_task_owner_key()):
        return jsonify({'ok': False, 'error': '无权操作这个任务。'}), 403
    started, error = start_failed_job_export_rebuild(normalized_task_id)
    if not started:
        return jsonify({'ok': False, 'error': error}), 400
    return jsonify({'ok': True, 'task_id': normalized_task_id})


@app.post('/api/jobs/<job_id>/cancel')
def api_cancel_job(job_id: str):
    job = load_persisted_job(job_id)
    if not job or not task_owner_matches_recipient(job, current_task_owner_key()):
        return jsonify({'ok': False, 'error': '任务不存在或不属于当前账号。'}), 404
    if job.get('status') not in {'running', 'queued'}:
        return jsonify({'ok': True, 'status': job.get('status')})
    run_id = str(job.get('active_run_id') or job.get('run_id') or job_id)
    stopped = {
        **job, 'status': 'cancelled', 'finished_at': time.time(),
        'active_sites': 0, 'progress_message': '抓取已停止，任务记录和已保存的文件已保留。',
    }
    with JOB_STORE_LOCK:
        if db_store.save_web_job(stopped, cancel_active_run=run_id):
            JOB_STORE[job_id] = stopped
            status = 'cancelled'
        else:
            status = (db_store.load_web_job(job_id) or {}).get('status', 'missing')
    clear_dashboard_stat_cache()
    return jsonify({'ok': True, 'status': status})


@app.route('/api/tasks/delete', methods=['POST'])
def api_delete_task_row():
    delete_kind = (request.form.get('kind') or '').strip()
    delete_id = (request.form.get('id') or '').strip()
    if not delete_kind or not delete_id:
        return jsonify({'ok': False, 'error': '缺少要删除的任务信息。'}), 400
    if delete_kind == 'job':
        task = load_persisted_job(delete_id)
        if not task or not task_owner_matches_recipient(task,current_task_owner_key()):
            return jsonify(ok=False,error='任务不属于当前账号或已删除。'),404
        existed = delete_persisted_job(delete_id)
        # Token usage records are a billing/quota ledger. Task deletion never refunds or deletes them.
        output_paths = output_dirs_for_task_delete(delete_id, task if isinstance(task, dict) else {})
        deleted_exports = delete_generated_exports_for_task(
            delete_id,
            normalize_country_request((task or {}).get('country_code') if isinstance(task, dict) else DEFAULT_COUNTRY_CODE),
        )
        deleted_outputs, delete_errors = delete_output_dirs(output_paths)
        if delete_errors:
            return jsonify({'ok': False, 'error': '；'.join(delete_errors), 'deleted_outputs': deleted_outputs, 'deleted_exports': deleted_exports}), 500
        config_version = bump_current_user_config_version()
        if not existed:
            return jsonify({'ok': True, 'deleted': False, 'cancelled': True, 'deleted_outputs': deleted_outputs, 'deleted_exports': deleted_exports, 'config_version': config_version})
        return jsonify({'ok': True, 'deleted_outputs': deleted_outputs, 'deleted_exports': deleted_exports, 'config_version': config_version})
    if delete_kind == 'draft':
        with APP_SETTINGS_RW_LOCK:
            if delete_draft_task_by_id(delete_id):
                return jsonify({'ok': True, 'config_version': current_user_config_version()})
        return jsonify({'ok': False, 'error': '草稿不存在或已被删除。'}), 404
    if delete_kind == 'output':
        target = Path(delete_id).resolve()
        if not path_is_within_allowed_output_dir(target):
            return jsonify({'ok': False, 'error': '无权删除该任务目录。'}), 400
        if not target.exists() or not target.is_dir():
            return jsonify({'ok': False, 'error': '任务目录不存在或已被删除。'}), 404
        metadata = read_output_dir_metadata(target)
        if not account_scope.owns(metadata,current_task_owner_key()):
            return jsonify(ok=False,error='未找到本账号的任务目录。'),404
        metadata_task_id = news_crawler.clean_text(metadata.get('task_id'))
        metadata_country = normalize_country_request(metadata.get('country_code') or DEFAULT_COUNTRY_CODE)
        deleted_job = False
        if metadata_task_id:
            task = load_persisted_job(metadata_task_id)
            if not isinstance(task, dict) or task_owner_matches_recipient(task, current_task_owner_key()):
                deleted_job = delete_persisted_job(metadata_task_id)
        deleted_exports = delete_generated_exports_for_task(metadata_task_id, metadata_country) if metadata_task_id else 0
        try:
            shutil.rmtree(target)
        except Exception as exc:
            return jsonify({'ok': False, 'error': f'删除任务失败：{exc}'}), 500
        return jsonify({
            'ok': True,
            'deleted_outputs': 1,
            'deleted_exports': deleted_exports,
            'deleted_job': deleted_job,
            'config_version': bump_current_user_config_version(),
        })
    return jsonify({'ok': False, 'error': '无法识别的任务类型。'}), 400


@app.route('/api/article-sources', methods=['GET'])
def api_article_sources():
    country_code = normalize_country_request(request.args.get('country_code'))
    return jsonify(build_article_source_payload(country_code))


@app.route('/api/article-stars/export', methods=['GET'])
def api_export_article_stars():
    country_code = normalize_country_request(request.args.get('country_code'))
    raw_article_source = (request.args.get('article_source') or '').strip()
    selected_platform = (request.args.get('article_platform') or '').strip()
    keyword = (request.args.get('article_keyword') or '').strip()
    scoped_export_requested = bool(raw_article_source or selected_platform or keyword)
    csv_path = None if is_db_article_source(raw_article_source) else (resolve_article_csv_path(raw_article_source, country_code=country_code) if scoped_export_requested else None)
    rows = build_starred_export_rows(
        csv_path=csv_path,
        article_source=raw_article_source if is_db_article_source(raw_article_source) else '',
        selected_platform=selected_platform,
        keyword=keyword,
        country_code=country_code,
    )
    fieldnames = [
        'article_id',
        'starred_updated_at',
        'platform_label',
        'title',
        'title_original',
        'summary',
        'source_name',
        'source_url',
        'article_url',
        'published_at',
        'category',
        'survey_dimensions',
        'survey_question_ids',
        'survey_indicator_examples',
        'survey_ai_reason_raw',
        'survey_ai_reason_translated',
        'survey_filter_confidence',
        'volume_fill',
        'briefing_sentiment',
        'briefing_sentiment_reason',
        'industry_trend_flag',
        'industry_trend_category',
        'industry_trend_impact',
        'industry_trend_reason',
        'source_file',
    ]
    buffer = io.StringIO()
    buffer.write('\ufeff')
    writer = csv.DictWriter(buffer, fieldnames=fieldnames, extrasaction='ignore')
    writer.writeheader()
    writer.writerows(rows)
    filename = f"starred_articles_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
    return Response(
        buffer.getvalue(),
        mimetype='text/csv; charset=utf-8',
        headers={'Content-Disposition': f'attachment; filename="{filename}"'},
    )


@app.route('/api/mapping-template/download', methods=['GET'])
def api_download_mapping_template():
    country_code = normalize_country_request(request.args.get('country_code'))
    preset_type = normalize_brand_preset_type(request.args.get('preset_type') or request.args.get('brand_preset'))
    mapping_config = read_task_mapping_config_for_request(country_code) or default_task_mapping_config(country_code, preset_type=preset_type)
    output = build_full_mapping_template_excel(country_code, mapping_config=mapping_config)
    country_abbr = country_template_filename_abbr(country_code)
    return send_file(
        output,
        as_attachment=True,
        download_name=f'{country_abbr}_mapping_template.xlsx',
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )


@app.route('/api/create-task/preset-defaults-all', methods=['GET'])
def api_create_task_preset_defaults_all():
    # 首页只带平台列表；各国各预设的映射默认值由页面空闲时一次取回
    return jsonify({'ok': True, 'defaults': create_task_country_preset_defaults_payload()})


@app.route('/api/create-task/preset-defaults', methods=['GET'])
def api_create_task_preset_defaults():
    country_code = normalize_country_request(request.args.get('country_code'))
    preset_type = normalize_brand_preset_type(request.args.get('preset_type') or request.args.get('brand_preset'))
    mapping_config = default_task_mapping_config(country_code, preset_type=preset_type)
    return jsonify({
        'ok': True,
        'country_code': country_code,
        'preset_type': preset_type,
        'platforms': default_platform_options_for_preset(country_code, preset_type),
        'mapping_config': deepcopy(mapping_config),
        'mapping_visual_state': build_survey_mapping_visual_state(country_code, mapping_config=mapping_config),
    })


@app.route('/api/mapping-template/reset', methods=['POST'])
def api_reset_mapping_template():
    country_code = normalize_country_request(request.form.get('country_code'))
    reset_mapping_configuration(country_code)
    return jsonify({'ok': True, 'config_version': current_user_config_version()})


@app.route('/api/mapping-indicators/delete', methods=['POST'])
def api_delete_mapping_indicator():
    country_code = normalize_country_request(request.form.get('country_code'))
    task_mapping_config = read_task_mapping_config_for_request(country_code, form=request.form)
    question_id = xlsx_source_test.normalize_question_id(request.form.get('question_id') or '')
    dimension = xlsx_source_test.normalize_survey_dimension(request.form.get('dimension') or '')
    text = xlsx_source_test.clean_text(request.form.get('text') or '')
    if not text:
        return jsonify({'ok': False, 'error': '缺少要删除的题号或二级指标。'}), 400

    question_key = question_id.lower()
    text_key = text.strip().lower()
    dimension_key = dimension.strip().lower()
    records = current_task_mapping_records(country_code, task_mapping_config)
    kept_records: list[dict[str, str]] = []
    removed_extra_count = 0
    for record in records:
        record_question_id = xlsx_source_test.normalize_question_id(record.get('question_id') or '')
        record_text = xlsx_source_test.clean_text(record.get('text') or '')
        record_dimension = xlsx_source_test.normalize_survey_dimension(record.get('dimension') or '')
        matches_question = bool(question_key and record_question_id.lower() == question_key)
        matches_text = bool(
            text_key
            and record_text.strip().lower() == text_key
            and (not dimension_key or record_dimension.strip().lower() == dimension_key)
        )
        if matches_question or matches_text:
            removed_extra_count += 1
            continue
        kept_records.append(record)
    if task_mapping_config is not None:
        disabled_ids = {
            value for value in (task_mapping_config.get('disabled_survey_question_ids') or [])
            if value
        }
        if question_key:
            disabled_ids.add(question_key)
        next_config = task_mapping_config_from_records(
            country_code,
            kept_records,
            disabled_ids,
            task_mapping_config.get('custom_mapping_dimensions') or [],
        )
        return jsonify({
            'ok': True,
            'country_code': country_code,
            'question_id': question_id,
            'removed_extra_count': removed_extra_count,
            'config_version': current_user_config_version(),
            'task_mapping_config': next_config,
        })

    if removed_extra_count:
        write_extra_mapping_records(country_code, kept_records)

    disabled_ids = disabled_survey_question_ids(country_code)
    if question_key:
        disabled_ids.add(question_key)
    save_disabled_survey_question_ids(country_code, disabled_ids)
    return jsonify({
        'ok': True,
        'country_code': country_code,
        'question_id': question_id,
        'removed_extra_count': removed_extra_count,
        'config_version': current_user_config_version(),
    })


@app.route('/api/mapping-indicators/update', methods=['POST'])
def api_update_mapping_indicator():
    country_code = normalize_country_request(request.form.get('country_code'))
    task_mapping_config = read_task_mapping_config_for_request(country_code, form=request.form)
    original_question_id = xlsx_source_test.normalize_question_id(request.form.get('original_question_id') or '')
    original_text = xlsx_source_test.clean_text(request.form.get('original_text') or '')
    question_id = xlsx_source_test.normalize_question_id(request.form.get('question_id') or '')
    text = xlsx_source_test.clean_text(request.form.get('text') or '')
    dimension = xlsx_source_test.normalize_survey_dimension(request.form.get('dimension') or '')
    if not original_question_id and not original_text:
        return jsonify({'ok': False, 'error': '保存映射失败'}), 400
    if not text:
        return jsonify({'ok': False, 'error': '请填写题号或二级指标。'}), 400

    all_indicators = load_effective_survey_indicators(country_code, mapping_config=task_mapping_config) if task_mapping_config else load_all_survey_indicators(country_code)
    original_indicator = next(
        (
            item for item in all_indicators
            if (
                original_question_id
                and xlsx_source_test.normalize_question_id(getattr(item, 'question_id', '') or '').lower() == original_question_id.lower()
            ) or (
                original_text
                and xlsx_source_test.clean_text(getattr(item, 'prompt_en', '') or getattr(item, 'prompt_zh', '') or '').strip().lower() == original_text.strip().lower()
            )
        ),
        None,
    )
    if not dimension and original_indicator:
        dimension = xlsx_source_test.normalize_survey_dimension(getattr(original_indicator, 'dimension', '') or '')
    if False and not dimension:
        return jsonify({'ok': False, 'error': '缺少一级指标。'}), 400

    target_key = question_id.lower()
    original_key = original_question_id.lower()
    if target_key:
        for item in all_indicators:
            item_key = xlsx_source_test.normalize_question_id(getattr(item, 'question_id', '') or '').lower()
            if item_key == target_key and item_key != original_key:
                return jsonify({'ok': False, 'error': '该题号已存在。'}), 400

    original_text_key = original_text.strip().lower()
    dimension_key = dimension.strip().lower()

    def is_replaced_extra_record(record: dict[str, str]) -> bool:
        record_question_key = xlsx_source_test.normalize_question_id(record.get('question_id') or '').lower()
        if original_key and record_question_key == original_key:
            return True
        if target_key and record_question_key == target_key:
            return True
        return bool(
            original_text_key
            and xlsx_source_test.clean_text(record.get('text') or '').strip().lower() == original_text_key
            and xlsx_source_test.normalize_survey_dimension(record.get('dimension') or '').strip().lower() == dimension_key
        )

    records = [
        record for record in current_task_mapping_records(country_code, task_mapping_config)
        if not is_replaced_extra_record(record)
    ]
    record = {'dimension': dimension, 'question_id': question_id, 'text': text, 'source': 'edited'}
    records.append(record)
    if task_mapping_config is not None:
        disabled_ids = {
            value for value in (task_mapping_config.get('disabled_survey_question_ids') or [])
            if value
        }
        if target_key:
            disabled_ids.discard(target_key)
        if original_key and target_key != original_key:
            disabled_ids.add(original_key)
        next_config = task_mapping_config_from_records(
            country_code,
            records,
            disabled_ids,
            task_mapping_config.get('custom_mapping_dimensions') or [],
        )
        return jsonify({
            'ok': True,
            'country_code': country_code,
            'config_version': current_user_config_version(),
            'task_mapping_config': next_config,
            'item': {
                **record,
                'parts': mapping_indicator_text_parts(text),
                'is_extra': True,
            },
        })

    write_extra_mapping_records(country_code, records)

    disabled_ids = disabled_survey_question_ids(country_code)
    if target_key:
        disabled_ids.discard(target_key)
    if original_key and target_key != original_key:
        disabled_ids.add(original_key)
    save_disabled_survey_question_ids(country_code, disabled_ids)
    return jsonify({
        'ok': True,
        'country_code': country_code,
        'config_version': current_user_config_version(),
        'item': {
            **record,
            'parts': mapping_indicator_text_parts(text),
            'is_extra': True,
        },
    })


@app.route('/api/mapping-indicators/add', methods=['POST'])
def api_add_mapping_indicator():
    country_code = normalize_country_request(request.form.get('country_code'))
    task_mapping_config = read_task_mapping_config_for_request(country_code, form=request.form)
    dimension = xlsx_source_test.normalize_survey_dimension(request.form.get('dimension') or '')
    question_id = xlsx_source_test.normalize_question_id(request.form.get('question_id') or '')
    text = xlsx_source_test.clean_text(request.form.get('text') or '')
    after_question_id = xlsx_source_test.normalize_question_id(request.form.get('after_question_id') or '')
    after_dimension = xlsx_source_test.normalize_survey_dimension(request.form.get('after_dimension') or '')
    if False and not dimension:
        return jsonify({'ok': False, 'error': '缺少一级指标。'}), 400
    if not text:
        return jsonify({'ok': False, 'error': '请填写题号或二级指标内容。'}), 400
    existing_records = current_task_mapping_records(country_code, task_mapping_config)
    existing_texts = {record['text'].strip().lower() for record in existing_records if record.get('text')}
    if text and text.strip().lower() in existing_texts:
        return jsonify({'ok': False, 'error': '该二级指标已存在。'}), 400
    existing_ids = {
        xlsx_source_test.normalize_question_id(getattr(item, 'question_id', '') or '').lower()
        for item in (load_effective_survey_indicators(country_code, mapping_config=task_mapping_config) if task_mapping_config else load_all_survey_indicators(country_code))
    }
    existing_ids.update({value for value in (task_mapping_config.get('disabled_survey_question_ids') or []) if value} if task_mapping_config else disabled_survey_question_ids(country_code))
    if question_id and question_id.lower() in existing_ids:
        return jsonify({'ok': False, 'error': '该题号已存在。'}), 400
    record = {'dimension': dimension, 'question_id': question_id, 'text': text, 'source': 'single'}
    if after_question_id:
        record['after_question_id'] = after_question_id
    if after_dimension:
        record['after_dimension'] = after_dimension
    existing_records.append(record)
    if task_mapping_config is not None:
        disabled_ids = {
            value for value in (task_mapping_config.get('disabled_survey_question_ids') or [])
            if value
        }
        if question_id:
            disabled_ids.discard(question_id.lower())
        next_dimensions = list(task_mapping_config.get('custom_mapping_dimensions') or [])
        if dimension and dimension not in next_dimensions:
            next_dimensions.append(dimension)
        next_config = task_mapping_config_from_records(country_code, existing_records, disabled_ids, next_dimensions)
        return jsonify({
            'ok': True,
            'country_code': country_code,
            'config_version': current_user_config_version(),
            'task_mapping_config': next_config,
            'item': {
                **record,
                'parts': mapping_indicator_text_parts(text),
                'is_extra': True,
            },
        })

    write_extra_mapping_records(country_code, existing_records)
    disabled_ids = disabled_survey_question_ids(country_code)
    if question_id:
        disabled_ids.discard(question_id.lower())
    save_disabled_survey_question_ids(country_code, disabled_ids)
    return jsonify({
        'ok': True,
        'country_code': country_code,
        'config_version': current_user_config_version(),
        'item': {
            **record,
            'parts': mapping_indicator_text_parts(text),
            'is_extra': True,
        },
    })


@app.route('/api/mapping-template/upload', methods=['POST'])
def api_upload_mapping_template():
    country_code = normalize_country_request(request.form.get('country_code'))
    task_mapping_config = read_task_mapping_config_for_request(country_code, form=request.form)
    uploaded_file = request.files.get('extra_mapping_file')
    if not uploaded_file or not uploaded_file.filename:
        return jsonify({'ok': False, 'error': '请先选择要上传的 Excel 模板文件。'}), 400
    if Path(uploaded_file.filename).suffix.lower() not in {'.xlsx', '.xlsm', '.xltx', '.xltm'}:
        return jsonify({'ok': False, 'error': '请上传 .xlsx 格式的 Excel 模板文件。'}), 400

    try:
        uploaded_records = parse_full_mapping_template_upload(uploaded_file)
        if not uploaded_records:
            return jsonify({'ok': False, 'error': 'Excel 模板中没有可导入的映射配置。'}), 400
        mapping_config = task_mapping_config_from_complete_records(country_code, uploaded_records)
        uploaded_filename = Path(uploaded_file.filename).name
        mapping_updated_at = datetime.now().isoformat(timespec='seconds')
        return jsonify({
            'ok': True,
            'items': uploaded_records,
            'count': len(uploaded_records),
            'config_version': current_user_config_version(),
            'task_mapping_config': mapping_config,
            'mapping_source': 'uploaded',
            'uploaded_mapping_filename': uploaded_filename,
            'mapping_updated_at': mapping_updated_at,
            'mapping_visual_state': build_survey_mapping_visual_state(country_code, mapping_config=mapping_config),
        })
    except Exception as exc:
        return jsonify({'ok': False, 'error': f'读取 Excel 模板失败：{exc}'}), 400


@app.route('/api/articles/briefing-table', methods=['POST'])
def api_generate_article_briefing_table():
    country_code = normalize_country_request(request.form.get('country_code'))
    raw_article_source = (request.form.get('article_source') or '').strip()
    selected_platform = (request.form.get('article_platform') or '').strip()
    keyword = (request.form.get('article_keyword') or '').strip()
    raw_star_filter = (request.form.get('article_starred_only') or '').strip().lower()
    star_filter = raw_star_filter if raw_star_filter in {'starred', 'unstarred'} else ''

    try:
        if is_db_article_source(raw_article_source):
            rows, _, _, _, _ = load_article_rows_from_db_source(
                raw_article_source,
                selected_platform=selected_platform,
                keyword=keyword,
                star_filter=star_filter,
                limit=None,
                hydrate_remote_summary=False,
            )
        else:
            csv_path = resolve_article_csv_path(raw_article_source, country_code=country_code)
            rows, _, _, _, _ = load_article_rows(
                csv_path,
                selected_platform=selected_platform,
                keyword=keyword,
                star_filter=star_filter,
                limit=None,
                hydrate_remote_summary=False,
            )
        rows = filter_rows_by_selected_article_ids(rows, request.form)
        forced_article_urls = forced_article_urls_from_rows_and_form(rows, request.form)
        matching_rows = len(rows)
        if not rows:
            return jsonify({'ok': False, 'error': '当前筛选条件下没有新闻可生成资讯表。'}), 400

        api_settings = survey_api_settings_for_request(country_code, request.form)
        missing_fields = [key for key in SURVEY_API_SETTING_FIELDS if not str(api_settings.get(key) or '').strip()]
        if missing_fields:
            return jsonify({'ok': False, 'error': '请先选择 AI 模型并保存对应 API Key，再生成资讯表。'}), 400

        raw_briefing_url = str(api_settings.get('survey_api_url') or '')
        raw_briefing_model = str(api_settings.get('survey_api_model') or '')
        excel_model = xlsx_source_test.resolve_flagship_excel_model(raw_briefing_url, raw_briefing_model)
        xlsx_source_test._FALLBACK_API_MODEL_CONTEXT.set('')
        api_settings = {
            **api_settings,
            'survey_api_model': excel_model,
            'survey_api_url': xlsx_source_test.canonical_chat_completions_url(raw_briefing_url, excel_model) if raw_briefing_url else raw_briefing_url,
        }

        ai_stats: dict[str, int] = {}
        output_path = build_article_briefing_table(rows, country_code=country_code, api_settings=api_settings, ai_stats=ai_stats)
        if not output_path.exists() or output_path.stat().st_size <= 0:
            return jsonify({'ok': False, 'error': '资讯表生成失败：后台未生成有效文件。'}), 500
    except ValueError as exc:
        return jsonify({'ok': False, 'error': str(exc) or exc.__class__.__name__}), 400
    except Exception as exc:
        detail = extract_api_error_detail(exc)
        message = str(exc) or exc.__class__.__name__
        if detail and detail not in message:
            message = f'{message}: {detail}'
        return jsonify({'ok': False, 'error': message, 'detail': traceback.format_exc()}), 500

    account_scope.register_exports(current_task_owner_key(),output_path)
    data = output_path.read_bytes()
    download_model = ai_model_display_name(api_settings.get('survey_api_model') or api_settings.get('api_model') or '')
    download_name = generated_download_name_for_values('briefing', country_code, download_model)
    return Response(
        data,
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        headers={
            'Content-Disposition': f"attachment; filename*=UTF-8''{quote(download_name)}",
            'X-Article-Matching-Rows': str(matching_rows),
            'X-Briefing-AI-Batch-Count': str(int(ai_stats.get('batch_count', 0) or 0)),
            'X-Briefing-AI-Failed-Batch-Count': str(int(ai_stats.get('failed_batch_count', 0) or 0)),
            'X-Briefing-AI-Failed-Row-Count': str(int(ai_stats.get('failed_row_count', 0) or 0)),
            'X-Briefing-AI-Completed-Row-Count': str(int(ai_stats.get('ai_completed_row_count', 0) or 0)),
        },
    )


def clean_download_filename_part(value: Any, fallback: str = '') -> str:
    text = news_crawler.clean_text(value) or fallback
    text = re.sub(r'[\\/:*?"<>|\r\n\t]+', ' ', text)
    text = re.sub(r'\s+', ' ', text).strip(' .')
    return text or fallback


def generated_download_name_for_values(kind: str, country_code: str, model_label: str) -> str:
    prefix = 'briefing_table' if kind == 'briefing' else 'news_summary'
    suffix = '.xlsx' if kind == 'briefing' else '.docx'
    normalized_country = normalize_country_request(country_code or DEFAULT_COUNTRY_CODE)
    safe_model = clean_download_filename_part(model_label, '未指定模型')
    download_time = datetime.now().strftime('%Y%m%d_%H%M%S')
    return f'{prefix}_{normalized_country}_{download_time}_{safe_model}{suffix}'


def generated_export_country_from_filename(filename: str, prefix: str) -> str:
    stem = Path(filename or '').stem
    match = re.match(rf'^{re.escape(prefix)}(.+?)_\d{{8}}_\d{{6}}$', stem)
    return normalize_country_request(match.group(1) if match else '')


def metadata_for_generated_export(filename: str, kind: str) -> dict[str, Any]:
    prefix = 'briefing_table_' if kind == 'briefing' else 'news_summary_'
    country_code = generated_export_country_from_filename(filename, prefix)
    directory = BRIEFING_TABLE_OUTPUT_DIR if kind == 'briefing' else NEWS_SUMMARY_OUTPUT_DIR
    generated_path = directory / Path(filename).name
    try:
        generated_mtime = generated_path.stat().st_mtime if generated_path.exists() else 0
    except OSError:
        generated_mtime = 0
    best: tuple[float, dict[str, Any]] | None = None
    for row in list_recent_output_dirs(limit=120, country_code=country_code or None):
        output_path = Path(str(row.get('path') or ''))
        metadata = read_output_metadata_for_file(output_path / 'after.csv')
        if account_scope.owner_filter() and not account_scope.owns(metadata,account_scope.owner_filter()):
            continue
        row_country = normalize_country_request(metadata.get('country_code') or country_code)
        if country_code and row_country != country_code:
            continue
        updated_at = parse_float_value(row.get('updated_at')) or 0
        distance = abs((generated_mtime or updated_at) - updated_at)
        if best is None or distance < best[0]:
            best = (distance, metadata)
    return dict(best[1]) if best else {}


def generated_download_name(filename: str, kind: str, task_id: str = '') -> str:
    prefix = 'briefing_table' if kind == 'briefing' else 'news_summary'
    task_context: dict[str, Any] = {}
    normalized_task_id = news_crawler.clean_text(task_id)
    if normalized_task_id:
        task_context = dict(load_persisted_job(normalized_task_id) or {})
    if account_scope.owner_filter() and not account_scope.owns(task_context,account_scope.owner_filter()):
        task_context = {}
    if task_context:
        execution_info = task_context.get('execution_info') if isinstance(task_context.get('execution_info'), dict) else task_execution_info(task_context)
        form_state = task_context.get('form_state') if isinstance(task_context.get('form_state'), dict) else {}
        country_code = normalize_country_request(task_context.get('country_code') or generated_export_country_from_filename(filename, f'{prefix}_') or DEFAULT_COUNTRY_CODE)
        api_url = news_crawler.clean_text(execution_info.get('api_url') or form_state.get('survey_api_url') or task_context.get('survey_api_url'))
        model_value = news_crawler.clean_text(execution_info.get('model') or task_context.get('ai_model'))
        resolved_model = (
            xlsx_source_test.resolve_flagship_excel_model(api_url, model_value)
            if kind == 'briefing'
            else xlsx_source_test.resolve_word_summary_model(api_url, model_value)
        )
        if resolved_model and resolved_model != model_value:
            model_label = ai_model_display_name(resolved_model)
        else:
            model_label = (
                news_crawler.clean_text(execution_info.get('model_label'))
                or news_crawler.clean_text(task_context.get('ai_model_label'))
                or ai_model_display_name(model_value)
            )
        return generated_download_name_for_values(kind, country_code, model_label)
    metadata = metadata_for_generated_export(filename, kind)
    country_code = (
        normalize_country_request(metadata.get('country_code'))
        or generated_export_country_from_filename(filename, f'{prefix}_')
        or DEFAULT_COUNTRY_CODE
    )
    execution_info = metadata.get('execution_info') if isinstance(metadata.get('execution_info'), dict) else {}
    api_url = news_crawler.clean_text(execution_info.get('api_url') or metadata.get('survey_api_url') or metadata.get('api_url'))
    model_value = news_crawler.clean_text(execution_info.get('model') or metadata.get('ai_model') or metadata.get('survey_api_model') or metadata.get('api_model'))
    resolved_model = (
        xlsx_source_test.resolve_flagship_excel_model(api_url, model_value)
        if kind == 'briefing'
        else xlsx_source_test.resolve_word_summary_model(api_url, model_value)
    )
    if resolved_model and resolved_model != model_value:
        model_label = ai_model_display_name(resolved_model)
    else:
        model_label = (
            news_crawler.clean_text(execution_info.get('model_label'))
            or news_crawler.clean_text(metadata.get('ai_model_label'))
            or ai_model_display_name(model_value)
        )
    return generated_download_name_for_values(kind, country_code, model_label)


@app.route('/api/articles/briefing-table/download/<path:filename>', methods=['GET'])
def api_download_generated_briefing_table(filename: str):
    safe_name = Path(filename or '').name
    if not safe_name or safe_name != filename or Path(safe_name).suffix.lower() != '.xlsx':
        return jsonify({'ok': False, 'error': '无效的下载文件名。'}), 400
    path = (BRIEFING_TABLE_OUTPUT_DIR / safe_name).resolve()
    allowed_dir = BRIEFING_TABLE_OUTPUT_DIR.resolve()
    if (allowed_dir not in path.parents or not path.is_file()
            or not account_scope.can_download(path.name,request.args.get('task_id',''))):
        return jsonify({'ok': False, 'error': '文件不存在或不可下载。'}), 404
    return send_file(
        path,
        as_attachment=True,
        download_name=generated_download_name(path.name, 'briefing', request.args.get('task_id') or ''),
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )


@app.route('/api/articles/news-summary', methods=['POST'])
def api_generate_article_news_summary():
    country_code = normalize_country_request(request.form.get('country_code'))
    raw_article_source = (request.form.get('article_source') or '').strip()
    selected_platform = (request.form.get('article_platform') or '').strip()
    keyword = (request.form.get('article_keyword') or '').strip()
    raw_star_filter = (request.form.get('article_starred_only') or '').strip().lower()
    star_filter = raw_star_filter if raw_star_filter in {'starred', 'unstarred'} else ''

    try:
        if is_db_article_source(raw_article_source):
            rows, _, _, _, _ = load_article_rows_from_db_source(
                raw_article_source,
                selected_platform=selected_platform,
                keyword=keyword,
                star_filter=star_filter,
                limit=None,
                hydrate_remote_summary=False,
            )
        else:
            csv_path = resolve_article_csv_path(raw_article_source, country_code=country_code)
            rows, _, _, _, _ = load_article_rows(
                csv_path,
                selected_platform=selected_platform,
                keyword=keyword,
                star_filter=star_filter,
                limit=None,
                hydrate_remote_summary=False,
            )
        rows = filter_rows_by_selected_article_ids(rows, request.form)
        forced_article_urls = forced_article_urls_from_rows_and_form(rows, request.form)
        matching_rows = len(rows)
        if not rows:
            return jsonify({'ok': False, 'error': '当前筛选条件下没有新闻可生成新闻总结。'}), 400

        api_settings = survey_api_settings_for_request(country_code, request.form)
        missing_fields = [key for key in SURVEY_API_SETTING_FIELDS if not str(api_settings.get(key) or '').strip()]
        if missing_fields:
            return jsonify({'ok': False, 'error': '请先选择 AI 模型并保存对应 API Key，再生成新闻总结。'}), 400

        raw_summary_url = str(api_settings.get('survey_api_url') or '')
        raw_summary_model = str(api_settings.get('survey_api_model') or '')
        word_model = xlsx_source_test.resolve_word_summary_model(raw_summary_url, raw_summary_model)
        xlsx_source_test._FALLBACK_API_MODEL_CONTEXT.set('')
        api_settings = {
            **api_settings,
            'survey_api_model': word_model,
            'survey_api_url': xlsx_source_test.canonical_chat_completions_url(raw_summary_url, word_model) if raw_summary_url else raw_summary_url,
        }

        ai_stats: dict[str, int] = {}
        news_summary_utils.NEWS_SUMMARY_OUTPUT_DIR = NEWS_SUMMARY_OUTPUT_DIR
        result = news_summary_utils.generate_news_summary(
            rows,
            country_code=country_code,
            api_settings=api_settings,
            stats=ai_stats,
            task_form_state={
                'date_mode': request.form.get('date_mode') or '',
                'days': request.form.get('days') or '',
                'start_date': request.form.get('start_date') or '',
                'end_date': request.form.get('end_date') or '',
            },
            forced_article_urls=forced_article_urls,
        )
    except ValueError as exc:
        return jsonify({'ok': False, 'error': str(exc) or exc.__class__.__name__}), 400
    except Exception as exc:
        detail = extract_api_error_detail(exc)
        message = str(exc) or exc.__class__.__name__
        if detail and detail not in message:
            message = f'{message}: {detail}'
        return jsonify({'ok': False, 'error': message, 'detail': traceback.format_exc()}), 500

    word_output_path = getattr(result, 'word_output_path', None)
    word_filename = word_output_path.name if isinstance(word_output_path, Path) else ''
    word_download_url = url_for('api_download_generated_news_summary', filename=word_filename) if word_filename else ''
    excel_output_path = getattr(result, 'excel_output_path', None)
    excel_filename = excel_output_path.name if isinstance(excel_output_path, Path) else ''
    excel_download_url = url_for('api_download_generated_news_summary', filename=excel_filename) if excel_filename else ''
    html_output_path = getattr(result, 'html_output_path', None)
    account_scope.register_exports(current_task_owner_key(),result.output_path,word_output_path,excel_output_path,html_output_path)
    html_filename = html_output_path.name if isinstance(html_output_path, Path) else ''
    html_download_url = url_for('api_download_generated_news_summary', filename=html_filename) if html_filename else ''
    return jsonify({
        'ok': True,
        'text': result.text,
        'html': getattr(result, 'html', '') or '',
        'filename': result.output_path.name,
        'word_filename': word_filename,
        'word_download_url': word_download_url,
        'excel_filename': excel_filename,
        'excel_download_url': excel_download_url,
        'html_filename': html_filename,
        'html_download_url': html_download_url,
        'matching_rows': matching_rows,
        'stats': result.stats,
    })


@app.route('/api/articles/news-summary/download/<path:filename>', methods=['GET'])
def api_download_generated_news_summary(filename: str):
    safe_name = Path(filename or '').name
    if not safe_name or safe_name != filename or Path(safe_name).suffix.lower() not in {'.docx', '.xlsx', '.txt', '.html'}:
        return jsonify({'ok': False, 'error': '无效的下载文件名。'}), 400
    path = (NEWS_SUMMARY_OUTPUT_DIR / safe_name).resolve()
    allowed_dir = NEWS_SUMMARY_OUTPUT_DIR.resolve()
    if path.suffix.lower() == '.xlsx' and not path.exists():
        docx_path = path.with_suffix('.docx')
        txt_path = path.with_suffix('.txt')
        if (not docx_path.exists() and txt_path.is_file() and not txt_path.is_symlink()
                and not docx_path.is_symlink() and txt_path.parent==allowed_dir
                and account_scope.can_download(txt_path.name,request.args.get('task_id',''))):
            try:
                news_summary_utils.save_news_summary_word(txt_path.read_text(encoding='utf-8-sig'), docx_path)
                account_scope.register_exports(current_task_owner_key(),docx_path,task=request.args.get('task_id',''))
            except Exception:
                pass
        path = docx_path.resolve()
    if (allowed_dir not in path.parents or not path.is_file()
            or not account_scope.can_download(path.name,request.args.get('task_id',''))):
        return jsonify({'ok': False, 'error': '文件不存在或不可下载。'}), 404
    mimetype = {
        '.docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
        '.xlsx': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        '.html': 'text/html; charset=utf-8',
        '.txt': 'text/plain; charset=utf-8',
    }[path.suffix.lower()]
    download_name = generated_download_name(path.name, 'summary', request.args.get('task_id') or '') if path.suffix.lower() == '.docx' else path.name
    return send_file(path, as_attachment=True, download_name=download_name, mimetype=mimetype)

@app.route('/api/articles/manual/suggest', methods=['POST'])
def api_suggest_manual_article():
    country_code = normalize_country_request(request.form.get('country_code'))
    raw_article_source = (request.form.get('article_source') or '').strip()
    article_url = (request.form.get('article_url') or '').strip()
    platform_hint = (request.form.get('platform_hint') or request.form.get('platform_label') or '').strip()
    try:
        validate_manual_article_source(raw_article_source)
        if not article_url:
            return jsonify({'ok': False, 'error': '请先填写新闻 URL。'}), 400
        api_settings = survey_api_settings_for_request(country_code, request.form)
        missing_fields = [key for key in SURVEY_API_SETTING_FIELDS if not str(api_settings.get(key) or '').strip()]
        if missing_fields:
            return jsonify({'ok': False, 'error': '请先选择 AI 模型并保存对应 API Key，再使用 AI 自动填写。'}), 400
        article_context = fetch_manual_article_url_context(article_url)
        payload = xlsx_source_test.call_survey_filter_api(
            manual_article_suggestion_messages(
                country_code=country_code,
                article_url=article_url,
                article_context=article_context,
                platform_hint=platform_hint,
            ),
            api_settings['survey_api_url'],
            api_settings['survey_api_key'],
            api_settings['survey_api_model'],
        )
        suggestion = normalize_manual_article_suggestion(payload, article_url=article_url, country_code=country_code)
    except ValueError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400
    except Exception as exc:
        detail = extract_api_error_detail(exc)
        message = str(exc) or exc.__class__.__name__
        if detail and detail not in message:
            message = f'{message}: {detail}'
        return jsonify({'ok': False, 'error': message, 'detail': traceback.format_exc()}), 500
    return jsonify({'ok': True, **suggestion})

@app.route('/api/articles/manual', methods=['POST'])
def api_save_manual_article():
    try:
        run_id, payload = manual_article_payload_from_form(request.form)
        manual_article_id, updated_existing = db_store.save_manual_article(
            run_id,
            payload.get('country_code') or normalize_country_request(request.form.get('country_code')),
            payload,
            manual_article_id=(request.form.get('manual_article_id') or '').strip() or None,
        )
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc) or exc.__class__.__name__}), 400
    return jsonify(
        {
            'ok': True,
            'manual_article_id': manual_article_id,
            'updated_existing': updated_existing,
        }
    )


@app.route('/api/articles/manual/<manual_article_id>/disable', methods=['POST'])
def api_disable_manual_article(manual_article_id: str):
    if not manual_article_id:
        return jsonify({'ok': False, 'error': 'missing_manual_article_id'}), 400
    try:
        changed = db_store.set_manual_article_enabled(manual_article_id, False)
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc) or exc.__class__.__name__}), 400
    if not changed:
        return jsonify({'ok': False, 'error': 'manual_article_not_found'}), 404
    return jsonify({'ok': True, 'manual_article_id': manual_article_id})


@app.route('/api/source-records', methods=['GET'])
def api_source_records():
    country_code = normalize_country_request(request.args.get('country_code'))
    return jsonify(
        build_source_record_payload(
            country_code=country_code,
            show_inactive=parse_bool_arg(request.args.get('show_inactive')),
            platform=(request.args.get('platform') or '').strip(),
            side=(request.args.get('side') or '').strip(),
            source_url=(request.args.get('source_url') or '').strip(),
        )
    )


@app.route('/api/article-stars', methods=['POST'])
def api_article_stars():
    payload = request_json_object()
    article_id = str(payload.get('article_id') or '').strip()
    if not article_id:
        return jsonify({'error': 'missing_article_id'}), 400

    starred = bool(payload.get('starred'))
    with ARTICLE_STAR_STORE_LOCK:
        read_article_star_store()
        if starred:
            star_payload = {
                'starred': True,
                'updated_at': int(time.time()),
                'country_code': str(payload.get('country_code') or ''),
                'title': str(payload.get('title') or ''),
                'article_url': str(payload.get('article_url') or ''),
            }
            account_scope.set_star(article_id, star_payload, True)
        else:
            account_scope.set_star(article_id, {}, False)
        store = account_scope.star_store()

    return jsonify(
        {
            'ok': True,
            'article_id': article_id,
            'starred': starred,
            'starred_count': len(store),
        }
    )

# ---------- 指标异动解释（v2 新增） ----------
# 流程：上传 KPI 变化表 → 列出待解释现象和搜索词 → 可选：让新建任务使用这些搜索词 → 选已完成任务生成现象解释报告。
# 旧的抓取、简报表和新闻总结流程不变；只有在本页“应用搜索词”后，新建任务才会改用异动搜索词。

ANOMALY_UPLOAD_DIR = anomaly_report_utils.ANOMALY_RUN_DIR / 'uploads'
ANOMALY_PLAN_KEY = 'anomaly_search_plan'
ANOMALY_DOWNLOAD_SUFFIXES = {'.docx', '.xlsx', '.json'}
ANOMALY_UPLOAD_SUFFIXES = kpi_anomaly_utils.kpi_table_reader.TABLE_SUFFIXES


def anomaly_survey_path(country_code: str) -> Path | None:
    config = get_country_config(country_code)
    raw_path = str(config.get('xlsx_path') or '').strip()
    if not raw_path:
        return None
    path = runtime_paths.runtime_project_path(raw_path)
    return path if path.is_file() else None


def active_anomaly_search_plan(country_code: str) -> dict[str, Any] | None:
    if not has_request_context():
        return None
    plan = read_current_user_country_settings(country_code).get(ANOMALY_PLAN_KEY)
    if isinstance(plan, dict) and plan.get('active') and str(plan.get('keyword_text') or '').strip():
        return plan
    return None


def anomaly_plan_blocks(plan: dict[str, Any] | None) -> list[dict[str, Any]]:
    """启用中的异动搜索词 → [{label, block, brands}]。旧版只存了文本的计划按行解析，配计划里的全部平台。"""
    if not plan:
        return []
    blocks = plan.get('blocks')
    if not isinstance(blocks, list):
        blocks = []
        for line in str(plan.get('anomaly_keyword_text') or plan.get('keyword_text') or '').splitlines():
            label, sep, query = line.partition(':')
            if sep and query.strip() and label.strip().startswith(('anomaly_', 'external_')):
                label = label.strip()
                blocks.append({'label': label, 'block': query.strip(),
                               'brands': [] if label.startswith('external_') else list(plan.get('platforms') or [])})
    result = []
    for b in blocks:
        if not isinstance(b, dict) or not str(b.get('block') or '').strip():
            continue
        label = str(b.get('label') or '')
        brands = [str(x) for x in b.get('brands') or []]
        if not brands and not label.startswith('external_'):
            brands = [str(x) for x in plan.get('platforms') or []]
        result.append({'label': label, 'block': str(b['block']).strip(), 'brands': brands})
    return result


def write_anomaly_search_plan(country_code: str, plan: dict[str, Any] | None) -> None:
    with APP_SETTINGS_RW_LOCK:
        payload = read_app_settings()
        user_payload = user_country_settings_payload(payload)
        country_payload = dict(user_payload.get(country_code) or {}) if isinstance(user_payload, dict) else {}
        if plan is None:
            country_payload.pop(ANOMALY_PLAN_KEY, None)
        else:
            country_payload[ANOMALY_PLAN_KEY] = plan
        write_current_user_country_settings_payload(payload, country_code, country_payload)
        # 不升 config_version：搜索计划只在抓取时读取，升版本会让同账号打开的首页 8 秒后整页刷新、丢掉正在填的内容
        write_app_settings(payload)


def anomaly_plan_status(country_code: str) -> dict[str, Any]:
    plan = active_anomaly_search_plan(country_code)
    if not plan:
        return {'active': False}
    return {
        'active': True,
        'run_id': plan.get('run_id') or '',
        'applied_at': plan.get('applied_at') or '',
        'block_count': len([line for line in str(plan.get('anomaly_keyword_text') or '').splitlines() if line.strip()]),
    }


def _anomaly_threshold(value: Any, default: float) -> float:
    """阈值：空值用默认值；nan / inf 和非数字报错（float('nan') 不会抛错，存进记录后 JSON 里会出现 NaN）。"""
    if value is None or str(value).strip() == '':
        return float(default)
    number = float(value)
    if not math.isfinite(number):
        raise ValueError('阈值必须是有限的数字')
    return number


def _anomaly_field_date_pair(start: Any, end: Any) -> tuple[str, str]:
    """访问期日期：统一成 YYYY-MM-DD，按日期（不是按字符串）比较先后，倒了就对调。格式不对时报错。"""
    out: list[str] = []
    for raw, name in ((start, '开始'), (end, '结束')):
        text = str(raw or '').strip()
        if not text:
            out.append('')
            continue
        parsed = _parse_ymd_date(text)
        if parsed is None:
            raise ValueError(f'访问期{name}日期「{text[:20]}」格式不对，请写成 2026-10-05 这样的年-月-日。')
        out.append(parsed.isoformat())
    fs, fe = out
    if fs and fe and fs > fe:  # ISO 格式下字符串顺序就是日期顺序
        fs, fe = fe, fs
    return fs, fe


def _parse_ymd_date(value: Any) -> date | None:
    text = re.sub(r'[./]', '-', str(value or '').strip())[:10]
    if not text:
        return None
    try:
        return datetime.strptime(text, '%Y-%m-%d').date()
    except ValueError:
        return None


def _job_task_date_range(form_state: dict[str, Any], article_source: str, task_id: str, created_ts: float) -> tuple[str, str]:
    mode = str(form_state.get('date_mode') or '').strip()
    start_val = _parse_ymd_date(form_state.get('start_date'))
    end_val = _parse_ymd_date(form_state.get('end_date'))
    if mode == 'range' and start_val and end_val:
        if start_val > end_val:
            start_val, end_val = end_val, start_val
        return start_val.isoformat(), end_val.isoformat()
    src_start, src_end = date_range_from_article_source(article_source)
    s_dt = _parse_ymd_date(src_start)
    e_dt = _parse_ymd_date(src_end)
    if not (s_dt and e_dt):
        m = re.search(r'range_(\d{8})_(\d{8})', str(task_id or ''))
        if m:
            s_dt = _parse_ymd_date(format_compact_date(m.group(1)))
            e_dt = _parse_ymd_date(format_compact_date(m.group(2)))
    if s_dt and e_dt:
        if s_dt > e_dt:
            s_dt, e_dt = e_dt, s_dt
        return s_dt.isoformat(), e_dt.isoformat()
    if start_val and end_val:
        if start_val > end_val:
            start_val, end_val = end_val, start_val
        return start_val.isoformat(), end_val.isoformat()
    days_val = max(1, parse_int_value(form_state.get('days')) or 7)
    anchor_dt = datetime.fromtimestamp(created_ts).date() if created_ts else date.today()
    s_dt = anchor_dt - timedelta(days=days_val - 1)
    return s_dt.isoformat(), anchor_dt.isoformat()


def anomaly_completed_tasks(country_code: str, limit: int = 300) -> list[dict[str, Any]]:
    # A project never grants a right to use another account's raw batches.
    owner_key = current_task_owner_key()
    if not owner_key:
        return []
    rows: list[dict[str, Any]] = []
    seen: set[str] = set()
    for raw_job in _result_jobs(owner_key,limit):
        if not isinstance(raw_job, dict) or str(raw_job.get('task_kind') or '') != 'news':
            continue
        if str(raw_job.get('status') or '').strip().lower() not in {'completed', 'success'}:
            continue
        task_id = news_crawler.clean_text(raw_job.get('job_id') or raw_job.get('task_id'))
        if not task_id or task_id in seen:
            continue
        job = job_status_payload(dict(raw_job))
        article_source = str(job.get('article_source') or '')
        if str(job.get('status') or '').strip().lower() != 'completed' or not article_source:
            continue
        form_state = job.get('form_state') if isinstance(job.get('form_state'), dict) else {}
        job_country = normalize_country_request(job.get('country_code') or form_state.get('country_code') or DEFAULT_COUNTRY_CODE)
        if country_code and job_country != country_code:
            continue
        seen.add(task_id)
        created_ts = task_created_sort_ts(job=raw_job)
        start_date, end_date = _job_task_date_range(form_state, article_source, task_id, created_ts or 0)
        argv_list = raw_job.get('argv') if isinstance(raw_job.get('argv'), list) else []
        rows.append({
            'task_id': task_id,
            'task_name': news_crawler.clean_text(job.get('task_name') or form_state.get('task_name')) or '未命名任务',
            'article_source': article_source,
            'article_count': max(0, parse_int_value(job.get('article_count'))),
            'start_date': start_date,
            'end_date': end_date,
            'has_anomaly_blocks': '--anomaly-search-blocks' in argv_list,
            'created_at': datetime.fromtimestamp(created_ts).strftime('%Y-%m-%d %H:%M') if created_ts else '',
            'sort_ts': created_ts or 0,
        })
    rows.sort(key=lambda row: -row['sort_ts'])
    return rows


def _period_token_to_dates(text: str) -> tuple[str, str, str]:
    raw = str(text or '').strip()
    if not raw:
        return '', '', ''
    norm = unicodedata.normalize('NFKC', raw)
    core = re.sub(r'^[A-Za-z]{2,3}[\s_\-]+(?=[\d\'QqHh])', '', norm)
    compact = re.sub(r"[\s'_]", '', core)

    def _yr(val: str) -> int:
        n = int(val)
        return n + 2000 if n < 100 else n

    q_match = (
        re.fullmatch(r'(?:FY)?(\d{4}|\d{2})[\-/年]?Q([1-4])', compact, re.I)
        or re.fullmatch(r'Q([1-4])[\-/]?(\d{4}|\d{2})', compact, re.I)
        or re.fullmatch(r'(\d{4}|\d{2})年?第?([1-4一二三四])季度?', compact)
    )
    start_dt: date | None = None
    end_dt: date | None = None
    if q_match:
        g1, g2 = q_match.group(1), q_match.group(2)
        if g1 in '1234':
            quarter, year = int(g1), _yr(g2)
        else:
            year = _yr(g1)
            quarter = '一二三四'.index(g2) + 1 if g2 in '一二三四' else int(g2)
        sm, em = (quarter - 1) * 3 + 1, quarter * 3
        start_dt = date(year, sm, 1)
        end_dt = date(year, em, calendar.monthrange(year, em)[1])
    else:
        h_match = (
            re.fullmatch(r'(?:FY)?(\d{4}|\d{2})[\-/年]?H([12])', compact, re.I)
            or re.fullmatch(r'H([12])[\-/]?(\d{4}|\d{2})', compact, re.I)
        )
        if h_match:
            g1, g2 = h_match.group(1), h_match.group(2)
            half, year = (int(g1), _yr(g2)) if compact.upper().startswith('H') else (int(g2), _yr(g1))
            sm, em = (1, 6) if half == 1 else (7, 12)
            start_dt = date(year, sm, 1)
            end_dt = date(year, em, calendar.monthrange(year, em)[1])
        else:
            y_match = re.fullmatch(r'(20\d{2})年?', compact)
            if y_match:
                year = int(y_match.group(1))
                start_dt = date(year, 1, 1)
                end_dt = date(year, 12, 31)
            else:
                parsed = kpi_anomaly_utils.kpi_table_reader.parse_period(raw)
                if parsed and parsed[1] and parsed[1][0] == 'd' and len(parsed[1]) >= 3:
                    _, year, month = parsed[1][:3]
                    month_start = date(int(year), int(month), 1)
                    start_dt = month_start - timedelta(days=30)
                    end_dt = date(int(year), int(month), calendar.monthrange(int(year), int(month))[1])

    if not (start_dt and end_dt):
        return '', '', ''
    today = date.today()
    if end_dt > today:
        end_dt = today
        if start_dt > end_dt or (end_dt - start_dt).days < 30:
            start_dt = min(start_dt, end_dt - timedelta(days=30))
    return start_dt.isoformat(), end_dt.isoformat(), raw


def infer_anomaly_period_dates(run: dict[str, Any] | None) -> tuple[str, str, str]:
    if not isinstance(run, dict):
        return '', '', ''
    rows = run.get('kpi_rows') or run.get('records') or []
    seen: list[str] = []
    for row in rows:
        val = str(row.get('curr_period') or '').strip()
        if val and val not in seen:
            seen.append(val)
    for candidate in seen:
        res = _period_token_to_dates(candidate)
        if res[0] and res[1]:
            return res
    filename = str(run.get('source_filename') or '').strip()
    if filename:
        for pat in (
            r'(?:FY)?(?:20\d{2}|2\d)[\-_年]?Q[1-4]',
            r'Q[1-4][\-_]?(?:20\d{2}|2\d)',
            r'(?:20\d{2}|2\d)[\-_年]?H[12]',
            r'(?:20\d{2})[\-_/.年](?:0?[1-9]|1[0-2])月?',
        ):
            m = re.search(pat, filename, re.I)
            if m:
                res = _period_token_to_dates(m.group(0))
                if res[0] and res[1]:
                    return res
    return '', '', ''


import report_library


_PERIOD_QUARTER_LABEL_RE = re.compile(r'^\s*(\d{2}|\d{4})\s*[Qq]([1-4])\s*$')


def _period_quarter_index(label: Any) -> int | None:
    """把 26Q4 / 2026Q4 这类期间标签换算成季度序号，无法识别时返回 None。"""
    match = _PERIOD_QUARTER_LABEL_RE.match(str(label or ''))
    if not match:
        return None
    year = int(match.group(1))
    if year < 100:
        year += 2000
    return year * 4 + (int(match.group(2)) - 1)


def research_period_gap_days(run: dict[str, Any] | None) -> int | None:
    """由 run 的比较期间推断两期间隔（季看≈91 天、半年≈182 天、年看≈364 天）。

    新闻窗口应当跟着比较口径走：本期与上一期隔多久，就需要覆盖多久的新闻，
    而不是所有项目一律提前固定天数。取 kpi_rows 里出现最多的 prev/curr 组合，
    long_term 里的期间作为补充；无法推断时返回 None，由调用方回退到旧逻辑。
    """
    if not isinstance(run, dict):
        return None
    pairs: dict[tuple, int] = {}
    for row in run.get('kpi_rows') or []:
        if isinstance(row, dict):
            key = (row.get('prev_period'), row.get('curr_period'))
            pairs[key] = pairs.get(key, 0) + 1
    long_term = run.get('long_term') or {}
    if isinstance(long_term, dict) and long_term.get('prev') and long_term.get('curr'):
        key = (long_term.get('prev'), long_term.get('curr'))
        pairs[key] = pairs.get(key, 0) + 1
    best_gap = 0
    best_count = 0
    for (prev, curr), count in pairs.items():
        prev_idx = _period_quarter_index(prev)
        curr_idx = _period_quarter_index(curr)
        if prev_idx is None or curr_idx is None or curr_idx <= prev_idx:
            continue
        if count > best_count:
            best_gap = curr_idx - prev_idx
            best_count = count
    if not best_gap:
        return None
    # 每季度约 91 天；超过一年的间隔对归因意义有限，且 assign_role 对一年以上事件会降级。
    return min(best_gap * 91, 364)


def anomaly_coverage_status(
    country_code: str,
    run: dict[str, Any] | None = None,
    start_date: str = '',
    end_date: str = '',
) -> dict[str, Any]:
    s_dt = _parse_ymd_date(start_date)
    e_dt = _parse_ymd_date(end_date)
    source_kind = 'explicit' if (s_dt and e_dt) else ''
    inferred_period = ''
    if not (s_dt and e_dt) and isinstance(run, dict):
        rs = _parse_ymd_date(run.get('field_start'))
        re_dt = _parse_ymd_date(run.get('field_end'))
        if rs and re_dt:
            s_dt, e_dt = rs, re_dt
            source_kind = 'explicit'
    if not (s_dt and e_dt):
        inf_s, inf_e, inferred_period = infer_anomaly_period_dates(run)
        s_dt = _parse_ymd_date(inf_s)
        e_dt = _parse_ymd_date(inf_e)
        if s_dt and e_dt:
            source_kind = 'inferred'
    if not (s_dt and e_dt):
        e_dt = date.today()
        s_dt = e_dt - timedelta(days=45)
        source_kind = 'fallback'
    if s_dt > e_dt:
        s_dt, e_dt = e_dt, s_dt

    target_days = max(1, (e_dt - s_dt).days + 1)
    window_mode = str(get_country_config(country_code).get('crawl_window_mode') or '').strip().lower()
    gap_days = research_period_gap_days(run) if window_mode == 'period_gap' else None
    if gap_days:
        # 新闻窗口长度 = 本期与上一期的间隔（季看≈3 个月、半年≈6 个月、年看≈12 个月），
        # 并保留最小提前量，期初前发生的事件仍可被用作本期打分依据。
        crawl_start_dt = min(e_dt - timedelta(days=gap_days), s_dt - timedelta(days=14))
    elif source_kind == 'explicit':
        crawl_start_dt = s_dt - timedelta(days=14)
    elif target_days < 60:
        crawl_start_dt = s_dt - timedelta(days=30)
    else:
        crawl_start_dt = s_dt
    crawl_end_dt = e_dt
    if crawl_start_dt > crawl_end_dt:
        crawl_start_dt = crawl_end_dt - timedelta(days=30)

    tasks = anomaly_completed_tasks(country_code)
    non_empty = [t for t in tasks if int(t.get('article_count') or 0) > 0]
    total_articles = sum(int(t.get('article_count') or 0) for t in non_empty)
    # 启用同比新闻窗口（period_gap）时，库存覆盖、公共新闻和缺口都按完整新闻窗口判断，
    # 调研期（target_*）只用于报告展示；未启用时窗口就是调研期，原有行为不变。
    stock_s = crawl_start_dt if gap_days else s_dt
    stock_e = crawl_end_dt
    window_days = max(1, (stock_e - stock_s).days + 1)
    intervals: list[tuple[date, date]] = []
    matched_tasks = 0
    matched_articles = 0
    for task in non_empty:
        ts = _parse_ymd_date(task.get('start_date'))
        te = _parse_ymd_date(task.get('end_date'))
        if not (ts and te):
            continue
        ov_s = max(ts, stock_s)
        ov_e = min(te, stock_e)
        if ov_s <= ov_e:
            intervals.append((ov_s, ov_e))
            matched_tasks += 1
            matched_articles += int(task.get('article_count') or 0)

    shared = report_library.public_articles(country_code, stock_s, stock_e)
    shared_days = {date.fromisoformat(item['published_at']) for item in shared}
    intervals.extend((day, day) for day in shared_days)
    total_articles += len(shared)
    matched_articles += len(shared)
    intervals.sort(key=lambda pair: pair[0])
    merged: list[tuple[date, date]] = []
    for iv_s, iv_e in intervals:
        if merged and iv_s <= merged[-1][1] + timedelta(days=1):
            merged[-1] = (merged[-1][0], max(merged[-1][1], iv_e))
        else:
            merged.append((iv_s, iv_e))
    covered_days = sum((iv_e - iv_s).days + 1 for iv_s, iv_e in merged)
    coverage_ratio = round(min(1.0, covered_days / window_days), 2)

    target_start_str = s_dt.isoformat()
    target_end_str = e_dt.isoformat()
    stock_start_str, stock_end_str = stock_s.isoformat(), stock_e.isoformat()
    crawl_start_str = crawl_start_dt.isoformat()
    crawl_end_str = crawl_end_dt.isoformat()
    pct = int(round(coverage_ratio * 100))
    crawl_lead_days = max(0, (s_dt - crawl_start_dt).days)
    if gap_days:
        window_note = f'（新闻窗口随比较期间从 {crawl_start_str} 起；调研期 {target_start_str} ~ {target_end_str} 用于报告展示）'
        scope = '新闻窗口'
        lead_note = window_note
    else:
        window_note = ''
        scope = '本期'
        # 抓取起点比新闻时间范围早几天：期初之前发生的事也会影响本期打分
        lead_note = f'（比新闻时间范围提前 {crawl_lead_days} 天开始，期初前发生的事也会影响本期打分）' if crawl_lead_days else ''

    if total_articles == 0:
        status = 'empty'
        need_crawl = True
        summary = f'该国暂无可用新闻库存，建议先抓取 {crawl_start_str} ~ {crawl_end_str} 的新闻后再生成{lead_note}'
    elif (coverage_ratio >= 0.65 and matched_articles >= 15) or (coverage_ratio >= 0.50 and matched_articles >= 80):
        status = 'covered'
        need_crawl = False
        summary = f'库存覆盖{scope} {stock_start_str} ~ {stock_end_str}（覆盖度 {pct}% · 共 {matched_articles} 条候选新闻）{window_note}'
    elif matched_tasks > 0 or shared:
        status = 'partial'
        need_crawl = True
        share_text = f'新闻窗口的 {pct}%' if gap_days else f'本期 {pct}%'
        summary = f'库存任务仅覆盖{share_text}（{matched_articles} 条新闻），建议先补抓 {crawl_start_str} ~ {crawl_end_str}{lead_note}'
    else:
        status = 'partial'
        need_crawl = True
        advice = '新闻窗口内的新闻' if gap_days else '本期新闻'
        summary = f'库存有 {len(non_empty)} 个其他时段任务（{total_articles} 条），未覆盖 {stock_start_str} ~ {stock_end_str}，建议先补抓{advice}'

    if need_crawl and matched_articles >= 15 and merged:
        gap = report_library.uncovered(stock_s, stock_e, merged)
        if gap:
            crawl_end_str = str(gap[1])
            if gap[0] > stock_s:
                crawl_start_str, crawl_lead_days, lead_note = str(gap[0]), 0, ''
            # A gap from the first day of the window keeps the earlier start: pre-period events still matter.
            summary = f'库存覆盖 {pct}%，建议仅补抓 {crawl_start_str} ~ {crawl_end_str}{lead_note}'
    return {
        'status': status,
        'shared_articles': len(shared),
        'need_crawl': need_crawl,
        'coverage_ratio': coverage_ratio,
        'source_kind': source_kind,
        'inferred_period': inferred_period,
        'target_start': target_start_str,
        'target_end': target_end_str,
        'window_mode': 'period_gap' if gap_days else '',
        'window_start': stock_start_str,
        'window_end': stock_end_str,
        'window_days': window_days,
        'crawl_start': crawl_start_str,
        'crawl_end': crawl_end_str,
        'crawl_lead_days': crawl_lead_days,
        'task_count': len(non_empty),
        'total_articles': total_articles,
        'matched_task_count': matched_tasks,
        'matched_articles': matched_articles,
        'summary': summary,
    }


ANOMALY_ALL_TASKS = '__all__'


def load_anomaly_task_rows(article_source: str, country_code: str, *, include_external: bool = False) -> list[dict[str, Any]]:
    if not account_scope.can_read_source(article_source,article_browser_utils):
        return []
    # 同批次筛选前的外部物流公告也可作为调查线索，不修改已筛选新闻。
    # 筛选后的新闻不带“由哪个搜索块找到”，按网址从筛选前的数据补回，报告预筛时优先保留异动搜索块找到的新闻。
    before_rows = []
    if is_db_article_source(article_source):
        rows, _, _, _, _ = load_article_rows_from_db_source(article_source, limit=None, hydrate_remote_summary=False)
        run_id, stage = article_browser_utils.parse_db_article_source(article_source)
        if stage == 'after':
            try:
                before_rows = db_store.load_articles(run_id, 'before')
            except Exception:
                before_rows = []
    else:
        csv_path = resolve_article_csv_path(article_source, country_code=country_code)
        rows, _, _, _, _ = load_article_rows(csv_path, limit=None, hydrate_remote_summary=False)
        before = csv_path.with_name(csv_path.name.replace('after', 'before', 1))
        if before != csv_path and before.is_file():
            import csv
            with before.open(encoding='utf-8-sig', newline='') as handle:
                before_rows = list(csv.DictReader(handle))
    originals = {r.get('article_url'): r for r in before_rows if r.get('article_url')}
    for row in rows:
        original = originals.pop(row.get('article_url'), None)
        if original:
            for key in ('body_excerpt', 'content_access', 'source_country_guess', 'search_query_strategy', 'search_query_label'):
                if not row.get(key) and original.get(key):
                    row[key] = original[key]
    if include_external:
        rows.extend(r for r in originals.values() if str(r.get('search_query_strategy') or '').startswith('external_'))
    return rows


@app.route('/anomaly', methods=['GET'])
def anomaly_page():
    """旧地址：指标异动解释已并入主站，跳转到对应模块。"""
    params = {'country_code': normalize_country_request(request.args.get('country_code') or 'mx')}
    if request.args.get('auth_session'):
        params['auth_session'] = request.args.get('auth_session')
    return redirect(url_for('index', **params) + '#user-anomaly-section')


def _country_hint_pattern(codes: str, names: str = '', cjk: str = '') -> re.Pattern[str]:
    """文件名里的国家线索。国家代码（MX / DE / ID…）只认大写，避免 "Relatório de NPS" 的 de、"_cn_en" 的 cn 被当成国家；
    英文国名不区分大小写；中文国名照写。"""
    parts = [rf'(?<![A-Za-z])(?:{codes})(?![A-Za-z])']
    if names:
        parts.append(rf'(?i:(?<![A-Za-z])(?:{names})(?![A-Za-z]))')
    if cjk:
        parts.append(cjk)
    return re.compile('|'.join(parts))


_FILENAME_COUNTRY_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (_country_hint_pattern('MX|MEX', 'Mexico|México', '墨西哥'), 'mx'),
    (_country_hint_pattern('BR|BRA', 'Brazil|Brasil', '巴西'), 'br'),
    (_country_hint_pattern('JP|JPN', 'Japan', '日本'), 'japan'),
    (_country_hint_pattern('FR|FRA', 'France', '法国'), 'france'),
    (_country_hint_pattern('ES|ESP', 'Spain|España', '西班牙'), 'es'),
    (_country_hint_pattern('IT|ITA', 'Italy|Italia', '意大利'), 'italy'),
    (_country_hint_pattern('DE|DEU', 'Germany|Deutschland', '德国'), 'germany'),
    (_country_hint_pattern('UK|GB|GBR', 'Britain', '英国'), 'gb'),
    (_country_hint_pattern(r'US|U\.S\.|USA', r'United[_\s]+States', '美国'), 'us'),
    (_country_hint_pattern('NL|NLD', 'Netherlands|Holland|Nederland', '荷兰'), 'nl'),
    (_country_hint_pattern('PL|POL', 'Poland|Polska', '波兰'), 'pl'),
    (_country_hint_pattern('AU|AUS', 'Australia', '澳大利亚|澳洲'), 'au'),
    (_country_hint_pattern('TR|TUR', 'Turkey|Türkiye|Turkiye', '土耳其'), 'tr'),
    (_country_hint_pattern('CN|CHN', 'China', '中国'), 'cn'),
    (_country_hint_pattern('KR|KOR', 'Korea', '韩国'), 'kr'),
    # ID 还常表示受访者 ID：「含ID」「保留ID」「with_ID_list」「ID清单」都不算印尼
    (re.compile(
        r'(?<![A-Za-z含留带附有无去删])(?<!with_)(?<!with )(?<!with-)ID'
        r'(?![A-Za-z]|[_\s\-]*(?:list|列表|清单|号|列|交付|匹配))'
        r'|(?i:(?<![A-Za-z])(?:Indonesia)(?![A-Za-z]))|(?<![A-Za-z])IDN(?![A-Za-z])|印尼|印度尼西亚'
    ), 'id'),
    (_country_hint_pattern('TH|THA', 'Thailand', '泰国'), 'th'),
    (_country_hint_pattern('VN|VNM', 'Vietnam', '越南'), 'vn'),
    (_country_hint_pattern('MY|MYS', 'Malaysia', '马来西亚'), 'my'),
    (_country_hint_pattern('PH|PHL', 'Philippines', '菲律宾'), 'ph'),
    (_country_hint_pattern('SG|SGP', 'Singapore', '新加坡'), 'sg'),
]
# 「CN_EN」「中英」这类语言对不是国家线索
_LANGUAGE_PAIR_HINT = re.compile(r'(?<![A-Za-z])(?:CN|ZH|EN|JP)[_\s\-/&]+(?:CN|ZH|EN|JP)(?![A-Za-z])', re.I)

_EXCLUSIVE_BRAND_COUNTRIES: dict[str, str] = {
    'Rakuten': 'japan', 'Mercari': 'japan', 'Yahoo!ショッピング': 'japan', 'Qoo10': 'japan',
    'au PAY マーケット': 'japan', 'PayPayフリマ': 'japan',
    'Cdiscount': 'france', 'Fnac / Darty': 'france',
    'Otto': 'germany', 'MediaMarkt / Saturn': 'germany',
    'Argos': 'gb', 'Currys': 'gb',
    'Target': 'us',
    'Magazine Luiza': 'br',
    'bol': 'nl', 'Coolblue': 'nl', 'Marktplaats': 'nl',
    'Allegro': 'pl', 'Empik': 'pl',
    'PG Mall': 'my',
    'TIKI.VN': 'vn', 'SENDO.VN': 'vn',
    'Coupang': 'kr', 'Naver Shopping': 'kr', '11st': 'kr', 'Gmarket': 'kr',
    'Kmart': 'au', 'JB Hi-Fi': 'au',
    'Trendyol': 'tr', 'Hepsiburada': 'tr', 'n11': 'tr', 'Çiçeksepeti': 'tr', 'Pazarama': 'tr',
    'Tmall': 'cn', 'JD': 'cn', 'Pinduoduo': 'cn', 'Douyin': 'cn', 'Kuaishou': 'cn', 'Xiaohongshu': 'cn',
    'Bukalapak': 'id', 'BliBli': 'id',
    'Line Shopping': 'th', 'Central App': 'th', 'JD Central': 'th',
    'Beauty MNL': 'ph',
}


def _detect_country_from_brands(brands: Sequence[str]) -> str:
    canonical = {kpi_anomaly_utils.canonical_brand(b) for b in (brands or ()) if str(b or '').strip()}
    matched: set[str] = {_EXCLUSIVE_BRAND_COUNTRIES[b] for b in canonical if b in _EXCLUSIVE_BRAND_COUNTRIES}
    if len(matched) == 1:
        return normalize_country_request(next(iter(matched)))
    if not matched:
        if 'Mercado Libre' in canonical and 'Walmart' in canonical:
            return 'mx'
        if 'Mercado Libre' in canonical and 'Shopee' in canonical:
            return 'br'
    return ''


def _detect_country_from_hints(*texts: str) -> str:
    combined = _LANGUAGE_PAIR_HINT.sub(' ', ' '.join(str(t or '') for t in texts))
    for pattern, code in _FILENAME_COUNTRY_PATTERNS:
        if pattern.search(combined):
            return normalize_country_request(code)
    return ''


@app.route('/api/anomaly/analyze', methods=['POST'])
def api_anomaly_analyze():
    country_code = normalize_country_request(request.form.get('country_code') or 'mx')
    auto_country = str(request.form.get('auto_country') or '').strip() in {'1', 'true', 'yes'}
    upload = request.files.get('kpi_file')
    if upload is None or not upload.filename:
        return jsonify({'ok': False, 'error': '请先选择 KPI 变化表文件。'}), 400
    original_name = Path(upload.filename).name
    detected_country = _detect_country_from_hints(original_name)
    if auto_country and detected_country:
        country_code = detected_country
    suffix = Path(original_name).suffix.lower()
    if suffix not in ANOMALY_UPLOAD_SUFFIXES:
        return jsonify({'ok': False, 'error': '支持 Excel 工作簿、ODS、CSV、TSV 和分隔文本 TXT。'}), 400
    try:
        min_gap = _anomaly_threshold(request.form.get('min_gap'), 2.0)
        min_segment_gap = _anomaly_threshold(request.form.get('min_segment_gap'), 5.0)
    except ValueError:
        return jsonify({'ok': False, 'error': '阈值必须是数字。'}), 400
    min_gap = min(max(min_gap, 0.1), 20.0)
    min_segment_gap = min(max(min_segment_gap, 0.5), 50.0)
    try:
        field_start, field_end = _anomaly_field_date_pair(request.form.get('field_start'), request.form.get('field_end'))
    except ValueError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400
    brand = (request.form.get('brand') or '').strip()[:60]
    study_context = (request.form.get('study_context') or '').strip()[:300]
    prev_upload = request.files.get('kpi_file_prev')
    prev_suffix = Path(prev_upload.filename).suffix.lower() if prev_upload is not None and prev_upload.filename else ''
    if prev_suffix and prev_suffix not in ANOMALY_UPLOAD_SUFFIXES:
        return jsonify({'ok': False, 'error': '前一期文件格式不支持，请上传工作簿或分隔文本。'}), 400
    # 品牌是否必填取决于表的版式（单品牌汇总表才需要），由读取时判断
    sheet_name = (request.form.get('sheet_name') or '').strip()[:80]
    # 长线看的对比期，留空 = 去年同期
    long_baseline = (request.form.get('long_baseline') or '').strip()[:20]
    ANOMALY_UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    stamp = f"{datetime.now().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
    saved_path = ANOMALY_UPLOAD_DIR / f'{stamp}{suffix}'
    upload.save(saved_path)
    saved_prev_path = None
    if prev_suffix:
        saved_prev_path = ANOMALY_UPLOAD_DIR / f'{stamp}_prev{prev_suffix}'
        prev_upload.save(saved_prev_path)

    def _drop_failed_upload():
        # 读不了的表不会生成记录，上传的文件也不留在服务器上
        for leftover in (saved_path, saved_prev_path):
            if leftover is not None:
                try:
                    Path(leftover).unlink(missing_ok=True)
                except OSError:
                    pass
    try:
        result = kpi_anomaly_utils.analyze_kpi_file(
            saved_path,
            prev_path=saved_prev_path,
            brand=brand,
            survey_path=anomaly_survey_path(country_code),
            min_gap=min_gap,
            min_segment_gap=min_segment_gap,
            sheet_name=sheet_name,
            long_baseline=long_baseline,
            country_code='' if (auto_country and not detected_country) else country_code,
        )
    except ValueError as exc:
        _drop_failed_upload()
        return jsonify({'ok': False, 'error': str(exc)}), 400
    except Exception as exc:
        _drop_failed_upload()
        app.logger.exception('anomaly analyze failed: %s', original_name)
        return jsonify({'ok': False, 'error': f'这个表格的版式暂时读不了（{type(exc).__name__}: {exc}）。可以把它整理成含品牌、题号、前一期、后一期四列的长表再上传。'}), 400
    payload = result.to_dict()
    if not detected_country:
        detected_country = _detect_country_from_hints(original_name, *(payload.get('sources') or []))
    if not detected_country:
        detected_country = _detect_country_from_brands(result.brands)
    if auto_country and detected_country and detected_country != country_code:
        country_code = detected_country
        result = kpi_anomaly_utils.analyze_kpi_file(
            saved_path,
            prev_path=saved_prev_path,
            brand=brand,
            survey_path=anomaly_survey_path(country_code),
            min_gap=min_gap,
            min_segment_gap=min_segment_gap,
            sheet_name=sheet_name,
            long_baseline=long_baseline,
            country_code=country_code,
        )
        payload = result.to_dict()
    country = get_country_config(country_code)
    run = {
        **payload,
        'country_code': country_code,
        'country_label': country.get('label') or country_code,
        'detected_country_code': detected_country or country_code,
        'country_needs_confirmation': bool(auto_country and not detected_country),
        'field_dates_estimated': bool(field_start and field_end and request.form.get('field_dates_estimated') == '1'),
        'source_filename': original_name if not saved_prev_path else f'{Path(prev_upload.filename).name} → {original_name}',
        'upload_path': str(saved_path),
        'prev_upload_path': str(saved_prev_path) if saved_prev_path else '',
        'sheet_name': sheet_name,
        'brand_hint': brand,
        'study_context': study_context,
        'field_start': field_start,
        'field_end': field_end,
        'owner_key': current_task_owner_key(),
        'created_at': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
    }
    import insight_sources
    run["input_sources"] = insight_sources.source_files(run)
    run['cs_focus'] = anomaly_report_utils.platform_attribution.initial_focus(run)
    run['keyword_plan'] = anomaly_report_utils.platform_attribution.keyword_plan(run)
    if not field_start or not field_end:
        inf_s, inf_e, _ = infer_anomaly_period_dates(run)
        if inf_s and inf_e and not field_start and not field_end and auto_country:
            # The upload wizard shows the inferred window explicitly and lets CS change it.
            run.update(field_start=inf_s, field_end=inf_e, field_dates_estimated=True)
        if not (inf_s and inf_e):
            run['warnings'] = [*run['warnings'], '没有填写访问期，报告不会按事件日期剔除访问期之后的新闻。']
    run_id = anomaly_report_utils.save_run(run)
    # 自动启用这次分析的搜索词，下一次抓取就会按指标方向（售后、物流、价格等）检索，不必再手动点“应用”
    apply_anomaly_run_plan({**run, 'run_id': run_id})
    return jsonify({
        'ok': True,
        'run_id': run_id,
        'run': public_anomaly_run(run, run_id),
        'plan_status': anomaly_plan_status(country_code),
        'coverage': anomaly_coverage_status(country_code, run),
    })


_ANOMALY_QUARTER_TOKEN = re.compile(r'(?:20)?(\d{2})Q([1-4])', re.IGNORECASE)


def load_owned_anomaly_run(run_id: str) -> dict[str, Any]:
    """本人的记录，或管理员打开没有归属账号的旧记录。不能打开别人名下的记录。"""
    run = anomaly_report_utils.load_run(run_id)
    owner = str(run.get('owner_key') or '')
    if owner and owner == current_task_owner_key():
        return run
    if not owner and current_user_role() == 'admin':
        return run
    raise ValueError('无权访问这条分析记录')


def _archive_anomaly_report_version(run: dict[str, Any]) -> None:
    """重新生成前把当前稿收进 report_versions。同一 generated_at 只留一份，然后清掉活记录上的修改和导出。"""
    last_rep = run.get('last_report') if isinstance(run.get('last_report'), dict) else {}
    briefs = last_rep.get('platform_briefs') or []
    generated_at = str(last_rep.get('generated_at') or '')
    if briefs:
        versions = run.get('report_versions')
        if not isinstance(versions, list):
            versions = []
        already = any(isinstance(item, dict) and str(item.get('generated_at') or '') == generated_at for item in versions)
        if not already:
            snapshot: dict[str, Any] = {
                'generated_at': generated_at,
                'platform_briefs': briefs,
                'stats': last_rep.get('stats') if isinstance(last_rep.get('stats'), dict) else {},
                'word_download_url': str(last_rep.get('word_download_url') or ''),
                'excel_download_url': str(last_rep.get('excel_download_url') or ''),
                'json_path': str(run.get('last_report_json') or ''),
                'news_sources': last_rep.get('news_sources') if isinstance(last_rep.get('news_sources'), list) else None,
                'news_source_mode': str(last_rep.get('news_source_mode') or ''),
                'quick_find_count': int(last_rep.get('quick_find_count') or 0),
            }
            edits_rec = run.get('report_edits') if isinstance(run.get('report_edits'), dict) else {}
            if edits_rec and str(edits_rec.get('report_generated_at') or '') == generated_at:
                snapshot['report_edits'] = edits_rec
            export_rec = run.get('last_export') if isinstance(run.get('last_export'), dict) else {}
            if export_rec and str(export_rec.get('report_generated_at') or '') == generated_at:
                snapshot['last_export'] = export_rec
            versions.append(snapshot)
        run['report_versions'] = versions
    run.pop('report_edits', None)
    run.pop('last_export', None)


def _anomaly_report_payload_from_version(snapshot: dict[str, Any]) -> dict[str, Any]:
    return {
        'ok': True,
        'generated_at': str(snapshot.get('generated_at') or ''),
        'stats': snapshot.get('stats') if isinstance(snapshot.get('stats'), dict) else {},
        'platform_briefs': snapshot.get('platform_briefs') or [],
        'word_download_url': str(snapshot.get('word_download_url') or ''),
        'excel_download_url': str(snapshot.get('excel_download_url') or ''),
        # 旧快照没有记录来源时保持 None（页面显示“未记录”）
        'news_sources': snapshot.get('news_sources') if isinstance(snapshot.get('news_sources'), list) else None,
        'news_source_mode': str(snapshot.get('news_source_mode') or ''),
        'quick_find_count': int(snapshot.get('quick_find_count') or 0),
    }


def _view_archived_anomaly_report(run: dict[str, Any], snapshot: dict[str, Any]) -> dict[str, Any]:
    """用某一版快照替换本次返回的稿，不写回磁盘。"""
    viewed = dict(run)
    viewed['last_report'] = _anomaly_report_payload_from_version(snapshot)
    if isinstance(snapshot.get('report_edits'), dict):
        viewed['report_edits'] = snapshot['report_edits']
    else:
        viewed.pop('report_edits', None)
    if isinstance(snapshot.get('last_export'), dict):
        viewed['last_export'] = snapshot['last_export']
    else:
        viewed.pop('last_export', None)
    viewed['last_report_json'] = str(snapshot.get('json_path') or '')
    viewed['history_archived'] = True
    return viewed


def _anomaly_history_quarter(period: str, source_filename: str) -> str:
    """比较期里最后一个季度记号；没有再到文件名里找。2026Q4 和 26Q4 都写成 26Q4。"""
    for text in (period or '', source_filename or ''):
        found = list(_ANOMALY_QUARTER_TOKEN.finditer(text))
        if found:
            match = found[-1]
            return f'{match.group(1)}Q{match.group(2)}'
    return ''


def _anomaly_comparison_period(run: dict[str, Any]) -> str:
    rows = run.get('kpi_rows') or []
    sample = next((r for r in rows if r.get('question_id') == 'NPS' and (r.get('segment') in (None, '', 'Total'))), rows[0] if rows else {})
    return ' → '.join(dict.fromkeys(p for p in (sample.get('prev_period'), sample.get('curr_period')) if p))


def _anomaly_history_item(
    run: dict[str, Any],
    run_id: str,
    report_payload: dict[str, Any],
    *,
    current: bool,
    edits_rec: dict[str, Any],
    export_rec: dict[str, Any],
    period: str,
    quarter: str,
) -> dict[str, Any] | None:
    briefs = report_payload.get('platform_briefs') or []
    if not briefs:
        return None
    generated_at = str(report_payload.get('generated_at') or '')
    edits_for_this = str(edits_rec.get('report_generated_at') or '') == generated_at if edits_rec else False
    edited = bool(edits_rec.get('edits')) and edits_for_this
    exported = str(export_rec.get('report_generated_at') or '') == generated_at
    # 导出之后又改过（包括把修改全部撤销、edits 变回 {}），或一直没导出过修改后的版本：
    # 历史里不给旧文件，点下载时按最新修改重新导出
    stale_export = (edited and not exported) or (
        exported and edits_for_this
        and str(export_rec.get('edits_saved_at') or '') != str(edits_rec.get('saved_at') or '')
    )
    # 访问期、交叉表或原声在这份文件之后改过：旧文件按旧条件写的，不再直接给，点下载时按现在的条件重导
    basis_at = str(run.get('basis_changed_at') or '')
    file_at = str(export_rec.get('exported_at') or '') if exported else generated_at
    basis_changed = bool(basis_at) and basis_at > file_at
    stale_export = stale_export or basis_changed
    if not exported and (report_payload.get("stats") or {}).get('qc_errors'):
        stale_export = True
    if stale_export:
        word_url = excel_url = ''
    elif exported:
        word_url = str(export_rec.get('word_download_url') or '')
        excel_url = str(export_rec.get('excel_download_url') or '')
    else:
        word_url = str(report_payload.get('word_download_url') or '')
        excel_url = str(report_payload.get('excel_download_url') or '')
    # 文件已经不在了（清理过、换了电脑）就不给直链，点下载时按这一版重新导出，不会 404
    word_url = word_url if _anomaly_download_file_exists(word_url) else ''
    excel_url = excel_url if _anomaly_download_file_exists(excel_url) else ''
    return {
        'run_id': run_id,
        'generated_at': generated_at,
        'current': current,
        'country_code': run.get('country_code') or '',
        'country_label': run.get('country_label') or '',
        'source_filename': run.get('source_filename') or '',
        'period': period,
        'quarter': quarter,
        'platforms': [str(b.get('platform') or '') for b in briefs if isinstance(b, dict)],
        'edited': edited,
        'edits_saved_at': edits_rec.get('saved_at') if edited else '',
        'exported_at': export_rec.get('exported_at') if exported else '',
        'stale_export': stale_export,
        'basis_changed': basis_changed,
        'demo': run_id.startswith('demo_'),
        # 旧报告没有记录来源时为 None，页面显示“未记录”
        'news_sources': report_payload.get('news_sources') if isinstance(report_payload.get('news_sources'), list) else None,
        'news_source_mode': str(report_payload.get('news_source_mode') or ''),
        'quick_find_count': int(report_payload.get('quick_find_count') or 0),
        'word_download_url': word_url,
        'excel_download_url': excel_url,
    }


def _anomaly_download_file_exists(url: str) -> bool:
    name = Path(unquote(str(url or '').split('?', 1)[0])).name
    if not name:
        return False
    return (anomaly_report_utils.ANOMALY_REPORT_OUTPUT_DIR / name).is_file()


def _anomaly_news_source_records(sources: list[str], tasks_by_source: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for source in dict.fromkeys(sources):
        task = tasks_by_source.get(source) or {}
        task_id = str(task.get('task_id') or '')
        if not task_id:
            continue
        records.append({
            'task_id': task_id,
            'task_name': str(task.get('task_name') or ''),
            'start_date': str(task.get('start_date') or ''),
            'end_date': str(task.get('end_date') or ''),
            'article_count': int(task.get('article_count') or 0),
        })
    return records


def public_anomaly_run(run, run_id):
    inf_start, inf_end, _ = infer_anomaly_period_dates(run)
    up_path = str(run.get('upload_path') or '').strip()
    # 访问期改短后，页面上旧稿的证据标签也按新访问期走：访问期之后的新闻只作参考
    last_rep = run.get('last_report') if isinstance(run.get('last_report'), dict) else None
    if last_rep and last_rep.get('platform_briefs'):
        start, end = run.get('field_start') or inf_start, run.get('field_end') or inf_end
        reviewed = anomaly_report_utils.review_briefs(last_rep['platform_briefs'],end,start)
        aligned = anomaly_report_utils.align_evidence(reviewed,start,end,automatic=False)
        run = {**run, 'last_report': {**last_rep, 'platform_briefs': aligned}}
    return {
        **{k: v for k, v in run.items() if k not in ('writing_cases','input_sources','last_report_json','report_versions')},
        'writing_count': len(run.get('writing_cases') or []),
        'run_id': run_id,
        'upload_path': '',
        'prev_upload_path': '',
        'has_upload_file': bool(up_path and Path(up_path).is_file()),
        # 只给页面看导入了什么，不给服务器上的路径
        'deep_dive_inputs': _public_deep_dive_inputs(run),
        'deep_dive_local_path_allowed': _deep_dive_local_path_allowed(),
        'deep_dive_topic_options': [d for d in anomaly_report_utils.platform_attribution._DIMENSION_ORDER if d != '其他'],
        'inferred_field_start': inf_start,
        'inferred_field_end': inf_end,
        'focus_options': anomaly_report_utils.platform_attribution.focus_options(run),
    }


@app.post('/api/anomaly/research-plan')
def api_research_plan():
    import research_plan
    import case_library
    import hypothesis_search
    try:
        run = load_owned_anomaly_run(request.form.get('run_id', ''))
    except ValueError as exc:
        return jsonify(ok=False, error=str(exc)), 400
    project_cases = project_library.references(auth_user_stable_id(current_auth_user() or {}),
                                               request.form.get('project_id', ''), run)
    options = anomaly_report_utils.platform_attribution.focus_options(run)
    note = request.form.get('note', '')[:400]
    matched = research_plan.focus_matches(note, [o for o in options if not o.get("cs_excluded")])
    selected = set(request.form.getlist('selected'))
    if note and matched['ids']:
        selected = set(matched['ids']) | {o['id'] for o in options if o.get('is_cs') and o['id'] in selected}
    chosen = [o for o in options if o['id'] in selected]
    cases = list(run.get('writing_cases') or [])
    filename = run.get('writing_source', '')
    upload = request.files.get('reference')
    imported_count = 0
    if upload and upload.filename:
        filename = Path(upload.filename).name
        mapped_market = request.form.get('reference_market','')
        if mapped_market and mapped_market not in research_plan.MARKET_NAMES:
            return jsonify(ok=False,error='请核对往期归因的市场。'),400
        try:
            imported = research_plan.read_reference(upload.stream, filename)
        except Exception:
            return jsonify(ok=False, error='无法读取 Word，请使用未加密的 .docx 归因稿。'), 400
        if not imported:
            return jsonify(ok=False, error='未找到带 [+] 或 [-] 的「平台 / 归因」或「平台 / 总结」表。'), 400
        for c in imported:
            if not c.get('market') and mapped_market:
                c['market']=mapped_market
        imported_count=len(imported)
        with APP_SETTINGS_RW_LOCK:
            fresh = load_owned_anomaly_run(run['run_id'])
            # Keep the latest file for offline fallback. Other documents live in the owner-scoped index.
            previous=fresh.get('writing_cases') or []
            if previous:
                case_library.library(fresh,('往期稿',previous))
            cases=imported
            fresh.update(writing_cases=cases, writing_source=filename)
            anomaly_report_utils.save_run(fresh, run['run_id'])
    run = {**run,'writing_cases':cases}
    warning=''
    try:
        pool = case_library.library(run,('往期稿',cases) if cases else None)
        if project_cases:
            pool = case_library.merge(pool, project_cases)
        pool = case_library.as_of(pool,next((o['period'].split('→')[-1].strip() for o in chosen if o.get('period')),''))
        if request.form.get('index_only')=='1':
            examples,mode=[],''
        else:
            examples,mode = case_library.rank(pool,chosen,note)
    except Exception:
        app.logger.exception('NPS reference index')
        pool = [c for c in cases if c.get('market') in ('',run['country_code'])]
        examples,mode = research_plan.retrieve(pool,chosen,run['country_code']),'仅当前文件'
        warning='历史库暂不可用，仅显示本项目最近一份材料。'
    if imported_count and any(not c.get('market') for c in cases):
        warning='有段落未识别出市场，仅在本项目显示。请指定文件所属市场后重新导入。'
    profile = case_library.profile(pool,run['country_code'])
    return jsonify(ok=True, **matched, examples=examples, count=len(pool), filename=filename or '历史库',
                   project_count=sum(c.get('origin') == '项目精选' for c in pool),
                   imported=imported_count,warning=warning,template=profile['label'], mode=mode,
                   ideas=hypothesis_search.preview(chosen))




@app.post('/api/anomaly/cs-focus')
def api_anomaly_cs_focus():
    body = request.get_json(silent=True)
    if not isinstance(body, dict) or not isinstance(body.get('ids'), list):
        return jsonify(ok=False, error='请选择本次分析中的指标。'), 400
    try:
        with APP_SETTINGS_RW_LOCK:
            run = load_owned_anomaly_run(body.get('run_id', ''))
            valid = {o['id'] for o in anomaly_report_utils.platform_attribution.focus_options(run)}
            if any(not isinstance(key, str) or key not in valid for key in body['ids']):
                raise ValueError('选择项与本次分析不符，请重新打开记录。')
            if body.get('revision', 0) != run.get('focus_revision', 0):
                return jsonify(ok=False, error='这份清单已在其他页面修改，请刷新后重新核对。'), 409
            run['cs_focus'] = list(dict.fromkeys(body['ids']))
            run['focus_revision'] = run.get('focus_revision', 0) + 1
            run['keyword_plan'] = anomaly_report_utils.platform_attribution.keyword_plan(run)
            anomaly_report_utils.save_run(run, run['run_id'])
        country = run['country_code']
        if (active_anomaly_search_plan(country) or {}).get('run_id') == run['run_id']:
            apply_anomaly_run_plan(run)
        return jsonify(ok=True, run=public_anomaly_run(run, run['run_id']), plan_status=anomaly_plan_status(country))
    except ValueError as exc:
        return jsonify(ok=False, error=str(exc)), 400


@app.route('/api/anomaly/run/<run_id>', methods=['GET'])
def api_anomaly_run(run_id: str):
    try:
        run = load_owned_anomaly_run(run_id)
    except ValueError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 404
    requested_at = str(request.args.get('generated_at') or '').strip()
    last_rep = run.get('last_report') if isinstance(run.get('last_report'), dict) else {}
    current_at = str(last_rep.get('generated_at') or '')
    if requested_at and requested_at != current_at:
        versions = run.get('report_versions') if isinstance(run.get('report_versions'), list) else []
        snapshot = next(
            (item for item in versions if isinstance(item, dict) and str(item.get('generated_at') or '') == requested_at),
            None,
        )
        if snapshot is None:
            return jsonify({'ok': False, 'error': '这份归因稿不存在。'}), 404
        run = _view_archived_anomaly_report(run, snapshot)
    country_code = normalize_country_request(run.get('country_code') or 'mx')
    return jsonify({
        'ok': True,
        'run': public_anomaly_run(run, run_id),
        'plan_status': anomaly_plan_status(country_code),
        'coverage': anomaly_coverage_status(country_code, run),
    })


@app.route('/api/anomaly/latest-run', methods=['GET'])
def api_anomaly_latest_run():
    raw_country = (request.args.get('country_code') or '').strip()
    target_country = normalize_country_request(raw_country) if raw_country else ''
    owner_key = current_task_owner_key()
    best_item: tuple[tuple[Any, ...], str, dict[str, Any]] | None = None
    run_dir = anomaly_report_utils.ANOMALY_RUN_DIR
    if run_dir.exists():
        for path in sorted(run_dir.glob('*.json')):
            run_id = path.stem
            try:
                run = anomaly_report_utils.load_run(run_id)
            except Exception:
                continue
            run_owner = str(run.get('owner_key') or '')
            # 只回到当前账号自己的记录。没有归属的旧记录不要自动出现在别人页面上，管理员也不例外。
            if not run_owner or run_owner != owner_key:
                continue
            run_country = normalize_country_request(run.get('country_code') or 'mx')
            if target_country and run_country != target_country:
                continue
            last_rep = run.get('last_report') if isinstance(run.get('last_report'), dict) else {}
            sort_key = (
                bool(last_rep.get('platform_briefs')),
                not run_id.startswith('demo_'),
                str(last_rep.get('generated_at') or ''),
                str(run.get('created_at') or ''),
                run_id,
            )
            if best_item is None or sort_key > best_item[0]:
                best_item = (sort_key, run_id, run)
    if best_item is None:
        return jsonify({'ok': False, 'error': 'not_found'}), 404
    _, best_run_id, best_run = best_item
    cc = normalize_country_request(best_run.get('country_code') or 'mx')
    return jsonify({
        'ok': True,
        'run': public_anomaly_run(best_run, best_run_id),
        'plan_status': anomaly_plan_status(cc),
        'coverage': anomaly_coverage_status(cc, best_run),
    })


@app.route('/api/anomaly/tasks', methods=['GET'])
def api_anomaly_tasks():
    country_code = normalize_country_request(request.args.get('country_code') or 'mx')
    run_id = (request.args.get('run_id') or '').strip()
    start_date = (request.args.get('start_date') or '').strip()
    end_date = (request.args.get('end_date') or '').strip()
    run_obj: dict[str, Any] | None = None
    if run_id:
        try:
            run_obj = load_owned_anomaly_run(run_id)
        except ValueError:
            run_obj = None
    return jsonify({
        'ok': True,
        'tasks': anomaly_completed_tasks(country_code),
        'plan_status': anomaly_plan_status(country_code),
        'supplement_count': len((run_obj or {}).get('quick_find_rows') or []),
        'coverage': anomaly_coverage_status(country_code, run_obj, start_date=start_date, end_date=end_date),
    })


@app.route('/api/anomaly/crawl', methods=['POST'])
def api_anomaly_crawl():
    body = request.get_json(silent=True) if request.is_json else None
    params = body if isinstance(body, dict) else request.form
    run_id = str(params.get('run_id') or '').strip()
    try:
        run = load_owned_anomaly_run(run_id)
    except ValueError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400
    country_code = normalize_country_request(run.get('country_code') or 'mx')

    def _parse_ids(raw: Any) -> list[Any]:
        if isinstance(raw, list):
            return raw
        text = str(raw or '').strip()
        if not text:
            return []
        return json.loads(text) if text.startswith('[') else [s.strip() for s in text.split(',') if s.strip()]

    raw_focus = params.get('focus_ids')
    raw_excluded = params.get('excluded_ids')
    if raw_focus is not None or raw_excluded is not None:
        try:
            valid_ids = {o['id'] for o in anomaly_report_utils.platform_attribution.focus_options(run)}
            if raw_focus is not None:
                run['cs_focus'] = list(dict.fromkeys(str(k) for k in _parse_ids(raw_focus) if str(k) in valid_ids))
            if raw_excluded is not None:
                run['excluded_focus'] = list(dict.fromkeys(str(k) for k in _parse_ids(raw_excluded) if str(k) in valid_ids))
        except Exception:
            pass
    if 'custom_focus_note' in params:
        run['custom_focus_note'] = str(params.get('custom_focus_note') or '').strip()[:400]

    s_arg = str(params.get('start_date') or params.get('field_start') or '').strip()
    e_arg = str(params.get('end_date') or params.get('field_end') or '').strip()
    s_dt = _parse_ymd_date(s_arg)
    e_dt = _parse_ymd_date(e_arg)
    if s_dt and e_dt:
        if s_dt > e_dt:
            s_dt, e_dt = e_dt, s_dt
        run['field_start'] = s_dt.isoformat()
        run['field_end'] = e_dt.isoformat()
        s_arg, e_arg = run['field_start'], run['field_end']

    run['keyword_plan'] = anomaly_report_utils.platform_attribution.keyword_plan(run)
    anomaly_report_utils.save_run(run, run['run_id'])
    apply_anomaly_run_plan(run)

    cov = anomaly_coverage_status(country_code, run, start_date=s_arg, end_date=e_arg)
    crawl_start = cov['crawl_start']
    crawl_end = cov['crawl_end']

    saved_api = read_current_user_survey_api_settings()
    api_url = news_crawler.clean_text(saved_api.get('survey_api_url'))
    api_model = news_crawler.clean_text(saved_api.get('survey_api_model'))
    api_key = news_crawler.clean_text(saved_api.get('survey_api_key'))
    if api_url and api_model and not api_key:
        api_key = resolve_current_user_api_key_for_model(api_url, api_model, '')
    has_ai = bool(api_url and api_model and api_key)

    platforms = [str(b).strip() for b in (run.get('brands') or []) if str(b).strip()]
    form_data = _DictFormWrapper({
        'country_code': country_code,
        'task_name': f"NPS归因抓取 · {run.get('country_label') or country_code} · {crawl_start}至{crawl_end}",
        'date_mode': 'range',
        'start_date': crawl_start,
        'end_date': crawl_end,
        'news_builtin_platforms': platforms,
        'news_sides': ['media', 'buyer', 'seller'],
        'recall_mode': 'global',
        'survey_filter_mode': USER_DEFAULT_SURVEY_FILTER_MODE if has_ai else 'keyword',
        'survey_api_url': api_url if has_ai else '',
        'survey_api_model': api_model if has_ai else '',
    })

    try:
        argv, news_form_state, news_filter_state = build_news_crawler_argv(form_data)
        news_form_state = {**news_form_state, 'skip_export_prebuild': True}
        if has_ai:
            assert_token_daily_limit_available(
                current_task_owner_key(),
                news_filter_state.get('survey_api_url') or '',
                news_filter_state.get('survey_api_model') or '',
            )
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400

    timing_profile = build_news_timing_profile(argv)
    total_sites, completed_sites, active_sites, selected_platform_count = estimate_news_site_counts(argv)
    job_form_state = {
        **news_form_state,
        'survey_api_url': news_filter_state.get('survey_api_url') or '',
        'survey_api_key': '',
        'survey_api_model': news_filter_state.get('survey_api_model') or '',
        # 任务管理里能跳回这次 NPS 分析
        'anomaly_run_id': str(run.get('run_id') or ''),
    }
    estimate_sec = int(timing_profile.get('total_seconds') or estimate_news_seconds(argv))
    job_id = create_job(
        active_tab='news',
        argv=argv,
        estimate_seconds=estimate_sec,
        country_code=country_code,
        form_state=job_form_state,
        task_kind='news',
        timing_profile=timing_profile,
    )
    update_job(
        job_id,
        status='queued',
        stage='setup',
        total_sites=total_sites,
        completed_sites=completed_sites,
        active_sites=active_sites,
        selected_platform_count=selected_platform_count,
        current_site='Preparing anomaly news crawl',
        progress_message=f'正在抓取 {crawl_start} 至 {crawl_end} 新闻…',
        progress_percent=2,
        news_filter_state=build_news_filter_state(news_filter_state, country_code=country_code),
    )
    run['last_crawl_job_id'] = job_id
    run_job_async(
        job_id=job_id,
        func=xlsx_source_test.main,
        argv=argv,
        active_tab='news',
        country_code=country_code,
        news_form_state=news_form_state,
        news_platforms_text=news_form_state['news_platforms_text'],
        news_sides=news_form_state['news_sides'],
        news_filter_state=news_filter_state,
    )
    # NPS 归因默认双模式：该国支持付费墙专读（日本/德国）时，再并行启动一个专读任务，
    # 用同一份异动搜索计划聚焦付费墙媒体名单。归因稿按 __auto__ 合并该国全部
    # 已完成任务的文章，两个任务的产出会自动汇合。专读任务失败不阻塞主流程。
    paywall_job_id = ''
    if xlsx_source_test.paywall_mode_supported(country_code):
        try:
            paywall_form = _DictFormWrapper({
                **dict(form_data),
                'task_name': f"NPS归因抓取（付费墙专读） · {run.get('country_label') or country_code} · {crawl_start}至{crawl_end}",
                'paywall_mode': 'paywall_exclusive',
            })
            pw_argv, pw_form_state, pw_filter_state = build_news_crawler_argv(paywall_form)
            pw_form_state = {**pw_form_state, 'skip_export_prebuild': True}
            pw_profile = build_news_timing_profile(pw_argv)
            pw_total, pw_completed, pw_active, pw_platforms = estimate_news_site_counts(pw_argv)
            paywall_job_id = create_job(
                active_tab='news',
                argv=pw_argv,
                estimate_seconds=int(pw_profile.get('total_seconds') or estimate_news_seconds(pw_argv)),
                country_code=country_code,
                form_state={
                    **pw_form_state,
                    'survey_api_url': pw_filter_state.get('survey_api_url') or '',
                    'survey_api_key': '',
                    'survey_api_model': pw_filter_state.get('survey_api_model') or '',
                    'anomaly_run_id': str(run.get('run_id') or ''),
                },
                task_kind='news',
                timing_profile=pw_profile,
            )
            update_job(
                paywall_job_id,
                status='queued',
                stage='setup',
                total_sites=pw_total,
                completed_sites=pw_completed,
                active_sites=pw_active,
                selected_platform_count=pw_platforms,
                current_site='Preparing anomaly paywall-exclusive crawl',
                progress_message=f'付费墙专读抓取 {crawl_start} 至 {crawl_end}…',
                progress_percent=2,
                news_filter_state=build_news_filter_state(pw_form_state, country_code=country_code),
            )
            run_job_async(
                job_id=paywall_job_id,
                func=xlsx_source_test.main,
                argv=pw_argv,
                active_tab='news',
                country_code=country_code,
                news_form_state=pw_form_state,
                news_platforms_text=pw_form_state['news_platforms_text'],
                news_sides=pw_form_state['news_sides'],
                news_filter_state=pw_filter_state,
            )
        except Exception:
            app.logger.exception('anomaly paywall-exclusive crawl job failed to start')
            paywall_job_id = ''
    if paywall_job_id:
        run['paywall_crawl_job_id'] = paywall_job_id
    else:
        run.pop('paywall_crawl_job_id', None)
    anomaly_report_utils.save_run(run, run['run_id'])
    return jsonify({
        'ok': True,
        'job_id': job_id,
        'paywall_job_id': paywall_job_id,
        'crawl_start': crawl_start,
        'crawl_end': crawl_end,
        'coverage': cov,
    })


@app.route('/api/anomaly/apply-keywords', methods=['POST'])
def api_anomaly_apply_keywords():
    try:
        run = load_owned_anomaly_run(request.form.get('run_id') or '')
    except ValueError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400
    country_code = normalize_country_request(run.get('country_code') or 'mx')
    anomaly_text = str((run.get('keyword_plan') or {}).get('keyword_text') or '').strip()
    if not anomaly_text:
        return jsonify({'ok': False, 'error': '这次分析没有生成搜索词。'}), 400
    apply_anomaly_run_plan(run)
    return jsonify({'ok': True, 'plan_status': anomaly_plan_status(country_code)})


def apply_anomaly_run_plan(run):
    country_code = normalize_country_request(run.get('country_code') or 'mx')
    anomaly_text = run['keyword_plan']['keyword_text']
    if not anomaly_text:
        write_anomaly_search_plan(country_code, None)
        return
    # 保留原有的默认相关新闻关键词，在后面追加异动方向的关键词块
    base_text = xlsx_source_test.default_related_news_search_keywords_text(country_code)
    write_anomaly_search_plan(country_code, {
        'active': True,
        'run_id': run.get('run_id') or '',
        'applied_at': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        'anomaly_keyword_text': anomaly_text,
        'keyword_text': f'{base_text}\n{anomaly_text}'.strip(),
        'platforms': (run.get('keyword_plan') or {}).get('platforms') or [],
        'blocks': [{'label': b.get('label'), 'block': b.get('block'), 'brands': b.get('brands') or []}
                   for b in (run.get('keyword_plan') or {}).get('blocks') or []],
    })



@app.route('/api/anomaly/clear-keywords', methods=['POST'])
def api_anomaly_clear_keywords():
    country_code = normalize_country_request(request.form.get('country_code') or 'mx')
    write_anomaly_search_plan(country_code, None)
    return jsonify({'ok': True, 'plan_status': anomaly_plan_status(country_code)})


def _resolve_anomaly_field_dates(run: dict[str, Any], start_arg: str = '', end_arg: str = '') -> tuple[str, str]:
    s_dt = _parse_ymd_date(start_arg)
    e_dt = _parse_ymd_date(end_arg)
    if s_dt and e_dt:
        if s_dt > e_dt:
            s_dt, e_dt = e_dt, s_dt
        run['field_start'] = s_dt.isoformat()
        run['field_end'] = e_dt.isoformat()
    effective_start = str(run.get('field_start') or '').strip()
    effective_end = str(run.get('field_end') or '').strip()
    if not effective_start or not effective_end:
        inf_s, inf_e, _ = infer_anomaly_period_dates(run)
        if inf_s and inf_e:
            effective_start, effective_end = inf_s, inf_e
    return effective_start, effective_end


def _resolved_anomaly_api_settings(country_code: str, form: Any) -> dict[str, str]:
    api_settings = survey_api_settings_for_request(country_code, form)
    raw_url = str(api_settings.get('survey_api_url') or '')
    raw_model = str(api_settings.get('survey_api_model') or '')
    fast_model = xlsx_source_test.resolve_model_pair(raw_model)[0] if raw_model else raw_model
    word_model = xlsx_source_test.resolve_word_summary_model(raw_url, raw_model) if (raw_url and raw_model) else raw_model
    xlsx_source_test._FALLBACK_API_MODEL_CONTEXT.set('')
    if raw_url and fast_model:
        api_settings = {
            **api_settings,
            'survey_api_model': fast_model,
            'survey_api_url': xlsx_source_test.canonical_chat_completions_url(raw_url, fast_model),
            'synthesis_api_model': word_model or fast_model,
            'synthesis_api_url': xlsx_source_test.canonical_chat_completions_url(raw_url, word_model or fast_model),
        }
    return api_settings


ANOMALY_REPORT_STALE_SECONDS = 60 * 60


def bind_background_account():
    """Flask copies the request and session into a new thread, but not g."""
    entry = current_auth_user_with_index()
    if not entry or auth_user_is_disabled(entry[1],entry[0]):
        raise ValueError('账号状态已变更，请重新登录。')
    account_scope.bind(current_task_owner_key(),current_user_role()=='admin',auth_user_stable_id(entry[1]))


@app.post('/api/anomaly/report')
def api_anomaly_report():
    form = request.form
    try:
        run = load_owned_anomaly_run((form.get('run_id') or '').strip())
    except ValueError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400
    run_id = run['run_id']
    if form.get('project_id'):
        with project_library.connection() as db:
            project_library.require_member(db, auth_user_stable_id(current_auth_user() or {}), form['project_id'])
    job, claimed = db_store.claim_anomaly_report_job(run_id, uuid.uuid4().hex, ANOMALY_REPORT_STALE_SECONDS)
    job_id = job['job_id']
    background = form.get('background') == '1'
    if not claimed:
        if background:
            return jsonify({'ok': True, 'job_id': job_id, 'run_id': run_id}), 202
        return jsonify({'ok': False, 'error': '这份归因稿正在生成，请查看现有任务。'}), 409

    def update_progress(progress):
        db_store.update_anomaly_report_job(run_id, job_id, {
            'phase': progress.get('phase') or 'prepare',
            'completed': progress.get('completed'),
            'total': progress.get('total'),
        })

    def execute():
        try:
            bind_background_account()
            response = make_response(_generate_anomaly_report(update_progress, job_id))
            payload = response.get_json(silent=True) or {}
        except Exception:
            app.logger.exception('anomaly report job failed: %s', job_id)
            payload = {'ok': False, 'error': '生成归因稿失败，请重试。'}
            response = make_response(jsonify(payload), 500)
        db_store.update_anomaly_report_job(
            run_id, job_id,
            {'phase': 'done'} if payload.get('ok') else {'error': payload.get('error') or '生成归因稿失败，请重试。'},
            status='completed' if payload.get('ok') else 'failed',
        )
        return response

    if not background:
        return execute()
    threading.Thread(target=copy_current_request_context(execute), daemon=True).start()
    return jsonify({'ok': True, 'job_id': job_id, 'run_id': run_id}), 202


@app.get('/api/anomaly/report/status/<run_id>')
def api_anomaly_report_status(run_id: str):
    try:
        run = load_owned_anomaly_run(run_id)
    except ValueError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 404
    job = db_store.load_anomaly_report_job(run_id)
    if not job:
        return jsonify({'ok': True, 'status': 'idle'})
    if job['status'] == 'running' and time.time() - job['updated_at'] >= ANOMALY_REPORT_STALE_SECONDS:
        job['status'] = 'failed'
        job['progress'] = {'error': '生成任务已中断，请重试。'}
    payload = {'ok': True, **job}
    if job['status'] == 'completed' and request.args.get('include') == 'report':
        # The worker may have committed the report after the ownership check above.
        report = load_owned_anomaly_run(run_id).get('last_report') or {}
        if report.get('report_job_id') == job['job_id']:
            payload['report'] = report
    return jsonify(payload)


# ---------- Deep-dive：交叉表、原始数据、大表预览、多国合并 ----------

DEEP_DIVE_DATA_DIR = anomaly_report_utils.ANOMALY_RUN_DIR / 'deep_dive_inputs'
DEEP_DIVE_KINDS = {
    'questionnaire': ({'.docx','.xlsx','.csv','.txt','.json'}, '指标问卷'),
    'tabbook': ({'.xlsx', '.xlsm'}, 'DP 交叉表（tab book）'),
    # Dimensions 的 Raw Data CSV、QC 整理的 ID+OE 表、Decipher 导出的 zip（CSV + datamap）
    'verbatims': ({'.csv', '.txt', '.xlsx', '.xlsm', '.zip'}, '问卷原始数据'),
}


def _deep_dive_local_path_allowed() -> bool:
    """本机文件路径只给本机访问或管理员用：大文件不用上传，但不能让别人借此读服务器上的文件。"""
    try:
        return not account_scope.web_login() and ((request.remote_addr or '') in {'127.0.0.1', '::1'} or current_user_role() == 'admin')
    except RuntimeError:  # 不在请求里调用（后台任务）
        return False


DEEP_DIVE_CACHE_KEEP = 12
DEEP_DIVE_CACHE_VERSION = 5   # 交叉表 / Raw Data 的读法改了就加 1，旧缓存自然不再命中


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open('rb') as handle:
        for chunk in iter(lambda: handle.read(8 << 20), b''):
            digest.update(chunk)
    return digest.hexdigest()


def _write_deep_dive_cache(path: Path, parsed: dict[str, Any]) -> None:
    """读过的交叉表 / Raw Data 结果按文件内容存一份，只留最近 DEEP_DIVE_CACHE_KEEP 份。"""
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(parsed, ensure_ascii=False), encoding='utf-8')
        files = sorted(path.parent.glob('*.json'), key=lambda p: p.stat().st_mtime, reverse=True)
        for old in files[DEEP_DIVE_CACHE_KEEP:]:
            old.unlink(missing_ok=True)
    except OSError:
        app.logger.warning('deep dive cache write failed: %s', path)


def _public_deep_dive_inputs(run: dict[str, Any]) -> dict[str, Any]:
    inputs = run.get('deep_dive_inputs') if isinstance(run.get('deep_dive_inputs'), dict) else {}
    return {kind: inputs.get(kind) for kind in DEEP_DIVE_KINDS if isinstance(inputs.get(kind), dict)}


def _deep_dive_tabbook_mismatch(run: dict[str, Any], parsed: dict[str, Any], what: str = '交叉表') -> str:
    """交叉表的国家或两期和这份归因稿对不上时返回原因：别国、别季度的数字不能写进这份稿。"""
    book_code = str(parsed.get('country_code') or '').strip()
    run_code = str(run.get('country_code') or '').strip()
    if book_code and run_code and normalize_country_request(book_code.lower()) != normalize_country_request(run_code):
        book_label = get_country_config(normalize_country_request(book_code.lower())).get('label') or book_code
        run_label = run.get('country_label') or get_country_config(normalize_country_request(run_code)).get('label') or run_code
        return f'这份{what}是{book_label}的，当前归因稿是{run_label}的，没有导入。请选{run_label}的{what}。'
    # 交叉表常按月份写期次（26Aug、26Nov），看数表按季度（26Q3、2026Q4）：都换成季度再比
    quarter = kpi_anomaly_utils.kpi_table_reader.quarter_label
    waves = [quarter(w) for w in parsed.get('waves') or [] if str(w).strip()]
    rows = run.get('kpi_rows') if isinstance(run.get('kpi_rows'), list) else []
    periods = next((
        (quarter(r.get('prev_period')) if r.get('prev_period') else '', quarter(r.get('curr_period')))
        for r in rows if isinstance(r, dict) and r.get('curr_period')
    ), ('', ''))
    # 大表按交叉表最后两期算变化：最后一期必须是本期，倒数第二期必须是上一期，否则分人群变化比的不是同两期
    if waves and periods[1]:
        last_two = waves[-2:]
        wrong_curr = last_two[-1] != periods[1]
        wrong_prev = len(last_two) == 2 and periods[0] and last_two[0] != periods[0]
        if wrong_curr or wrong_prev:
            return (f'这份{what}比的是 {" → ".join(last_two)}，当前归因稿比的是 {periods[0]} → {periods[1]}，没有导入。'
                    f'请选两期都对得上的{what}。')
    return ''


def _refresh_deep_dive_after_input_change(run_id: str, offline=False) -> str:
    """交叉表 / 原声导入或清除后，立刻按现有数据重建这份稿的大表；重建不了就把旧大表删掉，免得旧原声跟着导出。
    返回 'rebuilt'、'dropped' 或 ''（还没有归因稿）。"""
    run = load_owned_anomaly_run(run_id)
    if not ((run.get('last_report') or {}).get('platform_briefs') or run.get('last_report_json')):
        return ''
    try:
        country_code = normalize_country_request(run.get('country_code') or 'mx')
        synthesis_fn = None if offline else anomaly_report_utils.build_synthesis_fn(_resolved_anomaly_api_settings(country_code, {}))
        anomaly_report_utils.rebuild_deep_dive(run, synthesis_fn=synthesis_fn)
        return 'rebuilt'
    except Exception:
        app.logger.exception('deep dive auto rebuild failed: %s', run_id)
        path = Path(str(run.get('last_report_json') or ''))
        if path.is_file():
            try:
                saved = json.loads(path.read_text(encoding='utf-8'))
                if saved.pop('deep_dive', None) is not None:
                    path.write_text(json.dumps(saved, ensure_ascii=False, indent=2), encoding='utf-8')
            except Exception:
                app.logger.exception('could not drop stale deep dive: %s', run_id)
        return 'dropped'


@app.post('/api/anomaly/deep-dive-data')
def api_anomaly_deep_dive_data():
    """导入（或清除）这次分析的 DP 交叉表 / Raw Data。读出来的结果存成 JSON，上传的原文件读完即删。"""
    form = request.form
    run_id = (form.get('run_id') or '').strip()
    kind = (form.get('kind') or '').strip()
    clear = (form.get('action') or '').strip() == 'clear'
    if kind not in DEEP_DIVE_KINDS:
        return jsonify({'ok': False, 'error': '请选择要导入的数据类型。'}), 400
    try:
        load_owned_anomaly_run(run_id)
    except ValueError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400
    suffixes, kind_label = DEEP_DIVE_KINDS[kind]
    json_path = DEEP_DIVE_DATA_DIR / f"{re.sub(r'[^0-9A-Za-z_-]', '', run_id)}_{kind}.json"
    if clear:
        with APP_SETTINGS_RW_LOCK:
            fresh = load_owned_anomaly_run(run_id)
            inputs = dict(fresh.get('deep_dive_inputs') or {})
            inputs.pop(kind, None)
            inputs.pop({'tabbook':'tabbook_json','questionnaire':'questionnaire_json','verbatims':'verbatim_json'}[kind], None)
            fresh['deep_dive_inputs'] = inputs
            fresh['basis_changed_at'] = datetime.now().strftime('%Y-%m-%d %H:%M:%S.%f')
            anomaly_report_utils.save_run(fresh, run_id)
        json_path.unlink(missing_ok=True)
        refreshed = _refresh_deep_dive_after_input_change(run_id, offline=True) if kind=='questionnaire' else _refresh_deep_dive_after_input_change(run_id)
        return jsonify({'ok': True, 'inputs': _public_deep_dive_inputs(fresh), 'deep_dive_refreshed': refreshed})
    upload = request.files.get('file')
    local_path = (form.get('local_path') or '').strip().strip('"').strip("'")
    temp_path: Path | None = None
    if upload is not None and upload.filename:
        display_name = Path(upload.filename).name
        suffix = Path(display_name).suffix.lower()
        if suffix not in suffixes:
            return jsonify({'ok': False, 'error': f'{kind_label}只支持 {"、".join(sorted(suffixes))} 文件。'}), 400
        ANOMALY_UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
        temp_path = ANOMALY_UPLOAD_DIR / f"{datetime.now().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}_{kind}{suffix}"
        upload.save(temp_path)
        source_path = temp_path
    elif local_path:
        if not _deep_dive_local_path_allowed():
            return jsonify({'ok': False, 'error': '只有在本机打开工具（或管理员）时才能填本机文件路径，请改用上传。'}), 403
        source_path = Path(local_path)
        display_name = source_path.name
        if source_path.suffix.lower() not in suffixes:
            return jsonify({'ok': False, 'error': f'{kind_label}只支持 {"、".join(sorted(suffixes))} 文件。'}), 400
        if not source_path.is_file():
            return jsonify({'ok': False, 'error': f'找不到文件：{local_path}'}), 400
    else:
        return jsonify({'ok': False, 'error': f'请上传{kind_label}，或填本机文件路径。'}), 400
    try:
        # 同一份文件（按内容）读过就直接用上次的结果：同一季度几次上传、几份归因稿常用同一本交叉表
        digest = _file_sha256(source_path)
        run_obj_for_cc = load_owned_anomaly_run(run_id)
        run_cc = str(run_obj_for_cc.get('country_code') or '').strip() if kind != 'tabbook' else ''
        cache_suffix = f'_{run_cc}' if run_cc else ''
        cache_path = DEEP_DIVE_DATA_DIR / 'cache' / f'{kind}_v{DEEP_DIVE_CACHE_VERSION}_{digest}{cache_suffix}.json'
        parsed = anomaly_report_utils.deep_dive.load_json(cache_path)
        cached = parsed is not None
        if parsed is None:
            if kind == 'questionnaire':
                import study_profile
                parsed = study_profile.parse(source_path,run_cc)
            else:
                parsed = tabbook_reader.read_tabbook(source_path) if kind == 'tabbook' else verbatim_reader.read_verbatims(source_path, country_code=run_cc)
            _write_deep_dive_cache(cache_path, parsed)
        if kind == 'verbatims':
            # 原声的期次先看原文件名（上传时存的是临时名，缓存里的也可能是别的文件名）；文件名里没有时，
            # 访问日期落在本期那一季才算认出（数据里的日期可能跨季，对不上就仍请研究员确认，不直接拒收）
            waves = verbatim_reader.waves_from_name(display_name)
            if not waves:
                quarter = kpi_anomaly_utils.kpi_table_reader.quarter_label
                run_rows = load_owned_anomaly_run(run_id).get('kpi_rows') or []
                curr = next((quarter(r.get('curr_period')) for r in run_rows if isinstance(r, dict) and r.get('curr_period')), '')
                waves = [w for w in parsed.get('data_waves') or [] if curr and quarter(w) == curr]
            parsed = {**parsed, 'waves': waves}
        mismatch = _deep_dive_tabbook_mismatch(load_owned_anomaly_run(run_id), parsed, '交叉表' if kind == 'tabbook' else ('指标问卷' if kind=='questionnaire' else '问卷原声'))
        if mismatch:
            raise ValueError(mismatch)
        if kind == 'questionnaire':
            summary = dict(source=display_name,key_metrics=parsed['key_metrics'],waves=parsed['waves'],
                           mapping=[q+' → '+m['metric'] for q,m in parsed['mapping'].items()],
                           unresolved=sorted(parsed.get('unresolved',{})))
            import study_profile
            previous = request.files.get('previous_questionnaire')
            if previous and previous.filename:
                import tempfile
                ext=Path(previous.filename).suffix.lower()
                if ext not in suffixes:
                    raise ValueError('上期问卷文件格式不支持')
                with tempfile.TemporaryDirectory() as folder:
                    prior_path=Path(folder)/('previous'+ext)
                    previous.save(prior_path)
                    prior=study_profile.parse(prior_path,run_cc)
                summary['changes']=parsed['changes']=study_profile.compare(prior,parsed)
                summary['previous_source']=Path(previous.filename).name
        elif kind == 'tabbook':
            summary = {
                'source': display_name, 'brands': list(parsed['brands']), 'waves': parsed.get('waves') or [],
                'country_code': parsed.get('country_code') or '',
                'drilldown_count': sum(len(b.get('drilldowns') or []) for b in parsed['brands'].values()),
                'metric_count': max((len(t) for b in parsed['brands'].values() for t in (b.get('metric_tables') or {}).values()), default=0),
            }
        else:
            counts: dict[str, int] = {}
            for item in parsed['items']:
                counts[item['brand']] = counts.get(item['brand'], 0) + 1
            summary = {'source': display_name, 'respondents': parsed['respondents'], 'count': len(parsed['items']),
                       'by_brand': counts, 'encoding': parsed['encoding']}
            if not parsed.get('waves'):
                summary['warning'] = '文件名里没认出季度（如 26Q4），请确认这是本期的原声。'
            if not parsed.get('country_code'):
                summary['warning'] = (summary.get('warning') or '') + '没认出国家，请确认是本国的原声。'
            if summary.get('warning') and form.get('confirm_unknown') != '1':
                # 认不出季度或国家：先不替换现有原声，等研究员在弹窗里点「确定」再导入
                return jsonify({'ok': False, 'needs_confirm': True,
                                'error': summary['warning'] + '\n点「确定」按本期原声导入；不是的话点「取消」，现有原声不变。'}), 409
        parsed['source'] = display_name
        DEEP_DIVE_DATA_DIR.mkdir(parents=True, exist_ok=True)
        json_path.write_text(json.dumps(parsed, ensure_ascii=False), encoding='utf-8')
    except ValueError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400
    except Exception as exc:
        app.logger.exception('deep dive data import failed: %s', run_id)
        return jsonify({'ok': False, 'error': f'读取失败：{exc}'}), 500
    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)
    summary['imported_at'] = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    summary['cached'] = cached
    with APP_SETTINGS_RW_LOCK:
        fresh = load_owned_anomaly_run(run_id)
        inputs = dict(fresh.get('deep_dive_inputs') or {})
        inputs[kind] = summary
        inputs[{'tabbook':'tabbook_json','questionnaire':'questionnaire_json','verbatims':'verbatim_json'}[kind]] = str(json_path)
        fresh['deep_dive_inputs'] = inputs
        fresh['basis_changed_at'] = datetime.now().strftime('%Y-%m-%d %H:%M:%S.%f')
        anomaly_report_utils.save_run(fresh, run_id)
    refreshed = _refresh_deep_dive_after_input_change(run_id, offline=True) if kind=='questionnaire' else _refresh_deep_dive_after_input_change(run_id)
    message = {'rebuilt': '已导入，大表已按新数据更新。', 'dropped': '已导入。大表没能自动更新，请点「刷新大表」。'}.get(refreshed, '已导入。生成归因稿时会用上。')
    return jsonify({'ok': True, 'inputs': _public_deep_dive_inputs(fresh), 'message': message, 'deep_dive_refreshed': refreshed})


def _report_json_path(run: dict[str, Any], generated_at: str = '') -> str:
    current_at = str(((run.get('last_report') if isinstance(run.get('last_report'), dict) else {}) or {}).get('generated_at') or '')
    if generated_at and generated_at != current_at:
        snapshot = _find_anomaly_report_version(run, generated_at)
        return str((snapshot or {}).get('json_path') or '')
    return str(run.get('last_report_json') or '')


def _sync_reviewed_deep(run,deep,briefs):
    inf_start,inf_end,_ = infer_anomaly_period_dates(run)
    start,end = run.get('field_start') or inf_start,run.get('field_end') or inf_end
    reviewed = anomaly_report_utils.review_briefs(briefs,end,start)
    aligned = anomaly_report_utils.align_evidence(reviewed,start,end,automatic=False)
    return anomaly_report_utils.deep_dive.sync_edits(deep,aligned)


@app.post('/api/anomaly/feishu-draft')
@require_admin
def api_anomaly_feishu_draft():
    import report_feishu
    token, folder = os.getenv('GX_FEISHU_ACCESS_TOKEN'), os.getenv('GX_FEISHU_FOLDER_TOKEN')
    if not (token and folder and logged_in()):
        return forbidden_response()
    if not request.is_json or request.headers.get('X-GX-Draft') != 'confirmed':
        return forbidden_response()
    if request.headers.get('Origin', '').rstrip('/') != request.host_url.rstrip('/'):
        return forbidden_response()
    if not request.content_length or request.content_length > 16 * 1024 * 1024:
        return jsonify(ok=False, error='请缩小报告后再生成飞书草稿。'), 413
    body = request_json_object()
    try:
        run = load_owned_anomaly_run(str(body.get('run_id') or ''))
    except ValueError:
        return jsonify(ok=False, error='找不到当前报告。'), 404
    markup = body.get('html')
    if not isinstance(markup, str) or not markup.strip():
        return jsonify(ok=False, error='缺少报告内容。'), 400
    publisher = report_feishu.Publisher(token)
    try:
        doc = publisher.publish(folder, str(run.get('country_label') or '') + ' NPS 归因草稿', markup)
    except (report_feishu.PublishError, KeyError, TypeError, ValueError, IndexError):
        message = '飞书未完成写入。请检查应用权限及报告格式。'
        if publisher.document_id:
            message += '请先检查部分写入的草稿 ' + publisher.document_id
        return jsonify(ok=False, error=message), 502
    return jsonify(ok=True, document_id=doc)


@app.post('/api/anomaly/deep-dive-view')
def api_anomaly_deep_dive_view():
    """网页预览二级指标大表；带上网页上改过的 platform_briefs 时，归因列用改后的句子。html 用于复制到飞书。"""
    body = request_json_object()
    try:
        run = load_owned_anomaly_run(str(body.get('run_id') or '').strip())
    except ValueError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400
    saved = anomaly_report_utils.deep_dive.load_json(_report_json_path(run, str(body.get('report_generated_at') or '').strip())) or {}
    deep = saved.get('deep_dive')
    if not deep:
        return jsonify({'ok': True, 'deep_dive': None, 'inputs': _public_deep_dive_inputs(run),
                        'message': '这份归因稿生成时还没有二级指标大表，请重新生成。'})
    briefs = body.get('platform_briefs')
    if isinstance(briefs, list) and briefs:
        deep = _sync_reviewed_deep(run,deep,briefs)
    return jsonify({'ok': True, 'deep_dive': deep, 'html': anomaly_report_utils.deep_dive.to_html(deep),
                    'inputs': _public_deep_dive_inputs(run)})


@app.post('/api/anomaly/deep-dive-rebuild')
def api_anomaly_deep_dive_rebuild():
    """用已有归因稿和最新导入的交叉表 / Raw Data 重算二级指标大表与专题，不重跑新闻检索和主归因。"""
    body = request_json_object()
    run_id = str(body.get('run_id') or '').strip()
    try:
        run = load_owned_anomaly_run(run_id)
    except ValueError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400
    asked_at = str(body.get('report_generated_at') or '').strip()
    current_at = str(((run.get('last_report') if isinstance(run.get('last_report'), dict) else {}) or {}).get('generated_at') or '')
    if asked_at and asked_at != current_at:
        # 刷新只改最新一版；拿旧版的归因行刷新会混进最新一版的新闻
        return jsonify({'ok': False, 'error': '这是只读的旧版，不能刷新大表。要刷新，先点归因稿上方「改用这一版」。'}), 409
    country_code = normalize_country_request(run.get('country_code') or 'mx')
    try:
        api_settings = _resolved_anomaly_api_settings(country_code, {})
        synthesis_fn = anomaly_report_utils.build_synthesis_fn(api_settings)
        if body.get('synthesize_evidence') is True:
            if synthesis_fn is None:
                raise ValueError('请先配置可用的 AI 模型')
            deep = anomaly_report_utils.rebuild_deep_dive(run, synthesis_fn=synthesis_fn, synthesize=True)
        else:
            deep = anomaly_report_utils.rebuild_deep_dive(run, synthesis_fn=synthesis_fn)
    except ValueError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400
    except Exception as exc:
        app.logger.exception('deep dive rebuild failed: %s', run_id)
        return jsonify({'ok': False, 'error': f'刷新大表失败：{exc}'}), 500
    briefs = body.get('platform_briefs')
    if isinstance(briefs, list) and briefs:
        deep = _sync_reviewed_deep(run,deep,briefs)
    return jsonify({'ok': True, 'deep_dive': deep, 'html': anomaly_report_utils.deep_dive.to_html(deep),
                    'inputs': _public_deep_dive_inputs(run)})


@app.post('/api/anomaly/export-merged')
def api_anomaly_export_merged():
    """多国合并稿：选两份以上不同国家的归因稿，章节按国家并列。edits 是各稿网页上的修改（可选）。"""
    body = request_json_object()
    run_ids = [str(x).strip() for x in body.get('run_ids') or [] if str(x).strip()]
    run_ids = list(dict.fromkeys(run_ids))
    if len(run_ids) < 2:
        return jsonify({'ok': False, 'error': '请至少选两份归因稿。'}), 400
    edits = body.get('edits') if isinstance(body.get('edits'), dict) else {}
    try:
        runs = [load_owned_anomaly_run(run_id) for run_id in run_ids]
        runs = [{**run, '_inferred_field_start': dates[0], '_inferred_field_end': dates[1]}
                for run, dates in ((run, infer_anomaly_period_dates(run)) for run in runs)]
        codes = [str(run.get('country_code') or '').lower() for run in runs]
        if len(set(codes)) < len(codes):
            return jsonify({'ok': False, 'error': '所选归因稿里有同一个国家的两份，请每个国家只选一份。'}), 400
        import insight_sources
        for run in runs:
            label=run.get('country_label') or run.get('country_code')
            submitted=edits.get(run['run_id']) or {}
            if not isinstance(submitted,dict):
                return jsonify(ok=False,error="合并稿格式有误。"),400
            version=submitted.get('report_generated_at')
            if version and version!=(run.get('last_report') or {}).get('generated_at'):
                return jsonify(ok=False,error=f"{label} 已有更新稿，请刷新后再合并。"),409
            for level,message in insight_sources.changed_inputs(run,ANOMALY_UPLOAD_DIR):
                if level=='error':
                    return jsonify(ok=False,error=f"{label} · {message}"),422
        word_path, excel_path = anomaly_report_utils.export_merged_report(runs, edits)
        _record_merged_export_owner((word_path, excel_path), run_ids)
    except ValueError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400
    except Exception as exc:
        app.logger.exception('merged export failed')
        return jsonify({'ok': False, 'error': f'合并导出失败：{exc}'}), 500
    return jsonify({'ok': True, 'word_download_url': url_for('api_anomaly_download', filename=word_path.name),
                    'excel_download_url': url_for('api_anomaly_download', filename=excel_path.name)})


@app.post('/api/anomaly/reuse-preview')
def api_insight_preview():
    return _generate_anomaly_report(None, None, preview=True)


def _generate_anomaly_report(progress_callback, report_job_id, *, preview=False):
    import insight_memory
    try:
        run = load_owned_anomaly_run(request.form.get('run_id') or '')
    except ValueError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400
    country_code = normalize_country_request(run.get('country_code') or 'mx')
    # 支持前端在点击“查找依据并生成归因稿”时一步提交勾选的 focus_ids 和特别核对说明，无需先点保存按钮
    raw_focus_ids = (request.form.get('focus_ids') or '').strip()
    raw_excluded_ids = (request.form.get('excluded_ids') or '').strip()
    if raw_focus_ids or raw_excluded_ids:
        def _parse_ids(raw):
            if not raw:
                return []
            return json.loads(raw) if raw.startswith('[') else [s.strip() for s in raw.split(',') if s.strip()]
        try:
            valid_ids = {o['id'] for o in anomaly_report_utils.platform_attribution.focus_options(run)}
            run['cs_focus'] = list(dict.fromkeys(str(k) for k in _parse_ids(raw_focus_ids) if str(k) in valid_ids))
            run['excluded_focus'] = list(dict.fromkeys(str(k) for k in _parse_ids(raw_excluded_ids) if str(k) in valid_ids))
            run['selection_saved'] = True
            run['keyword_plan'] = anomaly_report_utils.platform_attribution.keyword_plan(run)
        except Exception:
            pass
    custom_focus_note = (request.form.get('custom_focus_note') or '').strip()[:400]
    # 清空了补充研究重点也要记下来，否则下次打开会冒出上一次的内容
    run['custom_focus_note'] = custom_focus_note
    if 'deep_dive_topics' in request.form:
        # 专题：页面上勾选的方面（如“物流配送、售后服务”），留空 = 按客户平台变化最大的方面自动选
        run['deep_dive_topics'] = [t for t in re.split(r'[,，、\s]+', request.form.get('deep_dive_topics') or '') if t][:6]
    s_arg = (request.form.get('field_start') or request.form.get('start_date') or '').strip()
    e_arg = (request.form.get('field_end') or request.form.get('end_date') or '').strip()
    effective_field_start, effective_field_end = _resolve_anomaly_field_dates(run, s_arg, e_arg)
    raw_article_source = (request.form.get('article_source') or '').strip()
    if not raw_article_source:
        return jsonify({'ok': False, 'error': '请选择一个已完成的抓取任务。'}), 400
    completed_tasks = anomaly_completed_tasks(country_code)
    allowed_sources = [task['article_source'] for task in completed_tasks]
    tasks_by_source = {task['article_source']: task for task in completed_tasks}
    used_sources: list[str] = []
    quick_find_cached = list(run.get('quick_find_rows') or [])
    survey_only = raw_article_source == '__survey_only__'
    auto_source = raw_article_source == '__auto__'
    shared = report_library.public_articles(country_code, effective_field_start, effective_field_end) if auto_source else []
    hydrate_flag = (str(request.form.get('hydrate_body') or '').strip() == '1') or (not auto_source)
    if survey_only:
        selected_sources = []
    elif auto_source:
        selected_sources = allowed_sources
        if not selected_sources and not quick_find_cached and not shared:
            survey_only = True
    elif raw_article_source == ANOMALY_ALL_TASKS:
        selected_sources = allowed_sources
    elif raw_article_source in allowed_sources:
        selected_sources = [raw_article_source]
    else:
        return jsonify({'ok': False, 'error': '所选任务不存在或不属于当前账号。'}), 400
    include_other = str(request.form.get('include_other') or '').lower() in {'1', 'true', 'on', 'yes'}
    try:
        rows = []
        include_external = any(str(b.get('label') or '').startswith('external_') or b.get('direction') == 'logistics' for b in (run.get('keyword_plan') or {}).get('blocks', []))
        for article_source in selected_sources:
            try:
                task_rows = load_anomaly_task_rows(article_source, country_code, include_external=include_external)
            except Exception:
                continue
            if task_rows:
                used_sources.append(article_source)
            rows.extend(task_rows)
        if shared:
            report_library.merge(rows, shared, anomaly_report_utils.article_url)
        if not survey_only and quick_find_cached:
            seen_qf = {
                (anomaly_report_utils.article_url(r) or anomaly_report_utils.clean_text(r.get('title'))).lower()
                for r in rows
                if anomaly_report_utils.article_url(r) or r.get('title')
            }
            for q_row in quick_find_cached:
                q_key = (anomaly_report_utils.article_url(q_row) or anomaly_report_utils.clean_text(q_row.get('title'))).lower()
                if q_key and q_key not in seen_qf:
                    seen_qf.add(q_key)
                    rows.append(dict(q_row))
        if not rows and auto_source and not survey_only:
            return jsonify(ok=False,error='已选任务没有可读取的新闻，请检查市场与任务归属。'),409
        if not rows and not survey_only:
            return jsonify({'ok': False, 'error': '所选任务里没有新闻。'}), 400
        api_settings = {} if survey_only else _resolved_anomaly_api_settings(country_code, request.form)
        stats: dict[str, Any] = {}
        import case_library
        project_cases = project_library.references(auth_user_stable_id(current_auth_user() or {}),
                                                   request.form.get('project_id', ''), run)
        user_id=auth_user_stable_id(current_auth_user() or {})
        with case_library.project_references(project_cases), insight_memory.session("study/"+user_id if user_id else "", preview=preview) as usage:
            result = anomaly_report_utils.generate_anomaly_report(
                rows,
                {
                    **run,
                    'field_start': effective_field_start,
                    'field_end': effective_field_end,
                    'survey_only': survey_only,
                    'audit_survey': request.form.get('audit_survey')=='1',
                    'synthesize_evidence': not preview and not survey_only and request.form.get('auto_synthesis','1')=='1',
                    'custom_focus_note': custom_focus_note,
                    'respondent_quotes': request.form.get('respondent_quotes', ''),
                },
                country_code=country_code, api_settings=api_settings, include_other=include_other,
                hydrate_article_body=hydrate_flag and not preview, stats=stats, progress_callback=progress_callback,
                persist_evidence_path=False,
            )
            if preview:
                return jsonify(ok=False,error="当前版本未提供预览"),409
            result.stats['reuse'] = usage.summary()
            result.stats['research_model'] = api_settings.get('survey_api_model') or 'local'
            result.stats['writing_model'] = api_settings.get('synthesis_api_model') or api_settings.get('survey_api_model') or 'local'
    except insight_memory.PreviewReady as ready:
        return jsonify(ok=True,preview=ready.payload)
    except ValueError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400
    except Exception as exc:
        detail = extract_api_error_detail(exc)
        message = str(exc) or exc.__class__.__name__
        if detail and detail not in message:
            message = f'{message}: {detail}'
        return jsonify({'ok': False, 'error': message}), 500
    report_payload = {
        'ok': True,
        'generated_at': datetime.now().strftime('%Y-%m-%d %H:%M:%S.%f'),
        'report_job_id': report_job_id,
        'stats': result.stats,
        'platform_briefs': result.platform_briefs,
        'word_download_url': '' if result.stats.get('qc_errors') else url_for('api_anomaly_download', filename=result.word_output_path.name),
        'excel_download_url': '' if result.stats.get('qc_errors') else url_for('api_anomaly_download', filename=result.excel_output_path.name),
        # 记下这份归因稿用了哪些抓取任务的新闻，历史里能对上「任务管理」里的任务
        'news_sources': [] if survey_only else _anomaly_news_source_records(used_sources, tasks_by_source),
        'news_source_mode': 'survey_only' if survey_only else ('auto' if auto_source else ('all' if raw_article_source == ANOMALY_ALL_TASKS else 'single')),
        'quick_find_count': 0 if survey_only else len(quick_find_cached),
        'news_warning': '本账号没有可用的新闻任务，本稿仅分析问卷和原声。' if auto_source and survey_only else '',
    }
    try:
        # 生成要跑一两分钟，期间页面可能已保存修改或做过单条检索：重新读一次磁盘上的记录再归档旧稿、写入新稿
        if not db_store.update_anomaly_report_job(run['run_id'], report_job_id, {'phase': 'save'}):
            return jsonify({'ok': False, 'error': '已有更新的生成任务，请打开该任务。'}), 409
        with APP_SETTINGS_RW_LOCK:
            fresh = load_owned_anomaly_run(run['run_id'])
            for key in ('cs_focus', 'excluded_focus', 'selection_saved', 'keyword_plan', 'custom_focus_note', 'field_start', 'field_end', 'deep_dive_topics'):
                if key in run:
                    fresh[key] = run[key]
            _archive_anomaly_report_version(fresh)
            fresh['last_report'] = report_payload
            if getattr(result, 'json_output_path', None):
                fresh['last_report_json'] = str(result.json_output_path)
            anomaly_report_utils.save_run(fresh, fresh['run_id'])
    except Exception:
        app.logger.exception('anomaly report save failed: %s', run.get('run_id'))
        return jsonify({'ok': False, 'error': '归因稿未能保存到历史报告，请重试。'}), 500
    return jsonify(report_payload)


_QUICK_FIND_CANCEL_LOCK = threading.Lock()
_QUICK_FIND_CANCEL_EVENTS: dict[str, tuple[float, str, threading.Event]] = {}


def _prune_quick_find_cancels_locked(now: float) -> None:
    stale = [k for k, (ts, _, _) in _QUICK_FIND_CANCEL_EVENTS.items() if now - ts > 600]
    for k in stale:
        _QUICK_FIND_CANCEL_EVENTS.pop(k, None)


def _register_quick_find_cancel(request_id: str, owner_key: str) -> threading.Event:
    ev = threading.Event()
    if not request_id:
        return ev
    now = time.monotonic()
    with _QUICK_FIND_CANCEL_LOCK:
        _prune_quick_find_cancels_locked(now)
        existing = _QUICK_FIND_CANCEL_EVENTS.get(request_id)
        if existing and existing[1] == owner_key:
            return existing[2]
        _QUICK_FIND_CANCEL_EVENTS[request_id] = (now, owner_key, ev)
    return ev


def _trigger_quick_find_cancel(request_id: str, owner_key: str) -> bool:
    if not request_id:
        return False
    now = time.monotonic()
    with _QUICK_FIND_CANCEL_LOCK:
        _prune_quick_find_cancels_locked(now)
        entry = _QUICK_FIND_CANCEL_EVENTS.get(request_id)
        if entry:
            if entry[1] != owner_key:
                return False
            entry[2].set()
            return True
        # Tombstone event handles quick-find-cancel arriving slightly before quick-find-group registers
        ev = threading.Event()
        ev.set()
        _QUICK_FIND_CANCEL_EVENTS[request_id] = (now, owner_key, ev)
        return True


def _cleanup_quick_find_cancel(request_id: str) -> None:
    if not request_id:
        return
    with _QUICK_FIND_CANCEL_LOCK:
        _QUICK_FIND_CANCEL_EVENTS.pop(request_id, None)


def _anomaly_country_site_items(country_code: str) -> list[dict[str, Any]]:
    """“网址管理”里这个国家配置的站点。"""
    try:
        all_sources = build_project_source_urls_by_country()
        ui_code = next(
            (k for k, v in PROJECT_SOURCE_COUNTRY_CODES.items() if normalize_country_request(v) == country_code),
            country_code,
        )
        return list(all_sources.get(ui_code) or all_sources.get(country_code) or [])
    except Exception:
        return []


def _external_ai_context(params: Any) -> tuple[dict[str, Any], dict[str, dict[str, Any]], list[str]]:
    """外部 AI 两个接口共用：读归因任务、套用页面上的访问期、算出归因组和这次要查的组。"""
    run = load_owned_anomaly_run(str(params.get('run_id') or '').strip())
    s_arg = str(params.get('field_start') or '').strip()
    e_arg = str(params.get('field_end') or '').strip()
    field_start, field_end = _resolve_anomaly_field_dates(run, s_arg, e_arg)
    run = {**run, 'field_start': field_start, 'field_end': field_end}
    include_other = str(params.get('include_other') or '').lower() in {'1', 'true', 'on', 'yes'}
    groups = external_ai_search.attribution_groups(run, include_other)
    raw_ids = params.get('group_ids') or []
    if isinstance(raw_ids, str):
        raw_ids = [x for x in re.split(r'[,\s]+', raw_ids) if x]
    scope = [str(x) for x in raw_ids if str(x) in groups]
    return run, groups, scope


def _external_ai_known_urls(run: dict[str, Any], group_ids: list[str]) -> dict[str, list[str]]:
    """每组已经用上的新闻链接（上次生成的依据）。"""
    known: dict[str, list[str]] = {gid: [] for gid in group_ids}
    path = str(run.get('last_report_json') or '').strip()
    if path and Path(path).is_file():
        try:
            saved = json.loads(Path(path).read_text(encoding='utf-8'))
        except Exception:
            saved = {}
        for card in saved.get('attribution_evidence') or []:
            gid = card.get('anomaly_id')
            url = anomaly_report_utils.clean_text(card.get('url'))
            if gid in known and url and card.get('role') in {'main', 'support', 'contradict', 'review'} and url not in known[gid]:
                known[gid].append(url)
    return known


@app.post('/api/anomaly/external-prompt')
def api_anomaly_external_prompt():
    params = request_json_object()
    try:
        run, groups, scope = _external_ai_context(params)
    except ValueError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400
    if not scope:
        return jsonify({'ok': False, 'error': '请至少选一个指标组。'}), 400
    try:
        plan = anomaly_report_utils.platform_attribution.keyword_plan(run)
    except Exception:
        plan = run.get('keyword_plan') or {}
    country_code = normalize_country_request(run.get('country_code') or 'mx')
    hosts: list[str] = []
    for item in _anomaly_country_site_items(country_code):
        host = (urlparse(str(item.get('url') or '')).hostname or '').lower()
        host = host[4:] if host.startswith('www.') else host
        if host and host not in hosts and not any(s in host for s in external_ai_search.SEARCH_HOSTS):
            hosts.append(host)
    prompt = external_ai_search.build_prompt(
        run, scope, groups=groups, plan=plan,
        known_urls_by_group=_external_ai_known_urls(run, scope),
        site_hosts=hosts[:10],
        show_numbers=bool(params.get('show_numbers')),
    )
    return jsonify({'ok': True, 'prompt': prompt, 'group_count': len(scope), 'chars': len(prompt)})


@app.post('/api/anomaly/external-check')
def api_anomaly_external_check():
    params = request_json_object()
    text = str(params.get('text') or '')[:200000]
    if not text.strip():
        return jsonify({'ok': False, 'error': '请先把 AI 的回复粘贴进来。'}), 400
    try:
        run, groups, scope = _external_ai_context(params)
    except ValueError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400
    parsed = external_ai_search.extract_items(text)
    if not parsed['items']:
        message = '没读到新闻：回复里没有【新闻开始】这类标记，也没有链接。请让 AI 按指令的格式重写一遍。'
        if parsed['format'] == 'prompt':
            message = '贴进来的是查找指令本身，请贴 AI 的回复。'
        elif parsed['not_found']:
            message = 'AI 说这些组都没找到新闻。'
        return jsonify({'ok': True, 'items': [], 'format': parsed['format'], 'message': message,
                        'not_found': [{'id': g, 'label': external_ai_search.group_label(groups[g])} for g in parsed['not_found'] if g in groups]})
    check_links = params.get('check_links', True) is not False
    results = external_ai_search.check_items(
        parsed['items'], run, groups, scope=scope or list(groups),
        known_urls_by_group=_external_ai_known_urls(run, list(groups)),
        fetch=(lambda row: news_summary_utils.fetch_article_body_context(
            row, timeout=10, country_code=str(run.get('country_code') or ''))) if check_links else None,
    )
    not_found = [g for g in parsed['not_found'] if g in groups]
    return jsonify({
        'ok': True,
        'items': results,
        'format': parsed['format'],
        'truncated': bool(parsed.get('truncated')),
        'not_found': [{'id': g, 'label': external_ai_search.group_label(groups[g])} for g in not_found],
        'group_labels': {gid: external_ai_search.group_label(t) for gid, t in groups.items()},
    })


@app.post('/api/anomaly/quick-find-cancel')
def api_anomaly_quick_find_cancel():
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        try:
            body = json.loads(request.get_data(as_text=True) or '{}')
        except Exception:
            body = {}
    if not isinstance(body, dict):
        body = {}
    request_id = str((body or {}).get('request_id') or request.form.get('request_id') or '').strip()[:120]
    cancelled = _trigger_quick_find_cancel(request_id, current_user_storage_key())
    return jsonify({'ok': True, 'cancelled': cancelled})


@app.post('/api/anomaly/quick-find-group')
def api_anomaly_quick_find_group():
    body = request.get_json(silent=True) if request.is_json else None
    params = body if isinstance(body, dict) else request.form
    run_id = str(params.get('run_id') or '').strip()
    group_id = str(params.get('group_id') or '').strip()
    custom_query = str(params.get('custom_query') or '').strip()[:240]
    request_id = str(params.get('request_id') or '').strip()[:120]
    wide_window = str(params.get('wide_window') or '').lower() in {'1', 'true', 'on', 'yes'}
    if not group_id:
        return jsonify({'ok': False, 'error': '缺少需要查找的归因组编号。'}), 400
    cancel_event = _register_quick_find_cancel(request_id, current_user_storage_key())
    try:
        try:
            run = load_owned_anomaly_run(run_id)
        except ValueError as exc:
            return jsonify({'ok': False, 'error': str(exc)}), 400

        country_code = normalize_country_request(run.get('country_code') or 'mx')
        s_arg = str(params.get('field_start') or params.get('start_date') or '').strip()
        e_arg = str(params.get('field_end') or params.get('end_date') or '').strip()
        effective_field_start, effective_field_end = _resolve_anomaly_field_dates(run, s_arg, e_arg)
        include_other = str(params.get('include_other') or '').lower() in {'1', 'true', 'on', 'yes'}
        quotes_text = str(params.get('respondent_quotes') or '')

        existing_rows: list[dict[str, Any]] = list(run.get('quick_find_rows') or [])
        for task in anomaly_completed_tasks(country_code):
            try:
                existing_rows.extend(load_anomaly_task_rows(task['article_source'], country_code, include_external=True))
            except Exception:
                continue

        country_site_items = _anomaly_country_site_items(country_code)
        # 外部 AI 查到、用户贴回来的新闻：不再联网搜，直接当作这次补搜到的新闻走同一套核对
        external_rows = [r for r in (external_ai_search.sanitize_row(x) for x in (params.get('external_rows') or [])[:30]) if r] \
            if isinstance(params.get('external_rows'), list) else []

        existing_section_cards: list[dict[str, Any]] = []
        last_json_path = str(run.get('last_report_json') or '').strip()
        if last_json_path and Path(last_json_path).is_file():
            try:
                saved_preview = json.loads(Path(last_json_path).read_text(encoding='utf-8'))
                existing_section_cards = list(saved_preview.get('attribution_evidence') or [])
            except Exception:
                existing_section_cards = []

        api_settings = _resolved_anomaly_api_settings(country_code, params)
        t0 = time.monotonic()
        try:
            res = anomaly_report_utils.quick_find_group_evidence(
                existing_rows,
                {
                    **run,
                    'audit_survey': params.get('audit_survey') is True,
                    'synthesize_evidence': params.get('auto_synthesis') is True,
                    'field_start': effective_field_start,
                    'field_end': effective_field_end,
                    'respondent_quotes': quotes_text,
                },
                group_id,
                country_code=country_code,
                api_settings=api_settings,
                custom_query=custom_query,
                include_other=include_other,
                wide_window=wide_window,
                country_site_items=country_site_items,
                existing_section_cards=existing_section_cards,
                cancel_check=cancel_event.is_set,
                search_fn=(lambda *args, **kwargs: [dict(r) for r in external_rows]) if external_rows else None,
            )
        except ValueError as exc:
            return jsonify({'ok': False, 'error': str(exc)}), 400
        except anomaly_report_utils.crawler_runtime.CrawlCancelled:
            return jsonify({'ok': False, 'cancelled': True, 'error': '已取消本次单条检索。'}), 499
        except Exception as exc:
            detail = extract_api_error_detail(exc)
            message = str(exc) or exc.__class__.__name__
            if detail and detail not in message:
                message = f'{message}: {detail}'
            return jsonify({'ok': False, 'error': f'单条查证失败：{message}'}), 500
    finally:
        _cleanup_quick_find_cancel(request_id)

    elapsed = round(time.monotonic() - t0, 1)
    updated_line = res.get('group_line')
    updated_headline = res.get('headline_line')
    word_url = ''
    excel_url = ''

    # 缓存单条新抓到的文章并原位更新 last_report 中对应的这一条及所属平台总述句。这是同一稿的修改，不要收进 report_versions。
    if res.get('fresh_rows'):
        seen_urls = {anomaly_report_utils.article_url(r).lower() for r in res['fresh_rows'] if anomaly_report_utils.article_url(r)}
        kept_old = [r for r in (run.get('quick_find_rows') or []) if anomaly_report_utils.article_url(r).lower() not in seen_urls]
        run['quick_find_rows'] = (res['fresh_rows'] + kept_old)[:80]

    last_rep = run.get('last_report') if isinstance(run.get('last_report'), dict) else None
    report_changed = False
    if updated_line and last_rep and isinstance(last_rep.get('platform_briefs'), list):
        for brief in last_rep['platform_briefs']:
            rich = brief.get('rich') or []
            replaced_idx = -1
            for idx, item in enumerate(rich):
                if item.get('kind') == 'group' and item.get('group_id') == group_id:
                    rich[idx] = updated_line
                    replaced_idx = idx
                    break
            if replaced_idx >= 0:
                if updated_headline:
                    for h_idx in range(replaced_idx - 1, -1, -1):
                        if rich[h_idx].get('kind') == 'headline':
                            rich[h_idx] = updated_headline
                            break
                brief['attribution'] = anomaly_report_utils.platform_attribution.brief_text(rich)
                report_changed = True
        if res.get('fresh_rows'):
            last_rep['quick_find_count'] = len(run.get('quick_find_rows') or [])
        inf_start,inf_end,_=infer_anomaly_period_dates(run)
        start,end=run.get('field_start') or inf_start,run.get('field_end') or inf_end
        last_rep['platform_briefs']=anomaly_report_utils.align_evidence(
            anomaly_report_utils.review_briefs(last_rep['platform_briefs'],end,start),start,end,automatic=False)
        updated_line=next((item for b in last_rep['platform_briefs'] for item in b.get('rich') or []
                           if item.get('kind')=='group' and item.get('group_id')==group_id),updated_line)
        if last_json_path and Path(last_json_path).is_file():
            try:
                saved_json = json.loads(Path(last_json_path).read_text(encoding='utf-8'))
                kept_ev = [c for c in (saved_json.get('attribution_evidence') or []) if c.get('anomaly_id') != group_id]
                saved_json['attribution_evidence'] = kept_ev + (res.get('group_cards') or [])
                saved_json['platform_briefs'] = last_rep['platform_briefs']
                if saved_json.get('deep_dive'):
                    saved_json['deep_dive'] = _sync_reviewed_deep(run,saved_json['deep_dive'],last_rep['platform_briefs'])
            except Exception:
                return jsonify(ok=False,error='无法读取原稿，未保存补搜结果。'),409
        try:
            if last_json_path and Path(last_json_path).is_file():
                import uuid as _uuid
                revised=Path(last_json_path).with_name('anomaly_report_'+country_code+'_edited_'+_uuid.uuid4().hex+'.json')
                revised.write_text(json.dumps(saved_json,ensure_ascii=False,indent=2),encoding='utf-8')
                run['last_report_json']=str(revised)
                last_rep['json_path']=str(revised)
            word_path, excel_path = anomaly_report_utils.export_edited_report(run, last_rep['platform_briefs'])
            word_url = url_for('api_anomaly_download', filename=word_path.name)
            excel_url = url_for('api_anomaly_download', filename=excel_path.name)
            last_rep['word_download_url'] = word_url
            last_rep['excel_download_url'] = excel_url
            last_rep.setdefault('stats',{})['verified_documents']=run.get('_verified_documents',{})
            run.pop('_verified_documents',None)
        except Exception:
            app.logger.exception("Failed to verify revised reports")
            return jsonify(ok=False,error='补搜后文档一致性校验未通过，原稿与下载链接已保留。'),422
    try:
        # 单条检索耗时较长，期间页面可能已保存过修改记录或导出成品：以磁盘上最新的为准，不覆盖
        try:
            on_disk = anomaly_report_utils.load_run(run['run_id'])
            for keep_key in ('report_edits', 'last_export'):
                if keep_key in on_disk:
                    run[keep_key] = on_disk[keep_key]
        except Exception:
            pass
        if report_changed:
            # 稿子内容变了：以前导出的成品已过期，历史里点下载时会按最新内容重新导出
            run.pop('last_export', None)
        anomaly_report_utils.save_run(run, run['run_id'])
    except Exception:
        app.logger.exception('Failed to save revised report')
        return jsonify(ok=False,error='补搜结果保存失败，未更新下载链接。'),500

    fresh_cnt = int(res.get('fresh_count') or 0)
    cand_cnt = int(res.get('candidate_count') or 0)
    card_cnt = len((updated_line or {}).get('cards') or []) if isinstance(updated_line, dict) else 0
    hints: list[str] = []
    if res.get('auto_widened'):
        hints.append('已自动扩窗至近 1 年')
    elif res.get('wide_window_used'):
        hints.append('近 1 年宽窗')
    if res.get('translated_terms'):
        hints.append('已扩搜当地语词：' + '、'.join(res['translated_terms'][:3]))
    if res.get('site_domains_used'):
        hints.append('含配置站：' + '、'.join(res['site_domains_used'][:2]))
    if res.get('ai_queries_used'):
        hints.append('含AI联想词：' + '、'.join(res['ai_queries_used'][:2]))
    extra_hint = ('；' + '；'.join(hints)) if hints else ''
    external_outcome = external_ai_search.outcome_summary(external_rows, res.get('group_cards') or []) if external_rows else None
    if external_outcome is not None:
        o = external_outcome
        parts = [f'{o["used"]} 条用作依据'] if o['used'] else []
        if o['review']:
            parts.append(f'{o["review"]} 条待复核')
        if o['contradict']:
            parts.append(f'{o["contradict"]} 条方向相反')
        if o['background']:
            parts.append(f'{o["background"]} 条只能作背景')
        if o['unused']:
            parts.append(f'{o["unused"]} 条工具判断与该指标无关、不是本国或时间不符，没用上')
        msg = f'已核对外部 AI 查到的 {len(external_rows)} 条新闻（耗时 {elapsed}s）：' + '，'.join(parts or ['都没用上']) + '。'
    elif card_cnt > 0:
        msg = f'已完成单条快搜（耗时 {elapsed}s{extra_hint}）：新抓取 {fresh_cnt} 篇，比对 {cand_cnt} 条候选，当前匹配 {card_cnt} 条相关依据。'
    elif fresh_cnt > 0:
        msg = f'已新搜 {fresh_cnt} 篇新闻并比对 {cand_cnt} 条候选（耗时 {elapsed}s{extra_hint}），暂未命中符合该指标主题的直接依据，可换具体关键词或勾选放宽时间窗重试。'
    else:
        msg = f'已完成本条库内复筛与定向快搜（{elapsed}s{extra_hint}，比对 {cand_cnt} 条），暂未找到新证据，可输入补充搜索词或勾选放宽时间窗再试。'

    return jsonify({
        'ok': True,
        'group_id': group_id,
        'group_line': updated_line,
        'headline_line': updated_headline,
        'fresh_count': fresh_cnt,
        'candidate_count': cand_cnt,
        'used_local_rag_fallback': bool(res.get('used_local_rag_fallback')),
        'external_outcome': external_outcome,
        'wide_window_used': bool(res.get('wide_window_used')),
        'auto_widened': bool(res.get('auto_widened')),
        'translated_terms': res.get('translated_terms') or [],
        'site_domains_used': res.get('site_domains_used') or [],
        'ai_queries_used': res.get('ai_queries_used') or [],
        'elapsed_seconds': elapsed,
        'message': msg,
        'word_download_url': word_url,
        'excel_download_url': excel_url,
    })


ANOMALY_EDITS_MAX_BYTES = 2 * 1024 * 1024


def _anomaly_saved_timestamp(value: Any) -> float:
    try:
        parsed = datetime.fromisoformat(str(value or '').replace('Z', '+00:00'))
        # Legacy saves used a local timestamp without an offset.
        return parsed.timestamp()
    except (ValueError, OSError, OverflowError):
        return float('-inf')


def _anomaly_edit_is_older(previous: dict[str, Any], record: dict[str, Any]) -> bool:
    return (previous.get('report_generated_at') == record.get('report_generated_at')
            and _anomaly_saved_timestamp(previous.get('saved_at')) > _anomaly_saved_timestamp(record.get('saved_at')))


def _anomaly_edits_record(body: dict[str, Any], run: dict[str, Any]) -> dict[str, Any] | None:
    """前端的修改记录（改写、删除、补充、小结），只接受针对当前这次生成结果的。"""
    edits = body.get('edits')
    if not isinstance(edits, dict):
        return None
    last_rep = run.get('last_report') if isinstance(run.get('last_report'), dict) else {}
    generated_at = str(body.get('report_generated_at') or '')
    if not last_rep.get('platform_briefs') or generated_at != str(last_rep.get('generated_at') or ''):
        return None
    if len(json.dumps(edits, ensure_ascii=False)) > ANOMALY_EDITS_MAX_BYTES:
        raise ValueError('修改内容过大，请精简后再保存。')
    raw_saved_at = body.get('saved_at')
    if raw_saved_at and _anomaly_saved_timestamp(raw_saved_at) == float('-inf'):
        raise ValueError('无法识别修改时间，请刷新后重试。')
    saved_at = (datetime.fromtimestamp(_anomaly_saved_timestamp(raw_saved_at), timezone.utc)
                if raw_saved_at else datetime.now(timezone.utc)).isoformat()
    return {'edits': edits, 'report_generated_at': generated_at, 'saved_at': saved_at, 'saved_by': current_task_owner_key()}


def _save_anomaly_run_fields(run_id: str, fields: dict[str, Any], report_download_urls: tuple[str, str, str] | None = None) -> None:
    """只更新 run 里的几个字段：重新从磁盘读一次再写，避免覆盖同时进行的单条检索等其他写入。"""
    with APP_SETTINGS_RW_LOCK:
        fresh = load_owned_anomaly_run(run_id)
        updates = dict(fields)
        if report_download_urls is not None:
            generated_at = report_download_urls[2]
            current_at = str((fresh.get('last_report') or {}).get('generated_at') or '')
            if generated_at != current_at:
                snapshot = _find_anomaly_report_version(fresh, generated_at)
                if snapshot is not None and updates.get('last_export'):
                    snapshot['last_export'] = updates['last_export']
                    anomaly_report_utils.save_run(fresh, fresh['run_id'])
                return
            record = updates.get('report_edits')
            if record and _anomaly_edit_is_older(fresh.get('report_edits') or {}, record):
                updates.pop('report_edits')
        fresh.update(updates)
        if report_download_urls is not None:
            word_url, excel_url, generated_at = report_download_urls
            last_rep = fresh.get('last_report')
            if isinstance(last_rep, dict) and str(last_rep.get('generated_at') or '') == generated_at:
                last_rep['word_download_url'] = word_url
                last_rep['excel_download_url'] = excel_url
        anomaly_report_utils.save_run(fresh, fresh['run_id'])


@app.post('/api/anomaly/check-quotes')
def api_anomaly_check_quotes():
    """生成前先按后端同一套规则核对用户原声，避免抓完十几分钟新闻才报格式错误。"""
    body = request_json_object()
    run_id = str(body.get('run_id') or '').strip()
    text = str(body.get('respondent_quotes') or '')
    try:
        run = load_owned_anomaly_run(run_id)
    except ValueError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400
    if not text.strip():
        return jsonify({'ok': True, 'count': 0})
    try:
        parsed = anomaly_report_utils.platform_attribution.parse_quotes(
            text, anomaly_report_utils.platform_attribution.survey_rows(run, run.get('anomalies') or []),
        )
    except ValueError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400
    return jsonify({'ok': True, 'count': sum(len(items) for items in parsed.values())})


@app.post('/api/anomaly/save-edits')
def api_anomaly_save_edits():
    body = request_json_object()
    run_id = str(body.get('run_id') or '').strip()
    try:
        with APP_SETTINGS_RW_LOCK:
            run = load_owned_anomaly_run(run_id)
            record = _anomaly_edits_record(body, run)
            if record is None:
                return jsonify({'ok': False, 'error': '这份修改对应的归因稿已重新生成，未保存。'}), 409
            previous = run.get('report_edits') or {}
            if _anomaly_edit_is_older(previous, record):
                return jsonify({'ok': False, 'error': '历史报告里已有更新的修改。请打开历史报告核对。'}), 409
            run['report_edits'] = record
            anomaly_report_utils.save_run(run, run_id)
    except ValueError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400
    return jsonify({'ok': True, 'saved_at': record['saved_at']})


@app.route('/api/anomaly/history', methods=['GET'])
def api_anomaly_history():
    """当前账号的 NPS 归因成品，含已归档的旧稿。没有归属账号的旧记录只对管理员显示。"""
    owner_key = current_task_owner_key()
    is_admin = current_user_role() == 'admin'
    items: list[dict[str, Any]] = []
    run_dir = anomaly_report_utils.ANOMALY_RUN_DIR
    for path in sorted(run_dir.glob('*.json')) if run_dir.exists() else []:
        try:
            run = json.loads(path.read_text(encoding='utf-8'))
        except Exception:
            continue
        run_owner = str(run.get('owner_key') or '')
        if not ((run_owner and run_owner == owner_key) or (is_admin and not run_owner)):
            continue
        period = _anomaly_comparison_period(run)
        quarter = _anomaly_history_quarter(period, str(run.get('source_filename') or ''))
        versions = run.get('report_versions') if isinstance(run.get('report_versions'), list) else []
        for snapshot in versions:
            if not isinstance(snapshot, dict):
                continue
            archived = _anomaly_history_item(
                run, path.stem, snapshot,
                current=False,
                edits_rec=snapshot.get('report_edits') if isinstance(snapshot.get('report_edits'), dict) else {},
                export_rec=snapshot.get('last_export') if isinstance(snapshot.get('last_export'), dict) else {},
                period=period, quarter=quarter,
            )
            if archived:
                items.append(archived)
        last_rep = run.get('last_report') if isinstance(run.get('last_report'), dict) else {}
        current_item = _anomaly_history_item(
            run, path.stem, last_rep,
            current=True,
            edits_rec=run.get('report_edits') if isinstance(run.get('report_edits'), dict) else {},
            export_rec=run.get('last_export') if isinstance(run.get('last_export'), dict) else {},
            period=period, quarter=quarter,
        )
        if current_item:
            items.append(current_item)
    items.sort(key=lambda item: (item['generated_at'], item['current'], item['run_id']), reverse=True)
    return jsonify({'ok': True, 'items': items})


@app.post('/api/anomaly/export-edited')
def api_anomaly_export_edited():
    body = request_json_object()
    feedback_count=0
    feedback_warning=''
    run_id = str(body.get('run_id') or '').strip()
    briefs = body.get('platform_briefs')
    if not run_id or not isinstance(briefs, list) or not briefs:
        return jsonify({'ok': False, 'error': '缺少归因稿内容或分析记录编号。'}), 400
    summary_override = body.get('platform_summary') if isinstance(body.get('platform_summary'), str) else None
    requested_at = str(body.get('report_generated_at') or '').strip()
    snapshot: dict[str, Any] | None = None
    try:
        run = load_owned_anomaly_run(run_id)
        current_at = str(((run.get('last_report') if isinstance(run.get('last_report'), dict) else {}) or {}).get('generated_at') or '')
        if requested_at and requested_at != current_at:
            # 从历史打开的以前版本：用那一版自己的证据明细导出，导出记录记在那一版上
            snapshot = _find_anomaly_report_version(run, requested_at)
            if snapshot is None:
                return jsonify({'ok': False, 'error': '这份归因稿已不存在，请刷新历史记录后再试。'}), 409
        generated_at = requested_at if snapshot is not None else current_at
        export_run = _view_archived_anomaly_report(run, snapshot) if snapshot is not None else run
        inferred = infer_anomaly_period_dates(export_run)
        export_run = {**export_run, '_inferred_field_start': inferred[0], '_inferred_field_end': inferred[1]}
        if summary_override is None:
            summary_override = (((export_run.get('last_report') or {}).get('stats') or {}).get('platform_summary') or '')
        checks=insight_qc.check(export_run,briefs,summary_override,uploads=ANOMALY_UPLOAD_DIR)
        if checks['errors']:
            return jsonify(ok=False,error='请先改正数字或来源错误。',qc=checks),422
        word_path, excel_path = anomaly_report_utils.export_edited_report(
            export_run, briefs, summary_override, version_stamp=generated_at or None, deep_images=body.get('deep_images'),
        )
    except ValueError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400
    except Exception as exc:
        return jsonify({'ok': False, 'error': f'导出失败：{exc}'}), 500
    word_url = url_for('api_anomaly_download', filename=word_path.name)
    excel_url = url_for('api_anomaly_download', filename=excel_path.name)
    # 记下这次导出的成品和对应的修改，历史记录里能找回“最终版”
    try:
        export_rec: dict[str, Any] = {
            'word_download_url': word_url, 'excel_download_url': excel_url,
            'verified_documents':export_run.get('_verified_documents',{}),
            'qc_counts':checks['counts'], 'qc_warnings':checks['warnings'],
            'exported_at': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'report_generated_at': generated_at,
        }
        if snapshot is not None:
            _save_anomaly_version_export(run_id, generated_at, export_rec)
        else:
            fields: dict[str, Any] = {'last_export': export_rec}
            record = _anomaly_edits_record(body, run)
            if record is not None:
                fields['report_edits'] = record
                export_rec['edits_saved_at'] = record['saved_at']
            else:
                old_edits = run.get('report_edits') if isinstance(run.get('report_edits'), dict) else {}
                if str(old_edits.get('report_generated_at') or '') == generated_at:
                    export_rec['edits_saved_at'] = str(old_edits.get('saved_at') or '')
            _save_anomaly_run_fields(run_id, fields, report_download_urls=(word_url, excel_url, generated_at))
            if record and isinstance(record.get('edits'),dict):
                import case_library
                with APP_SETTINGS_RW_LOCK:
                    current=load_owned_anomaly_run(run_id)
                    if (current.get('report_edits')==record and
                            (current.get('last_report') or {}).get('generated_at')==generated_at):
                        checked = anomaly_report_utils.review_briefs(
                            current['last_report']['platform_briefs'],current.get('field_end') or inferred[1],
                            current.get('field_start') or inferred[0])
                        feedback = case_library.confirmed({**current,'last_report':{**current['last_report'],'platform_briefs':checked}},record['edits'])
                        case_library.library(current,('CS',feedback))
                        feedback_count=len(feedback)
                    else:
                        feedback_warning='已有更新版本，本次修改未加入历史库。'
        if not feedback_warning:
            insight_review.remember_export(auth_user_stable_id(current_auth_user() or {}), export_run, briefs)
    except Exception:
        app.logger.exception('anomaly export record failed: %s', run_id)
        feedback_warning='报告已导出，记录保存异常，请检查本机历史库。'
    return jsonify({'ok': True, 'word_download_url': word_url, 'excel_download_url': excel_url,
                    'feedback_count':feedback_count,'feedback_warning':feedback_warning,
                    'verified_documents':export_run.get('_verified_documents',{}),'qc':checks})


def _find_anomaly_report_version(run: dict[str, Any], generated_at: str) -> dict[str, Any] | None:
    versions = run.get('report_versions') if isinstance(run.get('report_versions'), list) else []
    return next((item for item in versions if isinstance(item, dict) and str(item.get('generated_at') or '') == generated_at), None)


def _save_anomaly_version_export(run_id: str, generated_at: str, export_rec: dict[str, Any]) -> None:
    with APP_SETTINGS_RW_LOCK:
        fresh = load_owned_anomaly_run(run_id)
        snapshot = _find_anomaly_report_version(fresh, generated_at)
        if snapshot is None:
            return
        edits_rec = snapshot.get('report_edits') if isinstance(snapshot.get('report_edits'), dict) else {}
        snapshot['last_export'] = {**export_rec, 'edits_saved_at': str(edits_rec.get('saved_at') or '')}
        anomaly_report_utils.save_run(fresh, fresh['run_id'])


@app.post('/api/anomaly/restore-version')
def api_anomaly_restore_version():
    """把历史里的某一版改回当前版本继续编辑；原来的当前版本收进历史，不会丢。"""
    body = request_json_object()
    run_id = str(body.get('run_id') or '').strip()
    generated_at = str(body.get('generated_at') or '').strip()
    try:
        with APP_SETTINGS_RW_LOCK:
            fresh = load_owned_anomaly_run(run_id)
            snapshot = _find_anomaly_report_version(fresh, generated_at)
            if snapshot is None:
                return jsonify({'ok': False, 'error': '这份归因稿已不存在，请刷新历史记录后再试。'}), 404
            _archive_anomaly_report_version(fresh)
            fresh['report_versions'] = [
                item for item in fresh.get('report_versions') or []
                if not (isinstance(item, dict) and str(item.get('generated_at') or '') == generated_at)
            ]
            fresh['last_report'] = _anomaly_report_payload_from_version(snapshot)
            fresh['last_report_json'] = str(snapshot.get('json_path') or '')
            for key in ('report_edits', 'last_export'):
                if isinstance(snapshot.get(key), dict):
                    fresh[key] = snapshot[key]
            anomaly_report_utils.save_run(fresh, fresh['run_id'])
    except ValueError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400
    country_code = normalize_country_request(fresh.get('country_code') or 'mx')
    return jsonify({
        'ok': True,
        'run': public_anomaly_run(fresh, run_id),
        'coverage': anomaly_coverage_status(country_code, fresh),
    })


@app.post('/api/anomaly/update-settings')
def api_anomaly_update_settings():
    """在已上传（或历史恢复）的分析记录上直接更新阈值、国家、研究背景和调研日期，无需重新拖入文件。"""
    body = request_json_object()
    run_id = str(body.get('run_id') or '').strip()
    try:
        with APP_SETTINGS_RW_LOCK:
            run = load_owned_anomaly_run(run_id)
            old_settings = dict(run.get('settings') or {})
            old_min_gap = float(old_settings.get('min_gap', 2.0))
            old_min_seg_gap = float(old_settings.get('min_segment_gap', 5.0))
            try:
                min_gap = _anomaly_threshold(body.get('min_gap'), old_min_gap)
                min_segment_gap = _anomaly_threshold(body.get('min_segment_gap'), old_min_seg_gap)
            except (TypeError, ValueError):
                return jsonify({'ok': False, 'error': '阈值必须是数字。'}), 400
            min_gap = min(max(min_gap, 0.1), 20.0)
            min_segment_gap = min(max(min_segment_gap, 0.5), 50.0)
            threshold_changed = (min_gap != old_min_gap or min_segment_gap != old_min_seg_gap)

            run['settings'] = {**old_settings, 'min_gap': min_gap, 'min_segment_gap': min_segment_gap}
            if 'study_context' in body:
                run['study_context'] = str(body.get('study_context') or '').strip()[:300]
            if 'country_code' in body and str(body.get('country_code') or '').strip():
                cc = normalize_country_request(body.get('country_code'))
                if cc != normalize_country_request(run.get('country_code') or '') and (run.get('last_report') or run.get('report_versions')):
                    # 已经出过归因稿的项目不能换国家：否则日本的数据会以德国报告的名义导出
                    return jsonify({'ok': False, 'error': '这个项目已经生成过归因稿，不能改国家。要做别的国家，请重新上传那个国家的表格。'}), 409
                run['country_code'] = cc
                run['country_label'] = get_country_config(cc).get('label') or cc
            if 'field_start' in body or 'field_end' in body:
                fs = str(body.get('field_start') if 'field_start' in body else (run.get('field_start') or '')).strip()
                fe = str(body.get('field_end') if 'field_end' in body else (run.get('field_end') or '')).strip()
                try:
                    fs, fe = _anomaly_field_date_pair(fs, fe)
                except ValueError as exc:
                    return jsonify({'ok': False, 'error': str(exc)}), 400
                if (fs, fe) != (str(run.get('field_start') or ''), str(run.get('field_end') or '')):
                    run['basis_changed_at'] = datetime.now().strftime('%Y-%m-%d %H:%M:%S.%f')
                run['field_start'] = fs
                run['field_end'] = fe
                # 勾了「按推定」的日期照样用来筛新闻，但处处标“推定”；手填的日期清掉这个标记
                run['field_dates_estimated'] = bool(body.get('field_dates_estimated')) and bool(fs and fe)

            if body.get('confirm_country') is True and body.get('country_code') == run.get('country_code'):
                run['country_needs_confirmation'] = False
            old_long_baseline = str(old_settings.get('long_baseline') or '')
            old_sheet_name = str(run.get('sheet_name') or '')
            old_brand_hint = str(run.get('brand_hint') or '')
            new_long_baseline = str(body.get('long_baseline') if 'long_baseline' in body else old_long_baseline).strip()[:20]
            new_sheet_name = str(body.get('sheet_name') if 'sheet_name' in body else old_sheet_name).strip()[:80]
            new_brand_hint = str(body.get('brand') if 'brand' in body else old_brand_hint).strip()[:60]
            file_opt_changed = (
                new_long_baseline != old_long_baseline
                or new_sheet_name != old_sheet_name
                or new_brand_hint != old_brand_hint
            )
            up_path_str = str(run.get('upload_path') or '').strip()
            prev_up_str = str(run.get('prev_upload_path') or '').strip()
            if file_opt_changed and up_path_str and Path(up_path_str).is_file():
                cc_for_survey = normalize_country_request(run.get('country_code') or 'mx')
                reanalyzed = kpi_anomaly_utils.analyze_kpi_file(
                    Path(up_path_str),
                    prev_path=Path(prev_up_str) if (prev_up_str and Path(prev_up_str).is_file()) else None,
                    brand=new_brand_hint,
                    survey_path=anomaly_survey_path(cc_for_survey),
                    min_gap=min_gap,
                    min_segment_gap=min_segment_gap,
                    sheet_name=new_sheet_name,
                    long_baseline=new_long_baseline,
                    country_code=cc_for_survey,
                ).to_dict()
                for k in ('kpi_rows', 'anomalies', 'brands', 'sources', 'warnings', 'settings', 'long_term', 'segment_comparisons'):
                    if k in reanalyzed:
                        run[k] = reanalyzed[k]
                run['sheet_name'] = new_sheet_name
                run['brand_hint'] = new_brand_hint
                threshold_changed = True
            elif run.get('kpi_rows'):
                records = kpi_anomaly_utils.records_from_kpi_rows(run['kpi_rows'])
                if records:
                    max_main = int(old_settings.get('max_main') or 15)
                    anomalies = kpi_anomaly_utils.detect_anomalies(
                        records,
                        min_gap=min_gap,
                        min_segment_gap=min_segment_gap,
                        max_main=max_main,
                    )
                    run['anomalies'] = [anomaly.to_dict() for anomaly in anomalies]
            if threshold_changed:
                run['excluded_focus'] = []
                run['cs_focus'] = anomaly_report_utils.platform_attribution.initial_focus(run)
                run['selection_saved'] = False
            run['keyword_plan'] = anomaly_report_utils.platform_attribution.keyword_plan(run)
            anomaly_report_utils.save_run(run, run_id)
        cc = normalize_country_request(run.get('country_code') or 'mx')
        apply_anomaly_run_plan({**run, 'run_id': run_id})
        return jsonify({
            'ok': True,
            'run_id': run_id,
            'run': public_anomaly_run(run, run_id),
            'plan_status': anomaly_plan_status(cc),
            'coverage': anomaly_coverage_status(cc, run),
        })
    except ValueError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400


@app.post('/api/anomaly/delete-history')
def api_anomaly_delete_history():
    """删除当前账号历史中的某一版归因稿（或整份记录）。"""
    body = request_json_object()
    run_id = str(body.get('run_id') or '').strip()
    generated_at = str(body.get('generated_at') or '').strip()
    delete_all = bool(body.get('delete_all'))
    try:
        with APP_SETTINGS_RW_LOCK:
            fresh = load_owned_anomaly_run(run_id)
            last_rep = fresh.get('last_report') if isinstance(fresh.get('last_report'), dict) else {}
            current_at = str(last_rep.get('generated_at') or '')
            versions = fresh.get('report_versions') if isinstance(fresh.get('report_versions'), list) else []
            author_id = auth_user_stable_id(current_auth_user() or {})
            if not delete_all and generated_at and generated_at != current_at:
                remaining = [
                    item for item in versions
                    if not (isinstance(item, dict) and str(item.get('generated_at') or '') == generated_at)
                ]
                if len(remaining) == len(versions):
                    return jsonify({'ok': False, 'error': '这份归因稿已不存在。'}), 404
                project_library.withdraw_source(author_id, fresh['run_id'], generated_at)
                insight_review.withdraw(author_id, fresh['run_id'], generated_at)
                fresh['report_versions'] = remaining
                anomaly_report_utils.save_run(fresh, fresh['run_id'])
                return jsonify({'ok': True, 'deleted': 'version', 'run_id': run_id})
            valid_versions = [item for item in versions if isinstance(item, dict) and (item.get('platform_briefs') or [])]
            if not delete_all and valid_versions:
                project_library.withdraw_source(author_id, fresh['run_id'], current_at)
                insight_review.withdraw(author_id, fresh['run_id'], current_at)
                valid_versions.sort(key=lambda item: str(item.get('generated_at') or ''))
                promoted = valid_versions.pop()
                promoted_at = str(promoted.get('generated_at') or '')
                fresh['report_versions'] = valid_versions
                fresh['last_report'] = _anomaly_report_payload_from_version(promoted)
                fresh['last_report_json'] = str(promoted.get('json_path') or '')
                for key in ('report_edits', 'last_export'):
                    if isinstance(promoted.get(key), dict):
                        fresh[key] = promoted[key]
                    else:
                        fresh.pop(key, None)
                anomaly_report_utils.save_run(fresh, fresh['run_id'])
                return jsonify({
                    'ok': True,
                    'deleted': 'current_version',
                    'run_id': run_id,
                    'promoted_generated_at': promoted_at,
                })
            project_library.withdraw_source(author_id, fresh['run_id'])
            insight_review.withdraw(author_id, fresh['run_id'])
            anomaly_report_utils.delete_run(fresh['run_id'])
            return jsonify({'ok': True, 'deleted': 'run', 'run_id': run_id})
    except ValueError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400


@app.route('/api/anomaly/quotes-template', methods=['GET'])
def api_anomaly_quotes_template():
    """下载 7 列用户原声 Excel 模板，便于 CS 直接按列填写后复制粘贴。"""
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = '用户原声模板'
    headers = [
        '平台（必填）', '题号（必填）', '外文原话（必填）',
        '中文译文（可选）', '用户画像（可选）', '细分人群（可选）', '本期/长线（可选）',
    ]
    sheet.append(headers)
    for cell in sheet[1]:
        cell.font = Font(bold=True, color='FFFFFF')
        cell.fill = PatternFill('solid', fgColor='1D4ED8')
        cell.alignment = Alignment(horizontal='center', vertical='center')
    sheet.append([
        'TikTok Shop', 'C6_1', 'Delivery was much faster than before.',
        '配送比以前快了很多。', '女性 25-34岁', 'Total', '本期',
    ])
    for idx, width in enumerate((18, 12, 42, 34, 20, 16, 14), start=1):
        col_letter = chr(ord('A') + idx - 1)
        sheet.column_dimensions[col_letter].width = width
    sheet.freeze_panes = 'A2'
    buf = io.BytesIO()
    workbook.save(buf)
    buf.seek(0)
    return send_file(
        buf,
        as_attachment=True,
        download_name='NPS用户原声模板.xlsx',
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )


@app.route('/api/anomaly/download/<path:filename>', methods=['GET'])
def api_anomaly_download(filename: str):
    safe_name = Path(filename or '').name
    if not safe_name or safe_name != filename or Path(safe_name).suffix.lower() not in ANOMALY_DOWNLOAD_SUFFIXES:
        return jsonify({'ok': False, 'error': '无效的下载文件名。'}), 400
    base_dir = anomaly_report_utils.ANOMALY_REPORT_OUTPUT_DIR.resolve()
    path = (base_dir / safe_name).resolve()
    if base_dir not in path.parents or not path.is_file():
        return jsonify({'ok': False, 'error': '文件不存在或不可下载。'}), 404
    if not _anomaly_download_allowed(safe_name):
        return jsonify({'ok': False, 'error': '无权下载这份报告。'}), 403
    expected = str(request.args.get('verified') or '')
    if request.args.get('compact')=='1' and not expected:
        return jsonify(ok=False,error='请先核对归因稿。'),400
    if expected:
        import hashlib, io, hmac
        data=path.read_bytes()
        if not re.fullmatch('[a-f0-9]{64}',expected) or not hmac.compare_digest(expected,hashlib.sha256(data).hexdigest()):
            return jsonify(ok=False,error="这份文件已在另一窗口更新，请重新核对后下载。"),409
        if request.args.get('compact')=='1':
            if path.suffix.lower()!='.docx':
                return jsonify(ok=False,error='请选择 Word 归因稿。'),400
            try:
                compact=insight_qc.compact_verified(data)
            except ValueError as exc:
                return jsonify(ok=False,error=str(exc)),422
            return send_file(compact,as_attachment=True,download_name='平台归因_'+safe_name,max_age=0)
        return send_file(io.BytesIO(data), as_attachment=True,download_name=safe_name,max_age=0)
    return send_file(path, as_attachment=True, download_name=safe_name)


def _merged_owner_dir() -> Path:
    return anomaly_report_utils.ANOMALY_RUN_DIR / 'merged_exports'


def _record_merged_export_owner(paths, run_ids: list[str]) -> None:
    """多国合并稿不属于某一条分析记录：另记一份归属，下载时按做合并的账号放行。"""
    folder = _merged_owner_dir()
    folder.mkdir(parents=True, exist_ok=True)
    record = {'owner_key': current_task_owner_key(), 'run_ids': list(run_ids), 'created_at': datetime.now().isoformat(timespec='seconds')}
    for path in paths:
        (folder / f'{Path(path).name}.json').write_text(json.dumps(record, ensure_ascii=False), encoding='utf-8')


def _anomaly_download_allowed(file_name: str) -> bool:
    """报告文件只给它所属分析记录的账号下载；权限和打开记录一样（本人，或管理员看没有归属的旧记录）。"""
    owner_key = current_task_owner_key()
    is_admin = current_user_role() == 'admin'
    referenced = False
    merged = _merged_owner_dir() / f'{file_name}.json'
    if merged.is_file():
        try:
            owner = str(json.loads(merged.read_text(encoding='utf-8')).get('owner_key') or '')
        except Exception:
            owner = ''
        return bool(owner and owner == owner_key) or is_admin
    for run_path in anomaly_report_utils.ANOMALY_RUN_DIR.glob('*.json'):
        try:
            text = run_path.read_text(encoding='utf-8')
        except Exception:
            continue
        if file_name not in text:
            continue
        try:
            run = json.loads(text)
        except Exception:
            continue
        if file_name not in {p.name for p in anomaly_report_utils.run_file_paths(run)}:
            continue
        referenced = True
        owner = str(run.get('owner_key') or '')
        if (owner and owner == owner_key) or (not owner and is_admin):
            return True
    # 找不到归属记录的旧文件（记录已删除）只有管理员能下
    return is_admin and not referenced


@app.route('/favicon.ico', methods=['GET'])
def favicon():
    """浏览器会自己请求 /favicon.ico：直接给站点图标，不跳登录页。"""
    response = send_from_directory(app.static_folder, 'kantar-favicon.svg', mimetype='image/svg+xml', max_age=86400)
    return response


@app.errorhandler(HTTPException)
def handle_api_http_exception(exc: HTTPException):
    if request.path.startswith('/api/'):
        code = int(exc.code or 500)
        msg = '接口不存在（404）：若刚更新过后台代码，请重启服务。' if code == 404 else (exc.description or f'请求失败（HTTP {code}）')
        return jsonify({'ok': False, 'error': msg}), code
    return exc


def warm_up_home_page_caches() -> None:
    """服务启动后在后台先做首页最慢的几件事：编译页面模板、解析各国问卷模板、补录 token 记录。
    第一次打开首页就不用多等几秒。哪一步失败都只记日志，不影响正常使用。"""
    def survey_templates() -> None:
        for country_code, _label in country_options():
            load_default_survey_indicators(country_code)
            bht_path = ecommerce_bht_mapping_xlsx_path(country_code)
            if bht_path:
                load_survey_indicators_cached(bht_path)

    steps = (
        ('page template', lambda: app.jinja_env.get_template('user_app.html')),
        ('survey templates', survey_templates),
        ('token usage', backfill_token_usage_records),
    )
    for label, step in steps:
        try:
            with app.app_context():
                step()
        except Exception:
            app.logger.warning('home page warm-up failed: %s', label, exc_info=True)


def start_home_page_warmup() -> threading.Thread:
    thread = threading.Thread(target=warm_up_home_page_caches, name='home-page-warmup', daemon=True)
    thread.start()
    return thread


project_routes.install(sys.modules[__name__])
import insight_routes
insight_routes.install(sys.modules[__name__])


if __name__ == '__main__':
    install_terminal_signal_guards()
    start_home_page_warmup()
    app.run(host='0.0.0.0', port=int(os.environ.get('PORT') or 8000), debug=False, use_reloader=False)
