"""Report decision aids. Scores order the evidence; they are not probabilities."""
from collections import defaultdict
from datetime import date
from urllib.parse import urlsplit
import re, math, unicodedata


def split_change(chart, minimum):
    """Symmetric decomposition of a weighted mean, within one exhaustive partition."""
    total = chart['total']
    groups = defaultdict(list)
    for r in chart['rows']:
        groups[r.get('group')].append(r)
    out = []
    for name, members in groups.items():
        if not name or len({m['label'] for m in members}) != len(members) or len(members)<2:
            continue
        if any(m.get('borrowed') or not m.get('partition_ok') for m in members):
            continue
        if any((m.get(k) or 0)<minimum for m in members for k in ('n_prev','n_curr')):
            continue
        a,b = total.get('n_prev'),total.get('n_curr')
        if not a or not b or sum(m['n_prev'] for m in members)!=a or sum(m['n_curr'] for m in members)!=b:
            continue
        within = mix = 0.
        for m in members:
            p,q = m['n_prev']/a, m['n_curr']/b
            within += (p+q)*(m['curr']-m['prev'])/2
            mix += (q-p)*(m['prev']+m['curr'])/2
        residual = total['curr']-total['prev']-within-mix
        if abs(residual)>.15 or abs(within)+abs(mix)<.1:
            continue
        out.append(dict(qid=chart['qid'],group=name,within=round(within,3),mix=round(mix,3),
                        residual=round(residual,3),text=f"{chart['qid']} 按{name}拆分，组内评分变化 {within:+.2f}pt，样本占比变化 {mix:+.2f}pt。"))
    return out


def dominant_mix(splits, sign):
    direction={'up':1,'down':-1}.get(sign,0)
    valid=[s for s in splits if s['mix']*direction>=.5 and abs(s['mix'])>abs(s['within'])+.3]
    if not valid:
        return ''
    s=max(valid,key=lambda v:abs(v['mix']))
    return f"{s['qid']} 按{s['group']}拆分，样本占比变化的影响大于组内评分变化。"


def policy_scope(card):
    text = ' '.join(str(card.get(k) or '') for k in ('title','key_fact','audience','scope','eligibility'))
    patterns = [('新客',r'新用户|新客|首单|new customers|first order|primera compra|nouveaux clients|初回'),
                ('会员',r'会员专享|限会员|members.only|prime members|réservé aux membres|会員限定|solo miembros'),
                ('部分地区',r'限部分地区|部分城市|selected (cities|areas)|ciudades seleccionadas|一部地域'),
                ('部分商品',r'指定商品|部分商品|selected (items|products)|productos seleccionados|対象商品'),
                ('商家',r'卖家|商家|seller|vendeur|vendedor|出店者')]
    return '、'.join(label for label,pat in patterns if re.search(pat,text,re.I)) or '覆盖未核实'


def policy_events(records, line):
    """Merge only within an already scoped row and preserve every distinct source."""
    events = []
    for day,url,card in records:
        start,end = line.get('_field_start',''),line.get('_field_end','')
        effective = str(card.get('effective_date') or '')[:10]
        expired = str(card.get('expiry_date') or card.get('end_date') or '')[:10]
        if end and day>end or start and expired and expired<start:
            continue
        scope = policy_scope(card)
        key = (day, scope, str(card.get('brand') or '').casefold(), str(card.get('event_id') or ''))
        fact = re.sub(r'[\W_]+','',unicodedata.normalize('NFKC',card['key_fact']).casefold())
        grams = {fact[i:i+3] for i in range(len(fact)-2)}
        numbers = re.findall(r'\d+(?:\.\d+)?%?',card['key_fact'])
        signs = re.findall(r'取消|上调|下调|提高|降低|暂停|恢复|不再|没有|increase|decrease|not\b',card['key_fact'].lower())
        duplicate = next((e for e in events if e['key']==key and numbers==e['numbers'] and signs==e['signs']
            and (fact==e['fact'] or (len(grams)>=12 and len(grams&e['grams'])>=.86*len(grams|e['grams'])))),None)
        if duplicate:
            duplicate['sources'].append((url,card))
            continue
        timing = '生效' if effective else '事件日期，生效日未核实'
        if start and day<start:
            timing += '，调研前已发生'
        elif end and day<=end and start:
            timing += '，调研期间，接触情况待核'
        events.append(dict(key=key,day=day,sources=[(url,card)],grams=grams,numbers=numbers,signs=signs,
                           fact=fact,scope=scope,timing=timing))
    return events


TOPICS = {
    '商品与描述相符':r'货不对板|与描述不符|实物不符|图片不符|描述不一致|not as described|does not match|no coincide|非正規',
    '商品品质':r'质量|材质|做工|破损|quality|defect|calidad|qualité|品質',
    '配送时效':r'时效|送达|配送速度|发货|延误|迟到|delivery|delayed|dispatch|livraison|entrega|配送',
    '退款进度':r'退款|退钱|到账|退回来|refund|reembolso|remboursement|返金',
    '售后沟通':r'客服|联系卖家|customer service|service client|atención al cliente|問い合わせ',
    '价格可信度':r'价格|折扣|优惠|虚标|price|discount|precio|prix|割引',
    '商品真伪':r'假货|正品|仿冒|counterfeit|authentic|falso|contrefaçon|偽物',
    '支付体验':r'支付|付款|payment|paiement|pago|決済',
}
def topics(text):
    return {t for t,pat in TOPICS.items() if re.search(pat,text,re.I)}


