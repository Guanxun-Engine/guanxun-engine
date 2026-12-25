"""外部 AI 查新闻：生成给其他 AI 的查找指令，解析它返回的结果，并逐条核对后交给单指标补搜流程。

用法：
1. build_prompt()：按选中的归因组写一段指令，用户复制给 ChatGPT / Kimi / 豆包等能联网的 AI；
2. extract_items()：用户把 AI 的回复整段贴回来，这里尽量把它读成一条条新闻（JSON、表格、纯链接都认）；
3. check_items()：逐条核对（链接、日期、重复、原文能否打开、原话是否在原文里），
   通过的整理成与抓取结果同样格式的新闻行，再走单指标补搜那套相关性和方向核查，不直接进稿子。
"""

from __future__ import annotations

import json
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from gx_similarity import text_similarity
from typing import Any, Callable, Sequence
from urllib.parse import urlparse

import anomaly_report as ar
import kpi_anomaly
import news_summary
import platform_attribution as pa

# 指令里请 AI 查的时间范围：访问期前 PROMPT_LOOKBACK_DAYS 天到访问期结束
PROMPT_LOOKBACK_DAYS = 60
# 核对时的界限：访问期结束后 LATE_GRACE_DAYS 天以后发布的不收；比访问期早 EARLIEST_DAYS 天以上的不收
LATE_GRACE_DAYS = 7
EARLIEST_DAYS = ar.WINDOW_BEFORE_DAYS
MAX_PER_GROUP = 5
MAX_ITEMS = 40
ROW_TEXT_LIMITS = {'title': 300, 'summary': 1200, 'article_body_excerpt': 5000, 'source_name': 120}

LANG_NAMES = {
    'ja': '日语', 'en': '英语', 'es': '西班牙语', 'pt': '葡萄牙语', 'fr': '法语', 'de': '德语', 'it': '意大利语',
    'ko': '韩语', 'id': '印尼语', 'th': '泰语', 'vi': '越南语', 'ms': '马来语', 'zh': '中文', 'ar': '阿拉伯语',
    'nl': '荷兰语', 'pl': '波兰语', 'tr': '土耳其语', 'sv': '瑞典语', 'tl': '菲律宾语',
}
SEARCH_HOSTS = ('google.', 'bing.com', 'search.yahoo', 'duckduckgo.com', 'baidu.com', 'news.google.com', 'yandex.')

FIELD_ALIASES = {
    'group': ('group', 'group_id', 'groupid', 'id', '组', '编号', '指标组', '组编号', '指标组编号'),
    'platform': ('platform', 'brand', '平台', '品牌'),
    'title': ('title', 'headline', '标题', '新闻标题', '原文标题'),
    'date': ('date', 'published', 'published_at', 'publish_date', 'pub_date', '日期', '发布日期', '发布时间', '时间'),
    'source': ('source', 'media', 'outlet', 'publisher', '来源', '媒体', '来源媒体'),
    'url': ('url', 'link', 'href', '链接', '原文链接', '网址'),
    'summary': ('summary', 'content', 'description', '摘要', '内容', '内容摘要', '新闻内容'),
    'quote': ('quote', 'excerpt', 'original', '原话', '原文摘录', '摘录', '原文'),
    'relation': ('relation', 'reason', 'why', 'relevance', '关系', '与指标的关系', '理由', '为什么相关'),
    'direction': ('direction', 'effect', '方向', '影响方向'),
}
_ALIAS_TO_FIELD = {alias.lower(): field for field, aliases in FIELD_ALIASES.items() for alias in aliases}

# 纯文本回复的边界（2026-12-12）：整段在【回复开始】【回复结束】之间，每条新闻在【新闻开始】【新闻结束】之间，
# 字段一行一个、以【字段名】开头。指令和解析共用这几张表，改名时两边一起变。
PLAIN_MARKS = {'reply_start': '回复开始', 'reply_end': '回复结束', 'item_start': '新闻开始', 'item_end': '新闻结束',
               'not_found': '没找到'}
PLAIN_FIELDS = (('group', '组编号'), ('platform', '平台'), ('title', '标题'), ('date', '日期'), ('source', '媒体'),
                ('url', '链接'), ('summary', '摘要'), ('quote', '原话'), ('relation', '关系'), ('direction', '方向'))
PLAIN_FIELD_HINTS = {
    'group': '上面指标组的编号，如 {gid}',
    'platform': '新闻说的是哪个平台',
    'title': '原文标题，保持原语言',
    'date': '发布日期，写成 YYYY-MM-DD',
    'source': '媒体名',
    'url': '具体新闻页的网址，直接写网址',
    'summary': '用中文两三句说清发生了什么、什么时候、影响谁',
    'quote': '从原文原样复制的一句关键的话，保持原语言，不要翻译',
    'relation': '用中文一句话说明它为什么能解释这个指标的变化',
    'direction': '同向、反向、说不清，三选一',
}
PROMPT_HEAD = '你是电商行业的新闻研究员。请联网搜索真实新闻，帮我解释下面这些消费者调研指标为什么变化。'
PROMPT_TAIL = '最后再检查一遍格式：没有代码块和 JSON；第一行和最后一行是回复开始、结束标记；每条新闻都有开始和结束标记；字段名和【】都原样照抄。'


# ---------- 归因组 ----------

def attribution_groups(run: dict[str, Any], include_other: bool = False) -> dict[str, dict[str, Any]]:
    """与归因稿、单指标补搜同一口径的归因组（P0001…）。"""
    anomalies = [a for a in run.get('anomalies') or [] if include_other or a.get('rank_group') != 'other']
    targets = pa.attribution_targets(pa.make_sections(run, anomalies))
    return {t['anomaly_id']: t for t in targets}


