"""Client-facing platform summaries assembled from survey changes and matched evidence."""
from collections import defaultdict
from gx_similarity import text_similarity
import json
import re

import kpi_anomaly as kpi


def current_section_title(curr_period: str) -> str:
    """本期小标题：季度数据（或没有期次名）按交付模板写「本季度变化」；
    Pre / Week4、W1 / W2、月份等不是季度的期次写「本期变化」。"""
    key = kpi.kpi_table_reader.period_key(curr_period) if curr_period else None
    if not curr_period or (key and key[0] == 'd' and key[3:4] in (('q',), ())):
        return '本季度变化'
    return '本期变化'
import evidence_rag
import direction_polarity

_DIMENSION_ORDER = (
    '商品质量', '商家质量', '商品丰富度', '搜索与发现', '价格与促销', '内容',
    '物流配送', '售后服务', '支付与安全', '会员权益', '产品功能与支付',
    '信任', '安全感', '相关性', '有用性', '喜爱度', '其他',
)
_SIGN_ORDER = {'up': 0, 'down': 1, 'flat': 2}
# 只有其他市场的新闻才走“海外或行业背景”写法；本地新闻因解释不足被降为背景的不拿来凑依据
_LOCAL_GEO = {'national', 'city', 'single_carrier', 'multi_including_target'}
_PRIMARY_SELLER_QIDS = {'C2_1', 'B1_3', 'B1_4', 'B1_6', 'D1_3', 'D1_5', 'D1_6', 'D1_7'}
_REVIEW_TRUST_QIDS = {'C5_14', 'B5_15', 'B2_11', 'D5_11'}
_SEARCH_DISCOVERY_QIDS = {'C8_4', 'B5_1', 'B5_3', 'B5_9', 'B5_10', 'B5_11', 'D5_1', 'D5_2', 'D5_3', 'D5_6'}
_ORDER_TRACKING_QIDS = {'C8_1', 'B5_4', 'B5_5', 'D5_4'}
_PAYMENT_SAFETY_QIDS = {'C8_2', 'C8_5', 'C8_6', 'C8_7', 'C8_8', 'B5_7', 'B5_17', 'B5_18', 'D7_11'}
_MEMBERSHIP_QIDS = {'C8_3', 'B5_16', 'D5_12'}
_LABEL_NOTE_RE = re.compile(r'\s*[\(（]\s*(?:有|无)\s*(?:photo|说明)\s*[\)）]|\s*^[A-Za-z]{2}\s*做平行\s*[:：]\s*', re.I)


def _signed_number(value):
    """带符号的变化值；四舍五入后是 0（含 -0.0）时不带 +/-，避免持平被着成上升绿色或下降红色。"""
    if round(float(value), 2) == 0:
        return '0'
    return f'{value:+.2f}'.rstrip('0').rstrip('.')


def point(value):
    return _signed_number(value) + ' pt'


HEADLINE_MAX_CHARS = 110


def _short_metric_label(row) -> str:
    """总述句里点名指标时用短说法：有内置中文短名用短名，否则用表里的名字（去掉批注）。"""
    short = kpi.anomaly_country_data.QUESTION_LABELS_ZH.get(str(row.get('question_id') or ''), '')
    return short or _clean_metric_label(row.get('label'))


def _clean_metric_label(label: str) -> str:
    cleaned = kpi.clean_label_qc_notes(_LABEL_NOTE_RE.sub('', str(label or '').strip()))
    return re.sub(r'\s+', ' ', cleaned).strip() or str(label or '').strip()


def _attribution_dimension(row: dict) -> str:
    label = _clean_metric_label(row.get('label') or '')
    qid = str(row.get('question_id') or '').upper()
    # 优先按题目文字语义归类，避免不同国家问卷（C/B/D系列或同题号不同含义，如日本 C8_4 为积分奖励、巴西 C8_4 为搜索便捷）串组
    if label:
        if re.search(r'直播|短视频|视频|内容|创作者|达人|\blive(?:stream(?:ing)?)?\b|video', label, re.I):
            return '内容'
        if re.search(r'搜索|查找|检索|推荐|search|recommend', label, re.I):
            return '搜索与发现'
        if re.search(r'积分|ポイント|point|优惠券|クーポン|折扣|促销|价格|运费|送料|免邮|包邮|划算|实惠', label, re.I):
            return '价格与促销'
        if re.search(r'会员|プライム|prime|membership', label, re.I):
            return '会员权益'
        if re.search(r'商家|卖家|店铺|评论|评价|评级|真实有帮助', label, re.I):
            return '商家质量'
        if re.search(r'支付|信息安全|隐私|安全可靠|payment|security', label, re.I):
            return '支付与安全'
        if re.search(r'退货|退款|售后|客服|取消订单|return|refund', label, re.I):
            return '售后服务'
        if re.search(r'deliver(?:y|ies)|shipping|配送|送达|送货|物流|包裹|置き配|放置|准时|按指示|订单状态|查询订单|order\s*status|tracking', label, re.I):
            return '物流配送'
    if qid in _REVIEW_TRUST_QIDS or qid in _PRIMARY_SELLER_QIDS or qid.startswith('C2_'):
        return '商家质量'
    if qid in _ORDER_TRACKING_QIDS:
        return '物流配送'
    if qid in _SEARCH_DISCOVERY_QIDS:
        return '搜索与发现'
    if qid in _PAYMENT_SAFETY_QIDS:
        return '支付与安全'
    if qid in _MEMBERSHIP_QIDS:
        return '会员权益'
    return row.get('dimension_zh') or row.get('dimension') or '其他'


def _qid_sort_key(row: dict) -> tuple:
    qid = str(row.get('question_id') or '')
    match = re.match(r'^([A-Za-z]+)(\d+)_(\d+)$', qid)
    if match:
        prefix, major, minor = match.group(1).upper(), int(match.group(2)), int(match.group(3))
        # Keep primary key metrics in standard order inside each group
        return (0, prefix, major, minor)
    return (1, qid, 0, 0)


def survey_rows(run, anomalies):
    rows = run.get('kpi_rows') or [item for anomaly in anomalies for item in anomaly.get('items', [])]
    unique = {}
    for row in rows:
        key = (row['brand'], row.get('segment') or kpi.SEGMENT_TOTAL, row['question_id'])
        unique.setdefault(key, row)
    return list(unique.values())


def auto_included_ids(run):
    """不做任何勾选时，报告会自动写入的指标（与 make_sections 的阈值规则完全一致）。"""
    try:
        sections = make_sections({**run, 'cs_focus': [], 'excluded_focus': []}, run.get('anomalies') or [])
    except Exception:
        return set()
    return {f"{r['focus_index']}-{s['horizon']}" for s in sections for changes in s['groups'].values() for r, _ in changes}


def _cs_scope(value):
    """Treat a CS mark as a request, never turn a negative or blank flag into a request."""
    text = str(value or '').strip().casefold()
    if text in {'', '-', '—', '/', 'na', 'n/a', 'nan', '无', '未标注'}:
        return set(), False
    if text in {'0', '0.0', '否', 'no', 'n', 'false', 'skip', '不需要', '无需', '不用', '不选', '忽略', '×'} or re.match(
            r'^(?:请)?(?:不(?:用|必|需要|需|要)?|无需|暂不|不做)(?:再|做|进行)?(?:解释|归因|分析|关注|展开)', text):
        return set(), True
    if re.search(r'长线|长期|同比|全年|long[ -]?term|yoy', text):
        return ({'current', 'long'} if re.search(r'本期|当期|环比|本季|均需|两期|qoq|current', text)
                else {'long'}), False
    return {'current'}, False


def focus_options(run):
    options = []
    auto_ids = auto_included_ids(run)
    for index, row in enumerate(survey_rows(run, run.get('anomalies') or [])):
        has_long = row.get('baseline') is not None
        horizons = ('current', 'long') if has_long else ('current',)
        for horizon in horizons:
            long = horizon == 'long'
            sig = ('未检验' if long or row.get('z') is None else
                   '达到95%显著' if row.get('significant') else '未达95%显著')
            gap_val = round(row['curr'] - row['baseline'], 2) if long else row['gap']
            clean_lbl = _clean_metric_label(row['label'])
            seg_lbl = row.get('segment_label') or row.get('segment') or 'Total'
            feedback_str = row.get('cs_feedback') or ''
            requested, skipped = _cs_scope(feedback_str)
            missing_baseline = not has_long and 'long' in requested
            is_cs = horizon in requested or missing_baseline
            auto = f'{index}-{horizon}' in auto_ids
            is_rec = (auto and not skipped) or is_cs
            verb = '上升了 ' if gap_val > 0 else ('下降了 ' if gap_val < 0 else '持平 ')
            seg_prefix = '' if seg_lbl in {'Total', kpi.SEGMENT_TOTAL} else f'（{seg_lbl}）'
            horizon_prefix = '【长线】' if long else ''
            sentence = f"{horizon_prefix}{row['brand']}{seg_prefix} 的 {clean_lbl} {verb}{point(gap_val)}"
            options.append(dict(id=f'{index}-{horizon}', brand=row['brand'], question=row['question_id'],
                                label=row['label'], clean_label=clean_lbl, dimension=_attribution_dimension(row),
                                segment=seg_lbl, horizon=horizon,
                                prev=row.get('baseline') if long else row.get('prev'), curr=row.get('curr'),
                                gap=gap_val,
                                period=' → '.join(filter(None, [row.get('baseline_period' if long else 'prev_period'), row.get('curr_period')])),
                                significance=sig, feedback=feedback_str,
                                is_cs=is_cs, cs_excluded=skipped, cs_missing_baseline=missing_baseline,
                                auto=auto, recommended=is_rec, sentence=sentence))
    return options


def initial_focus(run):
    return [o['id'] for o in focus_options(run) if o['is_cs'] and o['question'] != kpi.NPS_ID]


