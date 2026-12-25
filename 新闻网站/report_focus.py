"""Create short, direction-specific client copy without losing the underlying tables."""
import re

# Reviewer wording only. Metric names and respondents' own words also contain 可能, 有待, 无法确认 or 暂无.
UNCERTAIN = re.compile(
    r'可能(?:与|是因|因为|由于|源于|反映|带动|推动|提升|改善|缓解|有助)|有助于|不排除|'
    r'待核实|待验证|(?:有待|需(?:要)?进一步)(?:核实|验证|确认|分析|研究|观察)|'
    r'(?:暂缺|暂无|尚无|尚缺|缺少直接|缺乏直接)(?:的)?(?:依据|证据|材料)|证据不足|'
    r'不足以(?:证明|说明|解释|判断|支撑)|尚不能(?:判断|确定|证明|确认|推断)|不能(?:直接)?推断|'
    r'尚未证实|仅供参考|仅能说明个别经历|缺少受访者实际接触|未能核实|未经核实|未见与指标变化同向|未见可概括')
PEER = ('与竞品对比', '与竞品差距', 'VS ')
DIRECTION = {'up': 1, 'down': -1}


def text(p):
    return ''.join(str(s.get('text') or '') for s in p).strip()


def paragraph(value):
    return [{'text': value, 'style': ''}]


def client_copy(value):
    """Discard the entire uncertain sentence. Never just remove its qualifier."""
    return ''.join(s for s in re.split(r'(?<=[。！？\n])', value or '')
                   if not UNCERTAIN.search(s)).strip()


def segment_note(chart, minimum):
    total = chart.get('total') or {}
    gap = total.get('gap')
    if gap is None and None not in (total.get('prev'), total.get('curr')):
        gap = total['curr'] - total['prev']
    if not gap:
        return ''
    candidates = []
    for row in chart.get('rows', []):
        if min(row.get('n_curr') or 0, row.get('n_prev') or 0) < minimum:
            continue
        if not row.get('label') or (row.get('gap') or 0) * gap <= 0:
            continue
        # Contributions have separate denominators. Never add them across groups.
        contribution = row.get('contribution') if row.get('partition_ok') else None
        candidates.append((contribution or 0, abs(row['gap']), row))
    if not candidates:
        return ''
    share, magnitude, row = max(candidates, key=lambda x: x[:2])
    direction = '上涨' if gap > 0 else '下滑'
    label = str(chart.get('label') or '该指标')
    statement = f"{row['label']}的{label}{direction}{magnitude:g}pt"
    if share > 0 and row.get('group'):
        statement += f"，在{row['group']}维度内的贡献率为{share:g}%"
    return statement + '。'


def sub_note(row):
    sign = DIRECTION.get(row.get('sign'), 0)
    selected = set(row.get('qids') or ())
    items = [i for i in row.get('sub_metric_items') or ()
             if i.get('qid') not in selected and i.get('label') and i.get('status') not in ('flat','new')
             and (i.get('gap') or 0)*sign > 0]
    items.sort(key=lambda i: (not i.get('significant'), -abs(i['gap'])))
    values = list(dict.fromkeys(i['label'] for i in items))[:2]
    if values:
        return '、'.join(values) + ('同步上涨。' if sign > 0 else '同步下滑。')
    return ''


