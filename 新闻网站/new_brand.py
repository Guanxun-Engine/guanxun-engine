"""新品牌：看数表里本期有数、上期没有数的平台。没有两期可比，改为和客户平台比同一期的水平。

差值一律是「客户平台 − 新品牌」，负数表示客户平台落后。新品牌不进 kpi_rows，原来两期对比的流程不受影响。
"""
from __future__ import annotations

import re
from typing import Any

import kpi_anomaly as kpi
import metric_review as mr
import report_contract as rc
import platform_attribution as pa
import verbatim_reader

MIN_GAP_PT = 5.0      # 和客户平台相差超过这个值才写（恰好等于不写）
MIN_SHARED = 5        # 两个平台共有的指标太少，多半不是同一份问卷
NPS_TOLERANCE = 0.55  # 交叉表总体 NPS 和看数表差得更多，就不是同一批样本
TOP = 5               # 开头总结里优势、短板各写几项
NOTE_PT = 5.0         # 下钻原因提及率相差到这个值才写进文字


def short(brand: str) -> str:
    return 'TTS' if brand == 'TikTok Shop' else brand


def load(run: dict[str, Any], known: list[str]) -> dict[str, dict[str, dict[str, Any]]]:
    """{新品牌: {题号: {curr, n_curr}}}。known 是已经有两期数据的平台。"""
    path = str(run.get('upload_path') or '')
    if not path or run.get('brand_hint'):   # 指定了只看一个平台时不找新品牌
        return {}
    sheets = kpi.kpi_table_reader.open_table_file(path)
    main, _ = kpi._pick_main_matrix(sheets, sheet_name=str(run.get('sheet_name') or ''),
                                    market_hint=kpi._market_code_hint(str(run.get('country_code') or ''), str(run.get('source_filename') or '')))
    if main is None or not main.curr or getattr(main.sheet, 'single_wave_benchmark', False):
        return {}
    wanted = next((r.get('curr_period') for r in run.get('kpi_rows') or [] if r.get('curr_period')), '')
    if wanted and mr.wave(wanted) != mr.wave(main.curr) and str(wanted) != str(main.curr):
        return {}
    sheet, curr = main.sheet, main.curr
    factor = kpi._matrix_factor(sheet, [p for p in (main.prev, curr) if p])
    have = {kpi.canonical_brand(b) for b in known}
    out: dict[str, dict[str, dict[str, Any]]] = {}
    for position, block in enumerate(sheet.blocks):
        brand = block.brand
        if not brand or kpi.canonical_brand(brand) in have or brand in out or kpi._block_segment(block.segment) != kpi.SEGMENT_TOTAL:
            continue
        rows: dict[str, dict[str, Any]] = {}
        earlier = False
        for row in sheet.rows:
            if row.kind not in {'metric', 'nps'}:
                continue
            values = row.values[position]
            sizes = (row.sizes or sheet.sizes)[position] or sheet.sizes[position]
            # 有答题人数时 0 是实测值。只把没有样本的占位 0 当作缺失。
            observed = {p for p, v in values.items() if v is not None and (v != 0 or rc.positive(sizes.get(p)))}
            if main.prev and main.prev in observed:
                rows = {}
                break
            earlier = earlier or bool(observed - {curr})
            if curr not in observed:
                continue
            value = values[curr]
            value = round(value * (1.0 if abs(value) > 100 else factor), 2)
            if not (-100 if row.kind == 'nps' else 0) <= value <= 100:
                continue
            rows.setdefault(row.question_id, {'curr': value, 'curr_period': curr, 'n_curr': sizes.get(curr)})
        if rows:
            for item in rows.values():
                item['earlier'] = earlier
            out[brand] = rows
    return out


def _qid_key(qid: Any) -> str:
    return str(qid or '').replace('-', '_').lower()


def _second(pair: Any) -> Any:
    return pair[1] if isinstance(pair, (list, tuple)) and len(pair) > 1 else None


