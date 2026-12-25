"""KPI 表格的通用读取：按内容识别表头，不依赖固定的表名和列位置。

这里只做“把表格读成中间结构”，不认识业务含义：
- open_table_file：打开 xlsx / xlsm / csv / tsv，返回每张表的二维数组。
- parse_period：识别期次表头（26Q3、FR 26Q2、2026H1、26APR、W2、前测 / 后测……）。
- parse_matrix：读“品牌横向分块、指标纵向排列”的看数表。
- choose_periods：从表里所有期次中挑出要比较的前后两期。
- parse_long_grid：读长表（一行一个指标），列名支持中英文别名。

品牌识别、题号识别由调用方传入，方便以后换规则。
"""
from __future__ import annotations

import csv
import io
import math
import re
import unicodedata
from itertools import islice
import zipfile
from collections import Counter
from dataclasses import dataclass, field
from insight_sources import position
from datetime import date, datetime
from pathlib import Path
from typing import Any, Callable

MAX_ROWS = 5000
MAX_COLS = 400
RAW_DATA_MIN_COLS = 150
HEADER_SCAN_ROWS = 80
EXCEL_SUFFIXES = {'.xlsx', '.xlsm', '.xltx', '.xltm', '.xls', '.xlsb', '.ods'}
TABLE_SUFFIXES = EXCEL_SUFFIXES | {'.csv', '.tsv', '.txt'}

try:
    csv.field_size_limit(2 ** 31 - 1)
except OverflowError:  # pragma: no cover
    csv.field_size_limit(2 ** 30)


class TableReadError(ValueError):
    """文件打不开或格式不支持时抛出，信息可以直接给用户看。"""


def clean_text(value: Any) -> str:
    return re.sub(r'\s+', ' ', str(value if value is not None else '')).strip()


_EMPTY_NUMBERS = {'NA', 'N/A', 'N.A.', 'N.A', 'NAN', 'NULL', 'NONE', '-', '--', '—', '——', '/', 'TBC', 'TBD', '待更新', '无', '#N/A', '#DIV/0!', '#VALUE!', '#REF!'}


class _PointValue(float):
    """A text value whose unit is explicitly percentage points."""


def to_number(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, _PointValue):
        return value
    if isinstance(value, (int, float)):
        return float(value) if math.isfinite(float(value)) else None
    if isinstance(value, (date, datetime)):
        return None
    text = unicodedata.normalize('NFKC', clean_text(value)).replace('−', '-').strip()
    if not text or text.upper() in _EMPTY_NUMBERS:
        return None
    unit = re.search(r'\s*(?:%|pp|pts?|个百分点)$', text, re.I)
    if unit:
        text = text[:unit.start()].strip()
    if re.fullmatch(r'\(\d[\d., ]*\)', text):
        text = '-' + text[1:-1]
    text = re.sub(r'(?<=\d) (?=\d{3}(?:[., ]|$))', '', text)
    if ',' in text:
        if re.fullmatch(r'[+-]?\d+,\d+', text) and (unit or text.lstrip('+-').startswith('0,')):
            text = text.replace(',', '.')
        elif re.fullmatch(r'[+-]?\d{1,3}(?:,\d{3})+(?:\.\d+)?', text):
            text = text.replace(',', '')
        elif re.fullmatch(r'[+-]?(?:\d+|\d{1,3}(?:\.\d{3})+),\d+', text):
            text = text.replace('.', '').replace(',', '.')
        else:
            return None
    try:
        number = float(text)
    except ValueError:
        return None
    if not math.isfinite(number):
        return None
    return _PointValue(number) if unit else number


def _size_number(value: Any) -> int | None:
    """样本量行数值，支持 '500'、500.0、'n=500'、'N=1,500'。"""
    number = to_number(value)
    if number is None:
        text = unicodedata.normalize('NFKC', clean_text(value))
        match = re.match(r'^n\s*=\s*([\d,]+(?:\.\d+)?)$', text, re.I)
        if match:
            number = to_number(match.group(1))
    if number is not None and number > 0:
        return int(round(number))
    return None


# ---------- 打开文件 ----------

@dataclass
class SheetGrid:
    title: str
    rows: list[list[Any]]
    hidden: bool = False
    raw_data: bool = False
    index: int = 0

    @property
    def width(self) -> int:
        return len(self.rows[0]) if self.rows else 0


def _looks_like_raw_header(row: list[Any]) -> bool:
    cells = [clean_text(cell) for cell in row]
    filled = [cell for cell in cells if cell]
    if not filled:
        return False
    if filled[0].lower().startswith('respondent.serial'):
        return True
    if len(filled) < RAW_DATA_MIN_COLS:
        return False
    # 很宽的看数表（品牌 × 期次 × 人群）表头也会超过阈值。看数表的期次在每个品牌下重复出现；
    # 原始数据的变量名（Q125、Q126…）虽然也像期次，但互不重复。
    period_labels = [found[0] for found in (parse_period(cell) for cell in filled) if found]
    repeated_periods = len(period_labels) >= 10 and len(set(period_labels)) * 2 <= len(period_labels)
    return not repeated_periods


def _normalize_rows(rows: list[list[Any]]) -> list[list[Any]]:
    while rows and not any(cell is not None and clean_text(cell) for cell in rows[-1]):
        rows.pop()
    width = min(max((len(row) for row in rows), default=0), MAX_COLS)
    return [list(row[:width]) + [None] * (width - len(row)) for row in rows]


def _decode_text(data: bytes) -> str:
    if data.startswith(b'\xef\xbb\xbf'):
        return data[3:].decode('utf-8', errors='replace')
    if data.startswith((b'\xff\xfe', b'\xfe\xff')):
        return data.decode('utf-16', errors='replace')
    sample = data[:2048]
    if len(sample) >= 4:
        for offset, encoding in ((1, 'utf-16-le'), (0, 'utf-16-be')):
            if sample[offset::2].count(0) > len(sample) * 0.12 and sample[1-offset::2].count(0) < len(sample) * 0.03:
                try:
                    return data.decode(encoding)
                except UnicodeDecodeError:
                    pass
    for encoding in ('utf-8', 'gb18030', 'big5', 'cp932'):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode('latin-1', errors='replace')


def _read_delimited(path: Path) -> SheetGrid:
    text = _decode_text(path.read_bytes())
    directive = re.match(r'^sep=([,;|\t])\r?\n', text, re.I)
    if directive:
        delimiter = directive.group(1)
        text = text[directive.end():]
    elif path.suffix.lower() == '.tsv':
        delimiter = '\t'
    else:
        # Compare parsed columns, so punctuation inside a quoted label cannot win.
        sample = '\n'.join(text.splitlines()[:HEADER_SCAN_ROWS + 12])
        def delimiter_score(char):
            widths = Counter(len(r) for r in csv.reader(io.StringIO(sample), delimiter=char) if len(r) > 1)
            return max(((count, width) for width, count in widths.items()), default=(0, 0))
        delimiter = max((',', ';', '\t', '|'), key=delimiter_score)
    rows: list[list[Any]] = []
    raw = False
    for index, row in enumerate(csv.reader(io.StringIO(text), delimiter=delimiter)):
        if index == 0 and _looks_like_raw_header(row):
            raw = True
            rows.append(row[:MAX_COLS])
            break
        rows.append([cell if cell != '' else None for cell in row[:MAX_COLS]])
        if len(rows) >= 200000:
            break
    return SheetGrid(title='CSV', rows=_normalize_rows(rows), raw_data=raw)


def _read_binary_workbook(path: Path) -> list[SheetGrid]:
    from python_calamine import CalamineWorkbook, CalamineError, PasswordError, SheetTypeEnum, SheetVisibleEnum
    sheets = []
    try:
        with CalamineWorkbook.from_path(str(path)) as workbook:
            for index, meta in enumerate(workbook.sheets_metadata):
                if meta.typ != SheetTypeEnum.WorkSheet:
                    continue
                sheet = workbook.get_sheet_by_index(index)
                rows = []
                raw = False
                for i, row in enumerate(islice(sheet.iter_rows(), MAX_ROWS)):
                    rows.append(row[:MAX_COLS])
                    if i < 3 and _looks_like_raw_header(row):
                        raw = True
                        break
                sheets.append(SheetGrid(meta.name, _normalize_rows(rows), meta.visible != SheetVisibleEnum.Visible, raw, index))
    except PasswordError as exc:
        raise TableReadError('文件设有打开密码，请另存为不加密的工作簿。') from exc
    except (CalamineError, OSError, ValueError) as exc:
        raise TableReadError(f'{path.suffix} 工作簿损坏或格式不符，请用 Excel 打开并另存为 .xlsx。') from exc
    return sheets


def _xlsx_value(cell: Any) -> Any:
    value = cell.value
    if type(value) not in (int, float):
        return value
    fmt = cell.number_format or ''
    if '%' in fmt:
        # Ignore escaped/quoted percent signs. Mixed or conditional formats keep the raw value.
        sections = re.sub(r'"[^"]*"|\\.|_.|\*.', '', fmt).split(';')[:3]
        if sections and all('%' in section for section in sections):
            return _PointValue(value * 100)
    return value


