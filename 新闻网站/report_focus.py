"""Create short, direction-specific client copy without losing the underlying tables."""
import re

# Client copy carries no inference and no defensive wording. Any such sentence is dropped whole.
# 推荐可能性 is a metric name, and 无法确认 / 有待提升 / 暂无物流更新 are respondents' own experiences.
UNCERTAIN = re.compile(
    r'(?:缺少|缺乏|尚无|没有|未见).{0,10}(?:体验支撑|反馈支撑|直接反馈|直接佐证|相关依据|足够证据)|'
    r'或可|或会|也许|大致推断|初步(?:判断|认为|推断)|看似|好像|看起来|猜想|据推断|'
    r'尚待|待人工核对|尚难判断|无法判断|有待观察|有待核对|不能排除|或与.{1,35}有关|'
    r'一定程度上|仍需改善|仍需提速|方向一致(?=[。；！？\s]|$)|'
    r'(?<!尽)可能(?!性)|或许|大概|似乎|疑似|推测|猜测|有望|或将|有助于|不排除|按常理|'
    r'(?:带动|导致|推动|拉动|促使|使得)[^。；]{0,16}(?:评分|指标|分数|NPS|满意度)|'
    r'待核|待复核|待验证|待观察|需(?:要)?进一步|'
    r'(?:有待|仍需|尚需|还需|建议|另行|分别)(?:进一步|另行|分别|结合)?(?:核实|验证|确认|核查|核对)|'
    r'(?:暂缺|暂无|尚无|尚缺|缺少|缺乏)(?:直接|可核对的?|的)?(?:依据|证据|材料|解释)|证据不足|'
    r'不足以(?:证明|说明|解释|判断|支撑)|不能(?:直接|单独)?(?:推断|证明|判断因果)|'
    r'尚(?:不|未)(?:能)?(?:判断|确定|证实|证明|确认|核实|一致|明确)|仅供|仅作|仅能说明|只能作|供核对|'
    r'缺少受访者实际接触|未能核实|未经核实|未见(?:直指|本国|与指标|可概括|平台级)|同期材料|线索|本地模型提示')
PEER = ('与竞品对比', '与竞品差距', 'VS ')
DIRECTION = {'up': 1, 'down': -1}


def text(p):
    return ''.join(str(s.get('text') or '') for s in p).strip()


def paragraph(value):
    return [{'text': value, 'style': ''}]


def display_segment(value):
    """Translate survey codes in generated prose only, preserving chart labels."""
    for raw,label in [('Kanto 关东','关东'),('Kinki 关西','关西'),('Kanto','关东'),('Kinki','关西'),
                      ('Others','其他地区'),('Male','男性'),('Female','女性'),
                      ('HIGH','高收入组'),('MEDIUM','中等收入组'),('LOW','低收入组'),
                      ('P3M不发起','近三个月未发起售后者'),('P3M发起','近三个月发起售后者')]:
        value=re.sub(r'(?<![A-Za-z])'+raw+r'(?![A-Za-z])',label,value)
    value=re.sub(r'(?<!\d)35\+(?!\d)(?:岁及以上)?(?:用户)?','35岁及以上用户',value)
    value=re.sub(r'(?<!\d)(18-24|25-34)(?![\d岁])',r'\1岁',value)
    return value


def client_copy(value):
    """Discard the entire uncertain sentence. Never just remove its qualifier."""
    return ''.join(s for s in re.split(r'(?<=[。！？；\n])', value or '')
                   if not UNCERTAIN.search(s)).strip().rstrip('；')


def clean_briefs(briefs, rebuild, brief_text):
    """Last gate for generated claims, whichever template or model wrote them. Returns what was held back."""
    held = []
    for brief in briefs:
        changed = False
        for line in brief.get('rich') or []:
            if line.get('manual') or line.get('added') or line.get('review_status') or line.get('editor_locked'):
                continue
            claim = str(line.get('claim') or '').strip()
            if not UNCERTAIN.search(claim):
                continue
            held.append({'platform': brief.get('platform') or '', 'text': claim})
            line['claim'] = client_copy(claim)
            line['segments'] = rebuild(line, line['claim'], line.get('refs') or [])
            changed = True
        if changed:
            brief['attribution'] = brief_text(brief['rich'])
    return held


