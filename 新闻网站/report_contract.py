"""Question, period and sample checks shared by the detailed NPS tables.

Market-specific exceptions describe the JP 26Q3 questionnaire. Other markets
keep their own question numbering and the legacy topic match for older books.
"""
from __future__ import annotations

import math
import re

import metric_review as mr


def eligible_drill_items(brand, drill):
    """Omit Instagram-only placeholders before ranking or displaying choices."""
    items = drill.get('items') or []
    if str(brand).strip().casefold() in ('ig', 'ins', 'instagram'):
        return items
    restricted = r'仅(?:针对|限|适用于)\s*(?:IG|Instagram)|\b(?:(?:IG|Instagram) only|only (?:for )?(?:IG|Instagram))\b'
    return [i for i in items if not re.search(restricted,
            str(i.get('label') or '')+' '+str(i.get('label_src') or ''), re.I)]


def question(value):
    return re.sub(r'[\s‐‑–—-]+', '_', str(value or '').strip()).upper()


def is_japan(market):
    return str(market or '').strip().casefold() in ('jp', 'japan', '日本')


def same_period(a, b):
    if not a or not b:
        return False
    return str(a).strip() == str(b).strip() or (mr.wave(a) is not None and mr.wave(a) == mr.wave(b))


def jp_26q3(market, row):
    return (is_japan(market) and same_period(row.get('curr_period'), '26Q3')
            and same_period(row.get('prev_period'), '26Q1'))


JP_MODULES = ('商品质量', '商家质量', '商品丰富度', '价格与促销', '内容',
              '物流配送', '售后服务', '产品功能', '跨境物流')
JP_KEY = {
    'C1_1': '商品质量好', 'C1_2': '商品正品保真', 'C2_1': '商家正规可信', 'C3_1': '商品丰富齐全',
    'C4_1': '商品价格有竞争力', 'C4_3': '运费价格有竞争力', 'C5_1': '直播/短视频内容及风格有吸引力',
    'C6_1': '送货速度快', 'C6_2': '配送服务可靠', 'C7_2': '退款/退货方便顺畅',
    'C8_2': '整体购物流程易操作', 'C8_7': '支付安全',
}


def jp_module(qid):
    code = question(qid)
    if re.fullmatch(r'H3(?:_[1-4])?', code):
        return '跨境物流'
    if re.fullmatch(r'C8A(?:_[1-3])?', code):
        return '产品功能'
    match = re.fullmatch(r'C([1-8])_\d+', code)
    return JP_MODULES[int(match[1]) - 1] if match else ''


def valid_pair(row):
    return (jp_26q3('jp', row) and score(row, 'prev', require_base=True)
            and score(row, 'curr', require_base=True))


def jp_metrics(rows):
    """The detailed table uses all measured items, including stable ones in each module."""
    out = {}
    for qid, row in rows.items():
        # 26Q3-only payment items have placeholder zeros in Q1.
        if re.fullmatch(r'C8A_[123]', question(qid)) and jp_26q3('jp', row):
            continue
        module = jp_module(qid)
        if not module or not valid_pair(row):
            continue
        gap = round(row['curr'] - row['prev'], 6)
        out[qid] = dict(row, question_id=qid, dimension_zh=module, gap=gap,
                        label=JP_KEY.get(question(qid)) or row.get('label') or qid)
    return out