_SIMPLIFIED_ONLY_RE = re.compile(r'[风发设运误停仓达约赔退诉签伪仿监质认违发现个推担控骗极滞爆]')
_HAS_CJK_RE = re.compile(r'[\u4e00-\u9fff]')


def _pick_custom_focus_terms(terms: list[str], country_code: str, limit: int = 12) -> list[str]:
    langs = set(kpi.country_languages(country_code))
    allow_cjk = bool(langs & {'zh', 'ja', 'zh-cn', 'zh-tw'})
    preferred: list[str] = []
    secondary: list[str] = []
    for term in terms:
        has_cjk = bool(_HAS_CJK_RE.search(term))
        if has_cjk and not allow_cjk:
            continue
        if has_cjk and 'ja' in langs and 'zh' not in langs:
            if _SIMPLIFIED_ONLY_RE.search(term):
                continue
            if re.search(r'[\u3040-\u30ff台風運遅増減]', term):
                preferred.append(term)
            else:
                secondary.append(term)
        elif not has_cjk:
            preferred.append(term)
        else:
            preferred.append(term)
    picked = list(dict.fromkeys([*preferred, *secondary]))[:limit]
    return picked or list(terms[:limit])


def keyword_plan(run):
    anomalies = run.get('anomalies') or []
    targets = attribution_targets(make_sections(run, anomalies))
    plan = kpi.build_search_keyword_plan([*anomalies, *targets], country_code=run['country_code'], tracked_brands=run.get('brands') or [r['brand'] for r in run.get('kpi_rows', [])])
    custom_note = str(run.get('custom_focus_note') or '').strip()
    if custom_note:
        parsed = evidence_rag.parse_custom_focus_note(custom_note)
        raw_terms = [str(t or '').strip() for t in (parsed.get('expanded_terms') or []) if str(t or '').strip()]
        selected_terms = _pick_custom_focus_terms(raw_terms, run['country_code'], limit=12)
        quoted_terms = []
        for term in selected_terms:
            if ' ' in term and not (term.startswith('"') and term.endswith('"')):
                quoted_terms.append(f'"{term}"')
            else:
                quoted_terms.append(term)
        if quoted_terms:
            block_str = '(' + ' OR '.join(quoted_terms) + ')'
            custom_block = {
                'label': 'anomaly_custom_focus',
                'direction': (parsed.get('directions') or ['logistics'])[0],
                'direction_label': '特别核对',
                'language': 'multi',
                'block': block_str,
                'anomaly_ids': [],
                'brands': list(plan.get('platforms') or []),
            }
            plan['blocks'] = [*(plan.get('blocks') or []), custom_block]
            prev_text = str(plan.get('keyword_text') or '').strip()
            plan['keyword_text'] = f"{prev_text}\nanomaly_custom_focus: {block_str}".strip()
    return plan


def _trend_word(value):
    return '增长' if value > 0 else '下降' if value < 0 else '持平'


def _metric_item_text(row, gap, is_long):
    label = _clean_metric_label(row.get('label', ''))
    if is_long:
        curr_gap = row.get('gap', 0)
        return f"{label}(本期{_trend_word(curr_gap)}{point(curr_gap)}，双期{_trend_word(gap)}{point(gap)})"
    return f"{label}({point(gap)})"


def _signed(value):
    value = round(float(value), 2)
    return 'up' if value > 0 else 'down' if value < 0 else 'flat'


def _metric_segments(row, gap, is_long):
    """和 _metric_item_text 文字完全一致，只是拆成带样式的片段：指标名加粗，数值按升降着色。"""
    label = _clean_metric_label(row.get('label', ''))
    if is_long:
        curr_gap = row.get('gap', 0)
        return [{'text': label, 'style': 'bold'}, {'text': f'(本期{_trend_word(curr_gap)}'},
                {'text': point(curr_gap), 'style': _signed(curr_gap)}, {'text': f'，双期{_trend_word(gap)}'},
                {'text': point(gap), 'style': _signed(gap)}, {'text': ')'}]
    return [{'text': label, 'style': 'bold'}, {'text': '('}, {'text': point(gap), 'style': _signed(gap)}, {'text': ')'}]


_PT_RE = re.compile(r'[+\-−]\s?\d+(?:\.\d+)?\s?pt', re.I)


def _headline_segments(text):
    """总述句整句加粗，其中的“+2.2pt”按升降着色。"""
    segments, position = [], 0
    for match in _PT_RE.finditer(text):
        if match.start() > position:
            segments.append({'text': text[position:match.start()], 'style': 'bold'})
        segments.append({'text': match.group(), 'style': 'up' if match.group().startswith('+') else 'down'})
        position = match.end()
    if position < len(text):
        segments.append({'text': text[position:], 'style': 'bold'})
    return segments


def source_tag(tier):
    """交付稿里的来源标签：官方（政府、平台、协会）、媒体、其他来源只写“链接”。"""
    return '官方' if tier in {'A', 'B'} else '链接' if tier == 'D' else '媒体'


def make_sections(run, anomalies):
    raw_threshold = float((run.get('settings') or {}).get('min_gap', 1))
    by_scope = defaultdict(list)
    selected = set(run.get('cs_focus', []))
    excluded = set(run.get('excluded_focus', [])) - selected
    for index, original in enumerate(survey_rows(run, run.get('anomalies') or anomalies)):
        row = dict(original, focus_index=index)
        by_scope[row['brand'], row.get('segment') or kpi.SEGMENT_TOTAL].append(row)
    scope_items = list(by_scope.items())
    scope_items.sort(key=lambda entry: (
        entry[0][1] != kpi.SEGMENT_TOTAL,
        0 if entry[0][0] in {'TikTok Shop', 'TTS', 'TikTok'} else 1,
    ))
    sections = []
    for (brand, segment), rows in scope_items:
        for horizon in ('current', 'long'):
            eligible = [r for r in rows if horizon == 'current' or r.get('baseline') is not None]
            if not eligible:
                continue
            has_selected = any(f"{r['focus_index']}-{horizon}" in selected for r in eligible)
            if segment != kpi.SEGMENT_TOTAL and not has_selected:
                continue
            metric_count = sum(1 for r in eligible if r['question_id'] != kpi.NPS_ID)
            if metric_count >= 20 and raw_threshold <= 2.0:
                eff_threshold = max(raw_threshold, 2.5 if horizon == 'long' else 2.0)
            else:
                eff_threshold = raw_threshold
            first = eligible[0]
            base_key = 'baseline_period' if horizon == 'long' else 'prev_period'
            base_period = first.get(base_key) or ''
            curr_period = first.get('curr_period') or ''
            period = ' → '.join(filter(None, [base_period, curr_period]))
            title = '长线看' if horizon == 'long' else current_section_title(curr_period)
            groups = defaultdict(list)
            nps = None
            nps_current = None
            for r in eligible:
                gap = round(r['curr'] - r['baseline'], 2) if horizon == 'long' else r['gap']
                focus = f"{r['focus_index']}-{horizon}" in selected
                if r['question_id'] == kpi.NPS_ID:
                    nps = gap
                    nps_current = r.get('gap')
                if segment != kpi.SEGMENT_TOTAL and not focus:
                    continue
                if not focus and f"{r['focus_index']}-{horizon}" in excluded and r['question_id'] != kpi.NPS_ID:
                    continue
                passes_long_pair = (
                    horizon == 'long'
                    and eff_threshold >= 2.5
                    and abs(r.get('gap', 0)) >= 2.0
                    and abs(gap) >= 2.0
                )
                if focus or (r['question_id'] != kpi.NPS_ID and (abs(gap) >= eff_threshold or passes_long_pair) and gap):
                    sign = 'up' if gap > 0 else 'down' if gap < 0 else 'flat'
                    dimension = _attribution_dimension(r)
                    groups[(dimension, sign, r['question_id'] if focus else '')].append((r, gap))
            # 商家质量组由评价真实性(C5_14/B5_15)触发时，若主指标“商家正规可信”(C2_1)同向变动>=1.6pt则一并纳入
            for sign in ('up', 'down'):
                seller_key = ('商家质量', sign, '')
                if seller_key in groups:
                    existing_qids = {r['question_id'] for r, _ in groups[seller_key]}
                    for r in eligible:
                        if f"{r['focus_index']}-{horizon}" in excluded:
                            continue
                        if r['question_id'] in _PRIMARY_SELLER_QIDS and r['question_id'] not in existing_qids:
                            gap = round(r['curr'] - r['baseline'], 2) if horizon == 'long' else r['gap']
                            row_sign = 'up' if gap > 0 else 'down' if gap < 0 else 'flat'
                            if row_sign == sign and abs(gap) >= max(1.6, eff_threshold * 0.8):
                                groups[seller_key].insert(0, (r, gap))
            for key in list(groups):
                groups[key].sort(key=lambda pair: _qid_sort_key(pair[0]))
            if not groups and nps is None:
                continue
            sections.append(dict(brand=brand, segment=segment, horizon=horizon, period=period,
                                 base_period=base_period, curr_period=curr_period, title=title,
                                 nps=nps, nps_current=nps_current, groups=groups))
    return sections


def _group_sort_key(entry):
    (dimension, sign, focus_qid), _ = entry
    dim_idx = _DIMENSION_ORDER.index(dimension) if dimension in _DIMENSION_ORDER else len(_DIMENSION_ORDER)
    return (bool(focus_qid), _SIGN_ORDER.get(sign, 9), dim_idx, dimension)