def pair_tab(other: dict[str, Any] | None, mine: dict[str, Any] | None) -> dict[str, Any] | None:
    """两个平台本期的交叉表拼成一张：每格 [新品牌, 客户平台]。两边都有的人群、题目和选项才保留。"""
    if not other or not mine:
        return None

    def join(a: dict[str, Any], b: dict[str, Any]) -> dict[str, list]:
        return {k: [_second(a[k]), _second(b[k])] for k in b if k in a and None not in (_second(a[k]), _second(b[k]))}

    base = join(other.get('base') or {}, mine.get('base') or {})
    tables = {}
    for name, table in (mine.get('metric_tables') or {}).items():
        theirs = (other.get('metric_tables') or {}).get(name) or {}
        tables[name] = {q: {**entry, 'values': join(theirs[q].get('values') or {}, entry.get('values') or {})}
                        for q, entry in table.items() if q in theirs}
    key = lambda d: (_qid_key(d['qid']), d['polarity'], d.get('initiated') or '')
    found = {key(d): d for d in other.get('drilldowns') or []}
    drills = []
    for drill in mine.get('drilldowns') or []:
        match = found.get(key(drill))
        if not match or not rc.positive(drill.get('n_curr')) or not rc.positive(match.get('n_curr')):
            continue
        theirs = {i.get('label_src') or i['label']: i.get('curr') for i in match['items']}
        items = [{**i, 'prev': theirs[i.get('label_src') or i['label']]} for i in drill['items']
                 if i.get('curr') is not None and theirs.get(i.get('label_src') or i['label']) is not None]
        if items:
            drills.append({**drill, 'n_prev': match['n_curr'], 'items': items})
    return {'base': base, 'nps': join(other.get('nps') or {}, mine.get('nps') or {}), 'metric_tables': tables, 'drilldowns': drills,
            'segments': [s for s in mine.get('segments') or [] if s['key'] in base]}


def _same_sample(tab: dict[str, Any] | None, rows: dict[str, dict[str, Any]], table_name: str) -> bool:
    import deep_dive as dd
    book, sheet = _second(((tab or {}).get('nps') or {}).get('Total')), (rows.get(kpi.NPS_ID) or {}).get('curr')
    if not tab or book is None or sheet is None or abs(book - sheet) > NPS_TOLERANCE:
        return False
    diff = dd._table_diff((tab.get('metric_tables') or {}).get(table_name), rows)
    return diff is not None and diff <= 1.0


def _gap_text(value: float) -> str:
    return f'{value:+.1f}'.replace('-', '−') if round(value, 1) else '0.0'


def _drill_note(drill: dict[str, Any], mine: str, other: str) -> str:
    """两个平台这道题里提及率差得最多的原因；图里有数字，文字不重复写。"""
    moved = sorted((i for i in drill['items'] if abs(i['curr'] - i['prev']) >= NOTE_PT), key=lambda i: -abs(i['curr'] - i['prev']))
    said = lambda items: '；'.join(str(i['label']).rstrip('。. ') for i in items[:2])
    more, less = [i for i in moved if i['curr'] > i['prev']], [i for i in moved if i['curr'] < i['prev']]
    parts = ([f'{mine} 提及更多：{said(more)}。'] if more else []) + ([f'{other} 提及更多：{said(less)}。'] if less else [])
    return ''.join(parts) or '两个平台各原因的提及率接近。'