def polish_output(briefs, deep, rebuild, brief_text):
    """Remove analysis hedges. Preserve the original wording of questions and testimonials."""
    held = clean_briefs(briefs,rebuild,brief_text)
    for platform in (deep or {}).get('platforms',[]):
        for row in platform.get('rows',[]):
            if row.get('editor_locked') or row.get('manual'):
                continue
            cols = row.get('columns') or {}
            for name in ('performance','attribution','quotes','case','policy','segment','sub_metrics'):
                if name not in cols:
                    continue
                kept = []
                for paragraph_items in cols[name]:
                    value = text(paragraph_items)
                    if name=='performance':
                        for item in paragraph_items:
                            item['text']=re.sub(r'[，,]?方向性观察','',item.get('text',''))
                        if text(paragraph_items):
                            kept.append(paragraph_items)
                        continue
                    analysis = name in ('attribution','segment','sub_metrics') or value.startswith('原声要点')
                    if value in ('待补','待核实','暂无可核对材料') or (analysis and UNCERTAIN.search(value)):
                        row.setdefault('internal_review_copy',[]).append(value)
                        continue
                    kept.append(paragraph_items)
                cols[name]=kept
    return held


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
        peers=[r for r in chart['rows'] if r.get('group')==row['group'] and r.get('partition_ok')]
        if (share>100 and any((r.get('contribution') or 0)<0 for r in peers)
                and abs(sum(r.get('contribution') or 0 for r in peers)-100)<=2):
            statement+='（其他组有反向抵消）'
    return display_segment(statement + '。')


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
        cols['segment'] = notes[:1]
    if row.get('sub_metric_items'):
        row['sub_note'] = sub_note(row)
        cols['sub_metrics'] = [paragraph(row['sub_note'])] if row['sub_note'] else []
    if row.get('drilldown_tables'):
        target = 'positive' if row['sign'] == 'up' else 'negative'
        selected = []
        for d in row['drilldown_tables']:
            d.setdefault('source_note', d.get('note', ''))
            if d.get('polarity') != target or (d.get('n_curr') or 0) < minimum:
                d['note'] = ''
            else:
                d['note'] = client_copy(d['source_note']).replace('仅有本期数据。', '')
                # Keep full option text in the chart. Narrate only a leading,
                # same-direction answer from the current wave.
                choices=[v for v in d.get('items') or [] if v.get('label') and
                         isinstance(v.get('curr'),(int,float)) and 0<v['curr']<=100]
                if (choices and d.get('style')=='matrix'
                        and not any(d.get(k) for k in ('experience','initiated','concern'))
                        and not any(v.get('prev') is not None for v in choices)):
                    top=max(choices,key=lambda v:v['curr'])
                    side='高分' if target=='positive' else '低分'
                    topic=d.get('topic_zh') or row.get('dimension') or ''
                    label=top['label'].replace('[平台]',row.get('platform') or '该平台').rstrip('。')
                    d['note']=f"{topic}{side}原因中，{top['curr']:g}%选择“{label}”（n={d['n_curr']}）。"
            d['focus_note'] = d['note']
            if d['note']:
                selected.append(paragraph(d['note']))
        cols['drilldown'] = selected[:1]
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
                or row.get('internal_review') or not (row.get('synthesis') or row.get('editor_trace'))):
            continue
        dim = row.get('dimension')
        trace=row.get('editor_trace')
        if trace and not any(k.startswith(('反馈','政策')) for k in trace['use']):
            continue
        claim = text(row['columns']['attribution'][0]) if trace else row['synthesis'][0]['text']
        if not dim or UNCERTAIN.search(claim) or re.search(r'(?<![A-Za-z0-9])[A-Z]\d+[_-]\d+', claim):
            continue
        sign = row.get('sign')
        against = bool(trend) and sign in DIRECTION and sign != trend
        rank = (not against, bool(row.get('key_metrics')), len(set(trace['use'] if trace else row['synthesis'][0]['refs'])),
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