def open_table_file(path: str | Path) -> list[SheetGrid]:
    """返回文件里每张表的内容。原始数据表（每行一位受访者）只读表头并打上 raw_data 标记。"""
    file_path = Path(path)
    suffix = file_path.suffix.lower()
    if suffix in {'.csv', '.tsv', '.txt'}:
        return [_read_delimited(file_path)]
    if suffix in {'.xls', '.xlsb', '.ods'}:
        return _read_binary_workbook(file_path)
    if suffix not in {'.xlsx', '.xlsm', '.xltx', '.xltm'}:
        raise TableReadError('支持 Excel 工作簿、ODS、CSV、TSV 和分隔文本 TXT。')
    with file_path.open('rb') as handle:
        head = handle.read(8)
    if head.startswith(b'\xd0\xcf\x11\xe0'):
        raise TableReadError('这个文件是旧版 Excel 格式（或设置了打开密码），读不了。请在 Excel 里另存为不加密的 .xlsx 后再上传。')
    if not head.startswith(b'PK'):
        # 有些系统导出的“xlsx”其实是文本
        try:
            grid = _read_delimited(file_path)
        except Exception as exc:  # pragma: no cover
            raise TableReadError(f'文件不是有效的 Excel 文件：{exc}') from exc
        if grid.rows and grid.width >= 2:
            return [grid]
        raise TableReadError('文件不是有效的 Excel 文件，请确认是用 Excel 保存的 .xlsx。')
    from openpyxl import load_workbook
    import warnings as _warnings
    try:
        with _warnings.catch_warnings():
            _warnings.simplefilter('ignore')
            workbook = load_workbook(file_path, data_only=True, read_only=True)
    except zipfile.BadZipFile as exc:
        raise TableReadError('Excel 文件已损坏或没有传完整，请重新导出后再上传。') from exc
    except Exception as exc:
        raise TableReadError(f'Excel 文件打不开：{exc}') from exc
    sheets: list[SheetGrid] = []
    has_dp_main = len(workbook.sheetnames) > 10 and any(name.lower().endswith('00ap') for name in workbook.sheetnames)
    try:
        for index, sheet in enumerate(workbook.worksheets):
            title_str = str(sheet.title)
            if has_dp_main and re.search(r'-(?:0[12][cp]|00[bcd][cp]|00ac)$', title_str, re.I):
                continue
            try:
                sheet.reset_dimensions()
            except Exception:
                pass
            rows: list[list[Any]] = []
            raw = False
            row_limit = 300 if has_dp_main else MAX_ROWS
            try:
                for row_index, cells in enumerate(sheet.iter_rows(max_row=row_limit, max_col=MAX_COLS)):
                    row = [_xlsx_value(cell) for cell in cells]
                    if row_index < 3 and _looks_like_raw_header(list(row)):
                        raw = True
                        rows.append(list(row[:MAX_COLS]))
                        break
                    rows.append(list(row[:MAX_COLS]))
                    if len(rows) >= row_limit:
                        break
            except Exception:
                # 单张表读坏了不影响其他表
                continue
            sheets.append(SheetGrid(
                title=title_str, rows=_normalize_rows(rows),
                hidden=str(getattr(sheet, 'sheet_state', 'visible')) != 'visible', raw_data=raw, index=index,
            ))
    finally:
        workbook.close()
    return sheets


def has_uncached_formulas(path: str | Path, title: str) -> bool:
    """表里是公式但没有保存计算结果（例如用程序生成后没用 Excel 打开过）。"""
    file_path = Path(path)
    if file_path.suffix.lower() not in {'.xlsx', '.xlsm'}:
        return False
    from openpyxl import load_workbook
    try:
        workbook = load_workbook(file_path, data_only=False, read_only=True)
    except Exception:
        return False
    try:
        if title not in workbook.sheetnames:
            return False
        sheet = workbook[title]
        try:
            sheet.reset_dimensions()
        except Exception:
            pass
        formulas = 0
        for row_index, row in enumerate(sheet.iter_rows(values_only=True)):
            formulas += sum(1 for cell in row[:MAX_COLS] if isinstance(cell, str) and cell.startswith('='))
            if formulas >= 5:
                return True
            if row_index >= 80:
                break
        return False
    finally:
        workbook.close()


# ---------- 期次 ----------

_MONTHS = {
    'jan': 1, 'feb': 2, 'mar': 3, 'apr': 4, 'may': 5, 'jun': 6, 'jul': 7, 'aug': 8, 'sep': 9, 'sept': 9, 'oct': 10, 'nov': 11, 'dec': 12,
    'january': 1, 'february': 2, 'march': 3, 'april': 4, 'june': 6, 'july': 7, 'august': 8, 'september': 9, 'october': 10, 'november': 11, 'december': 12,
}
_MONTH_PATTERN = '|'.join(sorted(_MONTHS, key=len, reverse=True))
_GAP_HINT = re.compile(r'gap|差|变化|change|diff|\bvs\b|trend|趋势|目标|target|反馈', re.I)
_QC_SUFFIX = re.compile(r'[\s_\-]*[\(（\[【]?\s*QC\s*(?:后|版)?\s*[\)）\]】]?$', re.I)
_ORDER_WORDS = {
    'pre': 0, 'prewave': 0, 'pre-wave': 0, 'before': 0, 'baseline': 0, 'prev': 0, 'previous': 0, 'last': 0,
    '前测': 0, '上期': 0, '上一期': 0, '前一期': 0, '上季度': 0, '上月': 0, '基线': 0,
    'post': 1, 'postwave': 1, 'post-wave': 1, 'after': 1, 'curr': 1, 'current': 1, 'this': 1, 'latest': 1,
    '后测': 1, '本期': 1, '当期': 1, '后一期': 1, '本季度': 1, '本月': 1,
}


def _year(text: str) -> int:
    value = int(text)
    return value + 2000 if value < 100 else value


def parse_period(value: Any) -> tuple[str, tuple | None] | None:
    """识别期次表头。返回 (显示用的名字, 排序键)；排序键为 None 表示只能按列顺序排。不是期次时返回 None。"""
    if isinstance(value, datetime):
        return value.strftime('%Y-%m'), ('d', value.year, value.month, 'm')
    if isinstance(value, date):
        return value.strftime('%Y-%m'), ('d', value.year, value.month, 'm')
    if value is None or isinstance(value, (int, float, bool)):
        return None
    text = unicodedata.normalize('NFKC', clean_text(value))
    text = re.sub(r'(?<=[1-4])\s*\(当期\)$', '', text)
    if not text or len(text) > 26 or _GAP_HINT.search(text):
        return None
    found = _parse_period_text(text, re.sub(r'[\s\']', '', text))
    if found is None:
        # 去掉前面的市场代码再试，例如 "FR 26Q2"、"MX_26Q3"
        core = re.sub(r'^[A-Za-z]{2,3}[\s_\-]+(?=[\d\'QqHh])', '', text)
        if core != text:
            found = _parse_period_text(text, re.sub(r'[\s\']', '', core))
    if found is None:
        # 去掉后面的“QC”标记再试，例如 "2026Q2 QC"、"26Q4(QC)"；显示时也去掉。
        # 只认 QC（交付口径）；"NF / Natural Fall" 是另一套数，不当成同一期。
        bare = _QC_SUFFIX.sub('', text).strip()
        if bare and bare != text:
            again = parse_period(bare)
            if again is not None:
                found = (bare, again[1])
    return found


def _parse_period_text(text: str, compact: str) -> tuple[str, tuple | None] | None:
    # 排序键 ('d', 年, 结束月份, 粒度)：粒度 q 季度 / h 半年 / y 全年 / m 月份。
    # 26Q4、26H2、2026、Dec-26 结束月份相同，但不是同一期，靠粒度区分。
    match = re.fullmatch(r'(?:FY)?(\d{4}|\d{2})[\-_/年]?Q([1-4])', compact, re.I)
    if match:
        return text, ('d', _year(match.group(1)), int(match.group(2)) * 3, 'q')
    match = re.fullmatch(r'Q([1-4])[\-_/]?(\d{4}|\d{2})', compact, re.I)
    if match:
        return text, ('d', _year(match.group(2)), int(match.group(1)) * 3, 'q')
    match = re.fullmatch(r'(\d{4}|\d{2})年?第?([1-4一二三四])季度?', compact)
    if match and ('季' in compact):
        quarter = '一二三四'.index(match.group(2)) + 1 if match.group(2) in '一二三四' else int(match.group(2))
        return text, ('d', _year(match.group(1)), quarter * 3, 'q')
    match = re.fullmatch(r'(?:FY)?(\d{4}|\d{2})[\-_/年]?H([12])', compact, re.I)
    if match:
        return text, ('d', _year(match.group(1)), int(match.group(2)) * 6, 'h')
    match = re.fullmatch(r'H([12])[\-_/]?(\d{4}|\d{2})', compact, re.I)
    if match:
        return text, ('d', _year(match.group(2)), int(match.group(1)) * 6, 'h')
    match = re.fullmatch(rf'(\d{{4}}|\d{{2}})[\-_/]?({_MONTH_PATTERN})', compact, re.I)
    if match:
        return text, ('d', _year(match.group(1)), _MONTHS[match.group(2).lower()], 'm')
    match = re.fullmatch(rf'({_MONTH_PATTERN})[\-_/.,]?(\d{{4}}|\d{{2}})', compact, re.I)
    if match:
        return text, ('d', _year(match.group(2)), _MONTHS[match.group(1).lower()], 'm')
    match = re.fullmatch(r'(20\d{2})[\-_/.年](\d{1,2})月?', compact)
    if match and 1 <= int(match.group(2)) <= 12:
        return text, ('d', int(match.group(1)), int(match.group(2)), 'm')
    match = re.fullmatch(r'(20\d{2})年?', compact)
    if match:
        return text, ('d', int(match.group(1)), 12, 'y')
    match = re.fullmatch(r'(?:W|Wave|Wk|Week|波次|第)(\d{1,2})(?:期|周|波|轮)?', compact, re.I)
    if match:
        return text, ('w', int(match.group(1)), 0)
    lowered = compact.lower()
    if lowered in _ORDER_WORDS:
        return text, ('o', _ORDER_WORDS[lowered], 0)
    return None


def order_periods(labels: list[str]) -> list[str]:
    """能按日期排就按日期排，否则保持表里的列顺序。

    只有个别期次认不出（例如 26Q4、26Q3、Pre-launch）时，认得出的按时间排、认不出的放最前面，
    不会因为一个认不出的期次就把整张表按出现顺序比较。"""
    keys = {label: (parse_period(label) or (label, None))[1] for label in labels}
    kinds = {key[0] for key in keys.values() if key}
    if all(keys.values()) and len(kinds) == 1:
        return sorted(labels, key=lambda label: keys[label])
    known = [label for label in labels if keys[label]]
    if len(known) >= 2 and len(kinds) == 1:
        return [label for label in labels if not keys[label]] + sorted(known, key=lambda label: keys[label])
    return list(labels)