def _group_brand(target: dict[str, Any]) -> str:
    return (target.get('brands') or [''])[0]


def _group_topic(target: dict[str, Any]) -> str:
    """与归因稿每一行显示的维度名一致（如“搜索与发现”）。"""
    items = target.get('items') or []
    if items:
        try:
            name = pa._attribution_dimension(items[0])
            if name:
                return name
        except Exception:
            pass
    labels = [x for x in (target.get('direction_labels') or []) if x]
    if labels:
        return '、'.join(labels)
    return (items[0].get('dimension_zh') or items[0].get('dimension') or '') if items else ''


def _group_direction(target: dict[str, Any]) -> str:
    total = sum(float(i.get('gap') or 0) for i in target.get('items') or [])
    return 'up' if total > 0 else ('down' if total < 0 else 'flat')


def group_label(target: dict[str, Any]) -> str:
    arrow = {'up': '上升', 'down': '下降', 'flat': '持平'}[_group_direction(target)]
    return f"{_group_brand(target)} · {_group_topic(target)} · {arrow}"


def _size_word(gap: float) -> str:
    size = abs(gap)
    return '大幅' if size >= 8 else ('明显' if size >= 4 else '小幅')


def _item_line(item: dict[str, Any], *, show_numbers: bool) -> str:
    gap = float(item.get('gap') or 0)
    segment = item.get('segment_label') if item.get('segment') and item.get('segment') != kpi_anomaly.SEGMENT_TOTAL else ''
    who = f"（{segment}）" if segment else ''
    if show_numbers:
        sig = '，统计显著' if item.get('significant') else ''
        return f"{item.get('label')}{who}：{float(item.get('prev') or 0):.1f} → {float(item.get('curr') or 0):.1f}（{gap:+.1f} pt{sig}）"
    word = '上升' if gap > 0 else ('下降' if gap < 0 else '持平')
    return f"{item.get('label')}{who}：{_size_word(gap)}{word}" if gap else f"{item.get('label')}{who}：持平"


def _block_terms(block: str) -> list[str]:
    # 块可能是 (A OR B) (C OR D) 这样几组括号连写，拆平成词表
    parts = re.split(r'\s+OR\s+|[()]', block)
    return [t.strip().strip('"').strip() for t in parts if t.strip().strip('"').strip()]


def group_search_terms(plan: dict[str, Any], group_id: str, limit: int = 10) -> dict[str, list[str]]:
    """关键词计划里属于这一组的词，按语言分开。"""
    by_lang: dict[str, list[str]] = {}
    for block in plan.get('blocks') or []:
        if group_id not in (block.get('anomaly_ids') or []):
            continue
        lang = str(block.get('language') or '').lower()
        bucket = by_lang.setdefault(lang, [])
        for term in _block_terms(str(block.get('block') or '')):
            if term not in bucket and len(bucket) < limit:
                bucket.append(term)
    return {lang: terms for lang, terms in by_lang.items() if terms}


def prompt_window(field_start: date | None, field_end: date | None) -> tuple[date | None, date | None]:
    if not field_start or not field_end:
        return None, None
    return field_start - timedelta(days=PROMPT_LOOKBACK_DAYS), field_end


def _local_languages(plan: dict[str, Any]) -> list[str]:
    langs = []
    for block in plan.get('blocks') or []:
        lang = str(block.get('language') or '').lower()
        if lang and lang not in {'en', 'multi'} and lang not in langs:
            langs.append(lang)
    return langs


# ---------- 指令 ----------

