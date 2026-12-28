"""交付稿 Deep-dive 部分：在“平台 | 归因”总表之外，补齐 TTS r-NPS 大面归因稿的其余章节。

- 与头部竞品的 NPS 差距变化（Summary 小结里的“拉近 / 扩大”）
- 分人群变化：NPS 变化最大的人群，以及同期在该人群里变化最多的指标
- 二级指标大表：每个指标组一行，8 列（指标表现、归因、调研相关数据/分人群数据、细分指标变化、下钻题、政策、用户原声、Case）
- 竞品详细归因：竞品各出一份同样的大表
- 专题：静态水平排名与差距、动态趋势、下钻题对比、各平台规则对比表（待 desk research）、社媒原声（外部 AI 指令）
- 人群结构变化小结

数据来自三处：KPI 表（run['kpi_rows']）、平台归因结果（platform_briefs）、可选的 DP 交叉表（tabbook_reader）
和 Raw Data 开放题（verbatim_reader）。没有交叉表或原始数据时，相应列写“待补”，不编造。
措辞沿用平台归因的规则：两期对比只说明同期变化，不写“驱动”“导致”。
"""
from __future__ import annotations

import html
import json
import re
from datetime import date
from urllib.parse import urlsplit
from collections import defaultdict
from pathlib import Path
from typing import Any, Callable

import kpi_anomaly as kpi
import platform_attribution as pa
import verbatim_reader
import metric_review as mr
import new_brand
import report_contract as rc

CLIENT_BRANDS = ('TikTok Shop',)
import report_focus
import study_profile, claim_review, research_rules as rules
MIN_SEGMENT_BASE = 50
FLAT_GAP = 1.0
STRUCTURE_STABLE_PT = 5.0
GAP_FLAT_PT = 0.3   # 与竞品差距变化不到 0.3pt 记“基本持平”，不写拉近/扩大
# 分人群和结构小结只看常用的人群分组；会员、品类、AOV 等分组太细，结构里也不写
SEGMENT_GROUP_RE = re.compile(r'年龄|性别|收入|地区|居住地|首购|新老|User\s*类型|用户类型|最常购买渠道|购买渠道|网购总金额|发起|Age|Gender|Income|Region', re.I)
# 合并档（Low+Middle、MEDIUM & High、Others (…)）与单档重复，不单独写
COMPOSITE_SEGMENT_RE = re.compile(r'[A-Za-z一-鿿]\s*\+\s*[A-Za-z一-鿿(]|&|^others|未QC|已QC', re.I)
INITIATED_GROUP_RE = re.compile(r'发起|initiat', re.I)
CATEGORY_GROUP_RE = re.compile(r'品类|category', re.I)
SEGMENT_NAME_ZH = {'male': '男性', 'female': '女性', 'core': '核心地区', 'others': '其他地区'}
INCOME_SEG_ZH = {
    'low': '低收入', 'medium': '中等收入', 'middle': '中等收入', 'high': '高收入',
    'mediumhigh': '中高收入', 'middlehigh': '中高收入', 'lowmiddle': '中低收入',
}

DRILL_DIMENSIONS = (
    (r'seller|商家', '商家质量'),
    (r'shipping fee|运费', '价格与促销'),
    # live 要整词：不然 Delivery（de-live-ry）会被当成内容
    (r'shoppable|content|(?<![a-z])live(?:stream)?(?![a-z])|video|内容|直播|视频', '内容'),
    (r'quality|authentic|质量|正品', '商品质量'),
    (r'deliver|logistic|shipping|物流|配送', '物流配送'),
    (r'return|refund|after.?sales|customer service|售后|退', '售后服务'),
    (r'price|promo|discount|coupon|voucher|价格|促销|优惠', '价格与促销'),
    (r'variety|assortment|丰富', '商品丰富度'),
    (r'search|recommend|搜索|推荐', '搜索与发现'),
    (r'payment|secur|支付|安全', '支付与安全'),
)
TOPIC_RULES = {
    '物流配送': ['卖家发货时限', '超时发货 / 延迟到货的赔付', '物流追踪与到货通知', '配送时效承诺（次日达、当日达）', '自提点 / 包裹柜'],
    '售后服务': ['退货申请时限', '退款到账时效', '退货运费由谁承担', '仅退款 / 免退货退款', '客服渠道（人工、AI 客服）'],
    '价格与促销': ['免运费门槛 / 运费券使用门槛', '平台补贴或运费补贴计划', '价格保护', '本期大促节点与力度'],
    '商品质量': ['正品保障（假一赔 N 等）', '商品审核与抽检', '品牌官方店认证', '货不对板的处理'],
    '商家质量': ['店铺表现评分', '卖家违规处罚（执法政策）', '卖家资质认证', '卖家回复时限'],
    '内容': ['直播、短视频带货规范', 'AIGC 内容标识', '达人 / 主播认证', '内容与商品详情一致性'],
    '支付与安全': ['支付方式（银行卡、钱包、现金、分期）', '货到付款', '账户安全与反诈骗', '个人信息保护'],
    '商品丰富度': ['品类准入', '跨境与本地商品', '新品牌入驻'],
    '搜索与发现': ['搜索与推荐规则', '个性化推荐设置', '广告标识'],
}
COUNTRY_TLD = {'mx': 'com.mx', 'br': 'com.br', 'fr': 'fr', 'es': 'es', 'it': 'it', 'uk': 'co.uk', 'gb': 'co.uk', 'us': 'com',
               'de': 'de', 'jp': 'co.jp', 'japan': 'co.jp', 'my': 'com.my', 'th': 'co.th', 'sg': 'sg', 'id': 'co.id', 'ph': 'ph', 'vn': 'vn'}
# 各平台发布规则和政策的官方页面，给 desk research 和外部 AI 指令用（{tld} 换成国家域名后缀，{cc} 换成国家代码）
OFFICIAL_SOURCES = {
    'TikTok Shop': ['seller-{cc}.tiktok.com（Seller Center 公告、学习中心）', 'TikTok Shop 帮助中心（买家政策）', 'newsroom.tiktok.com'],
    'Amazon': ['sellercentral.amazon.{tld}（卖家公告）', 'amazon.{tld} 帮助与客户服务', 'aboutamazon 新闻稿'],
    'Mercado Libre': ['vendedores.mercadolibre / mercadolivre（卖家中心公告）', 'Mercado Libre 帮助中心（Ayuda / Ajuda）', 'investor.mercadolibre.com'],
    'Shopee': ['seller.shopee.{tld}（卖家中心公告）', 'help.shopee.{tld}'],
    'SHEIN': ['SHEIN 帮助中心（Shipping、Return Policy）', 'sheingroup.com 新闻稿'],
    'TEMU': ['TEMU 帮助中心（Shipping、Return & Refund Policy）', 'seller.temu.com'],
    'Amazon.co.jp': ['sellercentral.amazon.co.jp'],
}


# ---------- 小工具 ----------

def seg(text: Any, style: str = '', url: str = '') -> dict[str, str]:
    item = {'text': str(text)}
    if style:
        item['style'] = style
    if url:
        item['url'] = url
    return item


def para(*segments: dict[str, str]) -> list[dict[str, str]]:
    return [s for s in segments if s.get('text')]


def text_of(paragraphs: list[list[dict[str, str]]]) -> str:
    return '\n'.join(''.join(s.get('text', '') for s in p) for p in paragraphs or [])


def _signed(value: float | None, digits: int = 1) -> str:
    if value is None:
        return ''
    value = round(float(value), digits)
    if value == 0:
        return '0'
    return f'{value:+.{digits}f}'


def _fmt(value: float | None, digits: int = 1) -> str:
    return '' if value is None else f'{float(value):.{digits}f}'


def _sign_style(value: float | None) -> str:
    if value is None or round(float(value), 1) == 0:
        return 'flat'
    return 'up' if value > 0 else 'down'


def _avg(values: list[float]) -> float | None:
    values = [v for v in values if v is not None]
    return sum(values) / len(values) if values else None


def load_json(path: Any) -> Any:
    try:
        if path and Path(str(path)).is_file():
            return json.loads(Path(str(path)).read_text(encoding='utf-8'))
    except Exception:
        return None
    return None


def client_brand(brands: list[str]) -> str:
    for brand in brands:
        if kpi.canonical_brand(brand) in CLIENT_BRANDS:
            return brand
    return brands[0] if brands else ''


def drill_dimension(drill: dict[str, Any]) -> str:
    text = f"{drill.get('topic_en', '')} {drill.get('topic_zh', '')}"
    for pattern, dimension in DRILL_DIMENSIONS:
        if re.search(pattern, text, re.I):
            return dimension
    return '其他'


def _metric_dimension(qid: str, label: str, dimension_zh: str = '') -> str:
    if not dimension_zh:
        dimension_zh = kpi.DIMENSION_ZH.get(kpi.question_dimension(qid, {}), '')
    return pa._attribution_dimension({'question_id': qid, 'label': label, 'dimension_zh': dimension_zh})


CROSS_GROUP_RE = re.compile(r'\s[x×X]\s|×')


def _is_cross(segment: dict[str, str]) -> bool:
    """交叉分组（如“性别 x 年龄”的 Male - 18-24）：和单维人群内容重叠，只在单维人群不够时补。"""
    return bool(CROSS_GROUP_RE.search(segment.get('group') or ''))


def _segment_platform(label: str) -> str:
    parts = [p.strip() for p in re.split(r'\s+-\s+', label or '') if p.strip()]
    return parts[-1] if len(parts) >= 2 else ''


def _other_platform_segments(segments: list[dict[str, str]], brand: str) -> set[str]:
    """“User 类型”这类分组按平台拆（非30D新客 - TikTok Shop / - Amazon / - Coppel…）：
    放在某平台表里只留这个平台自己的那几档，其他平台的用户不是这个平台的人群。"""
    if not brand:
        return set()
    target = kpi.canonical_brand(brand).lower()
    by_group: dict[str, list[dict[str, str]]] = defaultdict(list)
    for segment in segments:
        if segment['key'] != 'Total' and not re.search(r'年龄|性别|age|gender', segment.get('group') or '', re.I):
            by_group[segment.get('group') or ''].append(segment)
    skip = set()
    for members in by_group.values():
        tails = {s['key']: _segment_platform(s['label']) for s in members}
        mine = {k for k, t in tails.items() if t and kpi.canonical_brand(t).lower() == target}
        for key, tail in tails.items():
            if not tail or key in mine:
                continue
            # 组里有本平台那一档，其余按平台拆的都是别家；没有本平台档时，只去掉认得出的其他平台
            if mine or (kpi.known_brand(tail) and kpi.canonical_brand(tail).lower() != target):
                skip.add(key)
    return skip


def _shares_words(group: str, label: str) -> bool:
    """人群名里已经带了分组的意思（“MEDIUM-HIGH 月收入”之于“家庭月收入”）就不再补分组名。"""
    words = {group[i:i + 2] for i in range(len(group) - 1) if re.match(r'[一-鿿]{2}', group[i:i + 2])}
    return any(w in label for w in words)


def _segment_display(segment: dict[str, str]) -> str:
    label = segment['label']
    name = SEGMENT_NAME_ZH.get(label.strip().lower(), label)
    group = segment.get('group') or ''
    if _is_cross(segment) and re.search(r'性别|gender', group, re.I) and re.search(r'年龄|age', group, re.I):
        gender, _, age = label.partition(' - ')
        gender = SEGMENT_NAME_ZH.get(gender.strip().lower(), gender.strip())
        age = age.strip()
        return f"{gender} {age if age.endswith('岁') else age + '岁'}" if age else gender
    if re.search(r'年龄|age', group, re.I):
        return name if name.endswith('岁') else f'{name}岁'
    if re.search(r'性别|gender', group, re.I):
        return name
    if re.search(r'收入|income', group, re.I):
        zh_income = INCOME_SEG_ZH.get(re.sub(r'[\s\-_]+', '', label).lower())
        if zh_income:
            return zh_income
    if re.search(r'居住地|地区|region', group, re.I):
        return name if '地区' in name else f'{name}地区'
    if re.search(r'购买渠道|渠道', group, re.I):
        return name if '渠道' in name else f'{name}渠道'
    tail = _segment_platform(name)
    if tail and kpi.known_brand(tail):   # “非30D新客 - TikTok Shop”在 TikTok Shop 表里写“非30D新客”就够了
        name = name[:name.rindex(tail)].rstrip(' -')
    if not group or _shares_words(group, name):
        return name
    return f'{name}（{group}）'