_GRANULARITY_NAMES = {'m': '月份', 'q': '季度', 'h': '半年', 'y': '全年'}
_GRANULARITY_FINENESS = {'y': 0, 'h': 1, 'q': 2, 'm': 3}


def comparable_periods(labels: list[str]) -> tuple[list[str], list[str], str]:
    """挑出能放在一起比较的期次（保持原顺序）。返回 (保留, 去掉, 提示)。

    - 有认得出的期次（至少两期、同一类）时，认不出先后的期次（如 Pre-launch）不参与比较；
    - 季度、半年、全年、月份混在一起时，只比较最多的那种（一样多取更细的），
      避免 26Q4 → 2026（全年）或把 25H2 当成 26Q4 的去年同期。"""
    keys = {label: (parse_period(label) or (label, None))[1] for label in labels}
    known = [label for label in labels if keys[label]]
    kinds = {keys[label][0] for label in known}
    dropped: list[str] = []
    notes: list[str] = []
    kept = list(labels)
    if len(known) >= 2 and len(kinds) == 1 and len(known) < len(labels):
        unknown = [label for label in labels if not keys[label]]
        dropped.extend(unknown)
        kept = known
        notes.append(f'期次「{"、".join(unknown)}」认不出时间先后，没有参与比较')
    dated = [label for label in kept if keys[label] and keys[label][0] == 'd' and len(keys[label]) > 3]
    grans = Counter(keys[label][3] for label in dated)
    if len(grans) > 1:
        main_gran = max(grans, key=lambda g: (grans[g], _GRANULARITY_FINENESS.get(g, 0)))
        other = [label for label in dated if keys[label][3] != main_gran]
        dropped.extend(other)
        kept = [label for label in kept if label not in other]
        notes.append(f'表里{_GRANULARITY_NAMES.get(main_gran, main_gran)}和其他口径的期次混在一起，'
                     f'「{"、".join(other)}」不是{_GRANULARITY_NAMES.get(main_gran, main_gran)}，没有参与比较')
    return kept, dropped, '；'.join(notes) + ('。' if notes else '')


def zero_placeholder_periods(values_by_period: dict[str, list[float]]) -> list[str]:
    """整期都是 0 的期次（至少两个数）：多半是还没填数的占位，不当成真实数据。"""
    return [label for label, values in values_by_period.items() if len(values) >= 2 and all(value == 0 for value in values)]


# ---------- 长线看的对比期 ----------

def period_key(label: Any) -> tuple | None:
    """期次的排序键，例如 26Q4 → ('d', 2026, 12)；认不出时返回 None。"""
    parsed = parse_period(label)
    return parsed[1] if parsed else None


def _months(key: tuple | None) -> int | None:
    return key[1] * 12 + key[2] if key and key[0] == 'd' else None


def last_year_label(curr: Any) -> str:
    """去年同期的写法：把期次里的年份减一（26Q4 → 25Q4，2026Q4 → 2025Q4）。不是按日期的期次时返回空。"""
    key = period_key(curr)
    if not key or key[0] != 'd':
        return ''
    text = clean_text(curr)
    match = re.search(r'(?<!\d)(\d{4}|\d{2})(?!\d)', text)
    if not match or int(match.group(1)) < 1:
        return ''
    year = match.group(1)
    label = text[:match.start()] + f'{int(year) - 1:0{len(year)}d}' + text[match.end():]
    return label if period_key(label) == ('d', key[1] - 1, *key[2:]) else ''


def quarter_label(value: Any) -> str:
    """统一成季度写法：26Aug → 26Q3、26Nov → 26Q4、2026Q4 → 26Q4。交叉表按月份写期次，看数表按季度写。
    认不出时返回原文的大写。"""
    key = period_key(value)
    if key and key[0] == 'd' and len(key) >= 3 and 1 <= key[2] <= 12:
        return f'{key[1] % 100:02d}Q{(key[2] + 2) // 3}'
    return clean_text(value).upper()


def match_period(text: Any, labels: list[str]) -> str | None:
    """在 labels 里找和 text 同一期的写法（25Q4、2025Q4、25 q4 都算同一期）。找不到返回 None。"""
    wanted = clean_text(text)
    if not wanted:
        return None

    def compact(value: Any) -> str:
        return re.sub(r"[\s'_\-]", '', unicodedata.normalize('NFKC', clean_text(value))).lower()

    for label in labels:
        if compact(label) == compact(wanted):
            return label
    key = period_key(wanted)
    if key is not None:
        for label in labels:
            if period_key(label) == key:
                return label
    return None


LONG_VIEW_OFF = {'不做', '不做长线', '不做长线看', '只比上一期', '无', '否', 'none', 'off', 'no'}


def long_view_off(value: Any) -> bool:
    """「长线对比期」填“不做”：只比上一期（一般只做相邻一期的比较，如 26Q3 → 26Q4）。"""
    return re.sub(r'\s+', '', clean_text(value)).lower() in LONG_VIEW_OFF


def choose_baseline(candidates: list[str], curr: str, preferred: str = '') -> tuple[str | None, str]:
    """长线看的对比期。candidates 是比前一期更早、有数据的期次（按时间先后）。

    返回 (期次, 选法)。选法：preferred 按指定的期次；yoy 去年同期（26Q4 比 25Q4）；
    nearest 没有去年同期时最接近一年前的一期（一样近时取更早的）；earliest 期次不是日期时取最早一期。
    没有可选的期次时返回 (None, '')。指定的期次表里没有时，按自动规则选。preferred 填“不做”时返回 (None, 'off')。
    """
    if long_view_off(preferred):
        return None, 'off'
    if not candidates:
        return None, ''
    found = match_period(preferred, candidates) if clean_text(preferred) else None
    if found:
        return found, 'preferred'
    curr_months = _months(period_key(curr))
    if curr_months is not None:
        curr_gran = (period_key(curr) or ())[3:4]
        dated = [(label, _months(period_key(label))) for label in candidates if (period_key(label) or ())[3:4] == curr_gran]
        dated = [(label, months) for label, months in dated if months is not None and months < curr_months]
        for label, months in dated:
            if curr_months - months == 12:
                return label, 'yoy'
        if dated:
            label, _ = min(dated, key=lambda item: (abs(curr_months - item[1] - 12), item[1]))
            return label, 'nearest'
    return candidates[0], 'earliest'


# ---------- 看数表（品牌横向分块） ----------

_NOISE = re.compile(
    r'^(score|scores|final|trendline|wave|waves|得分|分数|n|base|kpi|metric|metrics|指标|类别|题号|cn|en|平台|platform)$'
    r'|gap|差距|目标|target|反馈|新增|rule|^t[12]b|看板|competitor|^w/|备注|comment|note|更新|表现|数据|^用 |^rank|排名|极值|^nps',
    re.I,
)
_TOTAL_WORDS = {'total', 'all', 'overall', '全体', '整体', '总体', '合计'}
_NPS_LABELS = {'NPS', 'NPS-A1题', 'NPS-A1', 'NPSSCORE', 'NPS得分', 'NPS值', 'NPS(%)', 'NPS分值', '净推荐值', 'NPS净推荐值'}
_SIZE_PREFIXES = ('sample size', 'samplesize', 'base', '样本量', '样本数', '基数', 'n=', '有效样本')
_QID_HEADERS = {'题号', 'question', 'questionid', 'question_id', 'qid', 'code', '指标代码', '题目编号', '变量'}
_CJK = re.compile(r'[぀-ヿ㐀-鿿가-힯]')


@dataclass
class MatrixBlock:
    brand: str
    segment: str
    columns: list[tuple[str, int]]  # (期次, 列号)
    known_brand: bool = True

    def column_of(self, label: str) -> int | None:
        for name, col in self.columns:
            if name == label:
                return col
        return None


@dataclass
class MatrixRow:
    kind: str  # metric / nps / segment
    question_id: str
    label: str
    group: str
    values: list[dict[str, float]]  # 每个块一份 {期次: 数值}
    cs_feedback: list[str] = field(default_factory=list)
    line: int = 0
    sizes: list[dict[str, int]] | None = None  # 这一行上方最近的子样本量行（只问用过某种支付方式的人）；None 用全表样本量


@dataclass
class MatrixSheet:
    title: str
    blocks: list[MatrixBlock]
    rows: list[MatrixRow]
    sizes: list[dict[str, int]]  # 每个块一份 {期次: 样本量}
    periods: list[str]
    warnings: list[str] = field(default_factory=list)
    has_segment_row: bool = False
    single_wave_benchmark: bool = False

    def data_counts(self) -> dict[str, int]:
        counts = {label: 0 for label in self.periods}
        for row in self.rows:
            for values in row.values:
                for label in values:
                    counts[label] = counts.get(label, 0) + 1
        return counts


def _is_noise(text: str) -> bool:
    return bool(_NOISE.search(text))


def _is_nps_label(text: str) -> bool:
    return text.upper().replace(' ', '') in _NPS_LABELS


def _is_size_label(text: str) -> bool:
    lowered = text.lower().replace(' ', '') if text else ''
    return bool(lowered) and (lowered in {'n', 'base'} or any(lowered.startswith(prefix.replace(' ', '')) for prefix in _SIZE_PREFIXES))


def _find_period_row(rows: list[list[Any]]) -> tuple[int, list[tuple[int, str]]] | None:
    best: tuple[int, list[tuple[int, str]]] | None = None
    for index, row in enumerate(rows[:HEADER_SCAN_ROWS]):
        cells = []
        for col, cell in enumerate(row):
            parsed = parse_period(cell)
            if parsed:
                cells.append((col, parsed[0]))
        if len(cells) >= 2 and (best is None or len(cells) > len(best[1])):
            best = (index, cells)
    return best


_QC_VERSION_HINT = re.compile(r'QC|修正|重算|定稿|终版|final|最终', re.I)
_NOT_VERSION_HINT = re.compile(r'gap|差|变化|change|diff|\bvs\b|目标|target|反馈|natural|\bNF\b|排名|rank|优先', re.I)
_PERIOD_TOKEN = re.compile(r'(?<!\d)(\d{4}|\d{2})\s*[Qq]\s*([1-4])|[Qq]([1-4])\s*[\-_/]?\s*(\d{4}|\d{2})(?!\d)')