def assess(row, facts):
    """Rank independent explanations. Repeated articles count as one source class."""
    strength = {'segment':3,'drilldown':4,'quotes':2,'policy':1,'sub_metrics':1}
    if any(d.get('n_prev') is None for d in row.get('drilldown_tables') or []):
        strength['drilldown'] = 2
    flagged = any(s.get('unverified') for p in (row.get('columns') or {}).get('policy', []) for s in p)
    if flagged or '生效日未核实' in facts.get('policy','') or '覆盖未核实' in facts.get('policy',''):
        strength['policy'] = 0
    weights = {k:v for k,v in strength.items() if k in facts}
    options = defaultdict(list)
    for k in ('drilldown','quotes','policy'):
        if k in weights:
            for t in sorted(topics(facts[k])):
                options[t].append(k)
    if 'segment' in weights and (not row.get('decomposition') or any(abs(x['within'])>=.1 for x in row['decomposition'])):
        options['特定人群评分变化'].append('segment')
    if any(abs(x['mix'])>=.5 and x['mix']*({'up':1,'down':-1}.get(row.get('sign'),0))>0
           for x in row.get('decomposition',[])):
        options['样本结构变化'].append('segment')
    names = {'segment':'同题人群','quotes':'个别原声','policy':'政策','drilldown':'下钻','sub_metrics':'细分指标'}
    alternatives = []
    for t,refs in options.items():
        score = sum(weights[k] for k in refs)
        if t=='样本结构变化':
            score = 5 if dominant_mix(row['decomposition'],row.get('sign')) else 2
        if refs==['policy']:
            note = '缺少用户接触证据'
        elif refs==['quotes']:
            note = '仅有个案'
        elif t=='样本结构变化':
            note = '与组内变化分开解读'
        else:
            note = '核对方向和基期'
        alternatives.append(dict(topic=t,refs=refs,weight=score,note=note,
                                 sources='、'.join(names[k] for k in refs)))
    return dict(weights=weights,alternatives=sorted(alternatives,key=lambda a:-a['weight']))


def connect(platforms):
    """Compare rows of a single platform, period and direction; never move citations."""
    for p in platforms:
        groups = defaultdict(list)
        for row in p.get('rows',[]):
            row['related_findings'] = []
            if (row.get('editor_locked') or row.get('filtered') or row.get('horizon')=='long'
                or row.get('comparison_policies') or row.get('sign') not in ('up','down')
                or row.get('evidence_grade')=='方向存在冲突'):
                continue
            for item in row.get('assessment',{}).get('alternatives',[]):
                if not set(item['refs']) & {'quotes','drilldown'}:
                    continue
                groups[str(row.get('period')),row['sign'],item['topic']].append(row)
        for (_,sign,topic), rows in groups.items():
            dims = list(dict.fromkeys(r.get('dimension') for r in rows if r.get('dimension')))
            if len(dims)<2:
                continue
            finding = '、'.join(dims)+'均'+('回落' if sign=='down' else '改善')+'，两处材料都提及'+topic+'，需核查是否为同一问题。'
            for r in rows:
                r['related_findings'].append(finding)


def pace(text):
    slow = re.search(r'慢|延误|延迟|迟到|好久|等待较长|时间延长|很久|没收到|才发货|不快|slow|delay|late\b|tardó|retraso|retard|遅い',text,re.I)
    quick = re.search(r'很快|立即|马上|发货快|准时|提前送达|及时到账|fast|quick|on time|instant|rápid|à temps|早い',text,re.I)
    return int(bool(quick))-int(bool(slow))


def counterexample(text,quote):
    shared = topics(text)&topics(quote)&{'配送时效','退款进度'}
    return bool(shared and pace(text)*pace(quote)<0)


def voice_check(rows):
    """Use a local embedding as a review signal only. No user quotes go to a remote model."""
    import semantic_retrieval as sem
    for r in rows:
        r.pop('voice_review',None)
    jobs = []
    for r in rows:
        quotes = [q.get('zh') or q.get('en') or q.get('text') for q in r.get('verbatims',[])]
        text = ''.join(s.get('text','') for para in r['columns'].get('attribution',[])[:2] for s in para)
        if text and quotes and '待核实' not in text:
            jobs.append((r,text,[str(q)[:500] for q in quotes if q]))
    if not jobs:
        return
    vectors = None
    if (sem.MODEL_DIR/'tokenizer.json').exists():
        vectors,_ = sem.prepare([s for _,_,quotes in jobs for s in quotes])
    pos = 0
    for row,text,quotes in jobs:
        review = []
        for q in quotes:
            overlap = sorted(topics(text)&topics(q))
            score = None
            if vectors is not None:
                try:
                    val = float(sem.similarities(text[:350],vectors[pos:pos+1])[0])
                    if math.isfinite(val):
                        score = round(val,3)
                except Exception:
                    pass
            pos += 1
            caution = '主题待核对'
            if overlap:
                caution = '同主题，需核对方向'
            if score is not None and score < .75:
                caution = '语义匹配较弱，需复核'
            if counterexample(text,q):
                caution = '方向可能相反，不作支持证据'
            review.append(dict(topics=overlap,similarity=score,note=caution))
        row['voice_review'] = review