def attribution_targets(sections):
    targets = []
    for section in sections:
        section['targets'] = []
        for (dimension, sign, focus_qid), changes in sorted(section['groups'].items(), key=_group_sort_key):
            movement = {'up': '上升', 'down': '下降', 'flat': '持平'}[sign]
            aid = f'P{len(targets) + 1:04d}'
            items = []
            for r, gap in changes:
                items.append(dict(r, prev=r['baseline'] if section['horizon'] == 'long' else r['prev'], gap=gap))
            directions = list(dict.fromkeys(d for row in items for d in kpi.question_directions(row['question_id'], row.get('dimension', ''))))
            targets.append(dict(anomaly_id=aid, type='平台归因', metric_dimension=dimension, brands=[section['brand']], items=items,
                                title=f"{section['brand']} {section['title']} {section['period']} {('CS指定 ' + items[0]['label']) if focus_qid else dimension}{movement}",
                                directions=directions, direction_labels=[kpi.DIRECTIONS[d]['label'] for d in directions]))
            section['targets'].append((aid, sign, changes, bool(focus_qid)))
    return targets


_SEGMENT_BY_LABEL = {label: code for code, label in kpi.SEGMENT_LABELS.items()}


def _quote_segment(text):
    """原声里的人群：全体 / Total、页面上的中文写法（近 3 个月发起过售后）、发起 / 未发起都认。"""
    text = str(text or '').strip()
    if not text:
        return kpi.SEGMENT_TOTAL
    if text in _SEGMENT_BY_LABEL:
        return _SEGMENT_BY_LABEL[text]
    compact = re.sub(r'\s+', '', text)
    for label, code in _SEGMENT_BY_LABEL.items():
        if re.sub(r'\s+', '', label) == compact:
            return code
    normalized = kpi.normalize_segment(text)
    if normalized != text:
        return normalized
    if re.search(r'initiate|发起', text, re.I):
        return 'P3M Not Initiate' if re.search(r'not|未|没', text, re.I) else 'P3M Initiate'
    return text


def parse_quotes(text, rows):
    """A quote is scoped to one platform, survey item and segment, entered by the researcher.

    平台名按表里的写法对：两期单品牌表里写的是 TikTok，原声里写 TikTok / TTS / TikTok Shop 都算同一个平台。"""
    known = {(r['brand'], r['question_id'], r.get('segment') or kpi.SEGMENT_TOTAL) for r in rows}
    brand_by_canonical = {}
    for r in rows:
        brand_by_canonical.setdefault(kpi.canonical_brand(r['brand']), r['brand'])
    result = defaultdict(list)
    for i, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        fields = [s.strip() for s in line.split('\t')]
        if not 3 <= len(fields) <= 7:
            raise ValueError(f'用户原声第 {i} 行格式有误，请使用制表符分隔平台、题号、原话和可选列。')
        brand, qid, original, translated, profile, segment, period = fields + [''] * (7 - len(fields))
        brand = brand_by_canonical.get(kpi.canonical_brand(brand), kpi.canonical_brand(brand))
        qid = kpi.normalize_question_id(qid) or qid
        key = brand, qid, _quote_segment(segment)
        if not original:
            raise ValueError(f'用户原声第 {i} 行缺少原话。')
        if key not in known:
            raise ValueError(f'用户原声第 {i} 行的平台「{fields[0]}」、题号「{fields[1]}」、人群「{segment or "全体"}」在 KPI 表里找不到对应的一行。')
        if '——' in original + translated:
            # 原话或译文里已经带了“——某某用户，画像”的署名，不再重复追加
            quote = f'{original}{translated}'
        else:
            author = f'——{brand}用户' + (f'，{profile}' if profile else '')
            quote = f'{original}{translated}{author}' if translated else f'{original} {author}'
        if period not in {'', '本期', '长线'}:
            raise ValueError(f'用户原声第 {i} 行的比较口径应填“本期”或“长线”。')
        quote_key = (*key, 'long' if period == '长线' else 'current')
        if quote not in result[quote_key]:
            result[quote_key].append(quote)
    return result


_FACT_NUMBER_RE = re.compile(r'(\d+(?:\.\d+)?)\s*(万日元|亿日元|日元|万|亿|%|％|小时|分钟|件|倍|个|家|人)')
_FACT_LATIN_RE = re.compile(r'[A-Za-z][A-Za-z0-9]{2,}')
_FACT_LATIN_COMMON = {'tiktok', 'shop', 'japan', 'live', 'amazon', 'rakuten', 'ichiba', 'shein', 'temu', 'mercado',
                      'libre', 'shopee', 'local', 'the', 'and'}


def _facts_conflict(a, b):
    """两句关键事实写的是不同的具体对象：同一单位的数字不同（600万日元/1000万日元），或各自点名了对方没有的商品、品牌。"""
    nums_a, nums_b = defaultdict(set), defaultdict(set)
    for value, unit in _FACT_NUMBER_RE.findall(a):
        nums_a[unit].add(value)
    for value, unit in _FACT_NUMBER_RE.findall(b):
        nums_b[unit].add(value)
    if any(nums_a[unit] and nums_b[unit] and not nums_a[unit] & nums_b[unit] for unit in set(nums_a) & set(nums_b)):
        return True
    latin_a = {w.lower() for w in _FACT_LATIN_RE.findall(a)} - _FACT_LATIN_COMMON
    latin_b = {w.lower() for w in _FACT_LATIN_RE.findall(b)} - _FACT_LATIN_COMMON
    return bool(latin_a - latin_b) and bool(latin_b - latin_a)


def _bigram_overlap(x, y):
    x, y = re.sub(r'\W+', '', str(x or '')).lower(), re.sub(r'\W+', '', str(y or '')).lower()
    grams_x, grams_y = {x[i:i + 2] for i in range(len(x) - 1)}, {y[i:i + 2] for i in range(len(y) - 1)}
    return len(grams_x & grams_y) / min(len(grams_x), len(grams_y)) if grams_x and grams_y else 0.0


def same_event(a, b):
    """两张证据卡是不是同一件事的不同报道（同一天且关键事实相近，或关键事实/标题高度相近）。
    关键事实里数字或点名的商品不同的，是同一类活动的不同场次，不合并。"""
    def ratio(x, y):
        x, y = re.sub(r'\W+', '', str(x or '')).lower(), re.sub(r'\W+', '', str(y or '')).lower()
        return text_similarity(x, y) if x and y else 0.0
    fact_a, fact_b = str(a.get('key_fact') or ''), str(b.get('key_fact') or '')
    if fact_a and fact_b and _facts_conflict(fact_a, fact_b):
        return False
    day_a, day_b = a.get('event_date') or a.get('published_at'), b.get('event_date') or b.get('published_at')
    fact_ratio = ratio(fact_a, fact_b)
    if day_a and day_a == day_b and fact_ratio >= 0.45:
        return True
    if fact_ratio >= 0.55:
        return True
    # 各家媒体措辞不同、语序不同时，按共有的字词片段判断（如“大阪…第二个退货仓”）
    if fact_ratio >= 0.4 and _bigram_overlap(fact_a, fact_b) >= 0.42:
        return True
    return ratio(a.get('title'), b.get('title')) >= 0.6