def _comparison_summary(group, charts, drills, mine, other, market, min_base=50):
    """只描述同题、同方向的差异，不把两个品牌写成前后两期。"""
    import deep_dive as dd
    strongest = max(group, key=lambda item: abs(item['gap']))
    direction = 1 if strongest['gap'] > 0 else -1
    winner, peer = (mine, other) if direction > 0 else (other, mine)
    label = strongest['label']
    opposite = [item for item in group if item['gap'] * direction < 0]
    if opposite:
        second = max(opposite, key=lambda item: abs(item['gap']))
        headline = f"{winner} 在「{label}」上占优，{peer} 则在「{second['label']}」上领先。"
    else:
        headline = f'{winner} 在「{label}」上领先 {peer}。'
    parts = [dd.para(dd.seg(headline, 'bold'))]
    larger = [r for chart in charts if chart['qid'] == strongest['qid'] for r in chart['rows']
              if min(r['n_prev'] or 0, r['n_curr'] or 0) >= min_base
              and (r['gap'] - strongest['gap']) * direction >= 1]
    observations = []
    if larger:
        r = max(larger, key=lambda x: x['gap'] * direction)
        segment = dd._segment_display(dict(r, key=''))
        observations.append(f'「{label}」的差距在{segment}中更大。')
    matches = rc.drills_for({'drilldowns': drills}, strongest['dimension'], [strongest], dd.drill_dimension, market)
    signals = []
    for d in matches:
        if d.get('concern') or min(d.get('n_curr') or 0, d.get('n_prev') or 0) < min_base:
            continue
        positive = d['polarity'] == 'positive'
        for i in d['items']:
            if not i.get('label') or None in (i.get('curr'), i.get('prev')):
                continue
            gap = (i['curr'] - i['prev']) * direction * (1 if positive else -1)
            if gap >= NOTE_PT:
                who, side = (winner, '高分') if positive else (peer, '低分')
                signals.append((gap, f"{who} 的{side}用户更常提到「{dd._short(i['label'], 42)}」。"))
    if signals:
        observations.append(max(signals, key=lambda pair: pair[0])[1])
    if observations:
        parts.append(dd.para(dd.seg(''.join(observations))))
    else:
        parts.append(dd.para(dd.seg('差距原因待核实。', 'ref')))
    return parts


