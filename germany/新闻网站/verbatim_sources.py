"""原声的其他来源，结果和 verbatim_reader.read_verbatims 同一结构。

- ID+OE 工作簿（QC 整理过的开放题表）：一行一个受访者，有 Brand 列、开放题原文、`题号_CN` 中文译文，
  常还有按题的 Bad OE 标记列（如「C11A_new体验上升原因」=1）和 Status 列。正负面看列名里的「上升/下降、
  高分/低分、积极/消极、正面/负面」；标了 1 的回答、Status 不是 1 的受访者不用。
- Decipher 导出（zip 里的 CSV + datamap.txt）：开放题从 datamap 找，平台看题干里的 [pipe: 变量]，
  或问卷里“隐藏：分配的平台”那一题。
- zip：里面是 Dimensions 的 Raw Data CSV、Decipher 导出或 ID+OE 工作簿都可以。
"""
from __future__ import annotations

import csv
import re
import shutil
import tempfile
import zipfile
from collections import Counter
from datetime import date, datetime
from pathlib import Path
from typing import Any, Callable, Iterable

import kpi_anomaly as kpi
import verbatim_reader as vr

DEFAULT_SCORE = 7   # 这两种来源没有 DQM 打分；QC 已剔除坏 OE，按“合格”算

ISO3 = {
    'GBR': 'GB', 'FRA': 'FR', 'DEU': 'DE', 'ESP': 'ES', 'ITA': 'IT', 'MEX': 'MX', 'BRA': 'BR', 'MYS': 'MY',
    'THA': 'TH', 'IDN': 'ID', 'VNM': 'VN', 'PHL': 'PH', 'SGP': 'SG', 'JPN': 'JP', 'KOR': 'KR', 'USA': 'US',
    'NLD': 'NL', 'POL': 'PL', 'TUR': 'TR', 'AUS': 'AU', 'CAN': 'CA', 'SAU': 'SA', 'ARE': 'AE', 'CHL': 'CL',
    'COL': 'CO', 'ARG': 'AR', 'PER': 'PE',
}
# 文件名里能当国家看的写法（不含 ID：ID+OE 的 ID 不是印尼；不含 EU）
NAME_COUNTRIES = {'UK': 'GB', 'GB': 'GB', 'FR': 'FR', 'DE': 'DE', 'ES': 'ES', 'IT': 'IT', 'MX': 'MX', 'BR': 'BR',
                  'MY': 'MY', 'TH': 'TH', 'VN': 'VN', 'PH': 'PH', 'SG': 'SG', 'JP': 'JP', 'KR': 'KR', 'US': 'US',
                  'NL': 'NL', 'PL': 'PL', 'TR': 'TR', **{k: v for k, v in ISO3.items()}}


COUNTRY_ALIAS_ISO2 = {
    'japan': 'JP', 'jpn': 'JP', 'jp': 'JP',
    'mexico': 'MX', 'mex': 'MX', 'mx': 'MX',
    'france': 'FR', 'fra': 'FR', 'fr': 'FR',
    'spain': 'ES', 'esp': 'ES', 'es': 'ES',
    'germany': 'DE', 'deu': 'DE', 'de': 'DE',
    'italy': 'IT', 'ita': 'IT', 'it': 'IT',
    'uk': 'GB', 'gb': 'GB', 'gbr': 'GB', 'britain': 'GB', 'united kingdom': 'GB',
    'brazil': 'BR', 'bra': 'BR', 'br': 'BR',
    'malaysia': 'MY', 'mys': 'MY', 'my': 'MY',
    'thailand': 'TH', 'tha': 'TH', 'th': 'TH',
    'indonesia': 'ID', 'idn': 'ID', 'id': 'ID',
    'philippines': 'PH', 'phl': 'PH', 'ph': 'PH',
    'vietnam': 'VN', 'vnm': 'VN', 'vn': 'VN',
    'singapore': 'SG', 'sgp': 'SG', 'sg': 'SG',
    'korea': 'KR', 'south_korea': 'KR', 'kor': 'KR', 'kr': 'KR',
    'netherlands': 'NL', 'nld': 'NL', 'nl': 'NL',
    'poland': 'PL', 'pol': 'PL', 'pl': 'PL',
    'turkey': 'TR', 'tur': 'TR', 'tr': 'TR',
}


def market_code(value: Any) -> str:
    text = re.sub(r'[{}\s]', '', str(value or '')).strip().upper()
    if text in ('UK', 'GB'):
        return 'GB'
    if text.lower() in COUNTRY_ALIAS_ISO2:
        return COUNTRY_ALIAS_ISO2[text.lower()]
    if len(text) == 3 and text in ISO3:
        return ISO3[text]
    return text if re.fullmatch(r'[A-Z]{2}', text) else ''


def country_to_iso2(value: Any) -> str:
    text = str(value or '').strip().lower()
    if not text:
        return ''
    return COUNTRY_ALIAS_ISO2.get(text) or market_code(text)


def market_from_name(name: str) -> str:
    found = {NAME_COUNTRIES[t] for t in re.split(r'[^A-Za-z]+', Path(str(name)).stem) if t in NAME_COUNTRIES}
    return found.pop() if len(found) == 1 else ''