# 每个归因维度的主题词：直接证据的关键事实或标题里至少要出现一个，才算写到了这个指标
_DIMENSION_TOPIC_TERMS = {
    '内容': r'直播|短视频|视频|(?<![a-z])LIVE(?![a-z])|ライブ|配信|创作者|クリエイター|达人|主播|网红|内容|种草|带货|发现式|推荐|购物助手|个人购物助理|AI\s*助手|AI\s*摘要|商品摘要|导购|比价|探索新?(?:产品|品牌|商品)|买手|测评|榜单|Alexa|Rufus|livestream|short\s*video|creator|influencer|en direct|en vivo|ao vivo|라이브|숏폼|ไลฟ์|canlı yayın',
    '商品丰富度': r'丰富|品类|种类|选品|上新|新品|目录|SKU|\d+.*种?产品|官方店|官方旗舰|品牌(?:入驻|开设|合作|矩阵)|自有.*品牌|下架商品|商品下架|清退商品|目录缩减|禁售商品|assortment|catalog|variety|sortiment|gamma|asortyment|ürün yelpazesi|품목|상품군|สินค้า|รายการ|variasi|produk baru|đa dạng',
    '价格与促销': r'折扣|优惠|促销|积分|ポイント|セール|SALE|福袋|返还|返现|优惠券|代金券|券|黑五|黒五|大促|低价|极低售价|价格|降价|涨价|提价|包邮|免邮|免运费|运费|小包税|进口税|免税|关税|满减|立减|补贴|半价|[一二三四五六七八九]折|划算|早割|感谢祭|感謝祭|Prime Day|Hot Sale|Buen Fin|分期免息|descuent|cup[oó]n|envíos? (?:gratis|sin costo)|arancel|impuest|aduan|tarifa|livraison gratuite|prix|réduction|solde|kostenloser Versand|Rabatt|Gutschein|Zoll|scont[io]|spedizione gratuita|prezz|dazi|korting|gratis verzending|invoerrechten|rabat|kupon|darmowa dostawa|cło|indirim|ücretsiz kargo|gümrük|할인|무료배송|관세|쿠폰|ส่งฟรี|ค่าส่ง|ส่วนลด|โปรโมชั่น|ภาษี|gratis ongkir|ongkir|diskon|promo|giảm giá|miễn phí vận chuyển|thuế|diskaun|cukai',
    '物流配送': r'配送|送达|送货|到货|收货|发货|派送|寄递|转运|揽件|时效|物流|快递|包裹|仓|置き配|配達|発送|誤配|误配|盗难|延误|延迟|遅延|揽派|揽收|停运|停派|承运|分拣|自提|罢工|ストライキ|strike|grève|mouvement social|ヤマト|佐川|郵便|顺丰|菜鸟|中通|圆通|韵达|申通|极兔|次日达|当日达|数小时达|清晨达|宅配|运力|投递|无人机|无人配送|無人配送|自动配送|自動配送|履约|追踪|订单状态|查询订单|Full仓|Turbo配送|delivery|deliveries|shipping|parcel|warehouse|fulfillment|tracking|Royal Mail|USPS|AusPost|Australia Post|SingPost|Pos Laju|LBC|Estafeta|Correos|La Poste|Chronopost|Colissimo|DHL|PostNL|InPost|Poczta Polska|Poste Italiane|Yurtiçi Kargo|Aras Kargo|CJ대한통운|Giao Hàng|Kerry|Flash Express|JNE|almac[eé]n|entreg|env[ií]|distribuci[oó]n|cedis|logístic|retras|demor|paquetería|repart|Correios|atras|encomend|grev|livrais|entrep[oô]t|retard|colis|Liefer|Versand|Paket|consegn|spedizion|ritard|pacc|magazzin|bezorg|verzend|vertrag|pakket|dostaw|paczkomat|paczk|opóźnien|teslimat|kargo|gecik|배송|택배|물류|지연|새벽배송|쿠팡|ส่งด่วน|ส่งเร็ว|จัดส่ง|คลัง|ขนส่ง|ล่าช้า|พัสดุ|pengiriman|ekspedisi|gudang|kirim|terlambat|giao hàng|vận chuyển|chậm|penghantaran|bungkusan|kelewatan',
    '售后服务': r'退货|退款|换货|仅退款|售后|客服|维权|理赔|赔付|纠纷|争议|消费者权益|买家保护|买家保障|消费者保护|交易保障|售后保障|返品|返金|投诉|取消|return|refund|customer service|chatbot|buyer protection|consumer protection|reembols|devoluci[oó]n|devoluç[aã]o|atención|atendimento|garantía|queja|Profeco|Procon|remboursement|retour|service client|protection\s+(?:des\s+)?acheteurs?|Rückgabe|Erstattung|Retoure|Kundenservice|rimbors|res[io]|assistenza clienti|terugbetal|retour|klantenservice|zwrot|reklamac|obsługa klienta|iade|müşteri hizmetleri|반품|환불|고객센터|교환|คืนสินค้า|คืนเงิน|บริการลูกค้า|retur|pengembalian dana|layanan pelanggan|trả hàng|hoàn tiền|chăm sóc khách hàng|pemulangan|bayaran balik|khidmat pelanggan',
    '商品质量': r'质量|品质|正品|真伪|翻新|残次|破损|超标|违禁|抽检|下架|伪劣|有害|检出|安全|危险|危険|假货|仿冒|召回|不良|货描|描述|标准|品控|合规|检测|检验|甲醛|工厂|quality|counterfeit|recall|defect|calidad|falso|falsificad|qualidade|contrefaçon|rappel|qualité|Fälschung|Rückruf|Qualität|contraffazion|richiamo|qualità|namaak|kwaliteit|podróbk|jakość|sahte|taklit|kalite|가품|유해물질|품질|리콜|hàng giả|chất lượng|ของปลอม|คุณภาพ|barang palsu|kualiti|tiruan',
    '商家质量': r'商家|卖家|店铺|评价|评论|评级|认证|出店|违规|联系客服|联系卖家|客服响应|售后响应|卖家支持|商家治理|店铺审核|高风险卖家|打击被盗|假冒卖家|seller|merchant|store|review|rating|vendedor|loja|vendeur|Händler|Verkäufer|venditor|verkoper|sprzedawc|satıcı|판매자|입점|ร้านค้า|ผู้ขาย|người bán|penjual|peniaga',
    '搜索与发现': r'搜索|检索|查找|推荐|发现|算法|个性化|精准|(?<![a-z])AI(?![a-z])|ChatGPT|search|recommendation|discover|algorithm|búsqueda|recherche|Suche|ricerca|zoek|wyszuk|arama|검색|추천|ค้นหา|pencarian|tìm kiếm',
    '支付与安全': r'支付|决済|结算|付款|分期|信用卡|交易安全|账户安全|资金安全|账号安全|信息安全|诈骗|詐欺|欺诈|盗号|钓鱼|假冒|冒充|个人信息|隐私|盗刷|钱包|泄露|payment|digital security|account security|transaction security|privacy|fraud|scam|breach|fraude|estafa|golpe|phishing|pago|pagamento|tarjeta|Mercado Pago|(?<![a-z])Pix(?![a-z])|OXXO|sécurité|paiement|arnaque|Zahlung|Sicherheit|Betrug|sicurezza|frode|truffa|betaling|veiligheid|oplichting|płatnoś|oszustw|bezpieczeństwo|ödeme|güvenlik|dolandırıcılık|결제|보안|사기|개인정보|การชำระเงิน|ความปลอดภัย|pembayaran|keamanan|penipuan|thanh toán|bảo mật|lừa đảo|keselamatan',
    '会员权益': r'会员|Prime|プライム|权益|membership|abonnement|Mitgliedschaft|suscripción|assinatura|abbonamento|Meli\+|WOW\+?|subskrypcja|üyelik|멤버십|hội viên|langganan|สมาชิก',
    '产品功能与支付': r'功能|界面|体验|下单|结账|搜索|推荐|订单状态|追踪|支付|(?<![a-z])app(?![a-z])|checkout|feature|tracking|interface',
}


# 指标本身更具体时（如“直播商品介绍可信”），主题词按指标文字取，而不只看所属维度
_LABEL_TOPIC_TERMS = (
    (r'可信|真实|信任|放心', r'可信|信任|真实|虚假|夸大|误导|造假|偽|やらせ|(?<![a-z])AI(?![a-z])|自动|违规|监管|处罚|投诉|炎上|质疑|曝|透明'),
)
_PLATFORM_LATIN_EDGE = r'a-z0-9\u00c0-\u024f\u1e00-\u1eff'
_PLATFORM_ALIASES = {
    'amazon': ('amazon', '亚马逊', 'アマゾン', '아마존'),
    'rakuten': ('rakuten', '楽天', '乐天'),
    'shein': ('shein', '希音', 'シーイン', '쉬인'),
    'temu': ('temu', '테무'),
    'tiktok': ('tiktok', 'ティックトック', '틱톡', 'ติ๊กต็อก'),
    'qoo10': ('qoo10',),
    'yahoo': ('yahoo', 'ヤフー', '雅虎'),
    'mercari': ('mercari', 'メルカリ', '煤炉'),
    'shopee': ('shopee', '虾皮', 'ช้อปปี้'),
    'mercado': ('mercado libre', 'mercadolibre', 'mercado livre'),
    'lazada': ('lazada', '来赞达', 'ลาซาด้า'),
    'tokopedia': ('tokopedia',),
    'blibli': ('blibli',),
    'bukalapak': ('bukalapak',),
    'tiki': ('tiki.vn', 'tiki'),
    'sendo': ('sendo.vn', 'sendo'),
    'coupang': ('coupang', '쿠팡', '酷澎'),
    'naver': ('naver shopping', 'naver', '네이버'),
    'gmarket': ('gmarket', 'g마켓', '지마켓'),
    '11st': ('11st', '11번가'),
    'cdiscount': ('cdiscount',),
    'fnac': ('fnac', 'darty'),
    'vinted': ('vinted',),
    'zalando': ('zalando',),
    'otto': ('otto',),
    'mediamarkt': ('mediamarkt', 'media markt', 'saturn'),
    'allegro': ('allegro',),
    'empik': ('empik',),
    'olx': ('olx',),
    'bol': ('bol.com', 'bol'),
    'coolblue': ('coolblue',),
    'marktplaats': ('marktplaats',),
    'trendyol': ('trendyol',),
    'hepsiburada': ('hepsiburada',),
    'n11': ('n11',),
    'ciceksepeti': ('çiçeksepeti', 'ciceksepeti'),
    'walmart': ('walmart', '沃尔玛'),
    'target': ('target.com', 'target corp', 'target circle'),
    'ebay': ('ebay',),
    'argos': ('argos',),
    'currys': ('currys',),
    'whatnot': ('whatnot',),
    'kmart': ('kmart',),
    'jbhifi': ('jb hi-fi', 'jb hifi'),
    'magalu': ('magazine luiza', 'magalu'),
    'aliexpress': ('aliexpress', '速卖通', '알리익스프레스'),
    'taobao': ('taobao', '淘宝', '淘寶'),
    'tmall': ('tmall', '天猫'),
    'jd': ('jd.com', '京东', '京東', 'jd'),
    'pinduoduo': ('pinduoduo', '拼多多'),
    'douyin': ('douyin', '抖音'),
    'xiaohongshu': ('xiaohongshu', '小红书', 'rednote'),
    'instagram': ('instagram', 'インスタグラム', '인스타그램'),
    'facebook': ('facebook shop', 'facebook'),
}


def _platform_keys(text):
    raw = str(text or '')
    lowered = raw.lower()
    keys = set()
    for key, names in _PLATFORM_ALIASES.items():
        if key == 'target':
            if re.search(r'(?<![A-Za-z0-9])Target(?![A-Za-z0-9])', raw) or any(n in lowered for n in names):
                keys.add('target')
            continue
        for name in names:
            if name.isascii():
                if re.search(rf'(?<![{_PLATFORM_LATIN_EDGE}]){re.escape(name)}(?![{_PLATFORM_LATIN_EDGE}])', lowered):
                    keys.add(key)
                    break
            elif name in lowered:
                keys.add(key)
                break
    return keys