def _version_matches_period(text: str, key: tuple | None) -> bool:
    """版本列表头里写了期次（QC后_26Q4）时，要和它前面那一期是同一期。没写期次也算。"""
    for match in _PERIOD_TOKEN.finditer(text):
        year, quarter = (match.group(1), match.group(2)) if match.group(1) else (match.group(4), match.group(3))
        if key is None or key[:3] != ('d', _year(year), int(quarter) * 3):
            return False
    return True


_NPS_BUCKET = re.compile(r'^(?:\d{1,2}\s*[～~\-–—至]\s*\d{1,2}\s*分?|promoters?|neutrals?|passives?|detractors?|推荐者|中立者|贬损者|(?:total|net)\s*nps)', re.I)
_REGION_BLOCK_RE = re.compile(r'^([A-Za-z]{2,3})\s*(?:指标表现|market|区)\b', re.I)


def _slice_region_columns(rows: list[list[Any]], market_hint: str, brand_of: Callable[[str], str | None]) -> list[list[Any]]:
    """当一张表把多个国家/区域并排放（如 EU / DE / FR / IT / ES），且明确知道目标市场（如 FR）时，只保留左侧标签 + 目标区域列。"""
    hint = clean_text(market_hint).upper()
    if hint == 'GB':
        hint = 'UK'
    if not hint or not rows:
        return rows
    for r_idx, row in enumerate(rows[:6]):
        regions: list[tuple[int, str]] = []
        for col, cell in enumerate(row):
            m = _REGION_BLOCK_RE.match(clean_text(cell))
            if m:
                code = m.group(1).upper()
                if code == 'GB':
                    code = 'UK'
                regions.append((col, code))
        if len({code for _, code in regions}) < 2:
            continue
        pos = next((i for i, (_, code) in enumerate(regions) if code == hint), None)
        if pos is None:
            continue
        left_end = regions[0][0]
        start = regions[pos][0]
        if pos + 1 < len(regions):
            stop = regions[pos + 1][0]
        else:
            stop = max(len(r) for r in rows[:min(len(rows), HEADER_SCAN_ROWS)])
            first_brand = None
            for b_row in rows[r_idx:min(len(rows), r_idx + 4)]:
                for col in range(start, min(stop, len(b_row))):
                    txt = clean_text(b_row[col])
                    b = brand_of(txt) if txt and not _is_noise(txt) else None
                    if b:
                        first_brand = b
                        break
                if first_brand:
                    break
            if first_brand:
                seen_first = False
                for col in range(start, stop):
                    row_brands = [
                        brand_of(clean_text(r[col])) if col < len(r) and clean_text(r[col]) and not _is_noise(clean_text(r[col])) else None
                        for r in rows[r_idx:min(len(rows), r_idx + 4)]
                    ]
                    if first_brand in row_brands:
                        if not seen_first:
                            seen_first = True
                        elif col > start + 2:
                            stop = col
                            break
        if stop <= start:
            continue
        return [list(r[:left_end]) + [None] * max(0, left_end - len(r)) + list(r[start:stop]) for r in rows]
    return rows


def regroup_period_blocks(rows: list[list[Any]], brand_of: Callable[[str], str | None]) -> list[list[Any]]:
    """期次在上、品牌在下的分块（Payment Key Data / SEA BNPL：26Q2 下面 TTPL / SPL，26Q4 下面再来一遍）：
    改成品牌在上、期次在下的标准分块，其余列（Gap、反馈）不要；如果期次行上方有 Total / 新客 / 老客 分组，一并保留。不是这种版式时原样返回。"""
    found = _find_period_row(rows)
    if found is None:
        return rows
    period_row, cells = found
    first = min(col for col, _ in cells)
    if any(brand_of(clean_text(cell)) for index in range(max(0, period_row - 3), period_row)
           for cell in rows[index][first:] if clean_text(cell)):
        return rows   # 上方已有品牌行：标准版式

    def top_segment_map() -> dict[int, str]:
        if period_row < 1:
            return {}
        top = rows[period_row - 1]
        out: dict[int, str] = {}
        cur = ''
        for col in range(first, len(top)):
            txt = clean_text(top[col])
            if txt:
                low = txt.lower()
                if low in _TOTAL_WORDS:
                    cur = ''
                elif _is_noise(txt) or _GAP_HINT.search(txt) or txt == '中期' or parse_period(txt):
                    cur = '__SKIP__'
                else:
                    cur = txt
            out[col] = cur
        return out

    seg_by_col = top_segment_map()
    for brand_row in range(period_row + 1, min(len(rows), period_row + 3)):
        header = rows[brand_row]
        spans: list[tuple[int, str, dict[str, int]]] = []
        for pos, (col, label) in enumerate(cells):
            if seg_by_col.get(col) == '__SKIP__':
                continue
            stop = cells[pos + 1][0] if pos + 1 < len(cells) else len(header)
            found_brands: dict[str, int] = {}
            for other in range(col, min(stop, len(header))):
                text = clean_text(header[other])
                if text and not _GAP_HINT.search(text) and brand_of(text) and text not in found_brands:
                    found_brands[text] = other
            spans.append((col, label, found_brands))

        groups: list[tuple[str, list[tuple[str, dict[str, int]]]]] = []
        cur_seg = seg_by_col.get(spans[0][0], '') if spans else ''
        if cur_seg == '__SKIP__':
            cur_seg = ''
        filled: list[tuple[str, dict[str, int]]] = []
        seen_keys: set[Any] = set()
        for col, label, found_brands in spans:
            seg = seg_by_col.get(col, cur_seg)
            if seg == '__SKIP__':
                continue
            key = period_key(label) or label
            if key in seen_keys or seg != cur_seg:
                if seg != cur_seg and seg:
                    if len(filled) >= 2:
                        groups.append((cur_seg, filled))
                    cur_seg = seg
                    filled = []
                    seen_keys = set()
                else:
                    break   # 同一人群里重复期次（例如右侧 T2B 副块），只取第一组
            seen_keys.add(key)
            if len(found_brands) >= 2:
                filled.append((label, found_brands))
        if len(filled) >= 2:
            groups.append((cur_seg, filled))
        if not groups:
            continue

        # 去掉只有一个品牌的退化组，确保每组至少 2 个公共品牌
        group_plans: list[tuple[str, list[str], list[tuple[str, dict[str, int]]]]] = []
        for seg_name, grp_filled in groups:
            brands = [b for b in grp_filled[0][1] if sum(1 for _, fb in grp_filled if b in fb) >= 2]
            if len(brands) >= 2:
                group_plans.append((seg_name, brands, grp_filled))
        if not group_plans:
            continue

        has_multi_seg = len(group_plans) >= 2 and period_row >= 1
        total_cols = sum(len(brands) * len(grp_filled) for _, brands, grp_filled in group_plans)
        width = first + total_cols
        out = []
        for index, row in enumerate(rows):
            left = list(row[:first]) + [None] * max(0, first - len(row))
            if not has_multi_seg:
                _, brands, grp_filled = group_plans[0]
                if index == period_row:
                    cells_out = [brand if position == 0 else None for brand in brands for position in range(len(grp_filled))]
                elif index == brand_row:
                    cells_out = [label for _ in brands for label, _ in grp_filled]
                elif index < period_row:
                    cells_out = [None] * (width - first)
                else:
                    cells_out = [row[fb[brand]] if brand in fb and fb[brand] < len(row) else None
                                 for brand in brands for _, fb in grp_filled]
            else:
                if index == period_row - 1:
                    cells_out = [brand if pos == 0 else None
                                 for _, brands, grp_filled in group_plans
                                 for brand in brands for pos in range(len(grp_filled))]
                elif index == period_row:
                    cells_out = [(seg_name if pos == 0 and seg_name else None)
                                 for seg_name, brands, grp_filled in group_plans
                                 for _brand in brands for pos in range(len(grp_filled))]
                elif index == brand_row:
                    cells_out = [label
                                 for _, brands, grp_filled in group_plans
                                 for _brand in brands for label, _ in grp_filled]
                elif index < period_row - 1:
                    cells_out = [None] * (width - first)
                else:
                    cells_out = [row[fb[brand]] if brand in fb and fb[brand] < len(row) else None
                                 for _, brands, grp_filled in group_plans
                                 for brand in brands for _, fb in grp_filled]
            out.append(left + cells_out)
        return out
    return rows


def promote_qc_columns(rows: list[list[Any]]) -> tuple[list[list[Any]], list[str]]:
    """同一期后面跟着几列 QC 版本（QC后_26Q4、1207重算QC、1209 修正版QC V3）：用最右边那一版当这一期，
    原来那列改名“…（QC前）”，不再当期次读。Gap、目标值、排名这些列不算版本。返回新表和说明。"""
    found = _find_period_row(rows)
    if found is None:
        return rows, []
    index, cells = found
    header = list(rows[index])
    used: dict[str, list[str]] = {}
    for pos, (col, label) in enumerate(cells):
        stop = cells[pos + 1][0] if pos + 1 < len(cells) else len(header)
        key = period_key(label)
        versions = []
        for other in range(col + 1, stop):
            text = clean_text(header[other])
            if text and _QC_VERSION_HINT.search(text) and not _NOT_VERSION_HINT.search(text) and _version_matches_period(text, key):
                versions.append((other, text))
        if not versions:
            continue
        chosen, chosen_text = versions[-1]
        header[chosen] = label
        header[col] = f'{label}（QC前）'
        used.setdefault(f'{label}|{chosen_text}', [label, chosen_text, *[text for _, text in versions[:-1]]])
    if not used:
        return rows, []
    out = list(rows)
    out[index] = header
    notes = []
    for label, chosen_text, *older in used.values():
        skipped = '、'.join(dict.fromkeys(older))
        notes.append(f'{label} 用的是「{chosen_text}」这一列（同一期最右边的 QC 版本'
                     + (f'；没用 QC 前的数和 {skipped}' if skipped else '；没用 QC 前的数') + '）')
    return out, notes