def prepare(row):
    if row.get('editor_locked') or row.get('manual') or row.get('comparison_policies') or not row.get('qids'):
        return
    if row.get('sign') not in DIRECTION or row.get('horizon') == 'long':
        return
    cols = row['columns']
    minimum = row.get('required_base') or 50
    notes = []
    for chart in row.get('segment_tables') or []:
        chart['focus_note'] = segment_note(chart, minimum)
        if chart['focus_note']:
            notes.append(paragraph(chart['focus_note']))
    if row.get('segment_tables'):
        row['segment_detail'] = cols.get('segment') or []
        cols['segment'] = notes
    if row.get('sub_metric_items'):
        row['sub_note'] = sub_note(row)
        cols['sub_metrics'] = [paragraph(row['sub_note'])] if row['sub_note'] else []
    if row.get('drilldown_tables'):
        target = 'positive' if row['sign'] == 'up' else 'negative'
        selected = []
        for d in row['drilldown_tables']:
            d['source_note'] = d.get('note', '')
            if d.get('polarity') != target or (d.get('n_curr') or 0) < minimum:
                d['note'] = ''
            else:
                d['note'] = client_copy(d.get('note')).replace('仅有本期数据。', '')
            d['focus_note'] = d['note']
            if d['note']:
                selected.append(paragraph(d['note']))
        cols['drilldown'] = selected
    for d in row.get('module_charts') or []:
        d.setdefault('focus_note', '')


def finish(row):
    if row.get('editor_locked') or row.get('manual'):
        return
    cols = row['columns']
    original = cols.get('attribution') or []
    kept, removed = [], []
    for index, p in enumerate(original):
        value = text(p)
        if value.startswith(PEER):
            kept.extend(original[index:])
            break
        if (UNCERTAIN.search(value) or
                row.get('evidence_grade') == '方向存在冲突' or value in ('NA', '待补', '—')):
            removed.append(value)
        else:
            kept.append(p)
    if removed:
        row['internal_review'] = removed
        cols['attribution'] = kept


def highlights(deep):
    """Use finalized evidence-linked findings from the client platform only."""
    client = next((p for p in (deep or {}).get('platforms', []) if p.get('is_client')), {})
    nps = client.get('nps') or {}
    gap = 0 if None in (nps.get('prev'), nps.get('curr')) else nps['curr'] - nps['prev']
    trend = 'up' if gap > 0 else 'down' if gap < 0 else ''
    found = {}
    for row in client.get('rows') or []:
        if (row.get('filtered') or row.get('horizon') == 'long' or row.get('editor_locked')
                or row.get('internal_review') or not row.get('synthesis')):
            continue
        dim = row.get('dimension')
        claim = row['synthesis'][0]['text']
        if not dim or UNCERTAIN.search(claim) or re.search(r'(?<![A-Za-z0-9])[A-Z]\d+[_-]\d+', claim):
            continue
        sign = row.get('sign')
        against = bool(trend) and sign in DIRECTION and sign != trend
        rank = (not against, bool(row.get('key_metrics')), len(set(row['synthesis'][0]['refs'])),
                max((abs(t.get('gap') or 0) for t in row.get('sub_metric_items') or []
                     if t.get('qid') in (row.get('qids') or [])), default=0))
        if dim not in found or rank > found[dim][0]:
            mark = f"（反向{'上升' if sign == 'up' else '下滑'}）" if against else ''
            found[dim] = (rank, mark + claim)
    order = sorted(found, key=lambda dim: found[dim][0], reverse=True)
    return '\n'.join(f"{dim}｜{found[dim][1]}" for dim in order[:3])


def batches(records, budget=4800):
    """Bound cross-row context by character count without clipping quotations."""
    group, size = [], 0
    for record in records:
        length = sum(map(len, record['facts'].values()))
        if group and (size + length > budget or len(group) >= 6):
            yield group
            group, size = [], 0
        group.append(record)
        size += length
    if group:
        yield group


def compare_inputs(original, focused):
    """Evidence size by input variant, not billed tokens."""
    base = {'performance', 'policy'}
    cross = {'segment', 'sub_metrics', 'drilldown'}
    variants = {'A': base, 'B': base | cross, 'C': base | {'quotes'},
                'D': base | cross | {'quotes'}, 'E': base | cross | {'quotes'}}
    return {name: sum(len(value) for facts in (focused if name == 'E' else original)
                      for key, value in facts.items() if key in fields)
            for name, fields in variants.items()}