def build_prompt(
    run: dict[str, Any],
    group_ids: Sequence[str],
    *,
    groups: dict[str, dict[str, Any]],
    plan: dict[str, Any],
    known_urls_by_group: dict[str, list[str]] | None = None,
    site_hosts: Sequence[str] = (),
    show_numbers: bool = False,
) -> str:
    field_start = ar.parse_date(run.get('field_start'))
    field_end = ar.parse_date(run.get('field_end'))
    win_start, win_end = prompt_window(field_start, field_end)
    country = ar.clean_text(run.get('country_label')) or ar.clean_text(run.get('country_code'))
    langs = [LANG_NAMES.get(x, x) for x in _local_languages(plan)]
    lang_text = f"请优先用{'、'.join(langs)}搜当地媒体，其次英文媒体" if langs else '请优先搜当地媒体，其次英文媒体'
    known_urls_by_group = known_urls_by_group or {}

    # 2026-12-12 起整段指令是纯文本：不出现代码块、JSON、Markdown 符号；【】只用作回复里的字段边界。
    lines: list[str] = []
    lines.append(PROMPT_HEAD)
    lines.append('')
    lines.append('一、背景')
    lines.append(f'市场：{country}。{lang_text}。下面的指标名是中文，请自己翻成当地语言再搜。')
    lines.append('调研：消费者对电商平台的评价（NPS 及分项指标），比较的是上一期和本期。')
    if field_start and field_end:
        lines.append(f'本期访问期：{field_start.isoformat()} 至 {field_end.isoformat()}。')
        lines.append(f'只要 {win_start.isoformat()} 至 {win_end.isoformat()} 之间发布的新闻；访问期内的最优先，访问期之前的只能作背景，请少给。')
    note = ar.clean_text(run.get('custom_focus_note'))
    if note:
        lines.append(f'研究方特别关注：{note}')
    lines.append('')
    lines.append('二、要查的指标组（每组单独查）')
    for gid in group_ids:
        target = groups.get(gid)
        if not target:
            continue
        lines.append('')
        lines.append(f'[{gid}] {group_label(target)}')
        for item in target.get('items') or []:
            lines.append(f'  {_item_line(item, show_numbers=show_numbers)}')
        terms = group_search_terms(plan, gid)
        brand = _group_brand(target)
        if terms:
            for lang, words in terms.items():
                lines.append(f"  可用搜索词（{LANG_NAMES.get(lang, lang or '多语言')}）：{brand} + " + ' / '.join(words))
        else:
            lines.append(f'  可用搜索词：{brand} + 上面指标的关键词')
        known = [u for u in known_urls_by_group.get(gid, []) if u][:8]
        if known:
            lines.append('  已经有的新闻（不要重复给）：' + '  '.join(known))
    if site_hosts:
        lines.append('')
        lines.append('三、可以优先看的网站')
        lines.append('、'.join(list(site_hosts)[:10]))
    lines.append('')
    lines.append('四、要求')
    lines.append('（1）只要能解释“用户感受为什么变了”的具体事件：平台政策、新功能、促销活动、物流配送、费用和退款规则、监管处罚、安全事故、口碑事件、竞品动作等。不要股价、财报数字和泛泛的行业评论。')
    lines.append('（2）每条必须是能打开的具体新闻页链接，不要搜索结果页、首页或栏目页。不确定链接真实存在就不要写。')
    lines.append('（3）绝对不要编造新闻、链接、日期或原话。某组找不到合适的新闻，就不给它写条目，把组编号写在最后的“没找到”里。')
    lines.append('（4）方向相反的新闻（可能让指标往反方向变的）也要，方向写“反向”；能解释这个变化的写“同向”；说不清写“说不清”。')
    lines.append(f'（5）每组最多 {MAX_PER_GROUP} 条，按相关程度从高到低排。')
    lines.append('（6）原话从原文里原样复制一句关键的话（保持原语言，不要翻译），我会用它核对原文。')
    lines.append('')
    lines.append('五、回复格式（必须严格照做，我会用程序按【】标记逐条读取）')
    lines.append('（1）只输出纯文本：不要代码块，不要 JSON，不要表格，不要 Markdown 排版（井号标题、星号加粗、列表符号都不要）。')
    lines.append('（2）第一行单独写回复开始标记，最后一行单独写回复结束标记，这两行之外不要写任何字。')
    lines.append('（3）每条新闻从新闻开始标记写到新闻结束标记，中间每个字段占一行：【字段名】原样照抄，内容紧跟在后面写完，不要换行；没有的写“无”。')
    lines.append('（4）所有新闻写完后，单独一行写没找到标记，后面写没找到新闻的组编号，用顿号隔开；都找到了写“无”。')
    lines.append('')
    lines.append('格式如下。标记一个字都不要改；有几条新闻，就把新闻开始到新闻结束这一段重复几次：')
    lines.append('')
    lines.append(f'【{PLAIN_MARKS["reply_start"]}】')
    lines.append(f'【{PLAIN_MARKS["item_start"]}】')
    for _key, name in PLAIN_FIELDS:
        lines.append(f'【{name}】')
    lines.append(f'【{PLAIN_MARKS["item_end"]}】')
    lines.append(f'【{PLAIN_MARKS["not_found"]}】')
    lines.append(f'【{PLAIN_MARKS["reply_end"]}】')
    lines.append('')
    lines.append('各字段填什么：')
    example_gid = next((g for g in group_ids if g in groups), 'P0001')
    for key, name in PLAIN_FIELDS:
        lines.append(f'{name}：' + PLAIN_FIELD_HINTS[key].replace('{gid}', example_gid))
    lines.append('')
    lines.append('输出前请逐条自查：链接是不是具体文章页？日期在不在范围内？原话是不是原文照抄？有一项不确定就删掉这条。')
    lines.append(PROMPT_TAIL)
    return '\n'.join(lines)


# ---------- 解析贴回来的内容 ----------

def _canon_key(key: Any) -> str:
    raw = str(key or '').strip().strip('*').strip().lower()
    return _ALIAS_TO_FIELD.get(raw, raw)


def _normalize_item(raw: dict[str, Any]) -> dict[str, str]:
    item: dict[str, str] = {}
    for key, value in raw.items():
        field = _canon_key(key)
        if field in FIELD_ALIASES and field not in item:
            if isinstance(value, (list, tuple)):
                value = '；'.join(str(v) for v in value if v not in (None, ''))
            item[field] = ar.clean_text(value)
    return item


def _json_candidates(text: str) -> list[str]:
    blocks = re.findall(r'```(?:json|JSON)?\s*(.*?)```', text, re.S)
    if blocks:
        return blocks
    start = min([i for i in (text.find('{'), text.find('[')) if i >= 0], default=-1)
    end = max(text.rfind('}'), text.rfind(']'))
    return [text[start:end + 1]] if start >= 0 and end > start else []


def _loads_lenient(chunk: str) -> Any:
    attempts = [chunk]
    fixed = re.sub(r'^[ \t]*//.*$', '', chunk, flags=re.M)       # 整行注释（只在本行内找，不跨行）
    fixed = re.sub(r',\s*([}\]])', r'\1', fixed)                  # 末尾多余逗号
    attempts.append(fixed)
    attempts.append(re.sub(r'[“”]', '"', fixed))                   # 中文引号当成了 JSON 引号
    attempts.append(re.sub(r'}\s*{', '},{', fixed))                 # 一行一个对象、没加逗号
    for attempt in attempts:
        try:
            return json.loads(attempt)
        except ValueError:
            continue
    try:  # 一行一个对象
        rows = [json.loads(line) for line in fixed.splitlines() if line.strip().startswith('{')]
        if rows:
            return rows
    except ValueError:
        pass
    raise ValueError('JSON 格式不完整')