def _plain_header_text(text: str) -> bool:
    """可以当作品牌名的表头文字：不是数字、期次、Score / Gap 之类的说明。"""
    return bool(text) and len(text) <= 40 and not _is_noise(text) and text.lower() not in _TOTAL_WORDS and not parse_period(text) and to_number(text) is None


_BRAND_SEGMENT_SUFFIX = re.compile(r'发起|initiate|全体|total|overall', re.I)


def brand_with_note(text: str, brand_of: Callable[[str], str | None]) -> tuple[str | None, str]:
    """品牌表头后面跟着中文说明（“TTS 主样本＋94 条合格售后追加”）：按前面的品牌读，说明另外返回。"""
    tokens = text.split()
    for cut in range(len(tokens) - 1, 0, -1):
        head, tail = ' '.join(tokens[:cut]), ' '.join(tokens[cut:])
        known = brand_of(head)
        if known and _CJK.search(tail):
            return known, tail
    return None, ''


def _build_blocks(
    rows: list[list[Any]], brand_row: int | None, period_row: int, period_cells: list[tuple[int, str]],
    first_data_col: int, width: int, brand_of: Callable[[str], str | None], *, brand_hint: str = '',
) -> tuple[list[MatrixBlock], int | None]:
    """按给定的品牌行，把期次列分到各个品牌（和人群）下面。"""
    brand_by_col: list[tuple[str, bool] | None] = [None] * width
    # 品牌表头里带人群后缀（TTS_发起、TTS_未发起、Amazon Initiate）：后缀当人群，不和全体块合并
    brand_suffix_by_col: list[str] = [''] * width
    if brand_row is None:
        brand_by_col = [(brand_hint, True)] * width
    else:
        current: tuple[str, bool] | None = None
        current_suffix = ''
        for col in range(width):
            text = clean_text(rows[brand_row][col]) if col < len(rows[brand_row]) else ''
            if text:
                known = brand_of(text)
                current_suffix = ''
                split = re.match(r'^(.+?)[\s_\-/]+(.+)$', text)
                if split and _BRAND_SEGMENT_SUFFIX.search(split.group(2)) and brand_of(split.group(1)) and (not known or brand_of(split.group(1)) == known):
                    known = brand_of(split.group(1))
                    current_suffix = split.group(2).strip()
                if not known:
                    known = brand_with_note(text, brand_of)[0]
                if known:
                    current = (known, True)
                elif _plain_header_text(text):
                    current = (text, False)
                else:
                    current = None
            brand_by_col[col] = current
            brand_suffix_by_col[col] = current_suffix if current is not None else ''

    # 人群行：品牌行和期次行之间，有非表头文字的一行（例如 P3M Initiate / P3M Not Initiate）
    segment_row = None
    if brand_row is not None:
        for index in range(brand_row + 1, period_row):
            texts = [clean_text(cell) for col, cell in enumerate(rows[index]) if col >= first_data_col and clean_text(cell)]
            real = [text for text in texts if not _is_noise(text) and text.lower() not in _TOTAL_WORDS and not parse_period(text) and not brand_of(text)]
            if real:
                segment_row = index
                break
    segment_by_col: list[str] = [''] * width
    if segment_row is not None and brand_row is not None:
        current_segment = ''
        for col in range(width):
            brand_text = clean_text(rows[brand_row][col]) if col < len(rows[brand_row]) else ''
            if brand_text and brand_by_col[col] is not None:
                current_segment = ''
            text = clean_text(rows[segment_row][col]) if col < len(rows[segment_row]) else ''
            if text and not _is_noise(text):
                current_segment = text
            segment_by_col[col] = current_segment

    blocks: list[MatrixBlock] = []
    seen_keys: set[tuple[str, str]] = set()
    for col, label in period_cells:
        owner = brand_by_col[col] if col < width else None
        if owner is None:
            continue
        key = (owner[0], segment_by_col[col] or brand_suffix_by_col[col])
        if blocks and (blocks[-1].brand, blocks[-1].segment) == key:
            # 同一品牌下重复出现的期次（例如右边又放了一组 T2B）只取第一组
            if blocks[-1].column_of(label) is None:
                blocks[-1].columns.append((label, col))
            continue
        if key in seen_keys:
            continue
        seen_keys.add(key)
        blocks.append(MatrixBlock(brand=owner[0], segment=key[1], columns=[(label, col)], known_brand=owner[1]))
    return blocks, segment_row


def _benchmark_header(
    title: str, rows: list[list[Any]], brand_of: Callable[[str], str | None],
) -> tuple[int, list[MatrixBlock], str, int] | None:
    """无期次分块行的单期横比表（Payment 26Q4 Key Data / MX BNPL）：品牌直接在表头横向排列，停在重复品牌或右侧 T2B 块之前。"""
    for idx, row in enumerate(rows[:min(len(rows), 20)]):
        candidates: list[tuple[int, str]] = []
        for col, cell in enumerate(row):
            text = clean_text(cell)
            if not text or _GAP_HINT.search(text):
                continue
            known = brand_of(text)
            if known:
                candidates.append((col, known))
        if len({b for _, b in candidates}) < 2:
            continue
        # 若表头上带有期次行（正常单期表：_lookup_rows(['MX 26Q4']) 只有一个期次格在上方），应由 _find_period_row / 缺期分支处理，不当作无期次横比表
        if idx >= 1:
            upper_periods = sum(1 for r in rows[max(0, idx - 3):idx] for c in r if parse_period(c))
            # Key Data R0 是整行标题 "FR 26Q4 · Key Data · T1B" + 1 个 "26Q4 · T1B"；若期次恰好落在某个品牌列正上方，则是单期看数表
            upper_above_brand = any(
                parse_period(rows[r_i][col])
                for r_i in range(max(0, idx - 3), idx)
                for col, _ in candidates
                if col < len(rows[r_i])
            )
            if upper_periods >= 1 and upper_above_brand:
                return None
        # 提取左起第一组不重复品牌列（避免把 MX BNPL 右侧 T2B 块混进来）
        chosen: list[tuple[int, str]] = []
        seen_brands: set[str] = set()
        first_col = candidates[0][0]
        # 跳过左侧 "T2B" / 第二个 "Total" 之后的新块
        cut_col = len(row)
        seen_total = False
        for col in range(len(row)):
            txt = clean_text(row[col])
            if col >= first_col and txt.lower() in _TOTAL_WORDS:
                if seen_total:
                    cut_col = col
                    break
                seen_total = True
            if col > first_col and re.fullmatch(r't[12]b|b[12]b', txt, re.I):
                cut_col = col
                break
        for col, known in candidates:
            if col >= cut_col:
                break
            if known in seen_brands:
                break
            seen_brands.add(known)
            chosen.append((col, known))
        if len(chosen) < 2:
            continue
        period_label = ''
        for r in [*rows[:idx + 1], [title]]:
            for cell in r:
                txt = clean_text(cell)
                m = re.search(r'(?<!\d)(\d{2,4}\s*[Qq][1-4])(?!\d)', txt)
                if m:
                    period_label = re.sub(r'\s+', '', m.group(1)).upper()
                    break
                p = parse_period(txt)
                if p:
                    period_label = p[0]
                    break
            if period_label:
                break
        period_label = period_label or '当期'
        blocks = [MatrixBlock(brand=known, segment='', columns=[(period_label, col)], known_brand=True) for col, known in chosen]
        return idx, blocks, period_label, chosen[0][0]
    return None