def build(run: dict[str, Any], found: dict[str, dict[str, dict[str, Any]]], rows: dict[str, dict[str, dict[str, Any]]], client: str,
          tabbook: dict[str, Any] | None, table_name: str, verbatims: dict[str, Any] | None, used: set[str],
          *, policy_briefs=(),profile=None) -> list[dict[str, Any]]:
    """每个新品牌一章：{platform, client, period, nps, lead, lag, rows}，rows 的列和二级指标大表相同。"""
    import deep_dive as dd
    out = []
    min_base = (profile or {}).get("min_base",dd.MIN_SEGMENT_BASE)
    gap_min = (profile or {}).get("new_brand_gap",MIN_GAP_PT)
    mine_rows, me = rows.get(client) or {}, short(client)
    for brand, theirs in found.items():
        name = short(brand)
        period = (mine_rows.get(kpi.NPS_ID) or {}).get('curr_period') or next(
            (r['curr_period'] for r in mine_rows.values() if r.get('curr_period')), '')
        if not period:
            continue
        jp = rc.is_japan(run.get('country_code')) and rc.same_period(period, '26Q3')
        def comparable(q):
            # Old cached new-brand rows came from a single current column and have no period key.
            a, b = mine_rows.get(q) or {}, theirs.get(q) or {}
            return (rc.score(a, 'curr', require_base=True, period=period)
                    and rc.score(b, 'curr', require_base=True)
                    and ('curr_period' not in b or rc.same_period(b['curr_period'], period)))
        shared = [q for q in mine_rows if q != kpi.NPS_ID and comparable(q)]
        if len(shared) < MIN_SHARED:
            continue
        items = [{'qid': q, 'label': (rc.JP_KEY.get(rc.question(q)) or mine_rows[q].get('label') or q) if jp else pa._short_metric_label(mine_rows[q]),
                  'dimension': (rc.jp_module(q) if jp else '') or pa._attribution_dimension(mine_rows[q]),
                  'mine': mine_rows[q]['curr'], 'other': theirs[q]['curr'], 'gap': round(mine_rows[q]['curr'] - theirs[q]['curr'], 2),
                  'n_mine': mine_rows[q].get('n_curr'), 'n_other': theirs[q].get('n_curr')} for q in shared]
        picked = [i for i in items if abs(i['gap']) > gap_min]
        tabs = [dd._tab_brand(tabbook, b) for b in (brand, client)]
        tab = pair_tab(*tabs) if _same_sample(tabs[0], theirs, table_name) and _same_sample(tabs[1], mine_rows, table_name) else None
        if tab and profile: tab = dict(tab,study_profile=profile)
        block_rows = []
        modules = list(dict.fromkeys(i['dimension'] for i in picked))
        if jp:
            modules.sort(key=lambda m: rc.JP_MODULES.index(m) if m in rc.JP_MODULES else 100)
        for dimension in modules:
            group = sorted((i for i in picked if i['dimension'] == dimension), key=lambda i: pa._qid_sort_key({'question_id': i['qid']}))
            everything = sorted((i for i in items if i['dimension'] == dimension), key=lambda i: pa._qid_sort_key({'question_id': i['qid']}))
            lead, lag = [i for i in group if i['gap'] < 0], [i for i in group if i['gap'] > 0]
            main = max(group, key=lambda i: abs(i['gap']))
            sign = 'up' if main['gap'] < 0 else 'down'
            performance = [dd.para(dd.seg(dimension, 'bold'))]
            for i in group:
                performance += [dd.para(dd.seg(f"{i['qid']} {i['label']}", 'bold')), dd.para(dd.seg(f"{period} {name} {i['other']:.1f} ｜ {me} {i['mine']:.1f}")),
                                dd.para(dd.seg(f'差值（{me} − {name}） '), dd.seg(f"{_gap_text(i['gap'])} pt", dd._sign_style(i['gap'])))]
            rest = [i for i in everything if i not in group]
            sub = []
            for who, part in ((name, [i for i in rest if i['gap'] <= -1]), (me, [i for i in rest if i['gap'] >= 1])):
                if part:
                    sub.append(dd.para(dd.seg(f'{who} 较高：' + '、'.join(f"{i['label']} {abs(i['gap']):.1f} pt" for i in part) + '。')))
            charts = dd._segment_tables([{'question_id': i['qid'], 'label': i['label'], 'prev': i['other'], 'curr': i['mine'], 'gap': i['gap'],
                                          'n_prev': i['n_other'], 'n_curr': i['n_mine']} for i in group], client, tab, table_name, [], dimension == '售后服务', limit=len(group)) if tab else []
            segment = []
            for chart in charts:
                for r in chart['rows']:
                    r.pop('contribution', None)   # 贡献率是两期变化的概念，横向对比不用
                ranked = sorted((r for r in chart['rows'] if min(r['n_prev'] or 0, r['n_curr'] or 0) >= min_base), key=lambda r: r['gap'])
                show = lambda r: dd._segment_display({'label': r['label'], 'group': r['group'], 'key': ''})
                ahead, behind = [r for r in ranked if r['gap'] <= -gap_min][:3], [r for r in reversed(ranked) if r['gap'] >= gap_min][:3]
                at = lambda part: (lambda t: (' ' if t[:1].isascii() else '') + t + (' ' if t[-1:].isascii() else ''))('、'.join(map(show, part)))
                text = '；'.join(([f'{name} 在{at(ahead)}中领先较多'] if ahead else []) + ([f'{me} 在{at(behind)}中领先较多'] if behind else []))
                close = [r for r in ranked if abs(r['gap']) < 1][:2]
                if close:
                    text += ('，' if text else '') + f'双方在{at(close)}中的差距不足 1 pt'
                if text:
                    segment.append(dd.para(dd.seg(chart['label'] + '：', 'bold'), dd.seg(text + '。')))
            drill_market = run.get('country_code') if jp else ''
            matched = rc.drills_for(tab, dimension, group, dd.drill_dimension, drill_market)
            drills = [dict(d, note=_drill_note(d, me, name)) for d in dd._drill_tables(matched, tab)]
            for d in drills:
                d['ask'] = {}   # 提问条件按客户平台自己的答题人数核对，两个平台并排时不写
            picked_quotes = []
            for direction, candidates in (('up', lead), ('down', lag)):
                if candidates:
                    picked_quotes.extend(verbatim_reader.pick(
                        verbatims, brand, dimension, direction, used=used, market=run.get('country_code'),
                        period=period, new_brand=True, limit=1 if lead and lag else 2,
                        metrics=[{'question_id': i['qid'], 'label': i['label']} for i in candidates]))
            blank = [dd.para(dd.seg('NA' if tab else '待补', 'ref'))]
            has_quotes = bool((verbatims or {}).get('items'))
            attribution = _comparison_summary(group, charts, drills, me, name, drill_market, min_base)
            qids = [i['qid'] for i in group]
            block_rows.append({
                'group_id': f'new-{brand}-{dimension}', 'platform': brand, 'dimension': dimension, 'sign': sign, 'horizon': 'current', 'qids': qids,
                'comparison_policies': True,
                'items': everything, 'sub_metric_items': everything, 'segment_tables': charts, 'drilldown_tables': drills,
                'verbatims': picked_quotes, 'quote_summary': '', 'has_verbatims': has_quotes,
                'columns': {
                    'performance': performance, 'attribution': attribution, 'segment': segment or blank, 'sub_metrics': sub or [dd.para(dd.seg('其余细分指标接近。' if rest else '—', '' if rest else 'ref'))],
                    'drilldown': [dd.para(dd.seg(f"{str(d['qid']).replace('-', '_')} {d['topic_zh'] or d['topic_en']}{'支付顾虑' if d.get('concern') else '低分原因' if d['polarity'] == 'negative' else '高分原因'}"
                                                 + (f"（{'已' if d['initiated'] == '发起' else '未'}发起售后）" if d.get('initiated') else '') + '：', 'bold'), dd.seg(d['note'])) for d in drills] or blank,
                    'policy': dd.comparison_policies(policy_briefs, (client, brand), period, qids),
                    'quotes': dd._quote_paragraphs({}, picked_quotes, has_quotes), 'case': [dd.para(dd.seg('NA', 'ref'))],
                },
            })
        a, b = (theirs.get(kpi.NPS_ID) or {}).get('curr'), (mine_rows.get(kpi.NPS_ID) or {}).get('curr')
        brief = lambda part: [{'qid': i['qid'], 'label': i['label'], 'gap': i['gap']} for i in sorted(part, key=lambda i: -abs(i['gap']))]
        out.append({'platform': brand, 'client': client, 'period': period,
                    'nps': {'other': a, 'mine': b, 'gap': round(b - a, 2)} if comparable(kpi.NPS_ID) else None,
                    'lead': brief(i for i in picked if i['gap'] < 0), 'lag': brief(i for i in picked if i['gap'] > 0), 'rows': block_rows,
                    # 更早的期次有数、只是缺上一期的，不叫新品牌
                    'first': not any(v.get('earlier') for v in theirs.values()), 'tabbook': bool(tab)})
    return out


def summary_lines(block: dict[str, Any]) -> list[str]:
    """这一章开头的几句话：NPS 同期水平、优势、短板。"""
    name, me, nps = short(block['platform']), short(block['client']), block.get('nps')
    lines = [f"{block['period']} {name} NPS {nps['other']:.1f}，{me} NPS {nps['mine']:.1f}，差值（{me} − {name}） {_gap_text(nps['gap'])} pt。"] if nps else []
    join = lambda part, word: '、'.join(f"{i['label']}（{word} {abs(i['gap']):.1f} pt）" for i in part[:TOP]) + (f'等 {len(part)} 项' if len(part) > TOP else '')
    if block.get('lead'):
        lines.append(f"{name} 的优势：{join(block['lead'], '领先')}。")
    if block.get('lag'):
        lines.append(f"{name} 的短板：{join(block['lag'], '落后')}。")
    if not block.get('rows'):
        lines.append(f'各项指标与 {me} 接近。')
    return lines