def _collect(data: Any, items: list[dict[str, Any]], not_found: list[str], group_hint: str = '') -> None:
    if isinstance(data, list):
        for entry in data:
            _collect(entry, items, not_found, group_hint)
        return
    if not isinstance(data, dict):
        return
    for key in ('not_found', 'notfound', '未找到', 'missing'):
        if isinstance(data.get(key), list):
            not_found.extend(str(x).strip() for x in data[key] if str(x).strip())
    known = {_canon_key(k) for k in data}
    if known & {'url', 'title'}:
        item = _normalize_item(data)
        if group_hint and not item.get('group'):
            item['group'] = group_hint
        items.append(item)
        return
    for key, value in data.items():
        if key in ('not_found', 'notfound', '未找到', 'missing'):
            continue
        hint = str(key) if re.fullmatch(r'[A-Za-z]?\d{1,5}', str(key).strip()) else group_hint
        if isinstance(value, (list, dict)):
            _collect(value, items, not_found, hint)


def _table_items(text: str) -> list[dict[str, str]]:
    rows = [line.strip() for line in text.splitlines() if line.strip().startswith('|')]
    if len(rows) < 2:
        return []
    def cells(line: str) -> list[str]:
        return [c.strip() for c in line.strip().strip('|').split('|')]
    header = [_canon_key(c) for c in cells(rows[0])]
    if 'url' not in header and 'title' not in header:
        return []
    out = []
    for line in rows[1:]:
        values = cells(line)
        if all(re.fullmatch(r':?-{2,}:?', v or '--') for v in values):
            continue
        out.append(_normalize_item(dict(zip(header, values))))
    return out


_URL_RE = re.compile(r'https?://[^\s<>"\'\]\)（）】【，。；、]+')


def _loose_link_items(text: str) -> list[dict[str, str]]:
    """AI 没按格式写时的兜底：每个链接算一条，链接前的文字当标题。"""
    out = []
    for line in text.splitlines():
        for match in _URL_RE.finditer(line):
            before = line[:match.start()]
            before = re.sub(r'^[\s\-*•\d.、)）]+', '', before)
            before = before.rstrip('[]（(：:| \t\u3000').strip()
            date_m = re.search(r'(20\d{2})[-/.年](\d{1,2})[-/.月](\d{1,2})', line)
            out.append({
                'title': before[:200],
                'url': match.group(0),
                'date': f'{date_m.group(1)}-{int(date_m.group(2)):02d}-{int(date_m.group(3)):02d}' if date_m else '',
            })
    return out


# ---------- 纯文本标记格式（指令要求的回复格式） ----------

_PLAIN_STRUCT = {
    '回复开始': 'reply_start', '开始回复': 'reply_start', '回复结束': 'reply_end', '结束回复': 'reply_end',
    '新闻开始': 'item_start', '开始新闻': 'item_start', '新闻结束': 'item_end', '结束新闻': 'item_end',
    '没找到': 'not_found', '未找到': 'not_found', '没有找到': 'not_found', '没找到的组': 'not_found',
}
_PLAIN_NAMES = {name: key for key, name in PLAIN_FIELDS}
_PLAIN_TEXT_FIELDS = {'title', 'summary', 'quote', 'relation', 'source'}
_PLAIN_EMPTY = {'', '无', '没有', '暂无', '不详', '未知', 'n/a', 'na', 'none', 'null', '-', '—', '--', '/'}
# 标记前常被 AI 加上的装饰：引用号、井号、列表符号、编号、加粗星号
_PLAIN_LEAD_RE = re.compile(r'^[\s>#*_~`•·+\-]*(?:\d{1,3}[.、)）]\s*)?[\s*_`]*')
_PLAIN_MARK_RE = re.compile(r'^[【\[［〖〔]\s*([^】\]］〗〕\n]{1,16}?)\s*[】\]］〗〕]')
_PLAIN_BARE_RE = re.compile(r'^([^\s：:【\[*]{2,4})[\s*]*[：:]\s*')
# 回复被挤成一行时，在每个已知的【标记】前补回换行（只认全角【】，标题里常见的【速報】之类不受影响）
_PLAIN_SPLIT_RE = re.compile(
    r'(?<=[^\s\-*•·+])(?:[ \t]*[-*•·+][ \t]+|[ \t]+\d{1,3}[.、)）][ \t]*)?(?:[ \t]*\*\*)?[ \t]*(?=【\s*(?:'
    + '|'.join(re.escape(n) for n in [*PLAIN_MARKS.values(), *(name for _key, name in PLAIN_FIELDS)])
    + r'|新闻\s*\d{1,3}\s*(?:开始|结束)?|第\s*\d{1,3}\s*条新闻(?:开始|结束)?)\s*】)')


def _plain_mark(name: str) -> tuple[str, str]:
    """【】里的字认成结构标记（mark）或字段（field）；都不是就返回空，当成正文。"""
    raw = name.strip().strip('*_').strip()
    key = re.sub(r'[\s0-9０-９第条个#＃：:.．、]', '', raw)
    if key == '新闻':  # 【新闻 1】这类带编号的也算一条的开始
        return ('mark', 'item_start') if re.search(r'[0-9０-９]', raw) else ('', '')
    if key in _PLAIN_STRUCT:
        return 'mark', _PLAIN_STRUCT[key]
    field = _canon_key(raw)
    return ('field', field) if field in FIELD_ALIASES else ('', '')