def parse_matrix(
    title: str,
    rows: list[list[Any]],
    *,
    brand_of: Callable[[str], str | None],
    question_of: Callable[[Any], str],
    brand_hint: str = '',
    row_mode: str = 'metric',
    market_hint: str = '',
) -> MatrixSheet | None:
    """读品牌横向分块的看数表。row_mode='segment' 时每行是一个人群（分人群 NPS 表）。"""
    rows = _slice_region_columns(rows, market_hint, brand_of)
    rows = regroup_period_blocks(rows, brand_of)
    rows, version_notes = promote_qc_columns(rows)
    found = _find_period_row(rows)
    single_wave_benchmark = False
    if found is not None:
        period_row, period_cells = found
        first_data_col = min(col for col, _ in period_cells)
        width = len(rows[period_row])

        # 同一期的不同写法（26Q2 / FR 26Q2）算同一期
        label_by_key: dict[tuple, str] = {}
        unified: list[tuple[int, str]] = []
        for col, label in period_cells:
            key = (parse_period(label) or (label, None))[1]
            unified.append((col, label_by_key.setdefault(key, label) if key else label))
        period_cells = unified

        # 品牌行：期次行上方，能让最多已知品牌各自对上期次列的那一行。
        # 不能只数品牌名的个数，表的右侧常有“排名”之类的区域也写着品牌名。
        best: tuple[tuple[int, int], int, list[MatrixBlock], int | None] | None = None
        for index in range(max(0, period_row - 8), period_row):
            if not any(clean_text(cell) and brand_of(clean_text(cell)) for cell in rows[index]):
                continue
            blocks, segment_row = _build_blocks(rows, index, period_row, period_cells, first_data_col, width, brand_of)
            known = [block for block in blocks if block.known_brand]
            score = (len(known), sum(len(block.columns) for block in known))
            if known and (best is None or score > best[0]):
                best = (score, index, blocks, segment_row)
        segment_row = None
        if best is not None:
            _, brand_row, blocks, segment_row = best
        else:
            blocks = []
            for index in range(period_row - 1, max(-1, period_row - 8), -1):
                texts = [clean_text(cell) for col, cell in enumerate(rows[index]) if col >= first_data_col and clean_text(cell)]
                texts = [text for text in texts if _plain_header_text(text)]
                if texts:
                    blocks, segment_row = _build_blocks(rows, index, period_row, period_cells, first_data_col, width, brand_of)
                    if blocks:
                        break
            if not blocks and brand_hint:
                blocks, segment_row = _build_blocks(rows, None, period_row, period_cells, first_data_col, width, brand_of, brand_hint=brand_hint)
        if not blocks:
            return None
    else:
        bench = _benchmark_header(title, rows, brand_of) if row_mode == 'metric' else None
        if bench is None:
            return None
        period_row, blocks, _, first_data_col = bench
        width = len(rows[period_row])
        segment_row = None
        best = (None, period_row, blocks, None)
        single_wave_benchmark = True

    warnings: list[str] = list(version_notes)
    if best is not None:
        for cell in rows[best[1]]:
            text = clean_text(cell)
            known, note = brand_with_note(text, brand_of) if text and not brand_of(text) else (None, '')
            if known:
                warnings.append(f'表头「{text}」按 {known} 读；说明是“{note}”，样本可能和主表不同，以样本量行为准')
    # 个别块的期次写法和其他块不一样（多半是表头没改），按位置对齐
    sequences = Counter(tuple(label for label, _ in block.columns) for block in blocks)
    reference = max(sequences, key=lambda seq: (sequences[seq], len(seq)))
    for block in blocks:
        labels = tuple(label for label, _ in block.columns)
        if labels != reference and len(labels) == len(reference) and sequences[reference] > sequences[labels]:
            warnings.append(f'{block.brand}{" " + block.segment if block.segment else ""} 的期次表头是 {" / ".join(labels)}，和其他品牌的 {" / ".join(reference)} 不一致，已按列位置对齐。')
            block.columns = [(reference[position], col) for position, (_, col) in enumerate(block.columns)]
    if any(block.known_brand for block in blocks):
        blocks = [block for block in blocks if block.known_brand or tuple(label for label, _ in block.columns) == reference]
        known_cnt = sum(1 for block in blocks if block.known_brand)
        unknown_cnt = len(blocks) - known_cnt
        if known_cnt >= 2 and unknown_cnt >= 6:
            trimmed: list[MatrixBlock] = []
            unknown_streak = 0
            for block in blocks:
                if block.known_brand:
                    unknown_streak = 0
                    trimmed.append(block)
                else:
                    unknown_streak += 1
                    if unknown_streak >= 3 and len(trimmed) >= 2:
                        break
            if len(trimmed) >= 2:
                blocks = trimmed
    period_labels: list[str] = []
    for block in blocks:
        for label, _ in block.columns:
            if label not in period_labels:
                period_labels.append(label)
    period_labels = order_periods(period_labels)
    period_labels, _, period_note = comparable_periods(period_labels)
    if period_note:
        warnings.append(period_note)

    # CS feedback belongs to the brand block immediately to its left.
    feedback_cols = []
    for pos, block in enumerate(blocks):
        end = blocks[pos + 1].columns[0][1] if pos + 1 < len(blocks) else width
        cols = [col for col in range(block.columns[-1][1] + 1, end)
                if clean_text(rows[period_row][col]).lower().replace(' ', '').startswith(('cs反馈', 'cs指定', 'cs需解释'))]
        feedback_cols.append(cols)

    def feedback_values(row):
        return [' / '.join(clean_text(row[col]) for col in cols if clean_text(row[col])) for cols in feedback_cols]

    left_width = min(first_data_col, 12)
    body = rows[period_row + 1:]

    question_col = None
    if row_mode == 'metric':
        counts = [0] * left_width
        for row in body:
            for col in range(left_width):
                if clean_text(row[col]) and question_of(row[col]) and not _is_nps_label(clean_text(row[col])):
                    counts[col] += 1
        if counts and max(counts) > 0:
            question_col = counts.index(max(counts))

    # 题号 / CN 表头行，用来定位中文名所在列
    label_col = None
    if question_col is not None:
        for row in rows[:period_row + 40]:
            if clean_text(row[question_col]).lower().replace(' ', '') in _QID_HEADERS:
                for col in range(left_width):
                    header = clean_text(row[col]).lower()
                    if col != question_col and (header in {'cn', '中文', '指标', '指标名', '指标名称'} or header.startswith('cn')):
                        label_col = col
                        break
                break

    def row_values(row: list[Any]) -> list[dict[str, float]]:
        result = []
        for block in blocks:
            values = {}
            for label, col in block.columns:
                number = to_number(row[col]) if col < len(row) else None
                if number is not None:
                    values[label] = number
            result.append(values)
        return result

    def row_sizes(row: list[Any]) -> list[dict[str, int]]:
        result = []
        for block in blocks:
            values = {}
            for label, col in block.columns:
                number = _size_number(row[col]) if col < len(row) else None
                if number is not None:
                    values[label] = number
            result.append(values)
        return result

    def pick_label(row: list[Any]) -> str:
        if label_col is not None and clean_text(row[label_col]):
            return clean_text(row[label_col])
        right = [clean_text(row[col]) for col in range((question_col or 0) + 1, left_width) if clean_text(row[col])]
        for text in right:
            if _CJK.search(text):
                return text
        if right:
            return right[0]
        if question_col is not None:
            raw = clean_text(row[question_col])
            code = question_of(raw)
            position = raw.upper().find(code) if code else -1
            rest = raw[position + len(code):] if position >= 0 else ''
            rest = re.sub(r'^[\s.．:：)）\]】(（]*(?:key)?[\s.．:：)）\]】]*', '', rest, flags=re.I).strip()
            if len(rest) >= 2:
                return rest
        return ''

    label_ids: dict[str, str] = {}
    used_qids: dict[str, str] = {}
    qid_counts: dict[str, int] = {}
    first_values: dict[str, Any] = {}
    sub_sizes: list[dict[str, int]] | None = None
    # 没有题号列时（或同一张表里部分汇总/细项行没写题号时），有足够“文字 + 数值”行就按指标名补编号
    label_only = row_mode == 'metric' and (
        question_col is None
        or any(clean_text(row[question_col]) == '' and any(clean_text(row[col]) and to_number(row[col]) is None for col in range(left_width)) and any(row_values(row))
               for row in body)
    ) and sum(
        1 for row in body
        if any(clean_text(row[col]) and to_number(row[col]) is None for col in range(left_width)) and any(row_values(row))
    ) >= 3
    parsed_rows: list[MatrixRow] = []
    sizes: list[dict[str, int]] = [{} for _ in blocks]
    sizes_found = False
    metric_seen = False
    nps_seen = False

    if row_mode == 'segment':
        text_counts = [sum(1 for row in body if clean_text(row[col]) and to_number(row[col]) is None) for col in range(left_width)]
        segment_col = max((col for col in range(left_width) if text_counts[col] > 0), default=None)
        if segment_col is None:
            return None
        group_col = max((col for col in range(segment_col) if text_counts[col] > 0), default=None)
        group = ''
        for source_line,row in enumerate(body,period_row+2):
            if group_col is not None and clean_text(row[group_col]):
                group = clean_text(row[group_col])
            name = clean_text(row[segment_col])
            if not name:
                continue
            values = row_values(row)
            if _is_size_label(name):
                continue
            parsed_rows.append(MatrixRow(kind='segment', question_id='NPS', label=name, group=group, values=values, cs_feedback=feedback_values(row),line=source_line))
        return MatrixSheet(title=title, blocks=blocks, rows=parsed_rows, sizes=sizes, periods=period_labels, warnings=warnings, has_segment_row=segment_row is not None)

    for source_line,row in enumerate(body,period_row+2):
        left = [clean_text(row[col]) for col in range(left_width)]
        values = row_values(row)
        has_values = any(values)
        question_id = question_of(left[question_col]) if question_col is not None and left[question_col] else ''
        if question_id == 'NPS' or (any(re.fullmatch(r'B1[.．]\s*NPS', x, re.I) for x in left)
                                    and any(re.match(r'NPS\s*[=＝]', x, re.I) for x in left)) or (not question_id and any(_is_nps_label(text) for text in left)):
            if not nps_seen and has_values:
                parsed_rows.append(MatrixRow(kind='nps', question_id='NPS', label='NPS', group='', values=values, cs_feedback=feedback_values(row),line=source_line))
                nps_seen = True
            continue
        if any(_is_size_label(text) for text in left):
            s_vals = row_sizes(row)
            if not sizes_found:
                for position, block_values in enumerate(s_vals):
                    sizes[position] = {label: int(number) for label, number in block_values.items() if number > 0}
                sizes_found = any(sizes)
            elif metric_seen:
                # 后面的样本量行是子样本（“have used the payment method in P3M”），只管到下一个样本量行；没填数的保留全表样本量
                block_sizes = [{label: int(number) for label, number in block_values.items() if number > 0} for block_values in s_vals]
                sub_sizes = block_sizes if any(block_sizes) else None
            continue
        if question_id:
            metric_seen = True
            lbl = pick_label(row)
            prev_lbl = used_qids.get(question_id)
            if prev_lbl is None:
                used_qids[question_id] = lbl
                qid_counts[question_id] = 1
                first_values[question_id] = values
                row_qid = question_id
            elif values == first_values.get(question_id):
                continue   # 同一指标在 key metrics 和所属板块各列一次（只差括号备注），各期数值完全相同，不重复计入
            elif lbl and lbl != prev_lbl:
                cnt = qid_counts.get(question_id, 1) + 1
                qid_counts[question_id] = cnt
                row_qid = f'{question_id}_{cnt}'
            else:
                row_qid = question_id
            parsed_rows.append(MatrixRow(kind='metric', question_id=row_qid, label=lbl, group='', values=values, cs_feedback=feedback_values(row),line=source_line, sizes=sub_sizes))
            continue
        if not question_id and (question_col is None or not left[question_col]) and has_values and label_only:
            # 没有题号列的看数表（MX Payment Key Data）或汇总行/细项行（Process Experience / BNPL Q21）：按指标名给 L01、L02…
            text = next((item for item in left if item and to_number(item) is None), '')
            numbers = [number for block_values in values for number in block_values.values()]
            looks_like_base = bool(numbers) and all(float(number).is_integer() for number in numbers) and max(numbers) > 100
            if text and not looks_like_base and not _is_size_label(text) and not _NPS_BUCKET.match(text) and not _is_noise(text) and not parse_period(text):
                metric_seen = True
                label_ids[f'{text}#{source_line}'] = f'L{len(label_ids) + 1:02d}'
                parsed_rows.append(MatrixRow(kind='metric', question_id=label_ids[f'{text}#{source_line}'], label=text, group='', values=values,
                                             cs_feedback=feedback_values(row), line=source_line, sizes=sub_sizes))
                continue
        # 期次行下面紧跟着没有文字的样本量行：售后发起表（后面还有没文字的 NPS 行），
        # 以及 FR 这类模板的全体表（整数且有超过 100 的，不会是 NPS 或百分比）
        if not metric_seen and not any(left) and has_values:
            s_vals = row_sizes(row)
            numbers = [number for block_values in s_vals for number in block_values.values()]
            integers = numbers and all(number > 0 for number in numbers)
            if not sizes_found and not nps_seen and integers and (segment_row is not None or max(numbers) > 100):
                for position, block_values in enumerate(s_vals):
                    sizes[position] = {label: int(number) for label, number in block_values.items()}
                sizes_found = True
            elif segment_row is not None and not nps_seen:
                parsed_rows.append(MatrixRow(kind='nps', question_id='NPS', label='NPS', group='', values=values, cs_feedback=feedback_values(row),line=source_line))
                nps_seen = True

    # 题号下面的基数行没有指标名：多数行有名字时，没名字的行不要
    metric_rows = [row for row in parsed_rows if row.kind == 'metric']
    labelled = sum(1 for row in metric_rows if row.label)
    if metric_rows and labelled * 2 >= len(metric_rows):
        parsed_rows = [row for row in parsed_rows if row.kind != 'metric' or row.label]
    if any(not block.known_brand for block in blocks):
        names = [block.brand for block in blocks if not block.known_brand]
        if names:
            warnings.append('以下品牌不在内置品牌表里，按表头原样使用：' + '、'.join(dict.fromkeys(names)) + '。')
    return MatrixSheet(title=title, blocks=blocks, rows=parsed_rows, sizes=sizes, periods=period_labels, warnings=warnings,
                       has_segment_row=segment_row is not None, single_wave_benchmark=single_wave_benchmark)