def majority_market(values: Iterable[Any]) -> str:
    counts = Counter(code for code in (market_code(v) for v in values) if code)
    if not counts:
        return ''
    code, n = counts.most_common(1)[0]
    return code if n >= 0.8 * sum(counts.values()) else ''


_DATE_PATTERNS = (
    (re.compile(r'(20\d{2})[-/.](\d{1,2})[-/.](\d{1,2})'), (1, 2)),
    (re.compile(r'(\d{1,2})[-/.](\d{1,2})[-/.](20\d{2})'), (3, 1)),   # 美式 月/日/年
)


def interview_date(value: Any) -> str:
    '''Keep only the interview day. Do not turn a wave or file date into an interview date.'''
    if isinstance(value, (datetime, date)):
        day = value
    else:
        raw = str(value or '').strip()
        iso = re.match(r'^(20\d{2})[-/.年](\d{1,2})[-/.月](\d{1,2})(?:日|\b|T)', raw)
        local = re.match(r'^(\d{1,2})[-/.](\d{1,2})[-/.](20\d{2})(?:\b|T)', raw)
        if iso:
            y, m, d = map(int, iso.groups())
        elif local:
            m, d, y = map(int, local.groups())
            if m > 12 and d <= 12:
                m, d = d, m
            elif m <= 12 and d <= 12 and m != d:
                return ''  # ambiguous without a regional date convention
        else:
            return ''
        try:
            day = date(y, m, d)
        except ValueError:
            return ''
    return f'{day.year}-{day.month}-{day.day}'


def _year_month(value: Any) -> tuple[int, int] | None:
    if isinstance(value, (datetime, date)):
        return value.year, value.month
    text = str(value or '').strip()
    for pattern, (y, m) in _DATE_PATTERNS:
        match = pattern.search(text)
        if match:
            year, month = int(match.group(y)), int(match.group(m))
            if 1 <= month <= 12:
                return year, month
    return None


def waves_from_dates(values: Iterable[Any]) -> list[str]:
    """访问日期最多的那个季度（26Q4 写法）；日期太散（最多的季度不到七成）时不判断。"""
    counts = Counter(f'{ym[0] % 100:02d}Q{(ym[1] + 2) // 3}' for ym in (_year_month(v) for v in values) if ym)
    if not counts:
        return []
    wave, n = counts.most_common(1)[0]
    return [wave] if n >= 0.7 * sum(counts.values()) else []


_BRAND_TERMS: list[tuple[re.Pattern, str]] = []


def brand_in_text(text: str) -> str:
    """文字里提到的已知平台（取最长的写法），没有返回空。"""
    text = re.sub(r'<[^>]+>', ' ', str(text or ''))
    direct = kpi.known_brand(text.strip())
    if direct:
        return direct
    if not _BRAND_TERMS:
        names = {key: name for key, name in kpi.BRAND_CANONICAL.items() if len(key) >= 4}
        names.update({name.lower(): name for name in set(kpi.BRAND_CANONICAL.values()) if len(name) >= 3})
        for alias in sorted(names, key=len, reverse=True):
            _BRAND_TERMS.append((re.compile(r'(?<![A-Za-z])' + re.escape(alias) + r'(?![A-Za-z])', re.I), names[alias]))
    for pattern, name in _BRAND_TERMS:
        if pattern.search(text):
            return name
    return ''