def _drop_overlapping_age_bins(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """同一分组里同时有 N+（如 35+）和 N-M（如 35-44）时，保留 N+，去掉下限 ≥N 的细档。"""
    plus_mins: dict[str, int] = {}
    by_group: dict[str, list[str]] = defaultdict(list)
    for item in items:
        group = item.get('group') or ''
        label = str(item.get('label') or item.get('segment') or '').strip()
        by_group[group].append(label)
    for group, labels in by_group.items():
        for label in labels:
            m = re.match(r'^(\d+)\+$', label)
            if m:
                n_str = m.group(1)
                if any(other.startswith(f'{n_str}-') for other in labels):
                    n_val = int(n_str)
                    if group not in plus_mins or n_val < plus_mins[group]:
                        plus_mins[group] = n_val
    if not plus_mins:
        return items
    kept = []
    for item in items:
        group = item.get('group') or ''
        min_n = plus_mins.get(group)
        if min_n is None:
            kept.append(item)
            continue
        label = str(item.get('label') or item.get('segment') or '').strip()
        m_range = re.match(r'^(\d+)-\d+$', label)
        m_plus = re.match(r'^(\d+)\+$', label)
        if (m_range and int(m_range.group(1)) >= min_n) or (m_plus and int(m_plus.group(1)) > min_n):
            continue
        kept.append(item)
    return kept


# ---------- KPI 表 ----------

def total_rows(run: dict[str, Any]) -> dict[str, dict[str, dict[str, Any]]]:
    """{平台: {题号: 全体人群那一行}}"""
    by_brand: dict[str, dict[str, dict[str, Any]]] = defaultdict(dict)
    for row in run.get('kpi_rows') or []:
        if (row.get('segment') or kpi.SEGMENT_TOTAL) == kpi.SEGMENT_TOTAL:
            by_brand[row['brand']].setdefault(row['question_id'], row)
    return by_brand


def _tab_brand(tabbook: dict[str, Any] | None, brand: str) -> dict[str, Any] | None:
    if not tabbook:
        return None
    brands = tabbook.get('brands') or {}
    return brands.get(brand) or brands.get(kpi.canonical_brand(brand))


# 交叉表和看数表的总体 NPS 相差超过这个值（两边都是一位小数，四舍五入最多差 0.1），就不是同一批样本
NPS_SAMPLE_TOLERANCE = 0.55


def drop_stale_brands(tabbook: dict[str, Any] | None, rows: dict[str, dict[str, dict[str, Any]]]) -> tuple[dict[str, Any] | None, list[str]]:
    """交叉表里某平台的总体 NPS 和看数表对不上（常见于 QC 重新选样后交叉表还是旧版）：这个平台的分人群、
    下钻题都按旧样本算，方向可能和定稿相反，整平台不用。返回 (去掉这些平台后的交叉表, 提示)。"""
    if not tabbook:
        return tabbook, []
    kept: dict[str, Any] = {}
    notes: list[str] = []
    for brand, tab in (tabbook.get('brands') or {}).items():
        book = ((tab or {}).get('nps') or {}).get('Total') or [None, None]
        kpi_row = (rows.get(brand) or rows.get(kpi.canonical_brand(brand)) or {}).get(kpi.NPS_ID) or {}
        pairs = [(book[0], kpi_row.get('prev')), (book[1] if len(book) > 1 else None, kpi_row.get('curr'))]
        off = [(b, k) for b, k in pairs if b is not None and k is not None and abs(float(b) - float(k)) > NPS_SAMPLE_TOLERANCE]
        if off:
            b, k = off[-1]
            notes.append(f'交叉表里 {brand} 的 NPS 是 {_fmt(b)}，看数表是 {_fmt(k)}，不是同一批样本（多半是重新选样前的交叉表）：'
                         f'{brand} 的分人群、下钻题没有用，换成定稿样本的交叉表后点「刷新大表」')
            continue
        by_q = rows.get(brand) or rows.get(kpi.canonical_brand(brand)) or {}
        _, diff = pick_metric_table(tab,by_q)
        if diff is not None and diff>1.0:
            notes.append(f'{brand} 交叉表与定稿同题均值平均相差 {diff:.1f}pt，暂不引用该平台交叉数据')
            continue
        kept[brand] = tab
    if not notes:
        return tabbook, []
    return {**tabbook, 'brands': kept}, notes


def _table_diff(table: dict[str, Any] | None, rows: dict[str, dict[str, Any]]) -> float | None:
    if not table:
        return None
    diffs = [abs(table[q]['values']['Total'][1] - r['curr']) for q, r in rows.items()
             if q in table and 'Total' in table[q]['values'] and table[q]['values']['Total'][1] is not None and r.get('curr') is not None]
    return (sum(diffs) / len(diffs)) if diffs else None


def pick_metric_table(tab: dict[str, Any] | None, rows: dict[str, dict[str, Any]]) -> tuple[str, float | None]:
    """交叉表里有 T1B、T2B、T1B-B2B 几种口径：选全体人群本期值和 KPI 表最接近的一种。返回（口径, 平均差）。"""
    tables = (tab or {}).get('metric_tables') or {}
    best, best_diff = '', None
    for name, table in tables.items():
        diff = _table_diff(table, rows)
        if diff is not None and (best_diff is None or diff < best_diff):
            best, best_diff = name, diff
    if not best and tables:
        best = 'T1B' if 'T1B' in tables else next(iter(tables))
    return best, best_diff


def _pick_unified_metric_table(tabbook: dict[str, Any] | None, brands: list[str], rows_by_brand: dict[str, dict[str, dict[str, Any]]]) -> str:
    if not tabbook:
        return ''
    candidates: list[str] = []
    for brand in brands:
        tab = _tab_brand(tabbook, brand)
        for name in (tab or {}).get('metric_tables') or {}:
            if name not in candidates:
                candidates.append(name)
    best, best_avg = '', None
    for name in candidates:
        diffs = []
        for brand in brands:
            tab = _tab_brand(tabbook, brand)
            table = ((tab or {}).get('metric_tables') or {}).get(name)
            d = _table_diff(table, rows_by_brand.get(brand, {}))
            if d is not None:
                diffs.append(d)
        if diffs:
            avg = sum(diffs) / len(diffs)
            if best_avg is None or avg < best_avg:
                best, best_avg = name, avg
    if best:
        return best
    return 'T1B' if 'T1B' in candidates else (candidates[0] if candidates else '')


def _eligible_segments(tab: dict[str, Any], brand: str = '', include_initiated: bool = False) -> list[dict[str, str]]:
    base = tab.get('base') or {}
    nps = tab.get('nps') or {}
    other_platform = _other_platform_segments(tab.get('segments') or [], brand)
    out, seen = [], set()
    for segment in tab.get('segments') or []:
        group = segment.get('group') or ''
        if segment['key'] == 'Total' or not SEGMENT_GROUP_RE.search(group):
            continue
        if not include_initiated and INITIATED_GROUP_RE.search(group):
            continue
        if COMPOSITE_SEGMENT_RE.search(segment['label']) or segment['key'] in other_platform:
            continue
        n_prev, n_curr = (base.get(segment['key']) or [None, None])[:2]
        if (n_prev or 0) < MIN_SEGMENT_BASE or (n_curr or 0) < MIN_SEGMENT_BASE:
            continue
        # 交叉表里同一人群有时放在两个分组里（如“LOW 月收入 (10K-)”和“LOW (10K-)”）：两期样本量和 NPS 全相同的只留第一个
        signature = (n_prev, n_curr, tuple(nps.get(segment['key']) or ()))
        if signature in seen:
            continue
        seen.add(signature)
        out.append({**segment, 'n_prev': n_prev, 'n_curr': n_curr})
    return _drop_overlapping_age_bins(out)


def _seg_gap(values: dict[str, list], key: str) -> float | None:
    pair = values.get(key)
    if not pair or pair[0] is None or pair[1] is None:
        return None
    return round(pair[1] - pair[0], 2)


# ---------- 1 与头部竞品的差距 ----------

def competitor_gaps(run: dict[str, Any], client: str) -> list[dict[str, Any]]:
    rows = total_rows(run)
    mine = rows.get(client, {}).get(kpi.NPS_ID)
    if not mine or None in (mine.get('prev'), mine.get('curr')):
        return []
    gaps = []
    for brand, by_q in rows.items():
        other = by_q.get(kpi.NPS_ID)
        if brand == client or not other or None in (other.get('prev'), other.get('curr')) or not _same_waves(mine, other):
            continue
        gap_prev = round(mine['prev'] - other['prev'], 2)
        gap_curr = round(mine['curr'] - other['curr'], 2)
        closer = round(abs(gap_prev) - abs(gap_curr), 2)
        if gap_prev * gap_curr < 0:
            trend = '反超' if gap_curr > 0 else '被反超'
        elif abs(closer) < GAP_FLAT_PT:
            trend = '持平'
        else:
            trend = '拉近' if closer > 0 else '扩大'
        gaps.append({'brand': brand, 'client': client, 'client_prev': mine['prev'], 'client_curr': mine['curr'],
                     'prev': other['prev'], 'curr': other['curr'], 'gap_prev': gap_prev, 'gap_curr': gap_curr,
                     'closer': closer, 'trend': trend, 'ahead': other['curr'] > mine['curr']})
    gaps.sort(key=lambda g: -g['curr'])
    for gap in gaps:
        verb = {'拉近': f"拉近 {abs(gap['closer']):.1f}pt", '扩大': f"扩大 {abs(gap['closer']):.1f}pt",
                '持平': '基本持平', '反超': '实现反超', '被反超': '被反超'}[gap['trend']]
        gap['text'] = (f"与 {gap['brand']} 的 NPS 差距由 {_signed(gap['gap_prev'])}pt 变为 {_signed(gap['gap_curr'])}pt（{verb}）")
    return gaps


def gap_summary(gaps: list[dict[str, Any]], client: str) -> str:
    """Summary 小结后面补一句：与排在前面的竞品（头部竞品）差距是拉近还是扩大。"""
    ahead = [g for g in gaps if g['ahead']] or gaps[:2]
    if not ahead:
        return ''
    return f"{client} " + '；'.join(g['text'] for g in ahead[:3])


# ---------- 2 分人群变化 ----------

def _single_first(ranked: list[Any], limit: int, segment_of: Callable[[Any], dict[str, Any]]) -> list[Any]:
    """先取单维人群（年龄、性别、收入…），不够 limit 个时再用交叉人群（性别 x 年龄）补。"""
    singles = [r for r in ranked if not _is_cross(segment_of(r))]
    crosses = [r for r in ranked if _is_cross(segment_of(r))]
    picked = singles[:limit]
    picked += crosses[:limit - len(picked)]
    order = {id(r): i for i, r in enumerate(ranked)}
    return sorted(picked, key=lambda r: order[id(r)])


def kpi_segment_changes(run: dict[str, Any], brand: str, limit: int = 3, why: str = '') -> dict[str, Any]:
    """交叉表用不上时，用看数表里的分人群 NPS 列出变化最大的几个人群（方向同全体）；驱动指标要交叉表，写“待补”。"""
    rows = [r for r in run.get('kpi_rows') or [] if r.get('brand') == brand and r.get('question_id') == kpi.NPS_ID]
    total = next((r for r in rows if (r.get('segment') or kpi.SEGMENT_TOTAL) == kpi.SEGMENT_TOTAL), None)
    if total is None or total.get('gap') is None:
        return {'items': [], 'note': '待补'}
    direction = 1 if total['gap'] >= 0 else -1
    items = []
    for row in rows:
        segment = row.get('segment') or kpi.SEGMENT_TOTAL
        if segment == kpi.SEGMENT_TOTAL or row.get('gap') is None or row['gap'] * direction <= 0:
            continue
        if min(row.get('n_prev') or MIN_SEGMENT_BASE, row.get('n_curr') or MIN_SEGMENT_BASE) < MIN_SEGMENT_BASE:
            continue
        label = str(row.get('segment_label') or segment).replace('：', ' ')
        n = f"，n={int(row['n_prev'])}→{int(row['n_curr'])}" if row.get('n_prev') and row.get('n_curr') else '' 
        items.append({'segment': label, 'group': row.get('segment_group') or '', 'key': segment, 'prev': row['prev'], 'curr': row['curr'],
                      'gap': row['gap'], 'n_prev': row.get('n_prev'), 'n_curr': row.get('n_curr'), 'drivers': [], 'cross': False,
                      'text': f"{label}：NPS {_fmt(row['prev'])} → {_fmt(row['curr'])}（{mr.comparison(row)} {_signed(row['gap'])}pt{n}）"})
    items.sort(key=lambda i: (not (i.get('n_prev') and i.get('n_curr')), -i['gap'] * direction))
    word = '提升' if direction > 0 else '下降'
    note = (why or '没有可用的交叉表') + '：以上为看数表里的分人群 NPS，各人群的驱动指标待补' if items else f'各人群 NPS 未见与全体同向的明显{word}'
    ranked = [x for x in items if x.get('n_prev') and x.get('n_curr')][:limit]
    if len(ranked)<min(limit,len(items)):
        note += '。样本量缺失的人群仅列在复核表，不作排序'
    return {'items': ranked, 'total_gap': total['gap'], 'all': items, 'note': note, 'min_base': MIN_SEGMENT_BASE, 'source': 'kpi'}


def segment_changes(tab: dict[str, Any] | None, table_name: str, labels: dict[str, str], limit: int = 3, brand: str = '') -> dict[str, Any]:
    """NPS 变化最大的几个人群（方向同全体），每个人群列出同期变化最多的指标。"""
    if not tab or not tab.get('nps'):
        return {'items': [], 'note': '待补'}
    nps = tab['nps']
    total_gap = _seg_gap(nps, 'Total')
    direction = 1 if (total_gap or 0) >= 0 else -1
    table = (tab.get('metric_tables') or {}).get(table_name) or {}
    items = []
    for segment in _eligible_segments(tab, brand):
        gap = _seg_gap(nps, segment['key'])
        if gap is None:
            continue
        prev, curr = nps[segment['key']]
        drivers = []
        for qid, entry in table.items():
            g = _seg_gap(entry['values'], segment['key'])
            if g is not None and g * direction >= 3:
                drivers.append({'qid': qid, 'label': labels.get(qid) or pa._short_metric_label({'question_id': qid, 'label': entry['label']}), 'gap': g})
        drivers.sort(key=lambda d: -d['gap'] * direction)
        items.append({'segment': _segment_display(segment), 'group': segment['group'], 'key': segment['key'],
                      'prev': prev, 'curr': curr, 'gap': gap, 'n_prev': segment['n_prev'], 'n_curr': segment['n_curr'],
                      'drivers': drivers[:3], 'cross': _is_cross(segment)})
    ranked = sorted((i for i in items if i['gap'] * direction > 0), key=lambda i: -i['gap'] * direction)
    ranked = _single_first(ranked, limit, lambda i: {'group': i['group']})
    word = '提升' if direction > 0 else '下降'
    for item in ranked:
        text = f"{item['segment']}：NPS {_fmt(item['prev'])} → {_fmt(item['curr'])}（QoQ {_signed(item['gap'])}pt，n={int(item['n_prev'])}→{int(item['n_curr'])}）"
        if item['drivers']:
            text += '，同期' + '、'.join(f"{d['label']}({_signed(d['gap'])})" for d in item['drivers']) + f'{word}较多'
        item['text'] = text
    note = '' if ranked else f'各人群 NPS 未见与全体同向的明显{word}'
    return {'items': ranked, 'total_gap': total_gap, 'all': items, 'note': note, 'min_base': MIN_SEGMENT_BASE}


# ---------- 3 二级指标大表 ----------

COLUMNS = (
    ('performance', '指标表现'),
    ('attribution', '归因'),
    ('segment', '调研相关数据/分人群数据'),
    ('sub_metrics', '细分指标变化'),
    ('drilldown', '下钻题'),
    ('policy', '政策'),
    ('quotes', '用户原声'),
    ('case', 'Case'),
)


def _sub_metrics(brand: str, dimension: str, rows: dict[str, dict[str, Any]], tab: dict[str, Any] | None, table_name: str,
                 *, kpi_all_rows: list[dict[str, Any]] | None = None, jp=False) -> list[dict[str, Any]]:
    """组内全部细分题：KPI 表里同一方面的题（含持平项），加上交叉表里本期新增的题。售后题补充发起/未发起对比。"""
    by_qid_as: dict[str, dict[str, tuple[float | None, float | None]]] = {}
    if dimension == '售后服务' and kpi_all_rows:
        for row in kpi_all_rows:
            if row.get('brand') != brand or row.get('question_id') == kpi.NPS_ID:
                continue
            seg_name = row.get('segment')
            if seg_name == 'P3M Initiate':
                by_qid_as.setdefault(row['question_id'], {})['initiated'] = (row.get('curr'), row.get('gap'))
            elif seg_name == 'P3M Not Initiate':
                by_qid_as.setdefault(row['question_id'], {})['not_initiated'] = (row.get('curr'), row.get('gap'))
    items = []
    for qid, row in rows.items():
        if qid == kpi.NPS_ID or (rc.jp_module(qid) if jp else pa._attribution_dimension(row)) != dimension:
            continue
        gap = row.get('gap')
        status = 'flat' if gap is None or abs(gap) < FLAT_GAP else ('up' if gap > 0 else 'down')
        entry = {'qid': qid, 'label': pa._clean_metric_label(row.get('label', '')), 'prev': row.get('prev'), 'curr': row.get('curr'),
                 'gap': gap, 'status': status, 'significant': bool(row.get('significant'))}
        if qid in by_qid_as:
            entry.update(by_qid_as[qid])
        items.append(entry)
    table = ((tab or {}).get('metric_tables') or {}).get(table_name) or {}
    for qid, entry in table.items():
        if jp and dimension == '产品功能' and re.fullmatch(r'C8A_[123]', rc.question(qid)) and qid not in rows:
            values = entry.get('values', {}).get('Total') or []
            if len(values) == 2 and values[0] in (0, None) and values[1] is not None:
                items.append(dict(qid=qid,label=entry['label'],prev=None,curr=values[1],gap=None,
                                  status='new',significant=False))
        if jp or qid in rows or qid == kpi.NPS_ID:
            continue
        prev, curr = (list(entry['values'].get('Total') or []) + [None, None])[:2]
        if curr is None or _metric_dimension(qid, entry['label']) != dimension:
            continue
        # 只在交叉表里的题：上期没有算本期新增，其余和 KPI 表的题一样按变化幅度判断持平 / 升 / 降
        gap = None if prev is None else round(curr - prev, 2)
        status = 'new' if prev is None else 'flat' if abs(gap) < FLAT_GAP else ('up' if gap > 0 else 'down')
        item_rec = {'qid': qid, 'label': entry['label'], 'prev': prev, 'curr': curr,
                    'gap': gap, 'status': status, 'significant': False}
        if qid in by_qid_as:
            item_rec.update(by_qid_as[qid])
        items.append(item_rec)
    items.sort(key=lambda i: pa._qid_sort_key({'question_id': i['qid']}))
    return items


def _sub_metric_paragraphs(items: list[dict[str, Any]]) -> list[list[dict[str, str]]]:
    out = []
    for item in items:
        if item['status'] == 'new':
            # 交叉表里新增题的题干常是整句英文，截短免得撑高大表
            out.append(para(seg(_short(item['label'], 45), 'bold'), seg(f" {_fmt(item['curr'])}，"), seg('本期新增', 'flat')))
            continue
        tail = '，持平' if item['status'] == 'flat' else ('，显著' if item['significant'] else '')
        parts = [seg(item['label'], 'bold'), seg(f" {_fmt(item['curr'])}（"),
                 seg(f"{_signed(item['gap'])}pt", _sign_style(item['gap']) if item['status'] != 'flat' else 'flat'), seg(f'{tail}）')]
        init_pair = item.get('initiated')
        non_pair = item.get('not_initiated')
        if init_pair or non_pair:
            parts.append(seg('；', 'ref'))
            if init_pair:
                parts.append(seg(f"已发起 {_fmt(init_pair[0])}({_signed(init_pair[1])})", 'ref'))
            if init_pair and non_pair:
                parts.append(seg(' / ', 'ref'))
            if non_pair:
                parts.append(seg(f"未发起 {_fmt(non_pair[0])}({_signed(non_pair[1])})", 'ref'))
        out.append(para(*parts))
    return out


def _category_segments(tab: dict[str, Any], brand: str = '') -> list[dict[str, Any]]:
    base = tab.get('base') or {}
    other_platform = _other_platform_segments(tab.get('segments') or [], brand)
    out = []
    for segment in tab.get('segments') or []:
        group = segment.get('group') or ''
        if segment['key'] == 'Total' or not CATEGORY_GROUP_RE.search(group):
            continue
        if COMPOSITE_SEGMENT_RE.search(segment['label']) or segment['key'] in other_platform:
            continue
        n_prev, n_curr = (base.get(segment['key']) or [None, None])[:2]
        if (n_prev or 0) < MIN_SEGMENT_BASE or (n_curr or 0) < MIN_SEGMENT_BASE:
            continue
        out.append({**segment, 'n_prev': n_prev, 'n_curr': n_curr})
    return out


def _kpi_initiated_paragraph(brand: str, qids: list[str], kpi_all_rows: list[dict[str, Any]] | None) -> list[dict[str, str]] | None:
    """没有交叉表（或交叉表未拆发起/未发起）时，从看数表售后页提取已发起/未发起售后人群的均值变化。"""
    if not kpi_all_rows:
        return None
    qid_set = set(qids)
    candidates = [r for r in kpi_all_rows if r.get('brand') == brand and r.get('segment') in ('P3M Initiate', 'P3M Not Initiate')
                  and r.get('question_id') != kpi.NPS_ID and r.get('gap') is not None]
    matched = [r for r in candidates if r.get('question_id') in qid_set] or [
        r for r in candidates if pa._attribution_dimension(r) == '售后服务'
    ]
    if not matched:
        return None
    init_scored = []
    for is_non_init, seg_key, label in ((False, 'P3M Initiate', '已发起售后人群'), (True, 'P3M Not Initiate', '未发起售后人群')):
        gap = _avg([r['gap'] for r in matched if r.get('segment') == seg_key])
        if gap is not None:
            init_scored.append((is_non_init, label, round(gap, 1)))
    if not init_scored:
        return None
    init_scored.sort(key=lambda x: x[0])
    parts = [seg('分是否发起售后看：')]
    for index, (_, label, gap) in enumerate(init_scored):
        parts += [seg('、' if index else ''), seg(label), seg(f'({_signed(gap)})', _sign_style(gap))]
    return para(*parts)


def _kpi_demographic_paragraph(brand: str, qids: list[str], sign: str, kpi_all_rows: list[dict[str, Any]] | None) -> list[dict[str, str]] | None:
    """没有交叉表时，用看数表里分人群页（如年龄/性别/收入/新老客）填充调研分人群列。"""
    if not kpi_all_rows:
        return None
    direction = 1 if sign != 'down' else -1
    word = '提升' if direction > 0 else '下降'
    rows = [r for r in kpi_all_rows if r.get('brand') == brand and r.get('gap') is not None
            and r.get('segment') not in (kpi.SEGMENT_TOTAL, 'P3M Initiate', 'P3M Not Initiate')
            and min(r.get('n_prev') or MIN_SEGMENT_BASE, r.get('n_curr') or MIN_SEGMENT_BASE) >= MIN_SEGMENT_BASE]
    q_rows = [r for r in rows if r.get('question_id') in set(qids) and (r.get('segment_group') or r.get('segment') in ('新客', '老客'))]
    using_nps = False
    if q_rows:
        by_seg: dict[str, list[float]] = defaultdict(list)
        for r in q_rows:
            label = str(r.get('segment_label') or r.get('segment') or '').replace('：', ' ')
            by_seg[label].append(r['gap'])
        scored = [(round(_avg(gaps) or 0.0, 1), label) for label, gaps in by_seg.items()]
    else:
        nps_rows = [r for r in rows if r.get('question_id') == kpi.NPS_ID and (r.get('segment_group') or r.get('segment') in ('新客', '老客'))]
        if not nps_rows:
            return None
        using_nps = True
        scored = [(round(r['gap'], 1), str(r.get('segment_label') or r.get('segment') or '').replace('：', ' ')) for r in nps_rows]
    scored.sort(key=lambda entry: -entry[0] * direction)
    lead = [(g, l) for g, l in scored if g * direction > 0][:3]
    against = [(g, l) for g, l in reversed(scored) if g * direction < 0][:2]
    if not lead and not against:
        return None
    parts = [seg('By 人群看（分人群 NPS）：' if using_nps else 'By 人群看：')]
    if lead:
        for index, (gap, label) in enumerate(lead):
            parts += [seg('、' if index else ''), seg(label), seg(f'({_signed(gap)})', _sign_style(gap))]
        parts.append(seg(f'{word}更明显'))
    else:
        parts.append(seg(f'各人群均未见明显{word}'))
    if against:
        parts.append(seg('；'))
        for index, (gap, label) in enumerate(against):
            parts += [seg('、' if index else ''), seg(label), seg(f'({_signed(gap)})', _sign_style(gap))]
        parts.append(seg('方向相反'))
    return para(*parts)


def _segment_paragraphs(qids: list[str], sign: str, tab: dict[str, Any] | None, table_name: str, brand: str = '', dimension: str = '',
                        *, kpi_all_rows: list[dict[str, Any]] | None = None) -> list[list[dict[str, str]]]:
    """同一组指标按人群拆开：各人群这几题的平均变化，写“By 人群看…”，售后补发起/未发起对比，有品类时补“By 品类看…”。"""
    table = ((tab or {}).get('metric_tables') or {}).get(table_name) or {}
    if not table:
        out: list[list[dict[str, str]]] = []
        dem_para = _kpi_demographic_paragraph(brand, qids, sign, kpi_all_rows)
        if dem_para:
            out.append(dem_para)
        if dimension == '售后服务':
            init_para = _kpi_initiated_paragraph(brand, qids, kpi_all_rows)
            if init_para:
                out.append(init_para)
        return out or [para(seg('待补', 'ref'))]
    scored = []
    for segment in _eligible_segments(tab, brand):
        gaps = [_seg_gap(table[q]['values'], segment['key']) for q in qids if q in table]
        gap = _avg([g for g in gaps if g is not None])
        if gap is not None:
            scored.append((round(gap, 1), segment))
    direction = 1 if sign != 'down' else -1
    word = '提升' if direction > 0 else '下降'
    out = []
    if scored:
        scored.sort(key=lambda entry: -entry[0] * direction)
        lead = _single_first([(g, s) for g, s in scored if g * direction > 0], 3, lambda e: e[1])
        against = _single_first([(g, s) for g, s in reversed(scored) if g * direction < 0], 2, lambda e: e[1])
        parts = [seg('By 人群看：')]
        if lead:
            for index, (gap, segment) in enumerate(lead):
                parts += [seg('、' if index else ''), seg(_segment_display(segment)), seg(f'({_signed(gap)})', _sign_style(gap))]
            parts.append(seg(f'{word}更明显'))
        else:
            parts.append(seg(f'各人群均未见明显{word}'))
        if against:
            parts.append(seg('；'))
            for index, (gap, segment) in enumerate(against):
                parts += [seg('、' if index else ''), seg(_segment_display(segment)), seg(f'({_signed(gap)})', _sign_style(gap))]
            parts.append(seg('方向相反'))
        out.append(para(*parts))
    if dimension == '售后服务':
        init_segs = [s for s in _eligible_segments(tab, brand, include_initiated=True) if INITIATED_GROUP_RE.search(s.get('group') or '')]
        init_scored = []
        for segment in init_segs:
            gaps = [_seg_gap(table[q]['values'], segment['key']) for q in qids if q in table]
            gap = _avg([g for g in gaps if g is not None])
            if gap is not None:
                is_non_init = bool(re.search(r'未|不|\bnot\b', segment['label'], re.I))
                init_scored.append((is_non_init, '未发起售后人群' if is_non_init else '已发起售后人群', round(gap, 1)))
        if init_scored:
            init_scored.sort(key=lambda x: x[0])
            parts = [seg('分是否发起售后看：')]
            for index, (_, label, gap) in enumerate(init_scored):
                parts += [seg('、' if index else ''), seg(label), seg(f'({_signed(gap)})', _sign_style(gap))]
            out.append(para(*parts))
        else:
            init_para = _kpi_initiated_paragraph(brand, qids, kpi_all_rows)
            if init_para:
                out.append(init_para)
    cat_scored = []
    for segment in _category_segments(tab, brand):
        gaps = [_seg_gap(table[q]['values'], segment['key']) for q in qids if q in table]
        gap = _avg([g for g in gaps if g is not None])
        if gap is not None and gap * direction > 0:
            cat_scored.append((round(gap, 1), segment))
    if cat_scored:
        cat_scored.sort(key=lambda entry: -entry[0] * direction)
        parts = [seg('By 品类看：')]
        for index, (gap, segment) in enumerate(cat_scored[:3]):
            parts += [seg('、' if index else ''), seg(str(segment['label']).strip()), seg(f'({_signed(gap)})', _sign_style(gap))]
        parts.append(seg(f'{word}更明显'))
        out.append(para(*parts))
    return out or [para(seg('NA', 'ref'))]


def _drill_paragraphs(dimension, sign, tab, items=None, market=''):
    """Keep the low/high pair. Interpret each question only within its own base."""
    if not tab:
        return [para(seg('待补', 'ref'))], []
    drills = rc.drills_for(tab, dimension, items, drill_dimension, market)
    if not drills:
        return [para(seg('NA', 'ref'))], []
    out, used = [], []
    for d in drills:
        note = rc.drill_note(d, sign, _asked_when(d, tab))
        if d.get('condition'):
            note = d['condition']+'。'+note
        used.append(dict(d, note=note))
        topic = d.get('topic_zh') or d.get('topic_en') or ''
        side = '支付顾虑' if d.get('concern') else ('低分原因' if d['polarity'] == 'negative' else '高分原因')
        if d.get('concern') and '支付' in topic:
            topic = ''
        qid = d['qid'].replace('-', '_')
        out.append(para(seg(f'{qid} {topic}{side}  ', 'bold'), seg(note)))
    return out, used


def _short(label: str, limit: int = 70) -> str:
    label = re.sub(r'\s+', ' ', str(label or '')).strip()
    label = re.sub(r'\s*[\(（]e\.g\.[^)）]*[\)）]', '', label)
    return label if len(label) <= limit else label[:limit - 1] + '…'


def _dated_policies(line):
    """Policy sources must match the row, be dated, and survive the prior evidence review."""
    wanted = {rc.question(i.get('question_id')) for i in line.get('items') or []} - {''}
    seen = set()
    cards = []
    for card in line.get('cards') or []:
        if (card.get('source_tier') not in {'A', 'B'} or card.get('role') not in ('main', 'support')
                or any(card.get(k) for k in ('exclusion', 'before_period', 'after_fieldwork', 'timing_review'))
                or card.get('geo_scope') in ('other_country', 'global') or not card.get('key_fact')):
            continue
        if card.get('direction_match') is False or card.get('contradiction') is True:
            continue
        if wanted and not wanted.intersection(rc.question(q) for q in card.get('matched_qids') or []):
            continue
        url = str(card.get('url') or '').strip()
        day = str(card.get('effective_date') or card.get('event_date') or '')[:10]
        try:
            date.fromisoformat(day)
            parsed = urlsplit(url)
        except ValueError:
            continue
        if (parsed.scheme not in ('http', 'https') or not parsed.hostname or parsed.username
                or parsed.password or re.search(r'\s', url) or url in seen):
            continue
        seen.add(url)
        cards.append((day, url, card))
    return sorted(cards, key=lambda event: event[0])


def _policy_paragraphs(line):
    out = []
    for event in rules.policy_events(_dated_policies(line),line):
        day = event['day']
        url,card = event['sources'][0]
        issuer = str(card.get('source_name') or card.get('publisher') or urlsplit(url).hostname)
        title = str(card.get('title') or '').strip()
        fact = card['key_fact'].strip().rstrip('。；; ')
        theme = title if title and len(title) <= 42 and title.rstrip('。') != fact else ''
        out.append(para(seg((theme or fact) + '。' if not theme else theme, 'bold')))
        out.append(para(seg(f"{day}  {issuer}" + (f'  {fact}。' if theme else ''), 'ref'),
                        seg('  '), seg('原文', 'link', url)))
        # Caveats stay off the page. research_rules.assess reads the flag to down-weight the policy.
        if '生效日未核实' in event['timing'] or event['scope'] == '覆盖未核实':
            out[-1][0]['unverified'] = True
        scope = event['scope'] if event['scope'] != '覆盖未核实' else ''
        timing = event['timing'].replace('事件日期，生效日未核实', '').replace('，接触情况待核', '').strip('，')
        context = ' · '.join(filter(None, (timing, scope)))
        if context:
            out[-1].append(seg('  ' + context, 'ref'))
        for other,source in event['sources'][1:]:
            out[-1].append(seg('  '+str(source.get('source_name') or urlsplit(other).hostname),'link',other))
    return out or [para(seg('待补', 'ref'))]


def comparison_policies(briefs, brands, period, qids):
    """新品牌同期对比只引用这两个品牌本期、同一题的已审核材料，并标明归属。"""
    wanted = {rc.question(q) for q in qids if q}
    out, seen = [], set()
    for brand in brands:
        if not brand:
            continue
        owner = kpi.canonical_brand(brand)
        cards = []
        for brief in briefs:
            if kpi.canonical_brand(brief.get('platform')) != owner:
                continue
            for group in brief.get('rich') or []:
                if (not isinstance(group, dict) or group.get('kind') != 'group' or group.get('horizon') == 'long'
                        or group.get('segment') not in ('Total', '', None) or group.get('evidence_status') == 'contradict'):
                    continue
                current = str(group.get('period') or '').split('→')[-1].strip()
                matched = [i for i in group.get('items') or [] if rc.question(i.get('question_id')) in wanted
                           and rc.same_period(i.get('curr_period') or current, period)]
                if not matched:
                    continue
                for _, url, card in _dated_policies(dict(group, items=matched)):
                    explicit = card.get('platform') or card.get('brand')
                    if (explicit and kpi.canonical_brand(explicit) != owner) or url in seen:
                        continue
                    cards.append(card)
                    seen.add(url)
        if cards:
            out.append(para(seg(new_brand.short(brand), 'bold')))
            out.extend(_policy_paragraphs({'cards': cards}))
    return out or [para(seg('待补', 'ref'))]


def _attribution_paragraphs(line, *, segments=(), drills=(), picked=()):
    """Keep policy detail and verbatim quotes in their own columns. Never invent a cause."""
    claim = str(line.get('claim') or '').strip()
    if line.get('review_status') or line.get('manual') or line.get('added'):
        return [para(seg(claim, 'bold'))]
    evidence = line.get('evidence_status')
    # Early reports carried an explicit editorial decision without an evidence grade.
    if evidence is None and claim.startswith(('暂缺可核对的解释材料', '暂缺可核对材料')):
        return [para(seg(claim, 'ref'))]
    policies = _dated_policies(line)
    facts = {str(c.get(k) or '').rstrip('。 ') for _, _, c in policies for k in ('key_fact', 'title')} - {''}
    literal = any(f in claim for f in facts if len(f) >= 8)
    pending = (not claim or literal or evidence in ('pending', 'missing')
               or bool(re.search(r'暂缺|暂无可核|具体原因待核实|缺少依据', claim)))
    if evidence == 'contradict':
        return []
    if not pending:
        # Suppress verbatim policy sentences and isolated repetitions of the KPI reading.
        kept = []
        for sentence in re.split(r'(?<=[。！？])',claim):
            text = sentence.strip()
            if not text or text.rstrip('。 ') in facts:
                continue
            if re.fullmatch(r'[“「]?[^，。；]{1,45}?[”」]?(?:上升|下降|提升|回落|增长|下滑)\s*[-+−]?\d+(?:\.\d+)?\s*(?:pt|个百分点)[。！]?',text,re.I):
                continue
            if text not in kept:kept.append(text)
        claim = ''.join(kept)
        pending = not claim
    if not pending:
        # The reviewed claim already describes the mechanism. Source paragraphs remain in the evidence view.
        sentences = [s.strip() for s in re.split(r'(?<=[。！？])', claim) if s.strip()]
        return [para(seg(sentences[0], 'bold'))] + ([para(seg(''.join(sentences[1:])))] if len(sentences) > 1 else [])
    observations = []
    mix = rules.dominant_mix(line.get('_splits',[]), line.get('sign'))
    if mix:
        observations.append(mix)
    elif segments:
        text = text_of(segments[:1])
        metric, _, details = text.partition(' · ')
        label = re.split(r'\s[-+−]?\d+(?:\.\d+)?→', details, maxsplit=1)[0].strip()
        if label:
            direction = '回落' if line.get('sign') == 'down' else '改善'
            observations.append(f'「{metric}」在{label}中的{direction}较明显。')
    relevant = 'negative' if line.get('sign') == 'down' else 'positive'
    eligible = [d for d in drills if d.get('polarity') == relevant and d.get('note')
                and '未见' not in d['note'] and (d.get('n_curr') or 0) >= line.get('_minimum',MIN_SEGMENT_BASE)]
    if eligible:
        d = eligible[0]
        context = d.get('topic_zh') or d.get('topic_en') or d.get('qid')
        if d.get('concern'):
            observations.append('支付顾虑来自专项提问，不能直接推断支付风险的发生率。')
        else:
            direction = '低分' if relevant == 'negative' else '高分'
            labels = sorted((i for i in d['items'] if i.get('label') and (i.get('curr') or 0) > 0),
                            key=lambda i: -i['curr'])
            if labels:
                observations.append(f'对{context}给出{direction}的受访者本期最常提到“{_short(labels[0]["label"], 45)}”。')
    if picked and not observations and picked[0].get('matched_labels'):
        observations.append('有受访者提及' + '、'.join(picked[0]['matched_labels'][:2]) + '，仅能说明个别经历。')
    if policies and not observations:
        observations.append('同期有相关措施，但缺少受访者实际接触这些措施的证据。')
    if not observations:
        return [para(seg('', 'ref'))]
    return [para(seg(t, 'bold' if i == 0 else '')) for i, t in enumerate(observations[:2])]


def brand_findings(platform):
    """Write the two directions independently of NPS; keep a missing direction empty."""
    groups = []
    for direction, title in (('up', '改善项'), ('down', '回落项')):
        findings = []
        for row in platform.get('rows') or []:
            if row.get('sign') != direction or row.get('horizon') == 'long' or row.get('manual'):
                continue
            selected = set(row.get('qids') or [])
            metrics = sorted((i for i in row.get('sub_metric_items') or []
                              if i.get('qid') in selected and i.get('gap') is not None),
                             key=lambda i: -abs(i['gap']))
            if not metrics:
                continue
            claims = row['columns'].get('attribution') or []
            gist = text_of(claims[:1]).strip()
            if gist in ('与竞品对比', '具体原因待核实。', '待补', 'NA') or gist.startswith('与竞品差距'):
                gist = ''
            findings.append({'title': '、'.join(i['label'] for i in metrics),
                             'text': gist, 'gap': metrics[0]['gap']})
        if findings:
            groups.append({'title': title, 'items': sorted(findings, key=lambda f: -abs(f['gap']))[:3]})
    return groups


def scope_notes(platform):
    rows = platform.get('rows') or []
    notes = []
    if any(r.get('segment_tables') for r in rows):
        notes.append('性别、年龄的贡献率按各自分组计算。')
    if any(r.get('dimension') == '售后服务' for r in rows):
        notes.append('售后申请经历与近三个月是否发起售后是两种口径。')
    if any(r.get('dimension') == '跨境物流' for r in rows):
        notes.append('跨境物流仅询问购买过跨境商品的受访者。')
    if any(d.get('concern') for r in rows for d in r.get('drilldown_tables') or []):
        notes.append('D8_7a 和 D8_7b 均询问支付顾虑。')
    return notes


def _jp_extras(platform):
    return dict(platform, findings=brand_findings(platform), scope_notes=scope_notes(platform))


def _peer_paragraphs(changes):
    if not changes:
        return []
    out = [para(seg('与竞品对比', 'bold'))]
    for brand in dict.fromkeys(x['brand'] for x in changes):
        out.append(para(seg(f'VS {brand}', 'bold')))
        for change in sorted((x for x in changes if x['brand'] == brand), key=lambda x: x['delta']):
            out.append(para(seg(rc.peer_outcome(change))))
    return out


def display_column(row, key):
    """旧稿中的原声不继承指标涨跌色，保留标题和原始数据。"""
    paragraphs = row['columns'].get(key)
    if key != 'quotes' or not paragraphs:
        return paragraphs
    return [[dict(part, style='') if part.get('style') in ('up', 'down') else part
             for part in paragraph] for paragraph in paragraphs
            if not re.match(r'^对应指标(?:\s|[：:])', text_of([paragraph]))]


def _quote_paragraphs(line: dict[str, Any], picked: list[dict[str, Any]], has_verbatims: bool = False, summary: str = '') -> list[list[dict[str, str]]]:
    out = []
    if summary:
        out.append(para(seg('原声要点  ' + summary, 'bold')))
    shown = set()
    for item in picked:
        text = verbatim_reader.report_quote(item)
        key = verbatim_reader.content_id(item['text'])
        if key not in shown and len(shown) < 2:
            shown.add(key)
            mark=item.get('verified_excerpt') or ''
            sign=item.get('verified_sign')
            if (4<=len(mark)<=45 and sign in ('up','down') and mark in (item.get('zh') or '')
                    and text.count(mark)==1 and re.search('[一-龥]',mark)):
                before,_,after=text.partition(mark)
                out.append(para(seg(before),seg(mark,sign),seg(after)))
            else:
                out.append(para(seg(text)))
    for ref in line.get('refs') or []:
        if not ref.get('sources') and '——' in str(ref.get('text') or ''):
            text = str(ref['text']).lstrip('①②③④⑤⑥⑦⑧⑨⑩')
            original = text.split('”', 1)[0].lstrip('“').rstrip('…')
            if any(str(item['text']).startswith(original) for item in picked):
                continue
            key = verbatim_reader.content_id(original)
            if key not in shown:
                shown.add(key)
                out.append(para(seg(text)))  # 保留研究员手工补充的原声。
    if not out:
        out.append(para(seg('NA' if has_verbatims else '待补', 'ref')))
    return out


def _performance_paragraphs(line: dict[str, Any]) -> list[list[dict[str, str]]]:
    items = line.get('items') or []
    sign = line.get('sign') or 'flat'
    if line.get('required') and items and items[0].get('prev') is None:
        return [para(seg(str(items[0]['label'])+' 本期 '+_fmt(items[0]['curr'])+'（无可比基期）','bold'))]
    word = {'up': '上升', 'down': '下降', 'flat': '持平'}[sign]
    head = [seg(f"{'[+]' if sign == 'up' else '[-]' if sign == 'down' else '[=]'} ", sign), seg(f"{line.get('dimension')}{word}", 'bold')]
    if line.get('horizon') == 'long':
        head.append(seg(f"（长线 {line.get('period') or ''}）", 'ref'))
    out = [para(*head)]
    for item in items:
        sig = '，显著' if item.get('significant') and line.get('horizon') != 'long' else '，方向性观察'
        out.append(para(seg(f"{item.get('label')} {_fmt(item.get('prev'))}→{_fmt(item.get('curr'))}（"),
                        seg(f"{_signed(item.get('gap'))}pt", _sign_style(item.get('gap'))), seg(f'{sig}）')))
    return out


def _case_paragraphs(line, brand, cases, market):
    """Only earlier same-market, same-question examples. Never promote to current evidence."""
    labels = {x['label'] for x in line.get('items') or [] if x.get('label')}
    now = mr.wave(str(line.get('period') or '').split('→')[-1])
    hits = []
    for c in cases:
        when = mr.wave(c.get('period'))
        if not market or c.get('market') != market or c.get('brand') != brand or not c.get('source'):
            continue
        if now is None or when is None or when>=now or not c.get('text'):
            continue
        if not labels.intersection(q.strip() for q in re.split('[、，,]',str(c.get('metric') or ''))):
            continue
        if c.get('direction') != {'up':1,'down':-1}.get(line.get('sign')):
            continue
        hits.append((when,c))
    if hits:
        c = max(hits,key=lambda x:x[0])[1]
        return [para(seg(f"历史对照 · {c['period']}（非本期依据）", 'bold')),
                para(seg(_short(c['text'],150))),para(seg(f"{Path(c['source']).name} {c.get('location','')}",'ref'))]
    return [para(seg('待补','ref'))]


def module_rows(platform, *, japan=False):
    """Match web grouping. Keep the first id for the complete set of user-edited images."""
    groups = {}
    for index, row in enumerate(platform.get('rows') or []):
        key = (row.get('dimension'), row.get('horizon') or 'current',
               row.get('period') if row.get('horizon') == 'long' else '')
        if row.get('manual') or not row.get('dimension'):
            key += (index,)
        groups.setdefault(key, []).append(row)
    result = []
    for batch in groups.values():
        first = batch[0]
        if first.get('manual'):
            result.append(first)
            continue
        columns = {}
        for column, _ in COLUMNS:
            parts, seen = [], set()
            for row in batch:
                for para_value in row['columns'].get(column) or []:
                    text = text_of([para_value]).strip()
                    if text in ('', 'NA', '待补', '—') or text in seen:
                        continue
                    seen.add(text)
                    parts.append(para_value)
            columns[column] = parts
        if japan and 'items' not in first:
            selected = {q for r in batch for q in r.get('qids') or []}
            found = {i['qid']: i for r in batch for i in r.get('sub_metric_items') or []}
            performance = [para(seg(first['dimension'], 'bold'))]
            rest = []
            for q in sorted(found, key=lambda k: pa._qid_sort_key({'question_id': k})):
                i = found[q]
                gap = i.get('gap')
                if q in selected:
                    performance.append(para(seg(f"{q} {i['label']}", 'bold' if rc.question(q) in rc.JP_KEY else '')))
                    performance.append(para(seg(f"26Q1 {_fmt(i.get('prev'))} → 26Q3 {_fmt(i.get('curr'))} ｜ "),
                                            seg(f"{_signed(gap)} pt", _sign_style(gap))))
                elif gap is not None:
                    rest.append(para(seg(i['label'] + ' '), seg('持平' if not gap else f'{_signed(gap)} pt',
                                                               _sign_style(gap))))
            if len(performance) > 1:
                columns['performance'] = performance
                columns['sub_metrics'] = rest
        if len(batch) > 1:
            columns['attribution'] = []
            comparisons = []
            for row in batch:
                own, peer = [], False
                for line in row['columns'].get('attribution') or []:
                    if text_of([line]) == '与竞品对比':
                        peer = True
                    (comparisons if peer else own).append(line)
                if own and row.get('sign') in ('up', 'down'):
                    own[0] = [seg('上升  ' if row['sign'] == 'up' else '下降  ', row['sign']), *own[0]]
                columns['attribution'].extend(own)
            columns['attribution'].extend(comparisons)
        result.append({**first, 'columns': columns})
    return result


def empty_columns(platforms):
    rows = [r for p in platforms for r in p.get('rows') or []]
    return {k for k in ('policy','case','drilldown','quotes','segment') if rows and
            all(text_of(r['columns'].get(k) or []).strip() in ('待补','NA','','—') for r in rows)}


def _same_question_segments(items, brand, tab, table_name, all_rows, *, charts=None, include_initiated=False, min_base=MIN_SEGMENT_BASE):
    """只比较同题同方向的人群，完整分组优先按绝对贡献率排序，不跨组加总。"""
    if charts is None:
        charts = _segment_tables(items, brand, tab, table_name, all_rows, include_initiated, limit=len(items))
    by_qid = {c['qid']: c for c in charts}
    out = []
    for item in sorted(items, key=lambda x: -abs(x.get('gap') or 0)):
        qid = item['question_id']
        overall = item.get('gap') or 0
        if not overall:
            continue
        rows = list(by_qid.get(qid, {}).get('rows') or [])
        if not rows:
            for r in all_rows or []:
                if (r.get('brand') != brand or r.get('question_id') != qid
                        or r.get('segment') in (None, kpi.SEGMENT_TOTAL)
                        or not _same_waves(item, r) or None in (r.get('prev'), r.get('curr'))):
                    continue
                group = r.get('segment_group') or ''
                label = r.get('segment_label') or r['segment']
                if (not include_initiated and INITIATED_GROUP_RE.search(group + label)) or CROSS_GROUP_RE.search(group + label):
                    continue
                rows.append(dict(r, label=label, group=group, gap=r['curr'] - r['prev']))
        ranked = []
        for r in rows:
            n, m = r.get('n_prev'), r.get('n_curr')
            if (min(n or 0, m or 0) < min_base or r['gap'] * overall <= 0
                    or abs(r['gap']) < FLAT_GAP or COMPOSITE_SEGMENT_RE.search(r['label'])):
                continue
            rate = r.get('contribution')
            label = _segment_display(dict(r, key=''))
            note = f"{label} {_fmt(r['prev'])}→{_fmt(r['curr'])}（{_signed(r['gap'])}pt"
            if rate is not None:
                note += f"，组内贡献率 {rate}%"
            note += f"，n={int(n)}→{int(m)}）"
            ranked.append((rate is not None, abs(rate or 0), abs(r['gap']), label, note))
        if ranked:
            display = {}
            for *_, label, note in sorted(ranked, reverse=True):
                display.setdefault(label, note)
            out.append(para(seg((item.get('label') or qid) + ' · ', 'bold'),
                            seg('，'.join(list(display.values())[:3]))))
    return out


def _same_waves(item, row):
    return all(not item.get(key) or not row.get(key) or rc.same_period(item[key], row[key])
               for key in ('prev_period', 'curr_period'))


CHART_GROUPS = (r'性别|gender', r'年龄|^age', r'首购|新老|新客|user\s*type|用户类型', r'地区|居住地|region', r'收入|income')


def _partition(members, total):
    """一个分组里常同时放单档和合并档：取人数刚好凑满全体、档数最多的那套。凑不满就去掉合并档，不算贡献率。"""
    singles = [m for m in members if not COMPOSITE_SEGMENT_RE.search(m['label'])]
    singles = singles if len(singles) > 1 else members
    if (not total or len(total) != 2 or not all(map(rc.positive, total))
            or any(not rc.positive(m[k]) for m in members for k in ('n_prev', 'n_curr'))):
        return singles, False
    best = None
    for mask in range(1, 1 << min(len(members), 12)):
        picked = [m for i, m in enumerate(members[:12]) if mask >> i & 1]
        off = max(abs(sum(m[k] for m in picked) / t - 1) for k, t in zip(('n_prev', 'n_curr'), total) if t)
        if len(picked) > 1 and off <= 0.01 and (best is None or (len(picked), -off) > best[0]):
            best = ((len(picked), -off), picked)
    return (best[1], True) if best else (singles, False)


def _segment_tables(items, brand, tab, table_name, all_rows, include_initiated=False, limit=2):
    """分人群小图的数据：变化最大的几题，按性别、年龄、新老客、地区、收入列两期得分、样本量和贡献率。"""
    table = ((tab or {}).get('metric_tables') or {}).get(table_name) or {}
    base = (tab or {}).get('base') or {}
    patterns = CHART_GROUPS + ((INITIATED_GROUP_RE.pattern,) if include_initiated else ())
    other_platform = _other_platform_segments(tab.get('segments') or [], brand) if tab else set()
    out = []
    for item in sorted(items, key=lambda x: -abs(x.get('gap') or 0)):
        qid = item.get('question_id')
        if item.get('prev') is None or item.get('curr') is None:
            continue
        values = (table.get(qid) or {}).get('values', {})
        total_n = (list(base.get('Total') or []) + [None, None])[:2]
        rows = []
        for s in (tab or {}).get('segments') or []:
            v, n = values.get(s['key']), base.get(s['key']) or [None, None]
            if (s['key'] == 'Total' or s['key'] in other_platform or _is_cross(s) or not v
                    or len(v) < 2 or len(n) < 2 or None in v[:2] or not all(map(rc.positive, n[:2]))):
                continue
            rows.append({'group': s.get('group') or '', 'label': s['label'].strip(), 'prev': v[0], 'curr': v[1], 'n_prev': n[0], 'n_curr': n[1]})
        if not rows:
            # 看数表的人群行：指标行不带样本量时，用同一人群 NPS 行的样本量（同一批答卷）；都没有就留空
            sizes = {r.get('segment'): (r.get('n_prev'), r.get('n_curr')) for r in all_rows or []
                     if r.get('brand') == brand and r.get('question_id') == kpi.NPS_ID and _same_waves(item, r)}
            rows = []
            for r in all_rows or []:
                if (r.get('brand') != brand or r.get('question_id') != qid or r.get('segment') in (None, kpi.SEGMENT_TOTAL)
                        or not _same_waves(item, r) or None in (r.get('prev'), r.get('curr'))):
                    continue
                name = str(r.get('segment_label') or r['segment'])
                group = r.get('segment_group') or ('是否发起售后' if INITIATED_GROUP_RE.search(r['segment'] + name) else '')
                if not group:
                    continue
                own = bool(r.get('n_prev') and r.get('n_curr'))
                size = (r['n_prev'], r['n_curr']) if own else sizes.get(r['segment'], (None, None))
                rows.append({'group': name.split('：')[0] if '：' in name else group, 'label': name.split('：', 1)[-1],
                             'prev': r['prev'], 'curr': r['curr'], 'n_prev': size[0] or None, 'n_curr': size[1] or None, 'borrowed': not own})
            total_n = [item.get('n_prev'), item.get('n_curr')] if item.get('n_curr') else list(sizes.get(kpi.SEGMENT_TOTAL, (None, None)))
        chosen = []
        for pattern in patterns:
            by_group = defaultdict(list)
            for row in rows:
                if re.search(pattern, row['group'], re.I) and (pattern == INITIATED_GROUP_RE.pattern or not INITIATED_GROUP_RE.search(row['group'])):
                    if row['label'] not in {r['label'] for r in by_group[row['group']]}:
                        by_group[row['group']].append(row)
            for members in list(by_group.values())[:1]:
                members, whole = _partition(members, total_n[:2])
                members = [dict(r, gap=round(r['curr'] - r['prev'], 2)) for r in members]
                # 按人数加权还原不出总体得分，说明这题的答题人数不是这批人：不算贡献率，从 NPS 行借来的样本量也不写
                if whole and any(abs(sum(r[n] * r[k] for r in members) / sum(r[n] for r in members) - item[k]) > 0.15
                                 for k, n in (('prev', 'n_prev'), ('curr', 'n_curr'))):
                    whole = False
                if not whole:
                    members = [dict(r, n_prev=None, n_curr=None) if r.get('borrowed') else r for r in members]
                size = sum(r['n_curr'] for r in members) if whole else 0
                change = sum(r['n_curr'] * r['gap'] for r in members) / size if size else 0
                # 贡献率 = 本期占比 × 变化 ÷ 同组合计；人群没有覆盖全体、或合计接近 0 时不算
                if whole and abs(change) >= 0.5 and change * (item['curr'] - item['prev']) > 0:
                    for r in members:
                        r['contribution'] = round(100 * r['n_curr'] * r['gap'] / size / change)
                for member in members:
                    member['partition_ok'] = whole
                chosen += members
        if not chosen:
            continue
        out.append({'qid': qid, 'label': item.get('label') or '', 'box': table_name if values else '',
                    'total': {'prev': item['prev'], 'curr': item['curr'], 'gap': item.get('gap'), 'n_prev': total_n[0], 'n_curr': total_n[1]},
                    'rows': chosen})
        if len(out) >= limit:
            break
    return out


def _asked_when(drill, tab):
    """下钻题的提问条件：答题人数占比和对应指标的 T2B 对得上时才写，对不上不写。"""
    if drill.get('mapped_metric'):
        return None
    match = re.match(r'^D(\d+)[-_](\d+)([cd])$', drill.get('qid') or '')
    total = ((tab or {}).get('base') or {}).get('Total') or [None, None]
    if (not match or drill.get('style') != 'matrix' or not rc.positive(drill.get('n_curr'))
            or len(total) < 2 or not rc.positive(total[1]) or drill['n_curr'] > total[1]):
        return {}
    qid = f'C{match.group(1)}_{match.group(2)}'
    entry = ((((tab or {}).get('metric_tables') or {}).get('T2B') or {}).get(qid) or {})
    values = (entry.get('values') or {}).get('Total') or []
    score = values[1] if len(values) > 1 else None
    share = 100 * drill['n_curr'] / total[1]
    negative = drill['polarity'] == 'negative'
    if score is None or abs(share - (100 - score if negative else score)) > 0.6:
        return {}
    return {'qid': qid, 'codes': '1/2/3' if negative else '4/5', 'label': entry.get('label') or ''}


def _drill_tables(drills, tab):
    """低分 / 高分原因小图的数据：整张下钻小表。"""
    return [{k: d.get(k) for k in ('qid', 'topic_zh', 'topic_en', 'polarity', 'initiated', 'n_prev', 'n_curr', 'note', 'concern', 'experience','mapped_metric','style')}
            | {'ask': _asked_when(d, tab), 'items': [{k: i.get(k) for k in ('label', 'label_src', 'prev', 'curr')} for i in d['items']]} for d in drills]


def complete_module_charts(platform, tab, market, excluded=()):
    # Supplement the display only. Supporting charts for other questions must
    # not enter the evidence used for a particular claim.
    seen = set()
    blocked = {rc.question(q) for q in excluded if isinstance(q, str)}
    for row in platform.get('rows') or []:
        dim = row.get('dimension')
        if dim in seen or row.get('horizon') == 'long':
            continue
        seen.add(dim)
        items = [i for i in row.get('sub_metric_items') or [] if rc.question(i.get('qid')) not in blocked]
        if not items:
            continue
        charts = rc.drills_for(tab, dim, items, drill_dimension, market)
        existing = {d['qid']:d for r in platform['rows'] if r.get('dimension') == dim
                    for d in r.get('drilldown_tables') or []}
        row['module_charts'] = [existing.get(d['qid'], d) for d in _drill_tables(charts, tab)]


def _gap_table(client, brands, rows, items):
    """主品牌各题与竞品的差值：本期差值，以及本期差值 − 上期差值。"""
    out = []
    for item in items:
        mine = rows.get(client, {}).get(item['qid']) or {}
        now, move = {}, {}
        for brand in brands:
            other = rows.get(brand, {}).get(item['qid']) or {}
            if brand == client or not _same_waves(mine, other) or not rc.score(mine, 'curr') or not rc.score(other, 'curr'):
                continue
            now[brand] = round(mine['curr'] - other['curr'], 2)
            if rc.score(mine, 'prev') and rc.score(other, 'prev'):
                move[brand] = round(now[brand] - (mine['prev'] - other['prev']), 2)
        if now:
            out.append({'qid': item['qid'], 'label': item['label'], 'now': now, 'move': move})
    return out


def _long_rows(rows,period):
    base = str(period or '').split('→')[0].strip()
    return {q:dict(r,prev=r['baseline'],gap=round(r['curr']-r['baseline'],2),
                   significant=bool(r.get('baseline_significant')))
            for q,r in rows.items() if r.get('curr') is not None and r.get('baseline') is not None
            and (not base or not r.get('baseline_period') or r['baseline_period']==base)}


def _review_row(line,segments,drills,picked):
    kinds = []
    if segments:
        kinds.append('同题人群')
    if drills:
        kinds.append('下钻题')
    if picked:
        kinds.append('同题原声')
    if any(c.get('role') in ('main','support') for c in line.get('cards') or []):
        kinds.append('外部材料')
    status = line.get('evidence_status')
    if status=='contradict':
        return kinds,'方向存在冲突','逐条核查相反证据和实际覆盖范围'
    if status=='direct' and '外部材料' in kinds:
        return kinds,'同期事件有报道','复核受影响人群及覆盖率，不能据此认定因果'
    if not kinds:
        return kinds,'缺少同题材料','核对两期同题交叉表，补充本地事件和用户反馈'
    return kinds,'仅有辅助线索','分开核对样本、事件和原声，不推断提及率或因果'


def platform_rows(brief: dict[str, Any], *, rows: dict[str, dict[str, Any]], tab: dict[str, Any] | None, table_name: str,
                  verbatims: dict[str, Any] | None, competitors: list[str], used_quotes: set[str],
                  kpi_all_rows: list[dict[str, Any]] | None = None, cases=(), market='', profile=None) -> list[dict[str, Any]]:
    brand = brief['platform']
    out = []
    has_verbatims = bool((verbatims or {}).get('items'))
    lines = [line for line in brief.get('rich') or [] if isinstance(line, dict) and line.get('kind') == 'group']
    if any(line.get('horizon') == 'current' for line in lines):
        # 大表按季度看；长线组只在本期没有同方面的组时补上
        current_dims = {(l.get('dimension'), l.get('sign')) for l in lines if l.get('horizon') == 'current'}
        lines = [l for l in lines if l.get('horizon') == 'current' or (l.get('dimension'), l.get('sign')) not in current_dims]
    if profile:
        existing = {rc.question(it.get('question_id')) for l in lines if l.get('horizon')!='long' for it in l.get('items') or []}
        for q,item in rows.items():
            key = rc.question(q)
            if key in existing or key not in profile['key_metrics'] or key in profile.get('blocked',[]) or q==kpi.NPS_ID:
                continue
            if item.get('curr') is None:
                continue
            gap = round(item['curr']-item['prev'],4) if item.get('prev') is not None else None
            dim = (rc.jp_module(q) if brief.get('jp_26q3') else pa._attribution_dimension(item)) or '关键指标'
            sign = 'flat' if not gap else 'up' if gap>0 else 'down'
            lines.append(dict(kind='group',group_id='required-'+key,detail_only=True,required=True,
                dimension=dim,items=[dict(item,question_id=q,gap=gap,label=item.get('label') or q)],
                horizon='current',sign=sign,refs=[],claim=''))
            existing.add(key)
    survey_indices = {}
    for line in lines:
        line = dict(line,**brief.get('_window',{}))
        dimension = line.get('dimension') or '其他'
        sign = line.get('sign') or 'flat'
        qids = [item['question_id'] for item in line.get('items') or []]
        long = line.get('horizon')=='long'
        items = line.get('items') or []
        basis = _long_rows(rows,line.get('period')) if long else rows
        locked = bool(line.get('manual') or line.get('added') or line.get('review_status'))
        if profile and not line.get('required') and not study_profile.include(dict(manual=locked,horizon=line.get('horizon'),qids=qids,
                sub_metric_items=[dict(qid=q,gap=basis.get(q,{}).get('gap')) for q in qids]),profile):
            continue
        sub = _sub_metrics(brand, dimension, basis, None if long else tab, table_name,
                           kpi_all_rows=None if long else kpi_all_rows, jp=bool(brief.get('jp_26q3')))
        drill_paras, drills = _drill_paragraphs(dimension, sign, None if long else tab, items,
                                              market if brief.get('jp_26q3') else '')
        current_period = next((basis[q].get('curr_period') for q in qids if basis.get(q, {}).get('curr_period')), '')
        picked = []
        if not long and not (line.get('required') and sign=='flat'):
            import survey_bridge
            if current_period not in survey_indices:
                survey_indices[current_period] = survey_bridge.index_items(verbatims or {},market,current_period)
            index = survey_indices[current_period]
            gaps = {i['question_id']: i.get('gap') or 0 for i in items if i.get('question_id')}
            excluded = [r.get('text','') for r in line.get('review_refs',[]) if r.get('survey_qid')]
            def allowed(v):
                return locked or survey_bridge.allowed_detail_voice(v, gaps, excluded)
            if line.get('survey_match') and not locked and verbatims:
                picked = survey_bridge.preferred(index,brand,line,used_quotes,market,accept=allowed)
            if len(picked) < 2:
                scoped = dict(verbatims or {}, items=[it for _,_,it in index.get(kpi.canonical_brand(brand),[])])
                picked.extend(verbatim_reader.pick(scoped, brand, dimension, sign, used=used_quotes,
                    metrics=items, market=market, period=current_period, limit=2-len(picked),accept=allowed))
        aftersales = dimension in ('售后服务', '售后')
        chart_items = [{**{k: basis.get(i['question_id'], {}).get(k) for k in
                           ('n_prev', 'n_curr', 'prev_period', 'curr_period', 'prev', 'curr', 'gap')}, **i}
                       for i in items]
        charts = [] if long else _segment_tables(chart_items, brand, tab, table_name, kpi_all_rows,
                                                 aftersales, limit=len(items))
        segments = [] if long else _same_question_segments(chart_items, brand, tab, table_name, kpi_all_rows,
                                                            charts=charts, include_initiated=aftersales, min_base=(profile or {}).get("min_base",MIN_SEGMENT_BASE))
        splits = [part for chart in charts for part in rules.split_change(chart,(profile or {}).get('min_base',MIN_SEGMENT_BASE))]
        segments = list(segments or []) + [para(seg(v['text'])) for v in splits]
        kinds,grade,check = _review_row(line,segments,drills,picked)
        if long:
            check = '仅用相同基期的资料，单季原声和下钻不作长线依据'
        attribution = _attribution_paragraphs(dict(line,_splits=splits,_minimum=(profile or {}).get('min_base',MIN_SEGMENT_BASE)), segments=segments, drills=drills, picked=picked)
        if line.get('required') and sign=='flat':
            attribution = [para(seg('仅有本期数据，无法判断变化。' if items[0].get('prev') is None else '指标持平，无需解释升降。','ref'))]
        if not drills:
            reason = '缺少同基期下钻' if long else '未提供可用交叉表' if not tab else '未匹配同题下钻材料'
            check = reason+'。'+check
        out.append({
            'group_id': line.get('group_id'), 'platform': brand, 'dimension': dimension, 'sign': sign,
            'original_claim': _edited_claim(line), 'original_review': line.get('review_status'),
            'source_group_id': line.get('source_group_id') or line.get('group_id'),
            'detail_only': bool(line.get('detail_only')), 'filtered': bool(line.get('filtered')),
            'horizon': line.get('horizon') or 'current', 'qids': qids,
            'period': line.get('period') or mr.scope(next(iter(rows.values()),{})),
            'evidence_grade':grade,'evidence_types':kinds,'next_check':check,
            'columns': {
                'performance': _performance_paragraphs(line),
                'attribution': attribution,
                'segment': segments or [para(seg('待补','ref'))],
                'sub_metrics': _sub_metric_paragraphs(sub) or [para(seg('NA', 'ref'))],
                'drilldown': drill_paras,
                'policy': _policy_paragraphs(line),
                'quotes': _quote_paragraphs(line, picked, has_verbatims),
                'case': _case_paragraphs(line,brand,cases,market),
            },
            'decomposition': splits, 'window':brief.get('_window',{}),
            'editor_locked': locked, 'required_base': (profile or {}).get('min_base',MIN_SEGMENT_BASE),
            'key_metrics': [q for q in qids if rc.question(q) in (profile or {}).get('key_metrics',[])],
            'sub_metric_items': sub,
            'drilldown_qids': [d['qid'] for d in drills],
            'drilldown_tables': _drill_tables(drills, tab),
            'segment_tables': charts,
            'verbatims': picked,
            'quote_summary': '',
            # 研究员手工粘贴的原声：原声补译文后重写这一格时要保留
            'quote_refs': [ref for ref in line.get('refs') or [] if not ref.get('sources') and '——' in str(ref.get('text') or '')],
            'has_verbatims': has_verbatims,
        })
    return out


# ---------- 4 专题 ----------

def _dimension_level(rows: dict[str, dict[str, Any]], dimension: str, qids: set[str] | None = None) -> tuple[float | None, float | None, list[str]]:
    picked = [r for q, r in rows.items() if q != kpi.NPS_ID and pa._attribution_dimension(r) == dimension and (qids is None or q in qids)]
    return _avg([r.get('curr') for r in picked]), _avg([r.get('prev') for r in picked]), [r['question_id'] for r in picked]


def _dimension_baseline(rows: dict[str, dict[str, Any]], dimension: str, qids: set[str] | None = None) -> tuple[float | None, str]:
    picked = [r for q, r in rows.items() if q != kpi.NPS_ID and pa._attribution_dimension(r) == dimension
              and (qids is None or q in qids) and r.get('baseline') is not None]
    if not picked:
        return None, ''
    base = _avg([r.get('baseline') for r in picked])
    base_period = next((str(r.get('baseline_period') or '') for r in picked if r.get('baseline_period')), '')
    return base, base_period


def _dimension_gaps(rows: dict[str, dict[str, dict[str, Any]]], client: str, dimension: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]], str]:
    brands = list(rows)
    qid_sets = [{q for q, r in rows[b].items() if q != kpi.NPS_ID and pa._attribution_dimension(r) == dimension} for b in brands]
    common = set.intersection(*qid_sets) if qid_sets and all(qid_sets) else None
    static = []
    for brand in brands:
        curr, prev, qids = _dimension_level(rows[brand], dimension, common or None)
        if curr is None:
            continue
        base, base_period = _dimension_baseline(rows[brand], dimension, common or None)
        static.append({'brand': brand, 'curr': round(curr, 1), 'prev': None if prev is None else round(prev, 1),
                       'gap': None if prev is None else round(curr - prev, 1),
                       'base': None if base is None else round(base, 1), 'base_period': base_period,
                       'long_gap': None if base is None else round(curr - base, 1), 'qids': qids})
    static.sort(key=lambda s: -s['curr'])
    for rank, entry in enumerate(static, 1):
        entry['rank'] = rank
    mine = next((s for s in static if s['brand'] == client), None)
    gaps = []
    if mine:
        for entry in static:
            if entry['brand'] == client or entry['prev'] is None or mine['prev'] is None:
                continue
            gap_curr, gap_prev = round(mine['curr'] - entry['curr'], 1), round(mine['prev'] - entry['prev'], 1)
            closer = round(abs(gap_prev) - abs(gap_curr), 1)
            trend = '拉近' if closer >= GAP_FLAT_PT else '扩大' if closer <= -GAP_FLAT_PT else '持平'
            if gap_curr*gap_prev < 0:
                trend = '反超' if gap_curr>0 else '被反超'
            verb = mr.crossing(gap_prev,gap_curr) or ('基本持平' if trend=='持平' else f'{trend} {abs(closer):.1f}pt')
            gaps.append({'brand': entry['brand'], 'gap_curr': gap_curr, 'gap_prev': gap_prev, 'closer': closer, 'trend': trend,
                         'text': f"与 {entry['brand']} 差 {_signed(gap_curr)}pt（上期 {_signed(gap_prev)}pt，{verb}）"})
    summary = ''
    if mine:
        summary = f"{client} {dimension}相关指标均值 {mine['curr']:.1f}，在 {len(static)} 个平台中排第 {mine['rank']}"
        if mine['gap'] is not None:
            summary += f"，本期 {_signed(mine['gap'])}pt"
        if mine.get('long_gap') is not None and mine.get('base_period'):
            summary += f"，较基期 {mine['base_period']} {_signed(mine['long_gap'])}pt"
    return static, gaps, summary