def on_topic(card, dimension, labels=(), brand=''):
    """关键事实是否写到了这个指标的主题。事实里同时写到别的平台时，主题要落在写本平台（或没点名平台）的分句里，
    避免“Rakuten强化AI客服，Amazon强调物流投入”被当成 Rakuten 的物流证据。"""
    label_patterns = [
        topic for label_re, topic in _LABEL_TOPIC_TERMS
        if labels and all(re.search(label_re, str(l)) for l in labels)
    ]
    if dimension == '搜索与发现' and labels and all(
        re.search(r'搜索|查找|检索|search', str(label), re.I) for label in labels
    ):
        # 搜索题要求事实提到查找商品；推荐流、直播热度和生成的机制说明不能代替。
        label_patterns = [r'搜索|搜尋|检索|検索|查找|搜寻|搜商品|找商品|找货|(?<![a-z])search(?:es|ing|ed)?(?![a-z])|b[uú]squeda|busca(?:r|dor)?\b|pesquisa|recherche|suche|ricerca|zoek|wyszuk|arama|검색|ค้นหา|pencarian|tìm kiếm']
    patterns = list(label_patterns)
    if not patterns and _DIMENSION_TOPIC_TERMS.get(dimension):
        patterns = [_DIMENSION_TOPIC_TERMS[dimension]]
    if not patterns:
        return True
    pattern = '|'.join(f'(?:{p})' for p in patterns)
    fact = str(card.get('key_fact') or '')
    own = _platform_keys(brand)
    if own and _platform_keys(fact) - own:
        if not (_platform_keys(fact) & own):
            return False
        for clause in re.split(r'[，,；;。]', fact):
            named = _platform_keys(clause)
            if re.search(pattern, clause, re.I) and (not named or named & own):
                return True
        return False
    metric_score = ((card.get('scores') or {}).get('metric') or 0) if isinstance(card.get('scores'), dict) else 0
    search_text = f"{fact} {card.get('title', '')}"
    if not label_patterns and metric_score >= 2 and card.get('news_detail'):
        search_text = f"{search_text} {card.get('news_detail', '')}"
    return bool(re.search(pattern, search_text, re.I))


def drop_off_topic(cards, dimension, labels=(), brand=''):
    """直接证据和相反证据都必须写到该指标主题（如“商家关闭自营站转向平台”不能放在促销组里，
    “税关查危险物品”不能解释价格竞争力）。都没写到时，该组按“暂缺材料、待核实”写。"""
    return [c for c in cards if c.get('role') not in {'main', 'support', 'contradict'}
            or on_topic(c, dimension, labels, brand)]


def _numbered_sources(sources):
    """同一条依据有多个同类来源时编号（媒体1 媒体2），读的人能分清是几篇报道。"""
    counts = defaultdict(int)
    for tag, _ in sources:
        counts[tag] += 1
    seen = defaultdict(int)
    labelled = []
    for tag, url in sources:
        seen[tag] += 1
        labelled.append((f'{tag}{seen[tag]}' if counts[tag] > 1 else tag, url))
    return labelled


_SHOP_NOTICE_CARD_RE = re.compile(
    r'(?:^|\n|[｜|]\s*)(?!(?:楽天市場|楽天グループ|楽天公式|Yahoo|Amazon)\b)[^\s｜|\-\n][^\n｜|]{0,28}?\s+-\s+(?:[^\n｜|]|-(?!\s+楽天市場)){2,80}\s+-\s+楽天市場'
    r'|\S+楽天市場店|\S+Yahoo!ショップ'
    r'|楽天市場店铺|楽天市場(?:内の|の)[「『](?!楽天|スーパー|お買い物|最強)[^」』]{1,32}[」』]|Shopのお知らせ|商店公告'
    r'|(?:乐天市场|楽天市場|亚马逊|Amazon|Shopee|Lazada|TikTok\s*Shop|Mercado\s*Libre).{0,6}(?:内|上|平台)?(?:的)?(?:某|一家|个别|单一|入驻|第三方)?(?:店铺|商家|卖家|网店|商店)(?:[「“][^」”]{1,28}[」”])?(?:公告|通知|表示|称|发布|提示)'
    r'|(?:个别|单一)(?:第三方|入驻)?(?:店铺|商家|卖家)(?:公告|通知|发货|调休)'
)


def _is_shop_only_notice_card(card):
    """Identify third-party single-store notices that cannot establish platform-wide KPI shifts."""
    reason = str((card or {}).get('role_reason') or '')
    if '个别第三方店铺' in reason or '单一店铺' in reason:
        return True
    text = f"{(card or {}).get('title') or ''}\n{(card or {}).get('key_fact') or ''}"
    return bool(_SHOP_NOTICE_CARD_RE.search(text))


def _clean_open_questions(card):
    """Normalize card['open_questions'] whether stored as a string or sequence."""
    raw = (card or {}).get('open_questions')
    if isinstance(raw, str):
        return [s.strip().rstrip('。；; ') for s in re.split(r'[；;\n]+', raw) if s.strip()]
    if isinstance(raw, (list, tuple)):
        return [str(x).strip().rstrip('。；; ') for x in raw if str(x).strip()]
    return []


def _card_proof_note(card):
    """Explain why an evidence card helps or why it alone cannot prove platform-wide KPI movement."""
    role = str((card or {}).get('role') or '')
    reason = str((card or {}).get('role_reason') or '').strip().rstrip('。；; ')
    oq = _clean_open_questions(card)
    oq_text = '；'.join(oq[:2])
    if role == 'main':
        tail = f'仍需核：{oq_text}' if oq_text else '仍需结合平台官方覆盖范围、时间窗口与调研走势交叉印证'
        return f'可作主证据（{reason or "直接涉及目标平台与本维度"}）；{tail}'
    if role == 'support':
        tail = f'待核：{oq_text}' if oq_text else '不能单独证明平台整体变动幅度'
        return f'可作辅助支撑（{reason or "可佐证部分成因"}）；{tail}'
    if role == 'contradict':
        tail = oq_text if oq_text else (reason or '需核查事件发生时间窗口、适用地域与人群范围是否一致')
        return f'方向提示冲突：报道态势与问卷变化相反；{tail}'
    if bool((card or {}).get('_is_macro_clue')) or any(k in reason for k in ('宏观动态', '未提及目标平台')):
        tail = f'待核：{oq_text}' if oq_text else '需确认目标平台订单是否集中经由该承运商或受同类因素波及'
        return f'仅行业/承运商线索（不能单独归因平台）：报道未直接点名目标平台；{tail}'
    if _is_shop_only_notice_card(card):
        tail = oq_text if oq_text else '单一入驻店铺公告样本过窄，除非平台整体公告或大量店铺同现，否则无法外推全平台表现'
        return f'不能单独证明平台整体（个别店铺公告）：{tail}'
    tail = f'待补：{oq_text}' if oq_text else '缺少明确的平台归属、影响范围或发生时间，暂不直接写入主归因'
    return f'待核对（{reason or "证据链路尚不完整"}）；{tail}'


# 纯文本（复制到飞书的文字版、Excel）里每条总述 / 归因前的圆点，和网页、Word 的圆点列表一致
BULLET = '• '


def rich_line_text(line):
    """一行 rich（title / headline / group）对应的纯文本：小标题原样，其余前面加圆点。"""
    text = ''.join(str(seg.get('text') or '') for seg in (line.get('segments') or []))
    return text if line.get('kind') == 'title' else BULLET + text


def brief_text(rich):
    """整个平台的纯文本归因，每条单独一行。"""
    return '\n'.join(rich_line_text(line) for line in rich or [])