def _plain_line(line: str) -> tuple[str, str, str, str]:
    """一行 → (kind, name, rest, content)。kind：mark / field / bare（不带【】的“标题：”）/ 空（正文续行）。"""
    content = re.sub(r'^\s*(?:[>#•·]+\s*|[-*+]\s+)*', '', line).strip()
    s = _PLAIN_LEAD_RE.sub('', line.strip(), count=1)
    m = _PLAIN_MARK_RE.match(s)
    if m and not (s[0] == '[' and s[m.end():m.end() + 1] == '('):  # [文字](链接) 是 Markdown 链接，不是标记
        kind, name = _plain_mark(m.group(1))
        if kind:
            return kind, name, re.sub(r'^[\s*_`：:]+', '', s[m.end():]), content
    m = _PLAIN_BARE_RE.match(s)
    if m and m.group(1) in _PLAIN_NAMES:
        return 'bare', _PLAIN_NAMES[m.group(1)], s[m.end():], content
    return '', '', '', content


def _plain_value(field: str, value: str) -> str:
    # 先压空白：后面几条正则里的 \s* 碰上一长串空格会回溯成平方级（6 万个空格要半分钟）
    text = re.sub(r'\s+', ' ', str(value or ''))
    text = re.sub(r'【\d{1,3}†[^】\n]{0,80}】', '', text)                        # ChatGPT 的引用角标
    if field != 'url':
        text = re.sub(r' ?\(\[[^\]\n]{0,200}\]\(https?://[^)\s]{1,2000}\)\)', '', text)  # ([网站](链接)) 引用
        text = re.sub(r'\[([^\]\n]{1,300})\]\(https?://[^)\s]{1,2000}\)', r'\1', text)   # [文字](链接) 只留文字
        head, tail = text[:-120], text[-120:]
        text = head + re.sub(r'(?: ?\[\d{1,2}\])+ ?$', '', tail)                # 句末 [1][2] 角标
    text = re.sub(r'\*\*|`', '', text) if field == 'url' else re.sub(r'\*\*|__|`', '', text).strip().strip('*_ ')
    text = text.strip()
    if field in {'title', 'quote'} and len(text) > 2:
        for left, right in ('""', '“”', '「」', '『』', "''"):
            if text[0] == left and text[-1] == right and left not in text[1:-1] and right not in text[1:-1]:
                text = text[1:-1].strip()
                break
    if text.lower().rstrip('。.') in _PLAIN_EMPTY:
        return ''
    return ar.clean_text(text)


def _plain_group_ids(text: str) -> list[str]:
    return ['P' + num.zfill(4) for num in re.findall(r'(?<![A-Za-z])[Pp]\s?(\d{1,5})(?!\d)', str(text or ''))]


def _plain_items(text: str, *, bare: bool = False) -> tuple[list[dict[str, str]], list[str], bool]:
    """按【】标记读纯文本回复，返回 (条目, 没找到的组, 是否见到标记)。

    有【回复开始】时只读它和【回复结束】之间的内容（前后的客套话、复述的指令都不管）；
    【新闻开始】到【新闻结束】是一条；AI 漏了开始/结束标记时，同一个字段第二次出现就算下一条。
    bare=True 时也认不带【】的“标题：……”（AI 把括号丢了时的兜底）。
    """
    parsed = [_plain_line(line) for line in _PLAIN_SPLIT_RE.sub('\n', text).split('\n')]
    inside = not any(kind == 'mark' and name == 'reply_start' for kind, name, _r, _c in parsed)
    items: list[dict[str, str]] = []
    not_found: list[str] = []
    state = {'cur': None, 'explicit': False, 'last': ''}
    seen = False

    def flush() -> None:
        cur = state['cur']
        if cur and (cur.get('url') or cur.get('title')):
            items.append(cur)
        state.update(cur=None, explicit=False, last='')

    for kind, name, rest, content in parsed:
        if kind == 'mark' and name in {'reply_start', 'reply_end'}:
            flush()
            inside = name == 'reply_start'
            continue
        if not inside:
            continue
        if kind == 'bare' and (state['explicit'] or bare):
            kind = 'field'
        if kind == 'mark':
            seen = True
            flush()
            if name == 'item_start':
                state.update(cur={}, explicit=True)
            elif name == 'not_found':
                state['last'] = 'not_found'
                not_found.extend(_plain_group_ids(rest))
            continue
        if kind == 'field':
            seen = True
            cur = state['cur']
            if cur is None:
                cur = state['cur'] = {}
            elif name in cur and not state['explicit']:
                flush()
                cur = state['cur'] = {}
            if not cur.get(name):
                cur[name] = _plain_value(name, rest)
            state['last'] = name
            continue
        last = state['last']
        if last == 'not_found':
            not_found.extend(_plain_group_ids(content))
        elif state['cur'] is not None and last:
            value = _plain_value(last, content)
            if value and not state['cur'].get(last):
                state['cur'][last] = value
            elif value and last in _PLAIN_TEXT_FIELDS:
                state['cur'][last] = (state['cur'][last] + ' ' + value)[:2000]
    flush()
    return items, not_found, seen


def _strip_prompt_echo(text: str) -> str:
    """误贴了指令本身，或 AI 先把指令复述了一遍：去掉指令那一段。"""
    head = text.find(PROMPT_HEAD)
    if head < 0:
        return text
    tail = text.find(PROMPT_TAIL, head)
    end = tail + len(PROMPT_TAIL) if tail >= 0 else len(text)
    return (text[:head] + '\n' + text[end:]).strip()