def jp_groups(brief, metrics, excluded=()):
    """Retain the source id of each edited group. Never reuse a broader claim for a subset."""
    blocked = {question(k) for k in excluded if isinstance(k, str)}
    pending = {q: item for q, item in metrics.items() if abs(item['gap']) >= 2.5 and question(q) not in blocked}
    # With a full projection, retain the strongest trend in each missing
    # module and material counter-trends in the questionnaire's anchor items.
    # Keep the standard threshold for extracts and never revive excluded items.
    if brief.get('jp_full_projection'):
        for module in JP_MODULES:
            eligible = [r for q,r in metrics.items() if r['dimension_zh'] == module
                        and question(q) not in blocked and abs(r['gap']) >= 1]
            if not eligible:
                continue
            if not any(r['dimension_zh'] == module for r in pending.values()):
                best = max(eligible, key=lambda r: abs(r['gap']))
                pending[best['question_id']] = best
            for r in eligible:
                q = r['question_id']
                if question(q) in JP_KEY or (module == '产品功能' and question(q) == 'C8_5'):
                    pending[q] = r
    groups = []
    def add(bucket, source=None):
        original = source or {}
        by_module = {}
        for item in bucket:
            sign = 'up' if item['gap'] > 0 else 'down'
            by_module.setdefault((item['dimension_zh'], sign), []).append(item)
        for (module, sign), items in by_module.items():
            original_id = original.get('group_id')
            group_id = original_id or f"detail-{brief['platform']}-{items[0]['question_id']}-{sign}"
            if len(by_module) > 1 and original_id:
                group_id += '-' + items[0]['question_id']
            exact = (len(items) == len(original.get('items') or []) and original.get('sign') == sign)
            line = dict(original, group_id=group_id, source_group_id=original_id, detail_only=not original_id,
                        filtered=not exact, kind='group', horizon='current', dimension=module, sign=sign,
                        items=items, period=mr.scope(items[0]), platform=brief['platform'])
            if not exact:
                line.update(claim='', refs=[], segments=[], evidence_status='missing')
            groups.append(line)
    for line in brief.get('rich') or []:
        if (not isinstance(line, dict) or line.get('kind') != 'group' or line.get('horizon') == 'long'
                or line.get('added') or line.get('segment') not in ('Total', '', None)):
            continue
        matches = [pending.pop(q) for i in line.get('items') or []
                   if (q := i.get('question_id')) in pending]
        add(matches, line)
    add(pending.values())
    return sorted(groups, key=lambda line: JP_MODULES.index(line['dimension']))


def jp_peer_changes(client, rows):
    """Compare signed gaps for every existing peer, independent of the client's 2.5 pt cutoff."""
    peers = {'amazon', 'amazoncojp', 'amazonjp', 'rakuten', 'rakutenichiba', 'qoo10', 'temu', 'shein'}
    clean = lambda name: re.sub('[^a-z0-9]', '', name.casefold())
    own = jp_metrics(rows.get(client, {}))
    result = {}
    for brand, other in rows.items():
        if brand == client or clean(brand) not in peers:
            continue
        for qid, metric in own.items():
            rival = other.get(qid) or {}
            if not valid_pair(rival):
                continue
            before = round(metric['prev'] - rival['prev'], 6)
            now = round(metric['curr'] - rival['curr'], 6)
            delta = round(now - before, 6)
            if delta >= 0:
                continue
            result.setdefault(metric['dimension_zh'], []).append(dict(
                brand=brand, qid=qid, label=metric['label'], own=metric['gap'],
                peer=round(rival['curr'] - rival['prev'], 6), before=before, now=now, delta=delta))
    return result


def peer_outcome(entry):
    a, b = entry['before'], entry['now']
    def move(value):
        return ('上升' if value > 0 else '下降') + f'{abs(value):.1f} pt' if value else '持平'
    def position(value):
        return ('领先' if value > 0 else '落后') + f'{abs(value):.1f} pt' if value else '持平'
    if a < 0:
        relative = f'落后幅度由 {abs(a):.1f} pt 扩大至 {abs(b):.1f} pt'
    elif b > 0:
        relative = f'领先幅度由 {a:.1f} pt 缩至 {b:.1f} pt'
    else:
        relative = f'由{position(a)}转为{position(b)}'
    return (f"{entry['label']}，TTS {move(entry['own'])}，{entry['brand']} {move(entry['peer'])}。"
            f"TTS {relative}，相对回落 {abs(entry['delta']):.1f} pt。")


def positive(value):
    return isinstance(value, (int, float)) and math.isfinite(value) and value > 0


def score(row, key, *, require_base=False, period=None):
    value = row.get(key)
    if not isinstance(value, (int, float)) or not math.isfinite(value):
        return False
    size = row.get('n_' + key)
    if (require_base or size is not None) and not positive(size):
        return False
    return period is None or same_period(row.get(key + '_period'), period)


def _linked_metrics(drill, japan):
    """Return None for a legacy title with no explicit question relationship."""
    code = question(drill.get('qid'))
    m = re.fullmatch(r'D(\d+_\d+)[A-Z]?', code)
    if m:
        linked = {'C' + m[1]}
        if japan and m[1] == '5_2':
            # The JP question on content can have separate LIVE and video follow-ups.
            linked.add('C5_1')
        return linked
    if japan and re.fullmatch('AS[34][CD]', code):
        return {'C7_2'}
    if japan and code in {'C8A', 'H3'}:
        return {code}
    return None