def choose_periods(sheet: MatrixSheet, preferred: tuple[str, str] | None = None) -> tuple[str | None, str | None, list[str]]:
    """返回 (前一期, 后一期, 提示)。只有一期有数时前一期为 None；都没数时两个都为 None。"""
    counts = sheet.data_counts()
    with_data = [label for label in sheet.periods if counts.get(label, 0) > 0]
    notes: list[str] = []
    zero_only = zero_placeholder_periods({
        label: [values[label] for row in sheet.rows if row.kind in {'metric', 'nps'} for values in row.values if label in values]
        for label in with_data
    })
    if zero_only:
        with_data = [label for label in with_data if label not in zero_only]
        notes.append(f'{sheet.title}：{"、".join(zero_only)} 整期都是 0（疑似还没填数的占位），没有当成真实数据。')
    if preferred and preferred[0] in with_data and preferred[1] in with_data:
        return preferred[0], preferred[1], notes
    if preferred:
        # 同一期在不同表里写法不同（2026Q2 / 26Q2）也算对上
        def same_period(label: str) -> str | None:
            key = (parse_period(label) or (label, None))[1]
            if key is None:
                return None
            return next((own for own in with_data if (parse_period(own) or (own, None))[1] == key), None)
        own_prev, own_curr = same_period(preferred[0]), same_period(preferred[1])
        if own_prev and own_curr:
            return own_prev, own_curr, notes
    if len(with_data) >= 3:
        last, prev_last = with_data[-1], with_data[-2]
        pairs = [
            (values[prev_last], values[last])
            for row in sheet.rows if row.kind in {'metric', 'nps'}
            for values in row.values if prev_last in values and last in values
        ]
        if len(pairs) >= 5 and all(a == b for a, b in pairs):
            prev, curr = with_data[-3], with_data[-2]
            notes.append(f'{sheet.title}：{last} 与 {prev_last} 数值完全一致（疑似占位数据），这次比较的是 {prev} → {curr}。')
            return prev, curr, notes
    if len(with_data) >= 2:
        prev, curr = with_data[-2], with_data[-1]
        empty_later = [label for label in sheet.periods[sheet.periods.index(curr) + 1:] if counts.get(label, 0) == 0]
        empty_later = [label for label in empty_later if label not in zero_only]
        if empty_later:
            notes.append(f'{sheet.title}：{"、".join(empty_later)} 还没有数据，这次比较的是 {prev} → {curr}。')
        elif len(sheet.periods) > 2:
            notes.append(f'{sheet.title}：表里有 {" / ".join(sheet.periods)} 共 {len(sheet.periods)} 期，比较最近两期 {prev} → {curr}。')
        return prev, curr, notes
    if len(with_data) == 1:
        return None, with_data[0], notes
    return None, None, notes


def wave_percent(value: float) -> float:
    if isinstance(value, _PointValue) or abs(value) > 1.0:
        return float(value)
    return value * 100


def scale_factor(numbers: list[float]) -> float:
    """数值全部在 0–1 之间（小数形式的百分比）时放大 100 倍。"""
    numbers = [number for number in numbers if number is not None]
    if any(isinstance(value, _PointValue) for value in numbers):
        return 1.0
    if len(numbers) >= 3 and all(abs(number) <= 1.0 for number in numbers) and any(not float(number).is_integer() for number in numbers):
        return 100.0
    return 1.0


# ---------- 长表 ----------

def _key(text: Any) -> str:
    return re.sub(r'[\s_\-./（）()：:]+', '', unicodedata.normalize('NFKC', clean_text(text)).lower())


_LONG_ALIASES = {
    'brand': ['电商平台', 'platform name', 'brand / platform', '品牌/平台', 'brand', 'brandname', 'platform', '品牌', '平台', '品牌名', '品牌名称', '平台名称'],
    'question': ['question code', 'question no', 'indicator code', '指标编号', '问题编号', '变量名', 'questionid', 'qid', 'question', '题号', '指标代码', 'code', 'kpi', 'kpicode', 'metric', 'metricid', '指标', 'item', '题目', '变量'],
    'label': ['label', 'cn', '指标名', '指标名称', '中文', '中文名', 'description', 'metricname', 'name', '说明', 'kpiname', 'cnmetrics'],
    'segment': ['segment', '人群', '分组', 'group', 'subgroup', 'cut', '细分', '人群分组'],
    'prev': ['previous wave','prior wave','前期得分','上期占比','上期数值','prev', 'previous', 'prevscore', 'prevvalue', '上期', '上一期', '前一期', '前测', 'pre', '上期值', '上期得分', '前一期数值'],
    # 意思不唯一的列名：表里没有真正的「上期」列时才当上期用（Baseline 也可能是更早的基线期，last 也可能是“最新”）
    'prev_alt': ['baseline', 'before', 'last', '基线'],
    'curr': ['current wave','本期占比','本期数值','当期值','本期得分','curr', 'current', 'currscore', 'currvalue', '本期', '当期', '后一期', '后测', 'post', 'after', 'latest', '本期值', '本期得分', '后一期数值'],
    'n_prev': ['nprev', 'prevn', 'baseprev', 'prevbase', '上期样本量', '上期样本', '上期基数', '前一期样本量', '前测样本量', 'npre'],
    'n_curr': ['ncurr', 'currn', 'basecurr', 'currbase', '本期样本量', '本期样本', '本期基数', '后一期样本量', '后测样本量', '当期样本量', 'npost'],
    'cs_feedback': ['CS反馈', 'CS指定', 'CS需解释', 'CS feedback', 'CS comment'],
    'period': ['period', 'wave', '期次', '波次', '季度', 'quarter', '时间', 'date', 'month', '月份', '期间', '周期'],
    'value': ['value', 'score', 'percent', 'pct', '%', '数值', '得分', '分值', '结果', 'percentage', '比例', '占比', 't1b', 'result'],
    'n': ['n', 'base', 'sample', 'samplesize', '样本量', '基数', '样本数', '样本'],
}
_LONG_LOOKUP = {_key(alias): field_name for field_name, aliases in _LONG_ALIASES.items() for alias in aliases}


@dataclass
class LongRow:
    brand: str
    question: str
    label: str
    segment: str
    prev: float
    curr: float
    n_prev: int | None
    n_curr: int | None
    cs_feedback: str = ''
    baseline_period: str = ''
    baseline: float | None = None
    addresses: dict = field(default_factory=dict)
    scale: float = 1.0


@dataclass
class LongTable:
    rows: list[LongRow]
    periods: tuple[str, str] | None = None
    warnings: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)  # 没找到的必需列
    filled_periods: list[str] = field(default_factory=list)  # 有数据的期次，按时间先后
    baseline_period: str = ''  # 长线看的对比期，见 choose_baseline
    baseline_how: str = ''
    baseline_candidates: list[str] = field(default_factory=list)


def _map_header(row: list[Any]) -> tuple[dict[str, int], list[tuple[str, int]], dict[str, int]]:
    """返回 (字段→列, 期次列, 期次样本量列)。"""
    fields: dict[str, int] = {}
    period_cols: list[tuple[str, int]] = []
    period_n_cols: dict[str, int] = {}
    for col, cell in enumerate(row):
        text = clean_text(cell)
        if not text:
            continue
        name = _LONG_LOOKUP.get(_key(text))
        if name and name not in fields:
            fields[name] = col
            continue
        parsed = parse_period(cell)
        if parsed:
            period_cols.append((parsed[0], col))
            continue
        match = re.match(r'^(?:n|base|sample ?size|样本量|基数)[\s_\-:：(（]*(.+?)[)）]?$', text, re.I)
        if match and parse_period(match.group(1)):
            period_n_cols[parse_period(match.group(1))[0]] = col
            continue
        match = re.match(r'^(.+?)[\s_\-:：(（]*(?:n|base|sample ?size|样本量|基数)[)）]?$', text, re.I)
        if match and parse_period(match.group(1)):
            period_n_cols[parse_period(match.group(1))[0]] = col
    if 'prev' not in fields and 'prev_alt' in fields:
        fields['prev'] = fields['prev_alt']
    return fields, period_cols, period_n_cols