def topic_analysis(dimension: str, run: dict[str, Any], client: str, tabbook: dict[str, Any] | None, country_code: str) -> dict[str, Any]:
    rows = total_rows(run)
    brands = list(rows)
    static, gaps, summary = _dimension_gaps(rows, client, dimension)
    base_period = next((s['base_period'] for s in static if s.get('base_period')), '') or str((run.get('long_term') or {}).get('baseline') or '')
    if not any(s.get('base') is not None for s in static):
        base_period = ''
    # 下钻题横向对比：每个平台同一道负面 / 正面题本期提及率
    drill_compare = []
    for polarity in ('negative', 'positive'):
        table: dict[str, dict[str, float]] = defaultdict(dict)
        title = ''
        for brand in brands:
            tab = _tab_brand(tabbook, brand)
            for drill in (tab or {}).get('drilldowns') or []:
                if drill_dimension(drill) != dimension or drill['polarity'] != polarity:
                    continue
                title = title or f"{drill['topic_zh'] or drill['topic_en']}{'正面' if polarity == 'positive' else '负面'}原因（{drill['qid']}）"
                for item in drill['items']:
                    if item['curr'] is not None:
                        table[_short(item['label'], 90)].setdefault(brand, item['curr'])
                break
        if table:
            drill_compare.append({'title': title, 'brands': brands, 'rows': [{'label': label, 'values': values} for label, values in table.items()]})
    rules = TOPIC_RULES.get(dimension) or ['相关平台规则']
    return {
        'dimension': dimension, 'static': static, 'gaps': gaps, 'summary': summary,
        'base_period': base_period,
        'trend': [{'brand': s['brand'], 'gap': s['gap']} for s in static if s['gap'] is not None],
        'long_trend': [{'brand': s['brand'], 'long_gap': s['long_gap'], 'base_period': s.get('base_period') or base_period}
                       for s in static if s.get('long_gap') is not None],
        'drill_compare': drill_compare,
        'rules': {'rows': rules, 'brands': brands},
        'rules_prompt': rules_prompt(dimension, brands, rules, country_code, run),
        'social_prompt': social_prompt(dimension, brands, country_code, run),
    }