def compose(sections, cards, quotes, claims=None, headlines=None):
    """拼出每个平台的归因。claims / headlines 是模型写的归因句和总述句（按组编号、段落序号），没有时用规则写法。"""
    by_target = defaultdict(list)
    for card in cards:
        by_target[card['anomaly_id']].append(card)
    platforms = defaultdict(list)
    # 按交付模板，“✅本季度变化”“✅长线看”两个小标题始终保留（只有本期一种口径时也写“✅本季度变化”）
    for section_index, section in enumerate(sections):
        brand, segment = section['brand'], section['segment']
        long = section['horizon'] == 'long'
        scope = '' if segment == kpi.SEGMENT_TOTAL else f'（{kpi.SEGMENT_LABELS.get(segment, segment)}）'
        lines = [f"✅{section['title']}{scope}"]
        up_raw = [dim for (dim, sign, focus), _ in sorted(section['groups'].items(), key=_group_sort_key) if not focus and sign == 'up']
        down_raw = [dim for (dim, sign, focus), _ in sorted(section['groups'].items(), key=_group_sort_key) if not focus and sign == 'down']
        up_dims = list(dict.fromkeys(up_raw))
        down_dims = list(dict.fromkeys(down_raw))
        overlap = set(up_dims) & set(down_dims)
        if overlap:
            for dim in overlap:
                up_changes = section['groups'].get((dim, 'up', ''), [])
                down_changes = section['groups'].get((dim, 'down', ''), [])
                up_alt = '、'.join(dict.fromkeys(_short_metric_label(r) for r, _ in up_changes[:2])) if up_changes else ''
                down_alt = '、'.join(dict.fromkeys(_short_metric_label(r) for r, _ in down_changes[:2])) if down_changes else ''
                if up_alt:
                    up_dims = [up_alt if d == dim else d for d in up_dims]
                if down_alt:
                    down_dims = [down_alt if d == dim else d for d in down_dims]
            up_dims = list(dict.fromkeys(up_dims))
            down_dims = list(dict.fromkeys(down_dims))
        headline = []
        if section['nps'] is not None:
            gap = section['nps']
            nps_pt = _nps_text(gap)
            flat = round(float(gap), 2) == 0
            if long:
                base_p = section.get('base_period') or (section['period'].split('→')[0].strip() if '→' in section.get('period', '') else '')
                prefix_p = f'与{base_p}相比，' if base_p else ''
                headline.append(f'{prefix_p}{brand} NPS' + ('持平' if flat else ('提升' if gap > 0 else '下降') + nps_pt))
            else:
                headline.append(f'{brand} NPS本期' + ('持平' if flat else ('提升' if gap > 0 else '下降') + nps_pt))
        # A month-over-month or wave comparison establishes co-movement, not an NPS driver.
        directions = [('up', up_dims), ('down', down_dims)]
        if section['nps'] is not None and section['nps'] < 0:
            directions.reverse()

        def movement_parts(max_dims):
            parts = []
            for direction, dimensions in directions:
                if not dimensions:
                    continue
                related = [(row, gap) for (dim, sign, focus), group in section['groups'].items()
                           if sign == direction and not focus for row, gap in group]
                verb = '上升' if direction == 'up' else '下降'
                if len(related) == 1:
                    row, gap = related[0]
                    magnitude = f'{abs(gap):.2f}'.rstrip('0').rstrip('.')
                    parts.append(f'{_clean_metric_label(row["label"])}{verb}{magnitude}pt')
                elif max_dims <= 0:
                    parts.append(f'{len(dimensions)}个方面相关指标{verb}')
                else:
                    shown = dimensions[:max_dims]
                    parts.append(f'{"、".join(shown)}{"等" if len(dimensions) > len(shown) else ""}相关指标{verb}')
            return parts

        # 总述句不超过 HEADLINE_MAX_CHARS 字：方面多时只列前几个，再长就只写“N 个方面”
        movements = []
        for max_dims in (4, 3, 2, 1, 0):
            movements = movement_parts(max_dims)
            text_try = '，'.join(headline + ([('同期' if headline else '') + '，'.join(movements)] if movements else []))
            if len(text_try) <= HEADLINE_MAX_CHARS:
                break
        if movements:
            headline.append(('同期' if headline else '') + '，'.join(movements))
        section.update(up_dims=up_dims, down_dims=down_dims, headline_default='，'.join(headline))
        headline_text = (headlines or {}).get(f'S{section_index + 1}') or section['headline_default']
        rich = [{'kind': 'title', 'horizon': section['horizon'], 'segments': [{'text': lines[0], 'style': 'title'}]}]
        if headline_text:
            lines.append(BULLET + headline_text)
            rich.append({'kind': 'headline', 'segments': _headline_segments(headline_text), 'segment':segment, 'horizon':section['horizon']})
        for aid, sign, changes, focus in section['targets']:
            metrics = '、'.join(_metric_item_text(r, gap, long) for r, gap in changes)
            refs, mechanisms, review_mechanisms, seen = [], [], [], set()   # refs: {'text': 文字, 'sources': [(来源标签, 链接)]}
            rev_aligned_count, rev_opposite_count = 0, 0
            ref_by_text = {}

            def add_ref(text, tag='', url='', card=None):
                # 多篇报道写的是同一件事时合成一条，后面并列多个来源：文字相同，
                # 或者同一天的事件、关键事实相近（各家媒体措辞不同），或者标题相近
                ref = ref_by_text.get(text)
                if ref is None and card is not None:
                    ref = next((r for r in refs if r.get('card') and r['opposite'] == text.startswith('相反证据：')
                                and same_event(r['card'], card)), None)
                if ref is None:
                    if card is not None and len(refs) >= 4:
                        return
                    ref = ref_by_text[text] = {'text': text, 'sources': [], 'card': card, 'opposite': text.startswith('相反证据：')}
                    refs.append(ref)
                if tag and (tag, url) not in ref['sources'] and len(ref['sources']) < 3:
                    ref['sources'].append((tag, url))
            dim_name = _attribution_dimension(changes[0][0]) if changes else '其他'
            sorted_target_cards = drop_off_topic(
                sorted(by_target[aid], key=lambda c: (c['role'] != 'main', c['role'] != 'support', -c['total_score'])),
                dim_name, [r.get('label') for r, _ in changes], brand)
            strong_card_count = sum(1 for c in sorted_target_cards if c['role'] in {'main', 'support'} and c.get('key_fact') and c.get('url'))
            shop_notice_refs = 0
            contradict_refs = 0
            for c in sorted_target_cards:
                if c['role'] not in {'main', 'support', 'contradict', 'review'} or not c['key_fact'] or not c['url'] or c['url'] in seen:
                    continue
                seen.add(c['url'])
                opposite = c['role'] == 'contradict'
                tag = source_tag(c['source_tier'])
                fact_text = c['key_fact'].rstrip('。；; ')
                if c['role'] == 'review':
                    # 已有直接/辅助证据时，不在正文括号追加“待复核材料”（原卡保留在 Excel 证据卡中供核查）
                    if strong_card_count >= 1 or any(r.get('card') and same_event(r['card'], c) for r in refs):
                        continue
                    if _is_shop_only_notice_card(c):
                        if shop_notice_refs >= 1:
                            continue
                        shop_notice_refs += 1
                    clauses = list(dict.fromkeys(check['scope_quote'] for check in c.get('local_nli', [])
                                                 if check.get('scope_quote')))
                    if clauses:
                        fact_text = ' / '.join(clauses)
                    add_ref(f'待复核材料（{c["role_reason"]}）：{fact_text}', tag, c['url'], c)
                    rev_mech = (c.get('mechanism') or '').strip('。；; ')
                    rev_reason_str = str(c.get('role_reason') or '')
                    nli_checks = c.get('local_nli') or []
                    opp_hits = sum(1 for ch in nli_checks if ch.get('status') == 'opposite')
                    aln_hits = sum(1 for ch in nli_checks if ch.get('status') == 'aligned')
                    is_rev_opp = opp_hits > 0 or '方向相反' in rev_reason_str or '方向相反' in rev_mech
                    is_rev_aln = aln_hits > 0 or (not is_rev_opp and ('初判一致' in rev_reason_str or '初判一致' in rev_mech))
                    if is_rev_opp:
                        rev_opposite_count += 1
                    if is_rev_aln:
                        rev_aligned_count += 1
                    if rev_mech and opp_hits <= aln_hits and '方向相反' not in rev_reason_str and '方向相反' not in rev_mech and not rev_mech.startswith(('检索到与', '候选解释')) and not _UNSUPPORTED_CLAIM_RE.search(rev_mech) and direction_agrees(rev_mech, sign) and rev_mech not in review_mechanisms:
                        review_mechanisms.append(rev_mech)
                    continue
                if opposite and strong_card_count >= 1:
                    if contradict_refs >= 1 or not on_topic({**c, 'news_detail': ''}, dim_name, [r.get('label') for r, _ in changes], brand):
                        continue
                    contradict_refs += 1
                add_ref(('相反证据：' if opposite else '') + fact_text, tag, c['url'], c)
                mechanism = c['mechanism'].strip('。；; ')
                if _UNSUPPORTED_CLAIM_RE.search(mechanism):
                    mechanism = ''   # 假设句或自认只能当背景的说明，不拿来当归因句
                if not direction_agrees(mechanism, sign):
                    mechanism = ''   # 说明写的方向和指标变化相反，不能当解释
                if not opposite and mechanism and mechanism not in mechanisms:
                    mechanisms.append(mechanism)
            for r, _ in changes:
                for quote in quotes.get((brand, r['question_id'], segment, section['horizon']), []):
                    add_ref(quote)
            bg_only = False
            if not refs:
                for c in sorted_target_cards:
                    if '不直接对应' in str(c.get('role_reason') or ''):
                        continue
                    # 背景也要写到这一项、且说明方向不能和指标变化相反，不拿无关或反向的新闻凑数
                    if not on_topic(c, dim_name, [r.get('label') for r, _ in changes], brand) or not direction_agrees(c.get('mechanism', ''), sign):
                        continue
                    if c['role'] == 'background' and c.get('key_fact') and c.get('url') and c['url'] not in seen and c.get('geo_scope') not in _LOCAL_GEO and '受益人位于其他市场' not in str(c.get('role_reason') or ''):
                        seen.add(c['url'])
                        add_ref(f"背景参考（{c.get('role_reason') or '外围背景'}）：{c['key_fact'].rstrip('。；; ')}", source_tag(c['source_tier']), c['url'], c)
                        bg_only = True
                        if len(refs) >= 2:
                            break
            synthesized = (claims or {}).get(aid)
            if bg_only:
                claim = '同期海外或行业存在相关政策与市场动态，但尚未检索到本国市场直接落地的公开依据（待核实）'
            elif synthesized and refs and direction_agrees(synthesized, sign):
                claim = synthesized
            elif mechanisms:
                claim = '；'.join(mechanisms).rstrip('。； ')
            elif rev_opposite_count and rev_aligned_count:
                claim = '同期候选报道同时包含同向与反向线索，整体方向尚未一致（待核实具体日期与适用范围）'
            elif rev_opposite_count and not rev_aligned_count:
                claim = '本地模型提示候选报道方向可能与观测变化相反，暂缺同向直接依据（待核实适用时间与范围）'
            elif review_mechanisms:
                claim = '；'.join(review_mechanisms[:2]).rstrip('。； ')
            elif focus and sign == 'flat':
                claim = '两期观测值持平' + ('，以下材料供核对同期背景' if refs else '，暂缺与该指标直接对应的材料，原因待核实')
            elif focus and not refs:
                claim = '暂缺与该指标直接对应的材料，原因待核实'
            elif refs and not any(r.get('card') for r in refs):
                # 只有用户原声、没有新闻（例如只用指标和原声生成）：不能说“检索到报道”
                claim = '用户原声提及相关体验变化，暂缺公开报道佐证（待核实）'
            elif refs and all(r.get('opposite') for r in refs if r.get('card')):
                if sign == 'down' and dim_name == '价格与促销':
                    claim = '同期主要检索到平台促销或投入动作（与指标回落方向相反），暂缺直接解释该项回落的负面报道，可能受活动覆盖范围、优惠门槛或竞品分流影响（待核实）'
                elif sign == 'down':
                    claim = '同期检索到的相关举措按常理应有助于该项改善（与指标回落方向相反），暂缺直接解释回落的公开报道（待核实）'
                elif sign == 'up':
                    claim = '同期主要检索到负面或争议报道（与指标提升方向相反），暂缺直接支撑该项提升的正面举措（待核实）'
                else:
                    claim = '同期检索到的公开报道方向与观测值不一致，具体原因待核实'
            elif refs:
                card_refs = [r.get('card') for r in refs if r.get('card')]
                if card_refs and all(bool(c.get('_is_macro_clue')) or '宏观动态' in str(c.get('role_reason') or '') for c in card_refs):
                    claim = '同期行业或主要承运商存在相关动态，暂缺直指该平台的直接公开依据，是否波及全平台待核实'
                elif card_refs and all(_is_shop_only_notice_card(c) for c in card_refs):
                    claim = '仅检索到个别第三方店铺公告（样本范围较窄），暂缺平台级公开举措或系统性通报（待核实）'
                else:
                    claim = '结合同期市场动态与用户反馈（具体原因待核实）'
            else:
                claim = '暂缺可核对的解释材料，具体原因待核实'
            # 依据：灰色斜体，来源标签（官方/媒体/链接）是可点击的原文链接
            ref_segments = []
            for i, ref in enumerate(refs, 1):
                marker = '' if len(refs) == 1 else ('①②③④⑤⑥⑦⑧⑨⑩'[i - 1] if i <= 10 else f'({i})')
                ref_segments.append({'text': marker + ref['text'], 'style': 'ref'})
                for tag, url in _numbered_sources(ref['sources']):
                    ref_segments.append({'text': ' ', 'style': 'ref'})
                    ref_segments.append({'text': tag, 'style': 'link', 'url': url})
            if refs:
                ref_segments = [{'text': '(', 'style': 'ref'}, *ref_segments, {'text': ')', 'style': 'ref'}]
            ref_suffix = ''.join(seg['text'] for seg in ref_segments)
            mark = {'up': '[+] ', 'down': '[-] ', 'flat': '[=] '}[sign]
            # CS 指定项的“CS指定 · 显著性”只作为网页上的标记（focus_note），不写进交付正文，正文保持模板的 [+] / [-] 开头
            focus_note = ''
            if focus:
                row = changes[0][0]
                sig = ('显著性未检验' if long or row.get('z') is None else
                       '达到95%显著' if row.get('significant') else '未达95%显著')
                focus_note = f'CS指定 · {sig}'
            segments = [{'text': mark, 'style': sign}]
            for index, (r, gap) in enumerate(changes):
                if index:
                    segments.append({'text': '、'})
                segments.extend(_metric_segments(r, gap, long))
            segments.append({'text': f'：{claim}'})
            segments.extend(ref_segments)
            lines.append(BULLET + ''.join(seg['text'] for seg in segments))
            group_quotes = [q for r, _ in changes for q in quotes.get((brand, r['question_id'], segment, section['horizon']), [])]
            allowed_card_roles = {'main', 'support', 'contradict', 'review', 'background'} if bg_only else {'main', 'support', 'contradict', 'review'}
            group_cards = [c for c in drop_off_topic(
                sorted(
                    by_target[aid],
                    key=lambda c: (
                        c['role'] != 'main',
                        c['role'] not in {'main', 'support'},
                        c['role'] == 'contradict',
                        _is_shop_only_notice_card(c),
                        -float(c.get('total_score') or 0),
                    ),
                ),
                dim_name,
                [r.get('label') for r, _ in changes],
                brand,
            ) if c['role'] in allowed_card_roles and c.get('key_fact') and c.get('url')]
            dummy_target = {'anomaly_id': aid, 'brands': [brand], 'items': [dict(r, gap=g) for r, g in changes]}
            expanded_meta = evidence_rag.expand_anomaly_hypotheses(dummy_target)
            ev_grade = evidence_rag.grade_group_evidence(
                group_cards, group_quotes, chain_requirement=expanded_meta['chain_requirement'],
            )
            main_texts = evidence_rag.main_card_texts(group_cards, _clean_open_questions)
            reconciled = evidence_rag.reconcile_status(ev_grade['status'], claim, [r_item['text'] for r_item in refs], main_texts)
            if reconciled != ev_grade['status']:
                meta = evidence_rag.STATUS_META[reconciled]
                ev_grade = {**ev_grade, 'status': reconciled, 'status_label': meta['label'], 'badge_class': meta['badge_class']}
            rich.append({
                'kind': 'group',
                'segments': segments,
                'group_id': aid, 'segment':segment,
                'platform': brand,
                'horizon': section['horizon'],
                'horizon_title': section['title'],
                'period': section['period'],
                'dimension': dim_name,
                'sign': sign,
                'focus': bool(focus),
                'focus_note': focus_note,
                'metrics_text': metrics,
                'claim': claim,
                'refs': [
                    {
                        'text': r_item['text'],
                        'opposite': bool(r_item.get('opposite')),
                        'sources': [{'tag': t, 'url': u} for t, u in r_item['sources']],
                    }
                    for r_item in refs
                ],
                'items': [
                    {
                        'question_id': r_row['question_id'],
                        'label': _clean_metric_label(r_row.get('label', '')),
                        'prev': r_row.get('baseline') if long else r_row.get('prev'),
                        'curr': r_row.get('curr'),
                        'gap': gap_val,
                        'curr_gap': r_row.get('gap'),
                        'significant': bool(r_row.get('baseline_significant') if long else r_row.get('significant')),
                        'cs_feedback': r_row.get('cs_feedback') or '',
                    }
                    for r_row, gap_val in changes
                ],
                'cards': [
                    {
                        'article_id': c_item.get('article_id', ''),
                        'geo_scope': c_item.get('geo_scope',''),
                        'matched_qids': c_item.get('matched_qids', []),
                        'title': c_item.get('title', ''),
                        'key_fact': c_item.get('key_fact', ''),
                        'excerpt': c_item.get('news_detail') or c_item.get('excerpt') or '',
                        'citation_status': c_item.get('citation_status', ''),
                        'evidence_excerpt': c_item.get('evidence_excerpt', '') if c_item.get('citation_status') == 'located' else '',
                        'sentence_id': c_item.get('sentence_id', ''),
                        'citation_start': c_item.get('citation_start'),
                        'citation_end': c_item.get('citation_end'),
                        'content_access': c_item.get('content_access', ''),
                        'mechanism': c_item.get('mechanism', ''),
                        'url': c_item.get('url', ''),
                        'source_name': c_item.get('source_name', ''),
                        'source_tier': c_item.get('source_tier', ''),
                        'source_tag': source_tag(c_item.get('source_tier', '')),
                        'published_at': c_item.get('event_date') or c_item.get('published_at') or '',
                    'published_date': c_item.get('published_at') or '',
                    'event_date': c_item.get('event_date') or '', 'effective_date': c_item.get('effective_date') or '',
                    'timing_review':bool(c_item.get('timing_review')),
                        'role': c_item.get('role', ''),
                        'role_label': c_item.get('role_label', ''),
                        'role_reason': c_item.get('role_reason', ''),
                        'proof_note': _card_proof_note(c_item),
                        'open_questions': _clean_open_questions(c_item),
                        'geo_label': c_item.get('geo_label', ''),
                        'total_score': c_item.get('total_score', 0),
                        'is_macro_clue': bool(c_item.get('_is_macro_clue')),
                    }
                    for c_item in group_cards
                ],
                'hypotheses': expanded_meta['hypotheses'],
                'chain_requirement': expanded_meta['chain_requirement'],
                'evidence_status': ev_grade['status'],
                'evidence_status_label': ev_grade['status_label'],
                'evidence_badge_class': ev_grade['badge_class'],
                'missing_hint': ev_grade['missing_hint'],
            })
        platforms[brand].append(('\n'.join(lines), rich))
    # attribution 是整段纯文字（复制、Excel 用）；rich 是同样内容按行拆开并带样式（Word、网页用）：
    # kind = title（✅本季度变化）/ headline（总述句）/ group（指标组）；
    # style = title / bold / up / down / flat / ref（依据，灰色斜体）/ link（来源标签，带 url）
    return [{'platform': brand, 'attribution': '\n'.join(text for text, _ in blocks if text),
             'rich': [line for _, block in blocks for line in block]} for brand, blocks in platforms.items()]