def extract_items(text: str) -> dict[str, Any]:
    """把 AI 的回复读成新闻条目。返回 items、not_found 和读法说明（format）。

    先按指令要求的纯文本【】标记读（plain）；读不到再认旧的 JSON、表格、不带【】的“标题：”，最后按链接兜底。
    """
    text = str(text or '').replace('\r\n', '\n').strip()
    if not text:
        return {'items': [], 'not_found': [], 'format': 'empty'}
    # 先在原文上读：指令里的格式模板是空的，读不出新闻；AI 复述了指令开头时，后面的回复照样读得到
    items, not_found, plain_seen = _plain_items(text)
    if not items:
        stripped = _strip_prompt_echo(text)
        if not stripped:
            return {'items': [], 'not_found': [], 'format': 'prompt'}
        if stripped != text:
            text = stripped
            items, not_found, plain_seen = _plain_items(text)
    fmt = 'plain'
    parsed_any = plain_seen
    if not items:
        for chunk in _json_candidates(text):
            try:
                data = _loads_lenient(chunk.strip())
            except ValueError:
                continue
            if not plain_seen:
                fmt, parsed_any = 'json', True
            _collect(data, items, not_found)
        if items:
            fmt = 'json'
    if not items:
        items = _table_items(text)
        fmt = 'table' if items else fmt
    if not items:
        items, bare_not_found, _seen = _plain_items(text, bare=True)
        not_found.extend(bare_not_found)
        fmt = 'plain' if items else fmt
    if not items:
        items = _loose_link_items(text)
        fmt = 'links' if items else (fmt if parsed_any else 'unknown')
    return {'items': items[:MAX_ITEMS], 'not_found': list(dict.fromkeys(not_found)), 'format': fmt,
            'truncated': len(items) > MAX_ITEMS}


# ---------- 核对 ----------

def clean_url(value: Any) -> str:
    text = ar.clean_text(value)
    md = re.search(r'\]\((https?://[^)\s]+)\)', text)
    if md:
        text = md.group(1)
    match = _URL_RE.search(text)
    if not match:
        return ''
    return match.group(0).rstrip('.,;:!?)」』')


def direction_code(value: Any) -> str:
    """方向统一成 same / opposite / unclear：指令里让 AI 写“同向 / 反向 / 说不清”，旧的 JSON 格式写英文。"""
    text = ar.clean_text(value).lower()
    if not text:
        return ''
    if any(w in text for w in ('说不清', '不确定', '不清楚', '不明', 'unclear', 'unknown')):
        return 'unclear'
    if any(w in text for w in ('反向', '相反', '反方向', '不一致', 'opposite')):
        return 'opposite'
    if any(w in text for w in ('同向', '同方向', '一致', '能解释', 'same')):
        return 'same'
    return 'unclear'


def parse_any_date(value: Any) -> date | None:
    text = ar.clean_text(value)
    m = re.search(r'(20\d{2})\s*[-/.年]\s*(\d{1,2})\s*[-/.月]\s*(\d{1,2})', text)
    if m:
        try:
            return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError:
            return None
    return ar.parse_date(text)


def _norm_text(text: str) -> str:
    return re.sub(r'[\s\W_]+', '', str(text or '').lower())