def looks_meaningful(text: str) -> bool:
    """去掉键盘乱敲、只有一两个词的回答（拉丁字母语言）。中日泰等文字不按词数判断。"""
    if re.search(r'[฀-๿぀-ヿ一-鿿가-힯]', text):
        return True
    words = re.findall(r'[^\W\d_]{2,}', text)
    if len(words) < 4:
        return False
    vowel_words = [w for w in words if re.search(r'[aeiouyáéíóúàèìòùâêîôûãõäëïöüåæøœ]', w, re.I)]
    if len(vowel_words) < 0.6 * len(words):
        return False
    common = Counter(w.lower() for w in words).most_common(1)[0][1]
    return common <= max(2, len(words) // 2)


def _keep_answer(text: str) -> bool:
    return len(text) >= vr.MIN_CHARS and not vr.EMPTY_ANSWER_RE.match(text) and looks_meaningful(text)


def _result(source: str, items: list[dict[str, Any]], respondents: int, market: str, data_waves: list[str],
            encoding: str, layout: str) -> dict[str, Any]:
    return {'source': source, 'encoding': encoding, 'respondents': respondents, 'items': items,
            'country_code': market, 'waves': vr.waves_from_name(source) or data_waves, 'data_waves': data_waves,
            'layout': layout}


# ---------- ID+OE 工作簿 ----------

ID_HEADERS = ('id号码', 'record', 'respondent.serial', 'serial', 'id', 'respondent id', 'uuid', '样本id', '编号')
BRAND_HEADERS = ('brand', '品牌', '平台', 'platform', 'main platform')
BRAND_ALT_HEADERS = ('q15',)
GENDER_HEADERS = ('gender', '性别', 'qgender', 's2', 'sex')
AGE_HEADERS = ('age', '年龄', 'age_net', 'age group', 'agegroup')
INCOME_HEADERS = ('mhi group', 'income group', 'income_group', 'hhi group', '收入', '收入分组', 'totalincome', 'income')
REGION_HEADERS = ('region_group', 'region group', '地区', '大区')
COUNTRY_HEADERS = ('country', '国家', 'market', 'countrycode', 'countryquo')
DATE_HEADERS = ('date', '日期', 'interview date', 'start date', 'datacollection.starttime')
STATUS_HEADERS = ('status',)
DELETE_HEADERS = ('oe 删除原因', '雷同 删除原因', '其他 删除原因')
BAD_FLAG_HEADERS = ('bad oe', '重复oe', 'badoe')
POS_LABEL = re.compile(r'积极|正面|上升|高分|好评|满意|喜欢|优点|positive', re.I)
NEG_LABEL = re.compile(r'消极|负面|下降|低分|差评|不满|担心|改进|缺点|negative', re.I)
NEUTRAL_LABEL = re.compile(r'中分')
RECALL_LABEL = re.compile(r'买了什么|购买了什么|必须答')
GENDER_WORDS = {'man': '男', 'male': '男', 'men': '男', 'm': '男', '男': '男', 'woman': '女', 'female': '女',
                'women': '女', 'f': '女', '女': '女', 'homme': '男', 'femme': '女', 'mann': '男', 'frau': '女',
                'hombre': '男', 'mujer': '女'}
INCOME_WORDS = {'low': '低收入', 'mid': '中等收入', 'middle': '中等收入', 'medium': '中等收入', 'high': '高收入',
                'low-mid': '中低收入', 'mid-high': '中高收入'}
REGION_WORDS = {'england': '英格兰', 'scotland': '苏格兰', 'wales': '威尔士', 'northern ireland': '北爱尔兰'}
# 常见题号的正负面，按问卷题干核过（TTS NPS UK 26Q4、Payment NPS EU 26Q4 的 datamap）。优先于 ID+OE 表的列名：
# UK 表把 H8 标成「低分原因」、H10 标成「高分原因」，问卷里 H8 是 “What do you like most”、H10 是 “did not meet your
# expectations”，正好相反。C12b 问“哪里可以改进”，和工具里别处一样算负面
KNOWN_QID_POLARITY = {
    'c11a_new': 'positive', 'c11b_new': 'negative', 'c12a': 'positive', 'c12b': 'negative', 'c12c': 'negative',
    'q11_1b': 'positive', 'q11_2b': 'negative', 'q12_1b': 'positive', 'q12_2b': 'negative',
    'q13_1': 'negative', 'q13_2': 'positive', 'h8': 'positive', 'h10': 'negative',
    'a17_1': 'positive', 'a17_2': 'negative', 'a17_3': 'negative', 'a17_4': 'positive', 'a12_3a': 'negative',
}


def _norm(header: Any) -> str:
    return re.sub(r'\s+', ' ', str(header or '').split('\n')[0]).strip().lower()


def _find(headers: list[str], names: tuple[str, ...]) -> int | None:
    lowered = [_norm(h) for h in headers]
    for name in names:
        if name in lowered:
            return lowered.index(name)
    return None


def _polarity_from_label(label: str, qid: str) -> str:
    if RECALL_LABEL.search(label):
        return 'skip'
    if qid.lower() in KNOWN_QID_POLARITY:
        return KNOWN_QID_POLARITY[qid.lower()]
    if NEUTRAL_LABEL.search(label):
        return 'neutral'
    if NEG_LABEL.search(label):
        return 'negative'
    if POS_LABEL.search(label):
        return 'positive'
    return KNOWN_QID_POLARITY.get(qid.lower(), '')


def _sheet_rows(ws) -> tuple[list[str], list[tuple]]:
    rows = ws.iter_rows(values_only=True)
    headers: list[str] = []
    for _ in range(5):
        first = next(rows, None)
        if first is None:
            return [], []
        if _find([str(c or '') for c in first], ID_HEADERS) is not None:
            headers = [str(c or '').strip() for c in first]
            break
    if not headers:
        return [], []
    return headers, [r for r in rows if any(c not in (None, '') for c in r)]


def _calamine_sheets(path: Path) -> list[tuple[str, list[str], list[tuple]]]:
    try:
        from python_calamine import CalamineWorkbook
        wb = CalamineWorkbook.from_path(str(path))
        out: list[tuple[str, list[str], list[tuple]]] = []
        for sname in wb.sheet_names:
            raw_rows = wb.get_sheet_by_name(sname).to_python()
            hdrs: list[str] = []
            start_i = 0
            for idx, r in enumerate(raw_rows[:5]):
                if _find([str(c or '') for c in r], ID_HEADERS) is not None:
                    hdrs = [str(c or '').strip() for c in r]
                    start_i = idx + 1
                    break
            body = [tuple(r) for r in raw_rows[start_i:] if any(c not in (None, '') for c in r)] if hdrs else []
            out.append((sname, hdrs, body))
        return out
    except ImportError:
        import openpyxl
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
        try:
            return [(ws.title, *_sheet_rows(ws)) for ws in wb.worksheets]
        finally:
            wb.close()


def _pick_text_col(indices: list[int], rows: list[tuple]) -> int | None:
    if not indices:
        return None
    if len(indices) == 1:
        return indices[0]
    best = indices[0]
    best_hits = -1
    sample_rows = rows[:40]
    for ci in indices:
        hits = sum(
            1 for r in sample_rows
            if ci < len(r) and isinstance(r[ci], str) and len(r[ci].strip()) > 3 and not re.fullmatch(r'[\d.,\-]+', r[ci].strip())
        )
        if hits > best_hits:
            best_hits = hits
            best = ci
    return best


def _oe_columns(headers: list[str], rows: list[tuple] = ()) -> list[dict[str, Any]]:
    """[{qid, text, zh, en, flag, polarity}]：有 `题号_CN` 或 `题号.CN` 译文列的题才算开放题。"""
    columns = []
    by_name: dict[str, list[int]] = {}
    for i, h in enumerate(headers):
        by_name.setdefault(h.strip(), []).append(i)
    seen_qids: set[str] = set()
    for index, header in enumerate(headers):
        match = re.match(r'^(?P<qid>[A-Za-z][\w.]*?)[._]CN(?![A-Za-z])(?P<label>.*)$', header.strip(), re.S)
        if not match:
            continue
        qid = match.group('qid').rstrip('._')
        if not qid or qid in seen_qids:
            continue
        label = re.sub(r'\s+', '', match.group('label'))
        text_col = _pick_text_col(by_name.get(qid, []), rows)
        en_col = _pick_text_col([*by_name.get(f'{qid}_EN', []), *by_name.get(f'{qid}.EN', [])], rows)
        if text_col is None and en_col is None:
            continue
        flag_col = None
        for other, header2 in enumerate(headers):
            h2 = header2.strip()
            rest = h2[len(qid):] if h2.startswith(qid) else None
            if rest and re.match(r'^\s*[一-鿿（(]', rest) and '每秒输入' not in rest:
                flag_col = other
                label = label or re.sub(r'\s+', '', rest)
                break
        polarity = _polarity_from_label(label, qid)
        if polarity == 'skip':
            continue
        seen_qids.add(qid)
        columns.append({'qid': qid, 'text': text_col if text_col is not None else en_col, 'zh': index, 'en': en_col,
                        'flag': flag_col, 'polarity': polarity or 'neutral'})
    return columns


def _profile(row: tuple, cols: dict[str, int | None]) -> dict[str, str]:
    def get(name: str) -> str:
        col = cols.get(name)
        return str(row[col]).strip() if col is not None and col < len(row) and row[col] not in (None, '') else ''
    profile = {}
    gender = GENDER_WORDS.get(get('gender').lower()) or vr.GENDER_LABELS.get(get('gender').lower())
    if gender:
        profile['gender'] = gender
    age = get('age')
    if re.fullmatch(r'\d{2}', age) and 15 <= int(age) <= 90:
        profile['age'] = f'{age}岁'
    elif re.fullmatch(r'\d{2}\s*[-–]\s*\d{2}|\d{2}\+', age):
        profile['age'] = f"{age.replace(' ', '')}岁"
    income = get('income')
    if income:
        profile['income'] = INCOME_WORDS.get(income.lower()) or vr.INCOME_LABELS.get(re.sub(r'[\s_\-]', '', income).lower(), income)
    region = get('region')
    if region:
        profile['region'] = REGION_WORDS.get(region.lower(), region)
    return profile


def _find_brand_col(headers: list[str], rows: list[tuple], *, is_bnpl: bool = False) -> int | None:
    lowered = [_norm(h) for h in headers]
    bnpl_names = {'tiktok paylater', 'spaylater', 'shopeepay', 'kueski pay', 'mercado pago', 'atome', 'grab paylater'}
    # BNPL 数据中 Brand 常填主电商平台（如 Amazon），Q15 才是先买后付品牌；优先选用能匹配 BNPL 品牌的列
    ordered_names = (*BRAND_ALT_HEADERS, *BRAND_HEADERS) if is_bnpl else (*BRAND_HEADERS, *BRAND_ALT_HEADERS)
    for name in ordered_names:
        indices = [i for i, h in enumerate(lowered) if h == name]
        if not indices:
            continue
        best = None
        best_hits = 0
        for ci in indices:
            vals = [str(r[ci]).strip() for r in rows[:40] if ci < len(r) and r[ci] not in (None, '')]
            hits = sum(1 for v in vals if kpi.known_brand(v))
            if is_bnpl:
                hits += sum(2 for v in vals if kpi.canonical_brand(v).lower() in bnpl_names)
            if hits > best_hits:
                best_hits = hits
                best = ci
        if best is not None:
            return best
        if name in BRAND_HEADERS and not is_bnpl:
            return indices[0]
    for name in BRAND_HEADERS:
        if name in lowered:
            return lowered.index(name)
    return None


def _id_oe_sheet_rank(title: str, headers: list[str], rows: list[tuple], oe: list[dict[str, Any]], wanted_cc: str, is_bnpl: bool) -> tuple[int, int, int]:
    cc_col = _find(headers, COUNTRY_HEADERS)
    cc_tier = 1
    if wanted_cc:
        sampled_cc = [market_code(r[cc_col]) for r in rows[:50] if cc_col is not None and cc_col < len(r) and r[cc_col] not in (None, '')]
        if market_from_name(title) == wanted_cc or wanted_cc in sampled_cc:
            cc_tier = 2
        elif any(sampled_cc):
            cc_tier = 0
    brand_col = _find_brand_col(headers, rows, is_bnpl=is_bnpl)
    has_brands = 1 if (brand_col is not None and any(brand_col < len(r) and r[brand_col] not in (None, '') for r in rows[:40])) else 0
    return (cc_tier, has_brands, len(oe))


def read_id_oe_workbook(path: Path, *, source: str = '', country_code: str = '') -> dict[str, Any] | None:
    """读 QC 的 ID+OE 表或 Data QC 表（含 `题号_CN` / `题号.CN` 列）。认不出时返回 None。多张表时：开放题取匹配当前市场且列最多的那张，
    Status 取最后一张有 Status 的表（后面的批次会更新保留名单）。"""
    sheets = _calamine_sheets(path)
    wanted_cc = country_to_iso2(country_code)
    is_bnpl = 'bnpl' in (source or path.name).lower()
    best = None
    best_rank = (-1, -1, -1)
    for title, headers, rows in sheets:
        oe = _oe_columns(headers, rows) if headers else []
        if not oe:
            continue
        rank = _id_oe_sheet_rank(title, headers, rows, oe, wanted_cc, is_bnpl)
        if best is None or rank > best_rank:
            best = (title, headers, rows, oe)
            best_rank = rank
    if best is None:
        return None
    _, headers, rows, oe_cols = best
    cols = {
        'id': _find(headers, ID_HEADERS), 'brand': _find_brand_col(headers, rows, is_bnpl=is_bnpl), 'gender': _find(headers, GENDER_HEADERS),
        'age': _find(headers, AGE_HEADERS), 'income': _find(headers, INCOME_HEADERS), 'region': _find(headers, REGION_HEADERS),
        'country': _find(headers, COUNTRY_HEADERS), 'date': _find(headers, DATE_HEADERS), 'status': _find(headers, STATUS_HEADERS),
    }
    if cols['brand'] is None:
        raise ValueError('ID+OE 表里没有 Brand（品牌）列，分不出原声是哪个平台的。')
    deletes = [i for i, h in enumerate(headers) if _norm(h) in DELETE_HEADERS]
    bad_flags = [i for i, h in enumerate(headers) if _norm(h) in BAD_FLAG_HEADERS]
    # 最新的保留名单：最后一张有 ID 和 Status 两列的表
    latest_status: dict[str, str] = {}
    for title, headers2, rows2 in sheets:
        id_col, status_col = (_find(headers2, ID_HEADERS), _find(headers2, STATUS_HEADERS)) if headers2 else (None, None)
        if id_col is not None and status_col is not None:
            latest_status = {str(r[id_col]).strip(): str(r[status_col]).strip() for r in rows2
                             if id_col < len(r) and r[id_col] not in (None, '') and status_col < len(r)}
    items: list[dict[str, Any]] = []
    respondents = 0
    for row in rows:
        if wanted_cc and cols['country'] is not None and cols['country'] < len(row):
            row_cc = market_code(row[cols['country']])
            if row_cc and row_cc != wanted_cc:
                continue
        serial = str(row[cols['id']]).strip() if cols['id'] is not None and row[cols['id']] not in (None, '') else ''
        status = latest_status.get(serial) if latest_status else None
        if status is None and cols['status'] is not None and cols['status'] < len(row):
            status = str(row[cols['status']] or '').strip()
        if status not in (None, '') and status.split('.')[0] != '1':
            continue
        if status in (None, '') and any(i < len(row) and str(row[i] or '').strip() for i in deletes):
            continue
        if any(i < len(row) and str(row[i] or '').strip().split('.')[0] == '1' for i in bad_flags):
            continue
        brand = kpi.canonical_brand(row[cols['brand']]) if cols['brand'] < len(row) and row[cols['brand']] else ''
        if not brand:
            continue
        respondents += 1
        profile = None
        for col in oe_cols:
            text = re.sub(r'\s+', ' ', str(row[col['text']] or '')).strip() if col['text'] < len(row) else ''
            if not _keep_answer(text):
                continue
            if col['flag'] is not None and col['flag'] < len(row) and str(row[col['flag']] or '').strip() not in ('', '0', '0.0'):
                continue   # QC 标了这一题的回答有问题（答非所问、乱答）
            zh = re.sub(r'\s+', ' ', str(row[col['zh']] or '')).strip() if col['zh'] < len(row) else ''
            if profile is None:
                profile = _profile(row, cols)
            en = re.sub(r'\s+', ' ', str(row[col['en']] or '')).strip() if col['en'] is not None and col['en'] < len(row) else ''
            when = interview_date(row[cols['date']]) if cols['date'] is not None and cols['date'] < len(row) else ''
            item = {'brand': brand, 'qid': col['qid'], 'polarity': col['polarity'], 'question': '',
                    'text': text, 'score': DEFAULT_SCORE, 'profile': profile, 'serial': serial, 'interview_date': when}
            if en and en != text:
                item['en'] = en
            if zh and zh != text:
                item['zh'] = zh
            items.append(item)
    name = source or path.name
    market = wanted_cc or (majority_market(row[cols['country']] for row in rows if cols['country'] is not None and cols['country'] < len(row))
                           if cols['country'] is not None else '')
    waves = waves_from_dates(row[cols['date']] for row in rows if cols['date'] is not None and cols['date'] < len(row)) \
        if cols['date'] is not None else []
    return _result(name, items, respondents, market or market_from_name(name), waves, 'xlsx', 'id_oe')


# ---------- Decipher 导出 ----------

SYSTEM_VARS = {'record', 'uuid', 'date', 'markers', 'status', 'url', 'start_date', 'ipaddress', 'useragent', 'session',
               'source', 'list', 'qtime', 'vlist', 'vos', 'vbrowser', 'vmobile', 'declang', 'lang', 'countrycode'}
OPINION_RE = re.compile(r'why|reason|what do you think|what specific|please explain|describe|improve|like most|'
                        r'fall short|falls short|attractive|appeal|great about|gotten worse|improved|not as good|'
                        r'what aspects|share specific|concerns?|benefits?', re.I)
NOT_OPINION_RE = re.compile(r'postcode|post code|zip code|e-?mail|phone number|your name|please specify', re.I)
HIDDEN_BRAND_RE = re.compile(r'hidden.*(?:assign|store).*(?:platform|brand)|assigned (?:core |main )?(?:platform|brand)', re.I)
PIPE_RE = re.compile(r'\[pipe:\s*([^\]\s]+)\s*\]', re.I)


def parse_datamap(text: str) -> dict[str, dict[str, Any]]:
    """{变量: {'text': 题干, 'values': {代码: 标签}, 'open': 是否开放文本}}"""
    out: dict[str, dict[str, Any]] = {}
    current = None
    for line in text.splitlines():
        head = re.match(r'^\[(?P<var>[^\]]+)\]:\s*(?P<text>.*)$', line)
        if head:
            current = out.setdefault(head.group('var'), {'text': head.group('text').strip(), 'values': {}, 'open': False})
            continue
        if current is None:
            continue
        if line.strip() == 'Open text response':
            current['open'] = True
        value = re.match(r'^\s+(-?\d+)=(.*)$', line)
        if value:
            current['values'][value.group(1)] = value.group(2).strip()
        elif line.strip() == '':
            current = None
    return out


def _decipher_profile(row: dict[str, str], gender_var: str, age_var: str, datamap: dict) -> dict[str, str]:
    profile = {}
    if gender_var:
        label = datamap[gender_var]['values'].get(str(row.get(gender_var) or '').strip(), '')
        gender = GENDER_WORDS.get(label.lower())
        if gender:
            profile['gender'] = gender
    age = str(row.get(age_var) or '').strip().split('.')[0] if age_var else ''
    if age.isdigit() and 15 <= int(age) <= 90:
        profile['age'] = f'{age}岁'
    return profile


def _read_decipher_rows(
    headers: set[str], rows: Iterable[dict[str, str]], datamap_text: str, *,
    source: str, encoding: str, country_code: str = '', progress: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    datamap = parse_datamap(datamap_text)
    oe_vars = [var for var, info in datamap.items()
               if info['open'] and var in headers and var.lower() not in SYSTEM_VARS
               and not re.search(r'r\d+oe$|oe$', var, re.I) and OPINION_RE.search(info['text'])
               and not NOT_OPINION_RE.search(info['text'])]
    if not oe_vars:
        raise ValueError('Decipher 数据里没有找到开放题（datamap 里标为 Open text response 的意见题）。')
    hidden = next((var for var, info in datamap.items() if HIDDEN_BRAND_RE.search(info['text']) and info['values'] and var in headers), '')
    gender_var = next((var for var, info in datamap.items() if re.search(r'\bgender\b', info['text'], re.I)
                       and any(GENDER_WORDS.get(v.lower()) for v in info['values'].values()) and var in headers), '')
    age_var = next((var for var, info in datamap.items() if re.search(r'what is your age|how old are you', info['text'], re.I)
                    and var in headers), '')
    wanted_cc = country_to_iso2(country_code)
    items: list[dict[str, Any]] = []
    respondents = 0
    markets: list[str] = []
    dates: list[str] = []
    for index, row in enumerate(rows):
        if 'status' in headers and str(row.get('status') or '').strip().split('.')[0] not in ('3', ''):
            continue   # 3 = Qualified；中途退出、超配额的不要
        raw_cc = str(row.get('countryCode') or row.get('country') or '')
        if not raw_cc and row.get('vcountryCode') and 'vcountryCode' in datamap:
            raw_cc = datamap['vcountryCode']['values'].get(str(row.get('vcountryCode') or '').strip().split('.')[0], '')
        if wanted_cc and raw_cc:
            rcc = market_code(raw_cc)
            if rcc and rcc != wanted_cc:
                continue
        respondents += 1
        markets.append(raw_cc)
        dates.append(str(row.get('date') or ''))
        if progress and index and index % 2000 == 0:
            progress(f'已读取 {index} 行')
        profile = None
        for var in oe_vars:
            text = re.sub(r'\s+', ' ', str(row.get(var) or '')).strip()
            if not _keep_answer(text):
                continue
            question = datamap[var]['text']
            brand = ''
            for pipe in PIPE_RE.findall(question):
                val_key = str(row.get(pipe) or '').strip().split('.')[0]
                label = datamap.get(pipe, {}).get('values', {}).get(val_key, '')
                brand = brand_in_text(label) if label else ''
                if brand:
                    question = question.replace(f'[pipe: {pipe}]', label).replace(f'[pipe:{pipe}]', label)
                    break
            brand = brand or brand_in_text(PIPE_RE.sub(' ', question))
            if not brand and hidden:
                h_key = str(row.get(hidden) or '').strip().split('.')[0]
                brand = brand_in_text(datamap[hidden]['values'].get(h_key, ''))
            if not brand:
                continue
            if profile is None:
                profile = _decipher_profile({k: str(v or '').split('.')[0] if k == gender_var else v for k, v in row.items()},
                                            gender_var, age_var, datamap)
            plain_q = re.sub(r'\s+', ' ', PIPE_RE.sub('', question)).strip()
            polarity = vr.question_polarity(plain_q)
            known = KNOWN_QID_POLARITY.get(var.lower())
            if known and polarity == 'neutral':
                # 题干看不出（正负面在 pipe 文字里）：按题号判断，并不存题干，免得挑原声时又判回中性
                polarity, plain_q = known, ''
            items.append({'brand': brand, 'qid': var, 'polarity': polarity,
                          'question': plain_q[:240], 'text': text, 'score': DEFAULT_SCORE,
                          'interview_date': interview_date(row.get('date')),
                          'profile': profile, 'serial': str(row.get('record') or row.get('uuid') or '')})
    return _result(source, items, respondents, wanted_cc or majority_market(markets) or market_from_name(source),
                   waves_from_dates(dates), encoding, 'decipher')


def read_decipher(csv_path: Path, datamap_text: str, *, source: str = '', country_code: str = '',
                  progress: Callable[[str], None] | None = None) -> dict[str, Any]:
    csv.field_size_limit(1 << 30)
    encoding = vr.detect_encoding(csv_path)
    with csv_path.open(encoding=encoding, errors='replace', newline='') as handle:
        reader = csv.DictReader(handle)
        headers = set(reader.fieldnames or [])
        return _read_decipher_rows(
            headers, reader, datamap_text,
            source=source or csv_path.name, encoding=encoding, country_code=country_code, progress=progress,
        )


def _datamap_sheet_to_text(dm_rows: Iterable[Any]) -> str:
    """将 Excel Datamap 页的各行恢复为 parse_datamap 可识别的文本（支持两列 [code, label] 或三列 ['', code, label]）。"""
    lines: list[str] = []
    for row in dm_rows:
        if not row or not any(c not in (None, '') for c in row[:3]):
            lines.append('')
            continue
        col0 = str(row[0]).strip() if row[0] not in (None, '') else ''
        if col0:
            if len(row) >= 2 and row[1] not in (None, '') and re.fullmatch(r'-?\d+(?:\.0+)?', col0):
                lines.append(f'  {int(float(col0))}={str(row[1]).strip()}')
            else:
                lines.append(col0)
        elif len(row) >= 3 and row[1] not in (None, '') and row[2] not in (None, ''):
            code = str(row[1]).strip()
            if re.fullmatch(r'-?\d+(?:\.0+)?', code):
                lines.append(f'  {int(float(code))}={str(row[2]).strip()}')
    return '\n'.join(lines)


def read_decipher_workbook(path: Path, *, source: str = '', country_code: str = '',
                           progress: Callable[[str], None] | None = None) -> dict[str, Any] | None:
    """读取 Decipher Excel 导出（含 Datamap 与 A1 数据页）。"""
    try:
        from python_calamine import CalamineWorkbook
        wb = CalamineWorkbook.from_path(str(path))
        names = set(wb.sheet_names)
        if 'Datamap' not in names or 'A1' not in names:
            return None
        dm_rows = wb.get_sheet_by_name('Datamap').to_python()
        datamap_text = _datamap_sheet_to_text(dm_rows)
        a1_rows = wb.get_sheet_by_name('A1').to_python()
    except ImportError:
        import openpyxl
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
        try:
            names = set(wb.sheetnames)
            if 'Datamap' not in names or 'A1' not in names:
                return None
            datamap_text = _datamap_sheet_to_text(wb['Datamap'].iter_rows(values_only=True))
            a1_rows = [list(r) for r in wb['A1'].iter_rows(values_only=True)]
        finally:
            wb.close()
    if not a1_rows:
        return None
    headers = [str(c or '').strip() for c in a1_rows[0]]
    dict_rows = ({h: ('' if v is None else str(v)) for h, v in zip(headers, row)} for row in a1_rows[1:])
    return _read_decipher_rows(
        set(headers), dict_rows, datamap_text,
        source=source or path.name, encoding='xlsx', country_code=country_code, progress=progress,
    )


# ---------- zip ----------

def _extract(member: zipfile.ZipInfo, archive: zipfile.ZipFile, folder: Path, name: str) -> Path:
    target = folder / name   # 不用压缩包里的路径，免得写到临时目录外
    with archive.open(member) as src, target.open('wb') as dst:
        shutil.copyfileobj(src, dst, 8 << 20)
    return target


def _member_rank(member: zipfile.ZipInfo, wanted_cc: str) -> tuple[int, int]:
    cc = market_from_name(Path(member.filename).name)
    if wanted_cc and cc == wanted_cc:
        tier = 0
    elif wanted_cc and cc and cc != wanted_cc:
        tier = 2
    else:
        tier = 1
    return (tier, -member.file_size)


def read_zip(path: Path, *, country_code: str = '', progress: Callable[[str], None] | None = None) -> dict[str, Any]:
    wanted_cc = country_to_iso2(country_code)
    with zipfile.ZipFile(path) as archive:
        members = [m for m in archive.infolist() if not m.is_dir()]
        datamap = next((m for m in members if Path(m.filename).name.lower() == 'datamap.txt'), None)
        csvs = sorted((m for m in members if m.filename.lower().endswith(('.csv', '.txt')) and m is not datamap
                       and Path(m.filename).name.lower() not in ('readme.txt',)), key=lambda m: _member_rank(m, wanted_cc))
        books = sorted((m for m in members if m.filename.lower().endswith(('.xlsx', '.xlsm'))), key=lambda m: _member_rank(m, wanted_cc))
        with tempfile.TemporaryDirectory(prefix='verbatims_') as tmp:
            folder = Path(tmp)
            if datamap is not None and csvs:
                data = _extract(csvs[0], archive, folder, 'data.csv')
                text = archive.read(datamap).decode('utf-8-sig', errors='replace')
                return read_decipher(data, text, source=path.name, country_code=country_code, progress=progress)
            empty_candidate = None
            for member in csvs:
                data = _extract(member, archive, folder, 'data' + Path(member.filename).suffix.lower())
                try:
                    parsed = vr.read_verbatims(data, country_code=country_code, progress=progress)
                except ValueError:
                    continue
                if parsed.get('items') or (wanted_cc and market_from_name(member.filename) == wanted_cc):
                    return {**parsed, 'source': path.name,
                            'waves': vr.waves_from_name(path.name) or parsed.get('data_waves') or [],
                            'country_code': parsed.get('country_code') or market_from_name(member.filename) or market_from_name(path.name)}
                empty_candidate = empty_candidate or parsed
            for member in books:
                m_cc = market_from_name(Path(member.filename).name)
                if wanted_cc and m_cc and m_cc != wanted_cc:
                    continue
                data = _extract(member, archive, folder, Path(member.filename).name)
                try:
                    parsed = read_workbook(data, source=path.name, country_code=country_code, progress=progress)
                except ValueError:
                    continue
                if parsed.get('items'):
                    return {**parsed, 'country_code': parsed.get('country_code') or m_cc or market_from_name(path.name)}
                if empty_candidate is None:
                    empty_candidate = {**parsed, 'country_code': parsed.get('country_code') or m_cc or market_from_name(path.name)}
            if empty_candidate is not None:
                return empty_candidate
    raise ValueError('压缩包里没有认得出的原始数据（Dimensions Raw Data CSV、Decipher 导出或 ID+OE / DataQC 工作簿）。')


# ---------- 工作簿 ----------

def read_workbook(path: Path, *, source: str = '', country_code: str = '', progress: Callable[[str], None] | None = None) -> dict[str, Any]:
    """Excel 里的原声：支持 Decipher Excel（A1+Datamap）、ID+OE/DataQC 工作簿、Dimensions Raw Data（含 DQM_OpenQ_withTrans 列）。"""
    decipher = read_decipher_workbook(path, source=source, country_code=country_code, progress=progress)
    if decipher is not None:
        return decipher
    parsed = read_id_oe_workbook(path, source=source, country_code=country_code)
    if parsed is not None:
        return parsed
    try:
        from python_calamine import CalamineWorkbook
        wb = CalamineWorkbook.from_path(str(path))
        for sname in wb.sheet_names:
            sheet_rows = wb.get_sheet_by_name(sname).to_python()
            if not sheet_rows:
                continue
            headers = [str(c or '').strip() for c in sheet_rows[0]]
            if not any(vr.EVAL_COLUMN_RE.match(h) for h in headers):
                continue
            records = ({h: ('' if v is None else str(v)) for h, v in zip(headers, row)} for row in sheet_rows[1:])
            return vr.read_rows(headers, records, name=source or path.name, encoding='xlsx', country_code=country_code, progress=progress)
    except ImportError:
        import openpyxl
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
        try:
            for ws in wb.worksheets:
                rows = ws.iter_rows(values_only=True)
                first = next(rows, None)
                headers = [str(c or '').strip() for c in (first or ())]
                if not any(vr.EVAL_COLUMN_RE.match(h) for h in headers):
                    continue
                records = ({h: ('' if v is None else str(v)) for h, v in zip(headers, row)} for row in rows)
                return vr.read_rows(headers, records, name=source or path.name, encoding='xlsx', country_code=country_code, progress=progress)
        finally:
            wb.close()
    raise ValueError('工作簿里没有认得出的原声：既没有 `题号_CN` / `.CN` 译文列，也没有 Decipher Datamap 或 DQM_OpenQ_withTrans 开放题列。')