def _country_label(run: dict[str, Any], country_code: str) -> str:
    return str(run.get('country_label') or country_code).strip()


def official_sources(brand: str, country_code: str) -> list[str]:
    code = (country_code or '').lower()
    tld = COUNTRY_TLD.get(code, 'com')
    cc = 'mx' if code == 'mx' else ('br' if code == 'br' else code[:2] or 'us')
    templates = OFFICIAL_SOURCES.get(kpi.canonical_brand(brand)) or [f'{brand} 官方帮助中心与卖家中心公告']
    return [t.format(tld=tld, cc=cc) for t in templates]


def rules_prompt(dimension: str, brands: list[str], rules: list[str], country_code: str, run: dict[str, Any]) -> str:
    country = _country_label(run, country_code)
    period = f"{run.get('field_start') or ''} 至 {run.get('field_end') or ''}".strip(' 至')
    lines = [
        f'请做一份 desk research：{country}市场各电商平台在「{dimension}」方面的现行规则对比。',
        f"平台：{'、'.join(brands)}。" + (f'重点关注 {period} 前后生效或调整的规则。' if period else ''),
        '只用平台官方页面（卖家中心公告、帮助中心、官方新闻稿）作为依据，每条写明生效或发布日期和原文链接；查不到的格子写“未查到”，不要推测。',
        '需要对比的规则：' + '；'.join(rules) + '。',
        '各平台可优先查的官方页面：',
    ]
    for brand in brands:
        lines.append(f"- {brand}：{'；'.join(official_sources(brand, country_code))}")
    lines.append('输出一张 Markdown 表：第一列是规则，其余每列一个平台；表后按平台列出引用的链接和日期。')
    return '\n'.join(lines)