# ---------- 归因句合成 ----------
# 交付稿里每个指标组只有一句归因，后面括号里是依据（新闻事实、用户原声）。
# 新闻匹配阶段每条新闻各有一句“机制”，这里再让模型把同一组的依据合成一句。

def synthesis_requests(sections, cards, quotes):
    """按平台返回需要写归因句的指标组：{平台: [组]}。没有可用新闻也没有原声的组不在其中。"""
    by_target = defaultdict(list)
    for card in sorted(cards, key=lambda c: (c['role'] != 'main', c['role'] != 'support', -c['total_score'])):
        if card['role'] in {'main', 'support'} and card.get('key_fact'):
            by_target[card['anomaly_id']].append(card)
    platforms = defaultdict(list)
    for section in sections:
        long = section['horizon'] == 'long'
        for aid, sign, changes, _focus in section.get('targets', []):
            news, seen, used = [], set(), []
            dimension = _attribution_dimension(changes[0][0]) if changes else '其他'
            for card in drop_off_topic(by_target[aid], dimension, [r.get('label') for r, _ in changes], section['brand']):
                if card['key_fact'] in seen or any(same_event(card, other) for other in used):
                    continue
                seen.add(card['key_fact'])
                used.append(card)
                news.append({'fact': card['key_fact'], 'mechanism': card.get('mechanism') or '',
                             'source': source_tag(card['source_tier'])})
            voices = list(dict.fromkeys(
                quote for row, _ in changes
                for quote in quotes.get((section['brand'], row['question_id'], section['segment'], section['horizon']), [])))
            if not news and not voices:
                continue
            platforms[section['brand']].append({
                'group_id': aid,
                'horizon': '长线（与更早一期相比）' if long else '本期（与上一期相比）',
                'period': section['period'],
                'direction': {'up': '上升', 'down': '下降', 'flat': '持平'}[sign],
                'metrics': [_metric_item_text(row, gap, long) for row, gap in changes],
                'news': news[:6],
                'respondent_quotes': voices[:4],
            })
    return dict(platforms)