def quote_in_body(quote: str, body: str) -> bool | None:
    """原话是否出现在原文里；原话太短无法判断时返回 None。允许 AI 略有删改：任取 12 个字的片段能对上即算。"""
    q, b = _norm_text(quote), _norm_text(body)
    if len(q) < 8 or not b:
        return None
    if q in b:
        return True
    size = 12 if len(q) >= 12 else len(q)
    step = max(1, size // 2)
    pieces = [q[i:i + size] for i in range(0, max(1, len(q) - size + 1), step)]
    hits = sum(1 for p in pieces if p in b)
    return hits >= max(1, len(pieces) // 3)


def route_group(item: dict[str, str], groups: dict[str, dict[str, Any]], scope: Sequence[str]) -> str:
    """把一条新闻对到归因组：先认组编号，认不出再按平台名和指标词猜，范围只有一组时直接归它。"""
    scope_ids = [g for g in scope if g in groups] or list(groups)
    raw = ar.clean_text(item.get('group')).upper()
    m = re.search(r'P\d{1,5}', raw) or re.fullmatch(r'\d{1,5}', raw)  # AI 有时只写数字
    if m:
        code = 'P' + m.group(0).lstrip('P').zfill(4)
        if code in scope_ids:
            return code
    if len(scope_ids) == 1:
        return scope_ids[0]
    platform = kpi_anomaly.canonical_brand(item.get('platform') or '') if item.get('platform') else ''
    text = ' '.join(item.get(k, '') for k in ('title', 'summary', 'relation')).lower()
    candidates = [g for g in scope_ids if not platform or kpi_anomaly.canonical_brand(_group_brand(groups[g])) == platform]
    if len(candidates) == 1:
        return candidates[0]
    scored = []
    for gid in candidates:
        words = [i.get('label', '') for i in groups[gid].get('items') or []] + [_group_topic(groups[gid])]
        score = sum(1 for w in words for part in re.split(r'[、/，,\s]+', w) if len(part) >= 2 and part.lower() in text)
        scored.append((score, gid))
    scored.sort(reverse=True)
    if scored and scored[0][0] > 0 and (len(scored) == 1 or scored[0][0] > scored[1][0]):
        return scored[0][1]
    return ''


def _is_search_or_home(url: str) -> str:
    parsed = urlparse(url)
    host = (parsed.hostname or '').lower()
    if any(part in host for part in SEARCH_HOSTS) and ('search' in parsed.path or 'q=' in parsed.query or 'news.google' in host):
        return '这是搜索结果页，不是新闻原文'
    if parsed.path.strip('/') == '' and not parsed.query:
        return '这是网站首页，不是具体新闻'
    return ''


def check_items(
    items: Sequence[dict[str, str]],
    run: dict[str, Any],
    groups: dict[str, dict[str, Any]],
    *,
    scope: Sequence[str] = (),
    known_urls_by_group: dict[str, Sequence[str]] | None = None,
    fetch: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
    max_workers: int = 6,
) -> list[dict[str, Any]]:
    """逐条核对。返回给页面预览：verdict 为 ok / warn / reject，selected 是默认勾不勾，row 是交给补搜流程的新闻行。

    known_urls_by_group：每组已经用上的新闻链接，同一组里重复的跳过（别的组用过的不算重复）。
    """
    group_known = {
        gid: {u.strip().lower().rstrip('/') for u in urls if u}
        for gid, urls in (known_urls_by_group or {}).items()
    }
    field_start = ar.parse_date(run.get('field_start'))
    field_end = ar.parse_date(run.get('field_end'))
    country_code = ar.clean_text(run.get('country_code'))
    local_iso = news_summary.target_source_country_iso(country_code)
    seen: set[tuple[str, str]] = set()
    per_group: dict[str, int] = {}
    results: list[dict[str, Any]] = []
    for index, raw in enumerate(items):
        item = dict(raw)
        url = clean_url(item.get('url'))
        gid = route_group(item, groups, scope)
        published = parse_any_date(item.get('date'))
        notes: list[dict[str, str]] = []
        bad: list[str] = []
        if not url:
            bad.append('没有原文链接')
        else:
            reason = _is_search_or_home(url)
            if reason:
                bad.append(reason)
            key = url.lower().rstrip('/')
            if gid and key in group_known.get(gid, set()):
                bad.append('重复：这一组已经用了这条新闻')
            elif (gid, key) in seen:
                bad.append('重复：上面已经贴过这条')
            seen.add((gid, key))
        if not gid:
            notes.append({'level': 'warn', 'text': '认不出属于哪个指标组，请在右边选一个'})
        if published and field_end and published > field_end + timedelta(days=LATE_GRACE_DAYS):
            bad.append(f'发布于访问期结束（{field_end.isoformat()}）之后，解释不了本期变化')
        elif published and field_start and published < field_start - timedelta(days=EARLIEST_DAYS):
            bad.append(f'发布时间太早（早于访问期 {EARLIEST_DAYS} 天以上）')
        elif published and field_start and published < field_start:
            notes.append({'level': 'warn', 'text': f'早于访问期（{field_start.isoformat()} 起），只能作背景'})
        if not published:
            notes.append({'level': 'warn', 'text': '没写发布日期，以原文为准'})
        if gid and not bad:
            per_group[gid] = per_group.get(gid, 0) + 1
            if per_group[gid] > MAX_PER_GROUP * 2:
                bad.append(f'这一组已经超过 {MAX_PER_GROUP * 2} 条，后面的不收')
        results.append({
            'index': index, 'group_id': gid, 'group_label': group_label(groups[gid]) if gid in groups else '',
            'title': item.get('title', ''), 'url': url, 'date': published.isoformat() if published else ar.clean_text(item.get('date')),
            'source': item.get('source', ''), 'summary': item.get('summary', ''), 'quote': item.get('quote', ''),
            'relation': item.get('relation', ''), 'direction': direction_code(item.get('direction')),
            'notes': notes + [{'level': 'bad', 'text': b} for b in bad], '_bad': bool(bad), '_published': published,
        })

    # 能打开原文的逐条打开：核对链接真假、原话、品牌；打不开的默认不收（AI 编的链接最常见的样子就是打不开）
    to_fetch = [r for r in results if not r['_bad']]
    contexts: dict[int, dict[str, Any]] = {}
    if fetch is not None and to_fetch:
        def _one(res: dict[str, Any]) -> tuple[int, dict[str, Any]]:
            try:
                # 不把 AI 写的日期当提示传进去，否则读出来的“网页日期”可能就是 AI 的日期
                return res['index'], fetch({'article_url': res['url'], 'title': res['title']}) or {}
            except Exception as exc:  # 单条失败不影响其他条
                return res['index'], {'article_body_fetch_status': 'failed', 'article_body_fetch_error': str(exc)[:120]}
        with ThreadPoolExecutor(max_workers=max(1, min(max_workers, len(to_fetch)))) as pool:
            for idx, ctx in pool.map(_one, to_fetch):
                contexts[idx] = ctx

    for res in results:
        ctx = contexts.get(res['index'], {})
        status = ctx.get('article_body_fetch_status') or ''
        body = ar.clean_text(ctx.get('article_body_excerpt')) if status in {'ok', 'snippet'} else ''
        page_title = ar.clean_text(ctx.get('article_page_title'))
        target = groups.get(res['group_id']) or {}
        brand = _group_brand(target)
        opened = bool(body or page_title) and status not in {'failed', 'missing_url', 'empty'}
        blocked = False
        if not res['_bad'] and fetch is not None:
            if opened:
                res['notes'].insert(0, {'level': 'ok', 'text': '原文能打开' + ('（只读到摘要）' if status == 'snippet' else '')})
                page_date = parse_any_date(ctx.get('article_published_at'))
                claimed = res['_published']
                if page_date and (not claimed or abs((page_date - claimed).days) > 2):
                    # AI 常把日期写错：以网页上的发布日期为准，并按它重新判断时间范围
                    res['notes'].append({'level': 'warn', 'text': f'原文发布日期是 {page_date.isoformat()}' + (f'，AI 写的是 {claimed.isoformat()}，已按原文' if claimed else '')})
                    res['_published'] = page_date
                    res['date'] = page_date.isoformat()
                    res['notes'] = [n for n in res['notes'] if '只能作背景' not in n['text'] and '没写发布日期' not in n['text']]
                    if field_end and page_date > field_end + timedelta(days=LATE_GRACE_DAYS):
                        res['notes'].append({'level': 'bad', 'text': f'按原文日期，发布于访问期结束（{field_end.isoformat()}）之后，解释不了本期变化'})
                        res['_bad'] = True
                    elif field_start and page_date < field_start - timedelta(days=EARLIEST_DAYS):
                        res['notes'].append({'level': 'bad', 'text': f'按原文日期，发布时间太早（早于访问期 {EARLIEST_DAYS} 天以上）'})
                        res['_bad'] = True
                    elif field_start and page_date < field_start:
                        res['notes'].append({'level': 'warn', 'text': f'早于访问期（{field_start.isoformat()} 起），只能作背景'})
                found = quote_in_body(res['quote'], f'{page_title}\n{body}') if body else None
                if found is True:
                    res['notes'].append({'level': 'ok', 'text': '原文里找到了 AI 给的原话'})
                elif found is False:
                    res['notes'].append({'level': 'warn', 'text': '原文里找不到 AI 给的原话，可能是 AI 概括或编的，请点开核对'})
                terms = ar.brand_terms([brand]) if brand else []
                hay = f'{page_title}\n{body}\n{res["title"]}'.lower()
                if terms and body and not any(ar._term_in_text(t, hay) for t in terms):
                    res['notes'].append({'level': 'warn', 'text': f'原文没提到 {brand}'})
                if page_title and res['title'] and text_similarity(_norm_text(page_title), _norm_text(res['title'])) < 0.35 \
                        and _norm_text(res['title'])[:10] not in _norm_text(page_title):
                    res['notes'].append({'level': 'warn', 'text': f'原文标题是「{page_title[:60]}」，和 AI 写的不一样'})
            else:
                code = re.search(r'\b([45]\d\d) (?:Client|Server) Error', str(ctx.get('article_body_fetch_error') or ''))
                code = int(code.group(1)) if code else 0
                if code in {401, 403, 429}:
                    # 网站挡了自动访问：页面多半存在，不能据此判假，留给人点开确认
                    blocked = True
                    res['notes'].insert(0, {'level': 'warn', 'text': f'网站拒绝自动打开（{code}），不代表链接是假的，请点开确认'})
                elif code in {404, 410}:
                    res['notes'].insert(0, {'level': 'bad', 'text': f'链接不存在（{code}），很可能是 AI 编的，默认不收'})
                else:
                    res['notes'].insert(0, {'level': 'warn', 'text': '链接打不开或读不到内容，可能是 AI 编的链接，默认不收'})
        if res['direction'] == 'opposite':
            res['notes'].append({'level': 'info', 'text': 'AI 认为方向相反（可能让指标往反方向变）'})
        warn = any(n['level'] in {'warn', 'bad'} for n in res['notes'])
        res['verdict'] = 'reject' if res['_bad'] else ('warn' if warn else 'ok')
        res['selected'] = not res['_bad'] and bool(res['group_id']) and (fetch is None or opened or blocked)
        res['opened'] = opened
        if not res['_bad']:
            published = res['_published']
            row = {
                'title': res['title'] or page_title,
                'title_original': page_title or res['title'],
                'article_url': res['url'],
                'resolved_article_url': ar.clean_text(ctx.get('resolved_article_url')) or res['url'],
                'published_at': published.isoformat() if published else '',
                'source_name': res['source'] or ar.source_label({'article_url': res['url']}),
                'summary': res['summary'] or ar.clean_text(ctx.get('article_meta_description')),
                'article_body_excerpt': body,
                'article_body_fetch_status': status or ('ok' if body else 'snippet'),
                'content_access': ar.clean_text(ctx.get('content_access')) or ('body' if body else 'snippet'),
                'platform_label': brand,
                'country_code': country_code,
                'source_country_guess': local_iso,
                'search_query_label': 'external_ai',
                'source_discovery': 'external_ai',
                'external_ai_relation': res['relation'],
                'external_ai_quote': res['quote'],
                'external_ai_direction': res['direction'],
            }
            res['row'] = sanitize_row(row)
        res.pop('_bad', None)
        res.pop('_published', None)
    return results


ROW_KEYS = (
    'title', 'title_original', 'article_url', 'resolved_article_url', 'published_at', 'source_name', 'summary',
    'article_body_excerpt', 'article_body_fetch_status', 'content_access', 'platform_label', 'country_code',
    'source_country_guess', 'search_query_label', 'source_discovery', 'external_ai_relation', 'external_ai_quote',
    'external_ai_direction',
)


def sanitize_row(row: Any) -> dict[str, str] | None:
    """页面传回来的新闻行只留已知字段并截断长度；没有可用链接的丢掉。"""
    if not isinstance(row, dict):
        return None
    clean = {k: ar.clean_text(row.get(k))[:ROW_TEXT_LIMITS.get(k, 600)] for k in ROW_KEYS if row.get(k) not in (None, '')}
    url = clean_url(clean.get('article_url'))
    if not url:
        return None
    clean['article_url'] = url
    clean['search_query_label'] = 'external_ai'
    clean['source_discovery'] = 'external_ai'
    return clean


def outcome_summary(rows: Sequence[dict[str, Any]], group_cards: Sequence[dict[str, Any]]) -> dict[str, int]:
    """贴进来的新闻最后各自被怎么用：主要/辅助依据、待复核、相反、背景、没用上。"""
    role_by_url: dict[str, str] = {}
    for card in group_cards or []:
        url = ar.clean_text(card.get('url')).lower().rstrip('/')
        if url:
            role_by_url.setdefault(url, card.get('role') or '')
    counts = {'used': 0, 'review': 0, 'contradict': 0, 'background': 0, 'unused': 0}
    for row in rows:
        keys = {ar.clean_text(row.get(k)).lower().rstrip('/') for k in ('article_url', 'resolved_article_url') if row.get(k)}
        role = next((role_by_url[k] for k in keys if k in role_by_url), '')
        if role in {'main', 'support'}:
            counts['used'] += 1
        elif role in counts:
            counts[role] += 1
        else:
            counts['unused'] += 1
    return counts