def social_prompt(dimension: str, brands: list[str], country_code: str, run: dict[str, Any]) -> str:
    country = _country_label(run, country_code)
    period = f"{run.get('field_start') or ''} 至 {run.get('field_end') or ''}".strip(' 至')
    return '\n'.join([
        f'请在 Reddit、X（Twitter）、YouTube 评论区和{country}本地论坛里，查找消费者对 {"、".join(brands)} 在「{dimension}」方面的讨论。',
        (f'时间范围：{period}。' if period else '时间范围：最近 3 个月。') + '只收消费者本人的经历，不收商家广告、媒体文章和带货内容。',
        '每个平台挑 2–3 条最有代表性的原话（正面、负面都要），保留原文，附中文翻译、发帖日期和链接；找不到的平台写“未找到”。',
        '输出：按平台分组的列表，每条一行：“原文（中文翻译）——来源，日期，链接”。',
    ])


def choose_topics(briefs: list[dict[str, Any]], client: str, requested: list[str] | None = None, limit: int = 3) -> list[str]:
    topics = [t for t in requested or [] if t]
    scored: dict[str, float] = {}
    for brief in briefs:
        if brief['platform'] != client:
            continue
        for line in brief.get('rich') or []:
            if isinstance(line, dict) and line.get('kind') == 'group' and line.get('horizon') == 'current':
                gaps = [abs(i.get('gap') or 0) for i in line.get('items') or []]
                if gaps:
                    scored[line['dimension']] = max(scored.get(line['dimension'], 0), max(gaps))
    for dimension, _ in sorted(scored.items(), key=lambda entry: -entry[1]):
        if dimension not in topics and dimension != '其他':
            topics.append(dimension)
    return topics[:max(limit, len(requested or []))]