def headline_requests(sections):
    """每个平台需要写总述句的段落（先调用一次 compose，段落上才有升降维度和规则写法）。{平台: [段落]}"""
    platforms = defaultdict(list)
    for index, section in enumerate(sections, 1):
        if section['nps'] is None or section['segment'] != kpi.SEGMENT_TOTAL or not section.get('headline_default'):
            continue
        item = {
            'section_id': f'S{index}',
            'horizon': '长线看（最新一期与更早一期相比）' if section['horizon'] == 'long' else '本季度变化（最新一期与上一期相比）',
            'base_period': section.get('base_period') or '', 'curr_period': section.get('curr_period') or '',
            'nps_change': _nps_text(section['nps']),
            'improved': section.get('up_dims') or [], 'declined': section.get('down_dims') or [],
            'default_headline': section['headline_default'],
        }
        if section['horizon'] == 'long' and section.get('nps_current') is not None:
            item['nps_change_latest_period_only'] = _nps_text(section['nps_current'])
        platforms[section['brand']].append(item)
    return dict(platforms)


def _nps_text(gap):
    return _signed_number(gap) + 'pt'


def _numbers_allowed(text, allowed):
    """句子里出现的“±x pt”必须都是给过的数值，防止模型自己写数字。"""
    normalize = lambda value: re.sub(r'\s', '', value).replace('−', '-').lower()
    return all(normalize(found) in {normalize(a) for a in allowed} for found in _PT_RE.findall(text))


_NPS_CAUSAL_LANGUAGE = re.compile(r'主要受|受.{1,36}影响|归功于|归因于|得益于|拖累|导致|带动|推动|驱动|源于|造成|拉动|贡献了|主要提升在')


def parse_headlines(payload, requested):
    """模型返回 → {section_id: 总述句}。必须原样带上 NPS 变化值，且不能出现没给过的数值。"""
    items = payload.get('headlines') if isinstance(payload, dict) else None
    by_id = {item['section_id']: item for item in requested}
    result = {}
    for item in items if isinstance(items, list) else []:
        if not isinstance(item, dict):
            continue
        section_id = str(item.get('section_id') or '').strip()
        text = re.sub(r'\s+', ' ', str(item.get('headline') or '')).strip().rstrip('。；;. ').lstrip('-•· ')
        request = by_id.get(section_id)
        if not request or not 12 <= len(text) <= HEADLINE_MAX_CHARS or _NPS_CAUSAL_LANGUAGE.search(text):
            continue
        allowed = [request['nps_change'], request.get('nps_change_latest_period_only', request['nps_change'])]
        if re.sub(r'\s', '', request['nps_change']) in re.sub(r'\s', '', text) and _numbers_allowed(text, allowed):
            result[section_id] = text
    return result


def summary_messages(sections, country_label, competitor_gaps=()):
    trend_by_brand = {gap['brand']: gap for gap in competitor_gaps or []}
    platforms = []
    for section in sections:
        if section['horizon'] != 'current' or section['segment'] != kpi.SEGMENT_TOTAL or section['nps'] is None:
            continue
        item = {'platform': section['brand'], 'nps_change': _nps_text(section['nps']),
                'improved': section.get('up_dims') or [], 'declined': section.get('down_dims') or []}
        gap = trend_by_brand.get(section['brand'])
        if gap:
            # 客户平台与该竞品的 NPS 差距变化，只给“拉近 / 扩大”这样的词，不给数值
            item['gap_with_client'] = {'client': gap['client'], 'competitor_ahead': gap['ahead'], 'trend': gap['trend']}
        platforms.append(item)
    if len(platforms) < 2:
        return None
    rules = [
        f'市场是{country_label}。platforms 是各平台最新一期相比上一期的 NPS 变化，以及明显上升（improved）和下降（declined）的方面。',
        '写一段给客户看的跨平台小结，1 到 2 句中文，不超过 120 个汉字：谁的 NPS 上升或下降最多、排在其后的是谁、第一个平台（客户自己的平台）主要改善或下滑在哪里。',
        'gap_with_client 是客户平台与该竞品的 NPS 差距变化（拉近、扩大、持平、反超、被反超），competitor_ahead 为 true 表示该竞品 NPS 高于客户平台（头部竞品）。'
        '有头部竞品时，用一个短句说明客户平台与头部竞品的差距是拉近还是扩大，不写差距数值。',
        '只能依据给出的数值和方面，不写原因、不写没有给出的指标，不必重复具体数值。品牌名保留原文。',
        '只返回 JSON：{"summary": "小结"}',
    ]
    return [
        {'role': 'system', 'content': '你是市场研究公司的分析师，负责写调研结果的跨平台小结。只返回 JSON。'},
        {'role': 'user', 'content': json.dumps({'rules': rules, 'platforms': platforms}, ensure_ascii=False, indent=1)},
    ]


def parse_summary(payload, sections):
    text = re.sub(r'\s+', ' ', str(payload.get('summary') or '')).strip() if isinstance(payload, dict) else ''
    allowed = [_nps_text(section['nps']) for section in sections if section['nps'] is not None]
    return text if 10 <= len(text) <= 260 and _numbers_allowed(text, allowed) and 'http' not in text.lower() and not _NPS_CAUSAL_LANGUAGE.search(text) else ''


def synthesis_messages(brand, groups, country_label, headline_items=()):
    rules = [
        f'市场是{country_label}，平台是{brand}。每个 group 是一组同方向变化的调研指标，news 是已核对过的新闻事实，respondent_quotes 是受访者原话。',
        '为每个 group 写一句中文归因（claim），说明平台做了什么或发生了什么、消费者因此如何感受，对应该组指标的上升或下降。',
        '只能使用该 group 的 news 和 respondent_quotes 里的内容，不补充其中没有的事实、数字、日期、政策或功能名称。',
        '同一组只解释有同题依据的子项，不把证据套给整组。仅有当前政策不能推断调查时新增，用户愿望不代表实际变化。搜索相关不等于推荐多样，免邮不等于运费券，海外发货与运输、通知、按时送达分别核实。有多条依据时合成一句，不要逐条罗列，不要照抄原话。只有受访者原话时，以“用户原声反映”或“用户反馈”开头，写原话体现的体验；当 respondent_quotes 为空时，归因句只能依据 news 撰写，不得提及或编造“用户原声”“用户反馈”。',
        '长线的 group 可以用“持续”“全年”等说法，但不能写出依据里没有的时间点。',
        '新闻条数不代表报道量变化：news 里没有前后对比的报道数或讨论量时，不写“报道增多”“讨论升温”“关注度上升”这类趋势，只写报道了什么。',
        '新闻只能说明可能的业务机制：没有直接因果证据时用“有助于”“带动”“可能”，不写“导致”“证明”。',
        'news 解释不了该组的升降方向时，claim 写空字符串，不要用“若”“如果”“一旦”等假设把方向说通，也不要写“难以解释”“未涉及”。',
        '一句话 40 到 120 个汉字，不带括号、编号和来源标签，不重复指标名后面的数值，结尾不加句号。品牌和机构名保留原文。',
        'sections 是需要写总述句（headline）的段落，每段一句中文，整句不超过 110 个汉字，结尾不加句号。',
        '总述句必须原样包含 nps_change 的值（如“+2.2pt”）。只描述同期变化，不把其他指标写成影响 NPS 的因果因素。例如：“TTS NPS本期提升+2.2pt，同期配送和售后体验评分上升，内容吸引力评分下滑”。',
        '长线看的句式参考：“与25Q4相比，Amazon在此期间也有较大改善，NPS提升+4.6pt，同期商品质量、商品品类丰富度和配送速度评分上升，价格稳定及售后服务评分下降”。有 nps_change_latest_period_only 时，可以据此写走势（如“此前提升较大，本期增速放缓”“本期有所回落”“稳步提升”），不写没有给出的时间段。',
        '总述句里提到的方面只能来自该段的 improved 和 declined，可以把名称改得更口语、合并相近的方面，但不能新增。可以加“整体保持平稳”“表现两极分化”这类概括，前提是和数值相符；NPS 下降时先写下滑的方面。',
        '只返回 JSON：{"claims": [{"group_id": "输入中的 group_id", "claim": "归因句"}], "headlines": [{"section_id": "输入中的 section_id", "headline": "总述句"}]}，每个 group、每个 section 各一项；没有 group 时 claims 为空数组。',
    ]
    return [
        {'role': 'system', 'content': '你是市场研究公司的分析师，负责把已核对的新闻事实和受访者原话写成给客户看的指标归因。只返回 JSON。'},
        {'role': 'user', 'content': json.dumps({'rules': rules, 'groups': groups, 'sections': list(headline_items)}, ensure_ascii=False, indent=1)},
    ]


_UNSUPPORTED_CLAIM_RE = re.compile(r'难以解释|无法解释|不能解释|未涉及|不能直接|不符合|方向相反|相反|[只仅]能作为?[^，。]{0,16}背景|对照背景|若后续|如果|一旦|假如|倘若|^若|，若')


def direction_agrees(text, sign):
    """归因句写出来的方向（变好/变差）不能和指标变化方向相反；看不出方向的不拦。"""
    if sign not in {'up', 'down'}:
        return True
    written = direction_polarity.polarity(text)
    return not written or written == sign


def parse_claims(payload, valid_ids):
    """模型返回 → {group_id: 归因句}；格式不对、编号不认识或内容明显不合规的丢弃。"""
    items = payload.get('claims') if isinstance(payload, dict) else payload
    if isinstance(items, dict):
        items = [{'group_id': key, 'claim': value} for key, value in items.items()]
    result = {}
    for item in items if isinstance(items, list) else []:
        if not isinstance(item, dict):
            continue
        aid = str(item.get('group_id') or '').strip()
        claim = re.sub(r'\s+', ' ', str(item.get('claim') or '')).strip().rstrip('。；;. ')
        # 模型自己承认解释不了，或靠“若……”假设把方向扭过来的句子不用，退回规则写法
        if _UNSUPPORTED_CLAIM_RE.search(claim):
            continue
        if aid in valid_ids and 8 <= len(claim) <= 260 and 'http' not in claim.lower():
            result[aid] = claim
    return result