def parse_long_grid(rows: list[list[Any]], *, brand_hint: str = '', long_baseline: str = '') -> LongTable | None:
    """读长表。表头不一定在第一行；列名支持中英文别名。认不出是长表时返回 None。"""
    header_index = None
    header: tuple[dict[str, int], list[tuple[str, int]], dict[str, int]] | None = None
    best_score = 0
    for index, row in enumerate(rows[:HEADER_SCAN_ROWS]):
        fields, period_cols, period_n_cols = _map_header(row)
        if 'question' not in fields:
            continue
        score = len(fields) + len(period_cols)
        has_values = ('prev' in fields and 'curr' in fields) or ('period' in fields and 'value' in fields) or len(period_cols) >= 2
        if has_values:
            score += 10
        if score > best_score:
            header_index, header, best_score = index, (fields, period_cols, period_n_cols), score
    if header is None or header_index is None:
        return None
    fields, period_cols, period_n_cols = header
    body = rows[header_index + 1:]
    def addresses(index,cols):
        return {name:position(index,col) for name,col in cols.items() if col is not None}
    by_cell = {}
    warnings: list[str] = []

    def cell(row: list[Any], name: str) -> Any:
        col = fields.get(name)
        return row[col] if col is not None and col < len(row) else None

    def as_int(value: Any) -> int | None:
        number = to_number(value)
        return int(number) if number and number > 0 else None

    def brand_of_row(row: list[Any]) -> str:
        return clean_text(cell(row, 'brand')) or brand_hint

    result: list[LongRow] = []
    periods: tuple[str, str] | None = None
    filled_periods: list[str] = []
    baseline_candidates: list[str] = []
    baseline_label: str | None = None
    baseline_how = ''
    if 'prev' in fields and 'curr' in fields:
        header_row = rows[header_index]
        alt_col = fields.get('prev_alt')
        alt_name = clean_text(header_row[alt_col]) if alt_col is not None and alt_col < len(header_row) else ''
        if alt_col is not None and alt_col == fields['prev']:
            warnings.append(f'表里没有「上期 / Prev」列，把「{alt_name}」列当作上期。如果它是更早的基线期，请改列名为「上期」。')
        elif alt_col is not None:
            prev_name = clean_text(header_row[fields['prev']]) if fields['prev'] < len(header_row) else '上期'
            warnings.append(f'上期用的是「{prev_name}」列；「{alt_name}」列没有当作上期，也没有用于长线看。')
        curr_values = [to_number(cell(row, 'curr')) for row in body if clean_text(cell(row, 'question'))]
        curr_values = [value for value in curr_values if value is not None]
        if len(curr_values) >= 2 and all(value == 0 for value in curr_values):
            return LongTable(rows=[], missing=['本期一列全是 0，像是还没填数的占位，请填好本期数据后再上传'])
        for line,row in enumerate(body,header_index+2):
            prev, curr = to_number(cell(row, 'prev')), to_number(cell(row, 'curr'))
            question = clean_text(cell(row, 'question'))
            if not question or prev is None or curr is None:
                continue
            result.append(LongRow(
                brand=brand_of_row(row), question=question, label=clean_text(cell(row, 'label')), segment=clean_text(cell(row, 'segment')),
                prev=prev, curr=curr, n_prev=as_int(cell(row, 'n_prev')), n_curr=as_int(cell(row, 'n_curr')),
                cs_feedback=clean_text(cell(row, 'cs_feedback')),
                addresses=addresses(line,{"prev":fields["prev"],"curr":fields["curr"]}),
            ))
    elif len(period_cols) >= 2:
        labels = order_periods(list(dict.fromkeys(label for label, _ in period_cols)))
        labels, _, period_note = comparable_periods(labels)
        if period_note:
            warnings.append(period_note)
        col_of = {label: col for label, col in reversed(period_cols)}
        counts = {label: sum(1 for row in body if col_of[label] < len(row) and to_number(row[col_of[label]]) is not None) for label in labels}
        with_data = [label for label in labels if counts[label] > 0]
        zero_only = zero_placeholder_periods({
            label: [to_number(row[col_of[label]]) for row in body if col_of[label] < len(row) and to_number(row[col_of[label]]) is not None]
            for label in with_data
        })
        if zero_only:
            with_data = [label for label in with_data if label not in zero_only]
            warnings.append(f'{"、".join(zero_only)} 整期都是 0（疑似还没填数的占位），没有当成真实数据。')
        if len(with_data) < 2:
            return LongTable(rows=[], missing=[f'期次列 {" / ".join(labels)} 里只有 {len(with_data)} 期有数据，至少要两期'])
        prev_label, curr_label = with_data[-2], with_data[-1]
        periods = (prev_label, curr_label)
        filled_periods = with_data
        baseline_candidates = with_data[:-2]
        baseline_label, baseline_how = choose_baseline(baseline_candidates, curr_label, long_baseline)
        if len(labels) > 2:
            warnings.append(f'表里有 {" / ".join(labels)} 共 {len(labels)} 期，比较 {prev_label} → {curr_label}。')
        for line,row in enumerate(body,header_index+2):
            question = clean_text(cell(row, 'question'))
            prev = to_number(row[col_of[prev_label]]) if col_of[prev_label] < len(row) else None
            curr = to_number(row[col_of[curr_label]]) if col_of[curr_label] < len(row) else None
            if not question or prev is None or curr is None:
                continue
            n_prev = as_int(row[period_n_cols[prev_label]]) if prev_label in period_n_cols else as_int(cell(row, 'n_prev')) or as_int(cell(row, 'n'))
            n_curr = as_int(row[period_n_cols[curr_label]]) if curr_label in period_n_cols else as_int(cell(row, 'n_curr')) or as_int(cell(row, 'n'))
            result.append(LongRow(
                brand=brand_of_row(row), question=question, label=clean_text(cell(row, 'label')), segment=clean_text(cell(row, 'segment')),
                prev=prev, curr=curr, n_prev=n_prev, n_curr=n_curr,
                cs_feedback=clean_text(cell(row, 'cs_feedback')),
                baseline_period=baseline_label or '',
                addresses=addresses(line,{"prev":col_of[prev_label],"curr":col_of[curr_label],
                                          "baseline":col_of.get(baseline_label)}),
                baseline=to_number(row[col_of[baseline_label]]) if baseline_label and col_of[baseline_label] < len(row) else None,
            ))
    elif 'period' in fields and 'value' in fields:
        table: dict[tuple[str, str, str], dict[str, tuple[float, int | None, str, str]]] = {}
        order: list[str] = []
        for line,row in enumerate(body,header_index+2):
            question = clean_text(cell(row, 'question'))
            raw_period = cell(row, 'period')
            parsed = parse_period(raw_period)
            period = parsed[0] if parsed else clean_text(raw_period)
            value = to_number(cell(row, 'value'))
            if not question or not period or value is None:
                continue
            if period not in order:
                order.append(period)
            key = (brand_of_row(row), clean_text(cell(row, 'segment')), question)
            by_cell.setdefault(key,{})[period]=position(line,fields["value"])
            table.setdefault(key, {})[period] = (value, as_int(cell(row, 'n')), clean_text(cell(row, 'label')), clean_text(cell(row, 'cs_feedback')))
        labels = order_periods(order)
        labels, _, period_note = comparable_periods(labels)
        if period_note:
            warnings.append(period_note)
        zero_only = zero_placeholder_periods({
            label: [by_period[label][0] for by_period in table.values() if label in by_period] for label in labels
        })
        if zero_only:
            labels = [label for label in labels if label not in zero_only]
            warnings.append(f'{"、".join(zero_only)} 整期都是 0（疑似还没填数的占位），没有当成真实数据。')
        if len(labels) < 2:
            return LongTable(rows=[], missing=[f'期次列里只有 {len(labels)} 期（{"、".join(labels)}），至少要两期' if labels else '期次列是空的，没有填期次（如 26Q3 / 26Q4）'])
        prev_label, curr_label = labels[-2], labels[-1]
        periods = (prev_label, curr_label)
        filled_periods = labels
        baseline_candidates = labels[:-2]
        baseline_label, baseline_how = choose_baseline(baseline_candidates, curr_label, long_baseline)
        if len(labels) > 2:
            warnings.append(f'表里有 {" / ".join(labels)} 共 {len(labels)} 期，比较 {prev_label} → {curr_label}。')
        for (brand, segment, question), by_period in table.items():
            if prev_label not in by_period or curr_label not in by_period:
                continue
            prev, n_prev, _, _ = by_period[prev_label]
            curr, n_curr, label, feedback = by_period[curr_label]
            baseline_period = baseline_label if baseline_label and baseline_label in by_period else ''
            locate=by_cell[(brand,segment,question)]
            result.append(LongRow(
                addresses={"prev":locate[prev_label],"curr":locate[curr_label],"baseline":locate.get(baseline_period)},
                brand=brand, question=question, label=label, segment=segment,
                prev=prev, curr=curr, n_prev=n_prev, n_curr=n_curr, cs_feedback=feedback,
                baseline_period=baseline_period, baseline=by_period[baseline_period][0] if baseline_period else None,
            ))
    else:
        return LongTable(rows=[], missing=['找不到上期和本期两列数值（列名可写“上期 / 本期”，或两个期次如 26Q3 / 26Q4）'])

    missing: list[str] = []
    if result and not any(row.brand for row in result):
        missing.append('找不到平台列（列名写“平台”或“品牌”）')
        result = []
    else:
        dropped = sum(1 for row in result if not row.brand)
        if dropped:
            warnings.append(f'{dropped} 行没有品牌，已跳过。')
        result = [row for row in result if row.brand]
    factor = scale_factor([value for row in result for value in (row.prev, row.curr, row.baseline)])
    if factor != 1.0:
        for row in result:
            row.scale = factor
            row.prev *= factor
            row.curr *= factor
            if row.baseline is not None:
                row.baseline *= factor
        warnings.append('数值是 0–1 的小数，已按百分比换算（×100）。')
    return LongTable(rows=result, periods=periods, warnings=warnings, missing=missing, filled_periods=filled_periods,
                     baseline_period=baseline_label or '', baseline_how=baseline_how, baseline_candidates=baseline_candidates)