# ---------- 5 人群结构 ----------

def decompose_nps(tab: dict[str, Any]) -> list[dict[str, Any]]:
    """Kitagawa 分解。两期都须覆盖全体，且按各组 base 可还原总 NPS。"""
    import math
    base = tab.get('base') or {}
    scores = tab.get('nps') or {}
    def valid(pair, low, high):
        return (isinstance(pair, (tuple, list)) and len(pair) >= 2
                and all(isinstance(v, (int, float)) and math.isfinite(v) and low <= v <= high for v in pair[:2]))

    total = base.get('Total')
    overall = scores.get('Total')
    if not valid(total, 1, math.inf) or not valid(overall, -100, 100):
        return []
    groups = {}
    for segment in tab.get('segments') or []:
        group = segment.get('group') or ''
        if (segment['key'] != 'Total' and not _is_cross(segment)
                and re.search(r'年龄|性别|新老|用户类型|Age|Gender|User Type', group, re.I)):
            groups.setdefault(group, []).append(segment['key'])
    parts = []
    for group, keys in groups.items():
        if len(set(keys)) != len(keys) or len(keys) < 2:
            continue
        if any(not valid(base.get(k), MIN_SEGMENT_BASE, math.inf)
               or not valid(scores.get(k), -100, 100) for k in keys):
            continue
        if any(abs(sum(base[k][t] for k in keys) - total[t]) > 1e-6 for t in (0, 1)):
            continue
        weights = {k: [base[k][t] / total[t] for t in (0, 1)] for k in keys}
        if any(abs(sum(weights[k][t] * scores[k][t] for k in keys) - overall[t]) > 0.11 for t in (0, 1)):
            continue
        mix = sum((weights[k][1] - weights[k][0]) * sum(scores[k][:2]) / 2 for k in keys)
        within = sum((scores[k][1] - scores[k][0]) * sum(weights[k]) / 2 for k in keys)
        residual = overall[1] - overall[0] - mix - within
        parts.append(dict(group=group, mix=round(mix, 3), within=round(within, 3),
                          residual=round(residual, 3), change=round(overall[1] - overall[0], 3)))
    return parts




