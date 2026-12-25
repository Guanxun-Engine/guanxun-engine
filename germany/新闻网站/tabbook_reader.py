"""读 Kantar DP 交叉表（tab book，如 “MX 26Aug nps 多期.xlsx”“FR 26Q4 TABLE.xlsx”）。

每个平台一张 “<国家>-<平台>-01P” 表，表里按 “Table No:” 分成很多小表；每张小表的表头是
“分组（年龄、性别…）× 人群（18-24、Male…）× 期次（25Oct、26Aug…）”。这里只取归因要用的几类：

- NPS Summary：各人群的 NPS 和样本量（样本量也用来算人群结构）
- 所有指标合集 Subgroup - T1B / T2B / T1B - B2B：各人群的全部指标
- 下钻题：正面、负面原因。旧题型是多选题（每行一个原因），26Q3 起是矩阵题（取 “Summary - Yes - Answered base”）

返回的结果只含基本类型，可以直接存成 JSON。
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Callable

import kpi_anomaly as kpi

SHEET_RE = re.compile(r'^([A-Za-z]{2,3})-(.+?)-01P$')
SHEET_P_RE = re.compile(r'^(.+?)-P$')
# 表名里的平台简写
SHEET_BRAND_ALIASES = {
    'tts': 'TikTok Shop', 'amaz': 'Amazon', 'amz': 'Amazon', 'meli': 'Mercado Libre', 'ml': 'Mercado Libre',
    'ig': 'Instagram', 'shp': 'Shopee', 'shopee': 'Shopee', 'shein': 'SHEIN', 'temu': 'TEMU',
}
METRIC_TABLE_RE = re.compile(r'(?:所有指标合集\s*Subgroup\s*-\s*(T1B\s*-\s*B2B|T1B|T2B)|^Summary\s+(T2B\s*-\s*B2B|TB\s*-\s*B2B|T2B|TB))\s*$', re.I)
DRILL_RE = re.compile(
    r'^(?P<qid>[A-Za-z]+\d+[\w\-]*)\s*[.．]\s*(?:新题型\s*-\s*)?(?P<zh>[^（(]*?)下钻\s*[（(](?P<en>[^）)]+)[）)]\s*(?:-\s*(?P<seg>未发起|发起)\s*)?-\s*(?P<pol>正面|负面)'
)
# 一次读几张平台表。通常 5～6 个平台，全部同时读最快；600MB 的 MX 交叉表峰值内存约 1.3GB
MAX_SHEET_THREADS = 6
_SKIP_LABELS = ('sigma', 'average', 'standard deviation', 'standard error', 'top break', 'back', 'table no', 'mean')


def _s(value: Any) -> str:
    return '' if value is None else str(value).strip()


def _num(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = _s(value).replace('%', '').replace(',', '')
    try:
        return float(text)
    except ValueError:
        return None


def sheet_brand(sheet_name: str) -> str:
    """表名 → 平台名；Total 表和不是平台表的返回空字符串。"""
    stripped = sheet_name.strip()
    match = SHEET_RE.match(stripped)
    if match:
        code = match.group(2).strip()
        if code.lower() in {'total', 'sum'} or code.lower().startswith('total'):
            return ''
        return SHEET_BRAND_ALIASES.get(code.lower()) or kpi.canonical_brand(code)
    p_match = SHEET_P_RE.match(stripped)
    if p_match:
        code = p_match.group(1).strip()
        if code.lower() in {'total', 'sum', 'summary'} or code.lower().startswith('total'):
            return ''
        return SHEET_BRAND_ALIASES.get(code.lower()) or kpi.known_brand(code) or ''
    return ''


def _load_rows(path: Path, sheet: str) -> list[list[Any]]:
    try:
        from python_calamine import CalamineWorkbook
        return CalamineWorkbook.from_path(str(path)).get_sheet_by_name(sheet).to_python(skip_empty_area=False)
    except ImportError:  # pragma: no cover - 没装 calamine 时退回 openpyxl（大表会慢很多）
        from openpyxl import load_workbook
        workbook = load_workbook(path, read_only=True, data_only=True)
        try:
            return [list(row) for row in workbook[sheet].iter_rows(values_only=True)]
        finally:
            workbook.close()


def _sheet_names(path: Path) -> list[str]:
    try:
        from python_calamine import CalamineWorkbook
        return list(CalamineWorkbook.from_path(str(path)).sheet_names)
    except ImportError:  # pragma: no cover
        from openpyxl import load_workbook
        workbook = load_workbook(path, read_only=True)
        try:
            return list(workbook.sheetnames)
        finally:
            workbook.close()


def split_blocks(rows: list[list[Any]]) -> list[list[list[Any]]]:
    blocks, start = [], 0
    for index, row in enumerate(rows):
        first = _s(row[0]) if row else ''
        if first.startswith('Table No:'):
            blocks.append(rows[start:index])
            start = index + 1
    if start < len(rows) and any(_s(row[0]) for row in rows[start:] if row):
        blocks.append(rows[start:])
    return blocks


def block_title(block: list[list[Any]]) -> str:
    banner = [i for i, row in enumerate(block[:16]) if len(row) > 1 and not _s(row[0]) and _s(row[1]) == 'Total']
    start = (banner[-1] + 1) if banner else 0
    for row in block[start:start + 14]:
        first = _s(row[0]) if row else ''
        if first and not any(_s(v) for v in row[1:]) and not first.lower().startswith(('back', 'top break', 'table no', 'base')):
            return first
    for row in block[:14]:
        first = _s(row[0]) if row else ''
        if first and not any(_s(v) for v in row[1:]) and not first.lower().startswith(('back', 'top break', 'table no', 'base')):
            return first
    return ''


def parse_block(block: list[list[Any]], *, default_wave: str = 'Curr') -> dict[str, Any] | None:
    """一张小表 → {title, columns: [(列号, 分组, 人群, 期次)], base: [...], rows: [(行名, [...])]}。
    表头不是“Total 开头的分组 × 人群”的（如 Grid Summary）返回 None；支持无 wave 行的单期交叉表。"""
    def cell(i: int, c: int) -> str:
        row = block[i]
        return _s(row[c]) if c < len(row) else ''

    banner = [i for i, row in enumerate(block[:14]) if len(row) > 1 and not _s(row[0]) and _s(row[1]) == 'Total']
    if len(banner) < 2:
        return None
    group_i, seg_i = banner[0], banner[1]
    wave_i = next((i for i in range(seg_i + 1, min(len(block), seg_i + 4))
                   if not _s(block[i][0]) and cell(i, 1) and cell(i, 1).lower() != 'wave'), None)
    columns: list[tuple[int, str, str, str]] = []
    group = segment = ''
    if wave_i is not None:
        for c in range(1, len(block[wave_i])):
            if cell(group_i, c):
                group = cell(group_i, c)
            if cell(seg_i, c):
                segment = cell(seg_i, c)
            wave = cell(wave_i, c)
            if wave:
                columns.append((c, group, segment, wave))
        title_search_start = wave_i + 1
    else:
        max_w = max(len(block[group_i]), len(block[seg_i]))
        for c in range(1, max_w):
            if cell(group_i, c):
                group = cell(group_i, c)
            seg_val = cell(seg_i, c)
            if seg_val:
                segment = seg_val
                columns.append((c, group, segment, default_wave))
        title_search_start = seg_i + 1
    if not columns:
        return None
    title, data_start = '', title_search_start
    for i in range(title_search_start, len(block)):
        first = _s(block[i][0]) if block[i] else ''
        if first and not any(_s(v) for v in block[i][1:]):
            title, data_start = first, i + 1
            break
    base, rows = None, []
    for row in block[data_start:]:
        label = _s(row[0]) if row else ''
        if not label or label.lower().startswith(_SKIP_LABELS):
            continue
        values = [_num(row[c]) if c < len(row) else None for c, *_ in columns]
        if label.lower().startswith('base'):
            if base is None:
                base = values
            continue
        rows.append((label, values))
    return {'title': title or block_title(block), 'columns': columns, 'base': base, 'rows': rows}


def _segment_key(group: str, segment: str) -> str:
    return 'Total' if group == 'Total' else f'{group}|{segment}'


def _layout(columns: list[tuple[int, str, str, str]]) -> tuple[list[str], list[dict[str, str]], dict[tuple[str, str], int]]:
    """期次（按出现顺序）、人群列表、(人群, 期次) → 列序号。平台分组（如 FR 的 T4a：TikTok Shop / Amazon…）不算人群。"""
    waves: list[str] = []
    segments: list[dict[str, str]] = []
    index: dict[tuple[str, str], int] = {}
    for position, (_, group, segment, wave) in enumerate(columns):
        if group != 'Total' and kpi.known_brand(segment):
            continue
        key = _segment_key(group, segment)
        if wave not in waves:
            waves.append(wave)
        if not any(s['key'] == key for s in segments):
            segments.append({'key': key, 'group': '' if key == 'Total' else group, 'label': 'Total' if key == 'Total' else segment})
        index.setdefault((key, wave), position)
    return waves, segments, index


def _pair(values: list[float | None], index: dict, key: str, prev_wave: str | None, curr_wave: str) -> tuple[float | None, float | None]:
    prev = values[index[(key, prev_wave)]] if prev_wave and (key, prev_wave) in index else None
    curr = values[index[(key, curr_wave)]] if (key, curr_wave) in index else None
    return prev, curr


def _wave_has_data(values: list[float | None], index: dict, wave: str | None) -> bool:
    if not wave:
        return False
    return any(values[pos] not in (None, 0) for (key, w), pos in index.items() if w == wave)


def _table_values(parsed: dict[str, Any], waves: list[str], index: dict, segments: list[dict[str, str]]):
    """每行 → {人群: [上期, 本期]}。某期整行都是 0（本期新增题 / 已停用的题）或样本量为 0 时记 None。"""
    prev_wave = waves[-2] if len(waves) >= 2 else None
    curr_wave = waves[-1]
    base = parsed.get('base') or []
    result = []
    for label, values in parsed['rows']:
        prev_ok = _wave_has_data(values, index, prev_wave)
        curr_ok = _wave_has_data(values, index, curr_wave)
        by_segment: dict[str, list[float | None]] = {}
        for seg in segments:
            prev, curr = _pair(values, index, seg['key'], prev_wave, curr_wave)
            n_prev, n_curr = _pair(base, index, seg['key'], prev_wave, curr_wave) if base else (None, None)
            if not prev_ok or n_prev == 0:
                prev = None
            if not curr_ok or n_curr == 0:
                curr = None
            if prev is not None or curr is not None:
                by_segment[seg['key']] = [prev, curr]
        result.append((label, by_segment))
    return result


def _base_by_segment(parsed: dict[str, Any], waves: list[str], index: dict, segments: list[dict[str, str]]) -> dict[str, list[float | None]]:
    base = parsed.get('base') or []
    prev_wave = waves[-2] if len(waves) >= 2 else None
    out = {}
    for seg in segments:
        n_prev, n_curr = _pair(base, index, seg['key'], prev_wave, waves[-1]) if base else (None, None)
        out[seg['key']] = [n_prev or None, n_curr or None]
    return out


def _metric_key(title: str) -> str:
    match = METRIC_TABLE_RE.search(title)
    if not match:
        return ''
    raw = re.sub(r'\s+', '', (match.group(1) or match.group(2) or '')).upper()
    if raw == 'TB':
        return 'T1B'
    if raw == 'TB-B2B':
        return 'T1B-B2B'
    return raw


def _clean_item_label(label: str) -> str:
    label = re.sub(r'\{#[^}]+\}', '[platform]', str(label or ''))
    label = re.sub(r'^[A-Za-z]+\d+(?:_\d+)?=\d+\s*-\s*', '', label)
    return re.sub(r'\s+', ' ', label).strip()


def _drill_info(title: str) -> dict[str, str] | None:
    if '下钻' not in title or 'Total base' in title:
        return None
    if 'Summary - Yes' in title:
        style = 'matrix'
    elif re.search(r'actual\s*base\s*$', title, re.I):
        style = 'multi'   # 旧题型：多选题，每行一个原因
    else:
        return None
    match = DRILL_RE.match(title)
    if not match:
        return None
    return {'qid': match.group('qid'), 'topic_zh': match.group('zh').strip(' -'), 'topic_en': match.group('en').strip(),
            'polarity': 'positive' if match.group('pol') == '正面' else 'negative', 'style': style,
            'initiated': match.group('seg') or ''}


_ANSWERED_ITEM_RE = re.compile(r'^(.*?)\s*-\s*Answered base\s*-\s*(?!Grid Summary)\S', re.I)


def _fix_answered_base(data: dict[str, Any], answered: dict[str, list[float | None]]) -> None:
    """矩阵下钻题的汇总表 Base 行常写成总样本，真正的答题人数在同题的单项小表里：有就换成它，没有又等于总样本就留空。"""
    total = (data['base'].get('Total') or [None, None])[:2]
    for drill in data['drilldowns']:
        if drill['style'] != 'matrix':
            continue
        real = answered.get(re.split(r'\s*-\s*Summary\b', drill['title'])[0].strip())
        if real:
            drill['n_prev'], drill['n_curr'] = real
        elif drill['n_curr'] is not None and [drill['n_prev'], drill['n_curr']] == total:
            drill['n_prev'] = drill['n_curr'] = None


def parse_brand_sheet(rows: list[list[Any]], *, default_wave: str = 'Curr') -> dict[str, Any]:
    answered: dict[str, list[float | None]] = {}
    data: dict[str, Any] = {'waves': [], 'segments': [], 'nps': {}, 'base': {}, 'metric_tables': {}, 'drilldowns': []}
    for block in split_blocks(rows):
        title = block_title(block)
        metric_key = _metric_key(title)
        drill = _drill_info(title)
        clean_title = re.sub(r'\s+', ' ', title).strip().lower()
        is_nps = clean_title.endswith('nps summary') or clean_title in {'summary nps', '(a1) nps'}
        item_table = _ANSWERED_ITEM_RE.match(title) if '下钻' in title and not drill else None
        if item_table and item_table.group(1).strip() not in answered:
            parsed = parse_block(block, default_wave=default_wave)
            if parsed and parsed['columns']:
                waves, segments, index = _layout(parsed['columns'])
                if waves:
                    answered[item_table.group(1).strip()] = _base_by_segment(parsed, waves, index, segments).get('Total', [None, None])
            continue
        if not (metric_key or drill or is_nps):
            continue
        parsed = parse_block(block, default_wave=default_wave)
        if not parsed or not parsed['columns']:
            continue
        waves, segments, index = _layout(parsed['columns'])
        if not waves:
            continue
        if not data['waves'] or len(waves) > len(data['waves']):
            data['waves'] = waves
        if is_nps:
            data['segments'] = segments
            data['base'] = _base_by_segment(parsed, waves, index, segments)
            for label, by_segment in _table_values(parsed, waves, index, segments):
                if label.strip().upper() == 'NPS':
                    data['nps'] = by_segment
                    break
        elif metric_key and metric_key not in data['metric_tables']:
            table = {}
            t_rows = _table_values(parsed, waves, index, segments)
            has_qids = any(kpi.normalize_question_id(lbl) for lbl, _ in t_rows)
            seq = 0
            for label, by_segment in t_rows:
                if not by_segment:
                    continue
                qid = kpi.normalize_question_id(label)
                if qid and qid not in table:
                    table[qid] = {'label': re.sub(r'^[A-Za-z]+\d+_\d+\s*[.．]\s*', '', label).strip(), 'values': by_segment}
                elif not has_qids and not label.lower().startswith(('promoters', 'neutrals', 'detractors')):
                    seq += 1
                    table[f'L{seq:02d}'] = {'label': label.strip(), 'values': by_segment}
            if table:
                data['metric_tables'][metric_key] = table
            if not data['segments']:
                data['segments'] = segments
        elif drill:
            items = []
            for label, by_segment in _table_values(parsed, waves, index, segments):
                if label.upper().startswith('NET') or 'Total' not in by_segment:
                    continue
                prev, curr = by_segment['Total']
                items.append({'label': _clean_item_label(label), 'prev': prev, 'curr': curr})
            if not items:
                continue
            n_prev, n_curr = _base_by_segment(parsed, waves, index, segments).get('Total', [None, None])
            data['drilldowns'].append({**drill, 'title': title, 'n_prev': n_prev, 'n_curr': n_curr, 'items': items})
    _fix_answered_base(data, answered)
    return data


def read_tabbook(path: str | Path, *, brands: list[str] | None = None,
                 progress: Callable[[str], None] | None = None) -> dict[str, Any]:
    """读整本交叉表。brands 给了时只读这些平台的表（平台名按工具里的统一写法比较）。"""
    path = Path(path)
    if not path.is_file():
        raise ValueError(f'找不到交叉表文件：{path}')
    wanted = {kpi.canonical_brand(b) for b in brands or [] if b}
    sheets = [(name, sheet_brand(name)) for name in _sheet_names(path)]
    sheets = [(name, brand) for name, brand in sheets if brand and (not wanted or brand in wanted)]
    if not sheets:
        raise ValueError('交叉表里没有 “国家-平台-01P” 这样的平台表，请确认上传的是 DP 交叉表（tab book）。')
    result: dict[str, Any] = {'source': path.name, 'country_code': '', 'brands': {}, 'waves': []}
    m_wave = re.search(r'(?i)(?<![0-9a-z])(\d{2}q[1-4])(?![0-9])', path.name)
    default_wave = m_wave.group(1).upper() if m_wave else 'Curr'
    unique: dict[str, str] = {}
    for name, brand in sheets:
        unique.setdefault(brand, name)
    if progress:
        progress(f"正在读取 {len(unique)} 张平台表：{'、'.join(unique.values())}")
    # 读表（解压、解析 XML）占了九成时间，各表互不相关：分线程同时读，600MB 的交叉表约快 4 倍
    from concurrent.futures import ThreadPoolExecutor
    # 每个线程读完马上解析，原始行随即释放，不用同时留着几张 2 万多行的整表
    with ThreadPoolExecutor(max_workers=min(MAX_SHEET_THREADS, len(unique)) or 1) as pool:
        parsed = dict(zip(unique.values(), pool.map(lambda sheet: parse_brand_sheet(_load_rows(path, sheet), default_wave=default_wave), unique.values())))
    m_cc = re.search(r'(?i)(?:^|[^A-Za-z])(UK|GB|DE|FR|ES|IT|MX|BR|MY|TH|ID|PH|JP|KR|SG)(?:[^A-Za-z]|$)', path.stem)
    file_cc = ('GB' if m_cc.group(1).upper() == 'UK' else m_cc.group(1).upper()) if m_cc else ''
    for name, brand in sheets:
        if brand in result['brands'] or unique.get(brand) != name:
            continue
        data = parsed.pop(name)
        if not (data['nps'] or data['metric_tables'] or data['drilldowns']):
            continue
        result['brands'][brand] = {'sheet': name, **data}
        cc_match = SHEET_RE.match(name)
        result['country_code'] = result['country_code'] or (cc_match.group(1).upper() if cc_match else file_cc)
        if len(data['waves']) > len(result['waves']):
            result['waves'] = data['waves']
    if not result['brands']:
        raise ValueError('交叉表里没有读到 NPS Summary、所有指标合集或下钻题。')
    return result


def segment_label(segment: dict[str, str] | None, key: str = '') -> str:
    if not segment:
        return key.split('|', 1)[-1] if key else ''
    if segment['key'] == 'Total':
        return '全体'
    return segment['label']