def drills_for(tab, dimension, items, classify, market=''):
    """Preserve the pair and its respondent group, preferring the comparable version."""
    wanted = {question(i.get('question_id') or i.get('qid')) for i in items or []}
    wanted.discard('')
    numbered = any(re.fullmatch(r'C\d+_\d+', k) for k in wanted)
    selected = {}
    for d in (tab or {}).get('drilldowns') or []:
        polarity, code = d.get('polarity'), question(d.get('qid'))
        profile = tab.get('study_profile') or {}
        if code in profile.get('unresolved',{}):
            continue
        rule = profile.get('mapping',{}).get(code)
        if rule:
            concern = rule['polarity']=='concern'
            polarity = 'negative' if concern else rule['polarity']
            d = dict(d, polarity=polarity, concern=concern, condition=rule.get('condition',''), mapped_metric=rule['metric'])
        if not code or polarity not in ('negative', 'positive'):
            continue
        if d.get('n_curr') is not None and not positive(d['n_curr']):
            continue
        if not any(i.get('curr') is not None for i in d.get('items') or []):
            continue
        linked = {rule["metric"]} if rule else _linked_metrics(d, is_japan(market))
        if linked is not None and (rule or numbered or (is_japan(market) and wanted)):
            if not linked & wanted:
                continue
        elif classify(d) != dimension:
            continue
        # AS concerns application experience, not the separate P3M subgroup.
        if is_japan(market) and re.fullmatch(r'AS[34][CD]', code):
            d = dict(d, initiated='', experience='有申请经历' if code[2] == '3' else '申请前认知')
        if is_japan(market) and code in ('D8_7A', 'D8_7B'):
            d = dict(d, polarity='negative', concern=True)
            polarity = 'negative'
        key = (code, polarity, d.get('initiated') or '')
        comparable = (positive(d.get('n_prev')) or ('n_prev' not in d and not is_japan(market))) and any(
            i.get('prev') is not None and i.get('curr') is not None for i in d['items'])
        if not comparable:
            d = dict(d, n_prev=None, items=[dict(i, prev=None) for i in d['items'] if i.get('curr') is not None])
        previous = selected.get(key)
        if previous is None or (comparable and not previous['_comparable']):
            selected[key] = dict(d, _comparable=comparable)
    return list(selected.values())


def drill_note(drill, sign, ask=None):
    """Summarise at most two reasons, separating a single wave from a change."""
    negative = drill['polarity'] == 'negative'
    group = '低分' if negative else '高分'
    who = (f"{ask['qid']} 评分为 {ask['codes']} 的受访者" if ask else f'给出{group}的受访者')
    if drill.get('concern'):
        who = '回答支付顾虑题的受访者'
    if drill.get('experience'):
        who = '有申请经历的受访者' if drill['experience'] == '有申请经历' else '回答申请前认知题的受访者'
    if drill.get('initiated') in ('发起', '未发起'):
        who = ('已发起' if drill['initiated'] == '发起' else '未发起') + '售后且' + who
    if drill.get('n_curr'):
        who += f"（n={int(drill['n_curr'])}）"
    items = [i for i in drill['items'] if i.get('curr') is not None and i.get('label')]
    comparable = [i for i in items if i.get('prev') is not None] if drill['_comparable'] else []
    def label(i):
        return re.sub(r'\s+', ' ', str(i['label'])).strip(' 。.；;')
    if not comparable:
        picked = sorted((i for i in items if i['curr'] > 0), key=lambda i: -i['curr'])[:2]
        return (who + '本期主要提到' + '、'.join(label(i) for i in picked) + '。仅有本期数据。'
                if picked else '仅有本期答题数据，未见可概括的原因。')
    direction = {'up': 1, 'down': -1}.get(sign, 0) * (-1 if negative else 1)
    aligned = [i for i in comparable if round(i['curr'] - i['prev'], 1) * direction > 0]
    picked = sorted(aligned, key=lambda i: -abs(i['curr'] - i['prev']))[:2]
    if picked:
        return who + '中，' + '、'.join(label(i) for i in picked) + '的提及率' + ('上升。' if direction > 0 else '下降。')
    return ''