def structure_summary(tabbook: dict[str, Any] | None) -> list[dict[str, Any]]:
    out = []
    for brand, tab in ((tabbook or {}).get('brands') or {}).items():
        base = tab.get('base') or {}
        n_prev, n_curr = (base.get('Total') or [None, None])[:2]
        if not n_prev or not n_curr:
            continue
        rows = []
        other_platform = _other_platform_segments(tab.get('segments') or [], brand)
        for segment in tab.get('segments') or []:
            group = segment.get('group') or ''
            if segment['key'] == 'Total' or not SEGMENT_GROUP_RE.search(group) or INITIATED_GROUP_RE.search(group) or COMPOSITE_SEGMENT_RE.search(segment['label']):
                continue
            if _is_cross(segment) or segment['key'] in other_platform:
                continue
            a, b = (base.get(segment['key']) or [None, None])[:2]
            if not a or not b:
                continue
            share_prev, share_curr = a / n_prev * 100, b / n_curr * 100
            rows.append({'segment': _segment_display(segment), 'group': group, 'label': segment['label'],
                         'share_prev': round(share_prev, 1), 'share_curr': round(share_curr, 1), 'shift': round(share_curr - share_prev, 1)})
        rows = _drop_overlapping_age_bins(rows)
        if not rows:
            continue
        moved = sorted((r for r in rows if abs(r['shift']) > STRUCTURE_STABLE_PT), key=lambda r: -abs(r['shift']))
        if moved:
            text = f"{brand}（n={int(n_prev)}→{int(n_curr)}）：" + '、'.join(f"{r['segment']}占比 {r['share_prev']:.0f}%→{r['share_curr']:.0f}%" for r in moved[:4]) + '，变化超过 ±5pt，解读分人群和整体变化时需注意'
        else:
            text = f"{brand}（n={int(n_prev)}→{int(n_curr)}）：各人群占比变化均在 ±5pt 以内，结构稳定"
        effects = decompose_nps(tab)
        if effects:
            text += '。NPS 变化分解（各维度独立计算）' + '；'.join(
                f"按{r['group']}看，样本构成变化 {_signed(r['mix'])}pt，组内评分变化 {_signed(r['within'])}pt"
                + (f"，舍入差 {_signed(r['residual'])}pt" if abs(r['residual']) >= .05 else '')
                for r in effects)
        out.append({'brand': brand, 'decomposition': effects, 'n_prev': n_prev, 'n_curr': n_curr, 'rows': rows, 'moved': moved, 'stable': not moved, 'text': text})
    return out


# ---------- 汇总 ----------

def _needs_zh(label: str) -> bool:
    return bool(re.search(r'[A-Za-z]{3,}', label or '')) and not re.search(r'[一-鿿]', label or '')


def localize_tabbook(tabbook: dict[str, Any] | None, brands: list[str], translate: Callable | None,
                     cache_path: Path | None = None) -> tuple[dict[str, Any] | None, int]:
    """交叉表里的下钻题选项、新增题题干多是英文：同一份问卷各平台一样，每条只译一次并存进 cache_path，
    之后各国各期直接用。没有模型时只用已有的译文。返回（替换成中文后的交叉表副本, 仍是英文的条数）。"""
    if not tabbook:
        return tabbook, 0
    picked = {kpi.canonical_brand(b) for b in brands}
    selected = {b: t for b, t in (tabbook.get('brands') or {}).items() if kpi.canonical_brand(b) in picked}
    labels: set[str] = set()
    for tab in selected.values():
        for drill in tab.get('drilldowns') or []:
            labels.update(i['label'] for i in drill['items'] if _needs_zh(i['label']))
        for table in (tab.get('metric_tables') or {}).values():
            labels.update(e['label'] for e in table.values() if _needs_zh(e['label']))
    cache = load_json(cache_path) or {}
    pending = sorted(label for label in labels if label not in cache)
    if pending and translate is not None:
        done = verbatim_reader.translate_texts(
            pending, translate, batch_size=40,
            system='你是市场研究公司的问卷翻译，把电商问卷的题干和选项译成简洁、自然的简体中文。只返回 JSON。',
            rules=['逐条翻译，意思忠实、尽量简短（选项不超过 30 个字）；[platform]、[Platform] 译成“平台”；品牌名保留原文。'],
        )
        for index, zh in done.items():
            cache[pending[index]] = zh
        if done and cache_path:
            try:
                Path(cache_path).parent.mkdir(parents=True, exist_ok=True)
                Path(cache_path).write_text(json.dumps(cache, ensure_ascii=False, indent=0), encoding='utf-8')
            except OSError:
                pass
    if not cache:
        return tabbook, len(labels)

    def zh(label: str) -> str:
        return cache.get(label, label)

    out_brands = dict(tabbook.get('brands') or {})
    for brand, tab in selected.items():
        out_brands[brand] = {
            **tab,
            'drilldowns': [{**d, 'items': [{**i, 'label': zh(i['label']), 'label_src': i.get('label_src') or i['label']} for i in d['items']]} for d in tab.get('drilldowns') or []],
            'metric_tables': {name: {q: {**e, 'label': zh(e['label'])} for q, e in table.items()}
                              for name, table in (tab.get('metric_tables') or {}).items()},
        }
    return {**tabbook, 'brands': out_brands}, sum(1 for label in labels if label not in cache)


def _load_new_brands(run: dict[str, Any], rows: dict[str, dict[str, dict[str, Any]]]) -> tuple[dict[str, Any], list[str]]:
    """上期没有数据的平台；看数表读不到时照常出大表，只给一句提示。"""
    if not run.get('upload_path') or not Path(str(run['upload_path'])).is_file():
        return {}, []
    try:
        return new_brand.load(run, list(rows)), []
    except Exception as exc:
        return {}, [f'看数表里有没有新品牌没查成（{type(exc).__name__}），其余内容不受影响']


def build(run: dict[str, Any], briefs: list[dict[str, Any]], *, tabbook: dict[str, Any] | None = None,
          verbatims: dict[str, Any] | None = None, translate: Callable | None = None,
          label_cache: Path | None = None) -> dict[str, Any]:
    country_code = str(run.get('country_code') or '').strip()
    rows = total_rows(run)
    brands = [b['platform'] for b in briefs] or list(rows)
    client = client_brand(brands or list(rows))
    policy_briefs = briefs
    sample_row = next((r for by_q in rows.values() for r in by_q.values() if r.get('prev_period')), {})
    profile = load_json((run.get('deep_dive_inputs') or {}).get('questionnaire_json')) or {}
    if (run.get('deep_dive_inputs') or {}).get('questionnaire_json') and not profile:
        raise ValueError('无法读取已保存的指标问卷，请重新导入')
    if profile and study_profile.market(profile.get('country_code')) != study_profile.market(country_code):
        raise ValueError('指标问卷与任务市场不一致')
    if profile.get('waves') and not any(rc.same_period(w,sample_row.get('curr_period')) for w in profile['waves']):
        raise ValueError('指标问卷与任务季度不一致')
    if profile:
        profile = dict(profile,blocked=[rc.question(q) for q in run.get('excluded_focus') or [] if isinstance(q,str)])
    reviewer = translate if run.get('synthesize_evidence') else None
    profile = study_profile.resolve(profile,{q for group in rows.values() for q in group},reviewer)
    jp = rc.jp_26q3(country_code, sample_row) and any(
        rc.jp_module(q) for by_q in rows.values() for q in by_q)
    if tabbook:
        # Platform restrictions apply to every period, including non-project comparisons.
        tabbook = dict(tabbook, brands={
            brand: dict(tab, drilldowns=[
                dict(d, items=rc.eligible_drill_items(brand,d)) for d in tab.get('drilldowns') or []])
            for brand, tab in (tabbook.get('brands') or {}).items()})
    if jp:
        # Apply the JP project rules locally, without changing the two-column narrative or the saved inputs.
        rows = {b: {**rc.jp_metrics(rs), **({kpi.NPS_ID: rs[kpi.NPS_ID]} if
                     kpi.NPS_ID in rs and rc.valid_pair(rs[kpi.NPS_ID]) else {})} for b, rs in rows.items()}
        briefs = [dict(b, jp_26q3=True, rich=rc.jp_groups(
            dict(b, jp_full_projection=run.get('jp_full_projection', len(rows.get(b['platform'], {})) >= 40)),
            rc.jp_metrics(rows.get(b['platform'], {})), run.get('excluded_focus') or ())) for b in briefs]
    period_warning = []
    if tabbook:
        waves = [mr.wave(w) for w in tabbook.get('waves') or []]
        expected = [mr.wave(sample_row.get(k)) for k in ('prev_period','curr_period')]
        if len(waves)>=2 and None not in waves[-2:]+expected and waves[-2:]!=expected:
            period_warning.append('交叉表最近两期与定稿比较期不一致，已隔离交叉表')
            tabbook = None
    original_brands = set((tabbook or {}).get('brands') or {})
    tabbook, stale_notes = drop_stale_brands(tabbook, rows)
    stale = original_brands - set((tabbook or {}).get('brands') or {})
    new_brands, new_note = _load_new_brands(run, rows)
    tabbook, untranslated = localize_tabbook(tabbook, brands + list(new_brands), translate, label_cache)
    warnings = period_warning + list(stale_notes) + new_note
    if profile and tabbook:
        tabbook = dict(tabbook,brands={b:dict(t,study_profile=profile) for b,t in tabbook['brands'].items()})
    if profile.get('changes'):
        for field,label in [('added','新增题'),('removed','移除题'),('changed','题干或条件变动')]:
            if profile['changes'][field]:
                warnings.append(label+' '+'、'.join(profile['changes'][field]))
    if profile.get('unresolved'):
        warnings.append('问卷条件待核对，已跳过下钻题 '+'、'.join(profile['unresolved']))
    missing = set(profile.get('key_metrics',[]))-{rc.question(q) for group in rows.values() for q in group}
    if missing:
        warnings.append('看数表缺少关键指标 '+'、'.join(sorted(missing)))
    platforms = []
    used_quotes: set[str] = set()
    mismatched = []
    window = {key:str(run.get(key[1:]) or '')[:10] for key in ('_field_start','_field_end')}
    briefs = [dict(b,_window=window) for b in briefs]
    unified_table = _pick_unified_metric_table(tabbook, brands, rows)
    for brief in briefs:
        brand = brief['platform']
        tab = _tab_brand(tabbook, brand)
        tables = (tab or {}).get('metric_tables') or {}
        if unified_table and unified_table in tables:
            table_name, diff = unified_table, _table_diff(tables[unified_table], rows.get(brand, {}))
        else:
            table_name, diff = pick_metric_table(tab, rows.get(brand, {}))
        if tabbook and not tab and brand not in stale and kpi.canonical_brand(brand) not in stale:
            warnings.append(f'交叉表里没有 {brand} 的平台表，{brand} 的分人群、下钻题待补')
        elif diff is not None and diff > 1.0:
            mismatched.append(f'{brand} {diff:.1f}pt')
            tab = None
        labels = {q: pa._short_metric_label(r) for q, r in rows.get(brand, {}).items()}
        competitors = [b for b in brands if b != brand]
        changes = segment_changes(tab, table_name, labels, brand=brand)
        if not tab:
            stale_brand = brand in stale or kpi.canonical_brand(brand) in stale
            changes = kpi_segment_changes(run, brand, why='交叉表不是定稿样本' if stale_brand else ('交叉表里没有这个平台' if tabbook else '没有导入交叉表'))
        nps_row = rows.get(brand, {}).get(kpi.NPS_ID) or {}
        for x in changes.get('all') or []:
            if x.get('text'):
                x['text'] = x['text'].replace('QoQ',mr.comparison(nps_row))
        platforms.append({
            'platform': brand, 'is_client': brand == client, 'metric_table': table_name, 'table_diff': diff,
            'nps': rows.get(brand, {}).get(kpi.NPS_ID),
            'segment_changes': changes,
            'rows': platform_rows(brief, rows=rows.get(brand, {}), tab=tab, table_name=table_name, verbatims=verbatims,
                                  competitors=competitors if brand == client else [client], used_quotes=used_quotes,
                                  kpi_all_rows=run.get('kpi_rows') or [], cases=run.get('writing_cases') or [], market=country_code, profile=profile),
        })
        if jp and tab and run.get('jp_full_projection', len(rows.get(brand, {})) >= 40):
            complete_module_charts(platforms[-1], tab, country_code, run.get('excluded_focus') or ())
    if mismatched:
        warnings.append('交叉表全体人群本期值与 KPI 表平均相差超过 1pt（' + '、'.join(mismatched)
                        + '），可能不是同一版数据或口径不同，分人群和下钻数据请核对后使用')
    if untranslated:
        warnings.append(f'交叉表里有 {untranslated} 条英文的下钻选项或题干还没有译文（模型未配置或调用失败），大表里先保留英文')
    # 客户平台每个维度行补上与本期头部竞品（最多前 2 个）的维度级差距
    client_plat = next((p for p in platforms if p.get('is_client')), None)
    for row in (client_plat or {}).get('rows') or []:
        compared = {b: _long_rows(rs, row['period']) for b, rs in rows.items()} if row.get('horizon') == 'long' else rows
        row['gap_table'] = _gap_table(client, brands, compared, row['sub_metric_items'])
    if jp and client_plat and kpi.canonical_brand(client) in CLIENT_BRANDS:
        peer_changes = rc.jp_peer_changes(client, rows)
        for row in client_plat['rows']:
            changes = peer_changes.pop(row['dimension'], [])
            if changes:
                row['peer_comparisons'] = changes
                row['columns']['attribution'].extend(_peer_paragraphs(changes))
        # No qualifying self movement: show relative performance separately, never as an admitted self metric.
        client_plat['other_comparisons'] = [
            {'dimension': module, 'paragraphs': _peer_paragraphs(peer_changes[module])[1:]}
            for module in rc.JP_MODULES if module in peer_changes and module != '售后服务']
    elif not jp and client_plat and client_plat.get('rows'):
        total_nps = {b: (rows.get(b, {}).get(kpi.NPS_ID) or {}).get('curr') for b in brands}
        client_nps = total_nps.get(client)
        ahead_brands = sorted(
            [b for b in brands if b != client and total_nps.get(b) is not None and (client_nps is None or total_nps[b] > client_nps)],
            key=lambda b: -total_nps[b],
        )[:2]
        if ahead_brands:
            for row in client_plat['rows']:
                comparison_rows = rows
                if row.get('horizon')=='long':
                    comparison_rows = {b:_long_rows(rs,row['period']) for b,rs in rows.items()}
                _, dim_gaps, _ = _dimension_gaps(comparison_rows, client, row['dimension'])
                gap_by_brand = {g['brand']: g for g in dim_gaps}
                matched = [gap_by_brand[b] for b in ahead_brands if b in gap_by_brand]
                if matched:
                    parts = []
                    for g in matched:
                        verb = mr.crossing(g['gap_prev'],g['gap_curr']) or ('基本持平' if g['trend'] == '持平' else f"{g['trend']} {abs(g['closer']):.1f}pt")
                        parts.append(f"VS {g['brand']} 差距由 {_signed(g['gap_prev'])}pt 变为 {_signed(g['gap_curr'])}pt（{verb}）")
                    row['columns']['attribution'].append(para(seg('与竞品差距：' + '；'.join(parts), 'ref')))
    newcomers = new_brand.build(run, new_brands, rows, client, tabbook, unified_table, verbatims, used_quotes,
                                policy_briefs=policy_briefs,profile=profile) if new_brands else []
    for block in newcomers:
        if tabbook and not block['tabbook']:
            warnings.append(f"新品牌 {block['platform']} 没有可用的交叉表（缺平台表或不是同一批样本），分人群、下钻题待补")
    picked = [q for p in platforms + newcomers for r in p['rows'] for q in r['verbatims']]
    has_verbatims = bool((verbatims or {}).get('items'))
    if picked and translate is not None:
        verbatim_reader.translate(picked, translate)
    if profile:
        for q in picked:
            q['quote_order'] = profile['quote_order']
            q['quote_fields'] = profile.get('quote_fields',['source','brand','market','date'])
    summary_targets = []
    summary_reqs = []
    for platform in platforms + newcomers:
        for row in platform['rows']:
            if row['verbatims']:
                idx = len(summary_targets)
                summary_targets.append(row)
                summary_reqs.append({'id': idx, 'platform': platform['platform'], 'dimension': row['dimension'],
                                     'sign': row['sign'], 'quotes': [q.get('en') or q['text'] for q in row['verbatims']]})
    if summary_reqs and translate is not None:
        summaries = verbatim_reader.summarize_rows(summary_reqs, translate)
        for idx, summary_text in summaries.items():
            if 0 <= idx < len(summary_targets):
                summary_targets[idx]['quote_summary'] = report_focus.client_copy(summary_text)
    for row in summary_targets:
        row['columns']['quotes'] = _quote_paragraphs(
            {'refs': row.get('quote_refs') or []}, row['verbatims'], has_verbatims, summary=row.get('quote_summary', ''),
        )
    synthesis = claim_review.process(platforms+newcomers,reviewer)
    if jp:
        platforms = [_jp_extras(p) for p in platforms]
    gap_run = {'kpi_rows': [r for rs in rows.values() for r in rs.values()]} if jp else run
    gaps = competitor_gaps(gap_run, client)
    topics = [topic_analysis(d, run, client, tabbook, country_code) for d in choose_topics(briefs, client, run.get('deep_dive_topics'))]
    return {
        'country_code': country_code, 'country_label': _country_label(run, country_code), 'client': client,
        'synthesis_stats': synthesis, 'key_metrics':profile.get('key_metrics',[]),
        'jp_26q3': jp,
        'data_sources': (['指标看数表'] if run.get('kpi_rows') else []) +
                        (['交叉表'] if (tabbook or {}).get('brands') else []) +
                        (['用户原声'] if picked else []) +
                        (['公开政策及公告'] if any(text_of(r['columns']['policy']) not in ('NA', '待补', '')
                            for p in platforms + newcomers for r in p['rows']) else []),
        'competitor_gaps': gaps, 'gap_summary': gap_summary(gaps, client),
        'platforms': platforms, 'new_brands': newcomers, 'topics': topics, 'structure': structure_summary(tabbook),
        'columns': [{'key': k, 'label': v} for k, v in COLUMNS],
        'sources': {'tabbook': (tabbook or {}).get('source', ''), 'verbatims': (verbatims or {}).get('source', ''),
                    'tabbook_waves': (tabbook or {}).get('waves') or []},
        'warnings': warnings,
    }


def _edited_claim(line: dict[str, Any]) -> str:
    """CS 在网页上改过的归因句：导出时 segments 里“：”后面那一段就是改后的句子。"""
    for segment in line.get('segments') or []:
        text = str(segment.get('text') or '')
        if not segment.get('style') and text.startswith('：'):
            return text[1:].strip()
    return str(line.get('claim') or '')


def _manual_row(line: dict[str, Any], platform: str, index: int) -> dict[str, Any]:
    """网页上「补充一条归因」写的组：大表里也加一行，指标和归因句照抄，其余列写 NA。"""
    metrics = next((str(s.get('text') or '') for s in line.get('segments') or [] if s.get('style') == 'bold'), '')
    sign_text = next((str(s.get('text') or '') for s in line.get('segments') or [] if s.get('style') in ('up', 'down', 'flat')), '')
    sign = 'up' if '+' in sign_text else ('down' if '-' in sign_text else 'flat')
    columns = {key: [para(seg('NA', 'ref'))] for key, _ in COLUMNS}
    columns['performance'] = [para(seg(metrics or '人工补充', 'bold'))]
    columns['attribution'] = [para(seg(_edited_claim(line) or '人工补充'))]
    return {'group_id': f'manual-{index}', 'platform': platform, 'dimension': '人工补充', 'sign': sign,
            'horizon': 'current', 'qids': [], 'manual': True, 'columns': columns}


def sync_edits(deep: dict[str, Any] | None, briefs: list[dict[str, Any]]) -> dict[str, Any] | None:
    """导出编辑稿时，大表跟着网页上的稿走：改过的归因句同步、删掉的组去掉、补写的组加一行。"""
    if not deep:
        return deep
    if any(r.get('comparison_policies') for block in deep.get('new_brands') or [] for r in block.get('rows') or []):
        updated = []
        for block in deep['new_brands']:
            comparison_rows = []
            for row in block.get('rows') or []:
                if row.get('comparison_policies'):
                    policies = comparison_policies(briefs, (block.get('client'), block.get('platform')),
                                                   block.get('period'), row.get('qids') or [])
                    changed = policies != row['columns'].get('policy')
                    row = dict(row, columns=dict(row['columns'], policy=policies))
                    if changed and row.pop('synthesis',None):
                        row['columns']['attribution'] = []
                        row['assessment'] = rules.assess(row,claim_review.evidence(row))
                        rules.voice_check([row])
                        claim_review.audit(row)
                comparison_rows.append(row)
            updated.append(dict(block, rows=comparison_rows))
        deep = dict(deep, new_brands=updated)
    groups = [line for brief in briefs for line in brief.get('rich') or []
              if isinstance(line, dict) and line.get('kind') == 'group']
    generated = [line for line in groups if not line.get('added')]
    lines = {line.get('group_id'): line for line in generated if line.get('group_id')}
    has_ids = any(row.get('group_id') for platform in deep.get('platforms') or [] for row in platform.get('rows') or [])
    if not has_ids or any(not line.get('group_id') for line in generated):
        return deep   # 旧结构（没有组编号）对不上，原样导出；有编号却一组不剩，是用户删光了，照删
    added_by_platform: dict[str, list[dict[str, Any]]] = {}
    for brief in briefs:
        for line in brief.get('rich') or []:
            if isinstance(line, dict) and line.get('kind') == 'group' and line.get('added'):
                added_by_platform.setdefault(str(brief.get('platform') or ''), []).append(line)
    platforms = []
    manual_index = 0
    for platform in deep.get('platforms') or []:
        rows = []
        for row in platform.get('rows') or []:
            if row.get('detail_only'):
                rows.append(row)
                continue
            line = lines.get(row.get('source_group_id') or row.get('group_id'))
            if line is None:
                continue
            claim = _edited_claim(line)
            columns = dict(row['columns'])
            attribution = [list(p) for p in columns.get('attribution') or []]
            if 'original_claim' in row:
                # Do not replace a synthesized conclusion just because the table was exported.
                changed = (claim != row['original_claim'] or line.get('review_status') != row.get('original_review'))
                if changed and not row.get('filtered'):
                    notes = [p for p in attribution if text_of([p]).startswith('与竞品差距')]
                    attribution = [para(seg(claim, 'bold'))] + notes + _peer_paragraphs(row.get('peer_comparisons'))
                if 'cards' in line and not row.get('policy_context'):
                    subset = [i for i in line.get('items') or [] if i.get('question_id') in row.get('qids', [])]
                    columns['policy'] = _policy_paragraphs(dict(line, **row.get('window',{}), items=subset or [
                        {'question_id': q} for q in row.get('qids') or []]))
            elif attribution:
                attribution[0] = para(seg(claim))
                if 'refs' in line:
                    notes = [p for p in attribution[1:] if text_of([p]).startswith(('与竞品差距', '同题分组观察', '有受访者提及'))]
                    attribution = _attribution_paragraphs(dict(line, claim=claim)) + notes
                    if 'cards' in line:
                        columns['policy'] = _policy_paragraphs(line)
            columns['attribution'] = attribution
            updated = dict(row,columns=columns)
            if 'cards' in line:
                kinds,grade,check = _review_row(line, text_of(columns.get('segment')) not in ('','待补','NA'),
                                                row.get('drilldown_qids'),row.get('verbatims'))
                updated.update(evidence_types=kinds,evidence_grade=grade)
                if row.get('horizon')!='long':
                    updated['next_check'] = check
            if 'sentence_audit' in row:
                if columns != row['columns']:
                    updated.pop('synthesis',None)
                    if row.get('synthesis') and attribution == row['columns']['attribution']:
                        columns['attribution'] = []
                    updated['assessment'] = rules.assess(updated,claim_review.evidence(updated))
                    updated['editor_locked'] = True
                    rules.voice_check([updated])
                claim_review.audit(updated)
            rows.append(updated)
        for line in added_by_platform.get(str(platform.get('platform') or ''), []):
            manual_index += 1
            rows.append(_manual_row(line, str(platform.get('platform') or ''), manual_index))
        updated_platform = {**platform, 'rows': rows}
        platforms.append(_jp_extras(updated_platform) if deep.get('jp_26q3') else updated_platform)
    rules.connect(platforms)
    return {**deep, 'platforms': platforms}


# ---------- 复制到飞书：HTML 表格 ----------

_HTML_STYLE = {
    'bold': 'font-weight:bold', 'up': 'color:#2EA121;font-weight:bold', 'down': 'color:#D83931;font-weight:bold',
    'flat': 'font-weight:bold', 'ref': 'color:#8F959E;font-style:italic', 'link': 'color:#3370FF;font-style:italic',
    'title': 'color:#245BDB;font-weight:bold;text-decoration:underline',
}


def _html_paragraphs(paragraphs: list[list[dict[str, str]]]) -> str:
    out = []
    for paragraph in paragraphs or []:
        runs = []
        for s in paragraph:
            text = html.escape(str(s.get('text') or ''))
            style = _HTML_STYLE.get(s.get('style') or '', '')
            if s.get('url', '').startswith(('http://', 'https://')):
                runs.append(f'<a href="{html.escape(s["url"])}" style="{style}">{text}</a>')
            else:
                runs.append(f'<span style="{style}">{text}</span>' if style else text)
        out.append('<p style="margin:0 0 4px 0">' + ''.join(runs) + '</p>')
    return ''.join(out)


def _html_table(headers: list[str], rows: list[list[str]]) -> str:
    th = ''.join(f'<th style="border:1px solid #D0D5DD;background:#F2F4F7;padding:4px;vertical-align:top">{html.escape(h)}</th>' for h in headers)
    body = ''.join('<tr>' + ''.join(f'<td style="border:1px solid #D0D5DD;padding:4px;vertical-align:top">{cell}</td>' for cell in row) + '</tr>' for row in rows)
    return f'<table style="border-collapse:collapse">{"<tr>" + th + "</tr>"}{body}</table>'


def to_html(deep: dict[str, Any] | None, *, sections: tuple[str, ...] = ('gaps', 'segments', 'client', 'competitors', 'topics', 'structure')) -> str:
    """飞书文档粘贴 HTML 表格会保留表格、颜色和链接。"""
    if not deep:
        return ''
    label = deep.get('country_label') or deep.get('country_code') or ''
    parts = []
    if 'gaps' in sections and deep.get('gap_summary'):
        parts.append(f'<p><b>与头部竞品差距：</b>{html.escape(deep["gap_summary"])}</p>')
    client_platforms = [p for p in deep.get('platforms') or [] if p.get('is_client')]
    other_platforms = [p for p in deep.get('platforms') or [] if not p.get('is_client')]
    headers = ['平台'] + [c['label'] for c in deep.get('columns') or []]
    for key, group, title in (('client', client_platforms, '详细归因'), ('competitors', other_platforms, '竞品详细归因')):
        if key not in sections:
            continue
        for platform in group:
            if 'segments' in sections and platform['segment_changes'].get('items'):
                parts.append(f'<h3>{html.escape(label)} {html.escape(platform["platform"])} 分人群变化</h3>')
                parts.append('<ul>' + ''.join(f'<li>{html.escape(i["text"])}</li>' for i in platform['segment_changes']['items']) + '</ul>')
            if not platform.get('rows') and not platform.get('other_comparisons'):
                continue
            parts.append(f'<h3>{html.escape(label)} {html.escape(platform["platform"])} {title}</h3>')
            jp = bool(deep.get('jp_26q3'))
            hidden = {'case'} if jp else empty_columns([platform])
            visible = [c for c in deep['columns'] if c['key'] not in hidden]
            prefix = [] if jp else ['平台']
            table_rows = module_rows(platform, japan=True) if jp else platform['rows']
            if table_rows:
                parts.append(_html_table(prefix + [c['label'] for c in visible],
                    [([] if jp else [html.escape(platform['platform'])]) +
                     [_html_paragraphs(display_column(row, c['key'])) for c in visible] for row in table_rows]))
            for note in platform.get('scope_notes') or []:
                parts.append(_html_paragraphs([para(seg(note, 'ref'))]))
            for other in platform.get('other_comparisons') or []:
                parts.append(_html_paragraphs([para(seg('与竞品对比 · ' + other['dimension'], 'bold'))] + other['paragraphs']))
    if 'topics' in sections:
        for topic in deep.get('topics') or []:
            parts.append(f'<h3>{html.escape(label)} 专题：{html.escape(topic["dimension"])}</h3>')
            if topic.get('summary'):
                parts.append(f'<p><b>静态问题分析：</b>{html.escape(topic["summary"])}'
                             + (('；' + '；'.join(html.escape(g['text']) for g in topic.get('gaps') or [])) if topic.get('gaps') else '')
                             + '</p>')
            if topic.get('static'):
                if topic.get('base_period') and any(s.get('base') is not None for s in topic['static']):
                    bp = topic['base_period']
                    parts.append(_html_table(
                        ['排名', '平台', '本期均值', '上期均值', '环比 pt', f'长线基期({bp})', '长线 pt'],
                        [[str(s['rank']), html.escape(s['brand']), _fmt(s['curr']), _fmt(s['prev']), _signed(s['gap']),
                          _fmt(s.get('base')), _signed(s.get('long_gap'))] for s in topic['static']],
                    ))
                else:
                    parts.append(_html_table(['排名', '平台', '本期均值', '上期均值', '变化 pt'],
                                             [[str(s['rank']), html.escape(s['brand']), _fmt(s['curr']), _fmt(s['prev']), _signed(s['gap'])] for s in topic['static']]))
            trend = '；'.join(f"{t['brand']} {_signed(t['gap'])}pt" for t in topic.get('trend') or [])
            if topic.get('long_trend'):
                lt_text = '；'.join(f"{t['brand']} {_signed(t['long_gap'])}pt" for t in topic['long_trend'])
                trend = (trend + f'｜长线（较 {topic.get("base_period") or "基期"}）：' + lt_text) if trend else f'长线：{lt_text}'
            if trend:
                parts.append(f'<p><b>动态趋势分析：</b>{html.escape(trend)}</p>')
            for compare in topic.get('drill_compare') or []:
                parts.append(f'<p><b>{html.escape(compare["title"])}（本期提及率 %）</b></p>')
                cbrands = compare.get('brands') or []
                parts.append(_html_table(['原因'] + cbrands,
                                         [[html.escape(r['label'])] + [_fmt(r['values'].get(b)) for b in cbrands] for r in compare.get('rows') or []]))
            rules = topic.get('rules') or {}
            parts.append('<p><b>各平台规则对比</b></p>')
            parts.append(_html_table(['规则'] + list(rules.get('brands') or []), [[html.escape(r)] + [''] * len(rules.get('brands') or []) for r in rules.get('rows') or []]))
    if 'structure' in sections and deep.get('structure'):
        parts.append(f'<h3>{html.escape(label)} 人群结构变化</h3>')
        parts.append('<ul>' + ''.join(f'<li>{html.escape(s["text"])}</li>' for s in deep['structure']) + '</ul>')
    return ''.join(parts)
