"""Deterministic evidence checks shared by news synthesis and survey tables."""
import re
from functools import lru_cache

# Match the construct in the question, not just its dimension or a brand in the headline.
_RULES = [
    ('独特有趣',r'独特|特色商品|新奇|unique products|unusual products|originalit[eé]|productos [uú]nicos'),
    ('直播/短视频中的商品有吸引力',r'商品吸引力|商品有吸引力|选品|product appeal|appealing products|productos atractivos|produits attrayants'),
    ('货描相符|描述相符',r'货描|货不对板|符合描述|与描述|as described|match.{0,12}description|conforme.{0,10}description|corresponde.{0,16}descripci'),
    ('运费券',r'运费券|免邮券|shipping voucher|shipping coupon|coupon.{0,15}livraison|cup[oó]n.{0,12}env[ií]o'),
    ('退款速度|申请与退款速度',r'退款速度|到账|退款时效|refund.{0,20}(days?|time|slow|fast|quick|delay)|(?:faster|slow|quick).{0,12}refund|d[eé]lai.{0,18}rembourse|reembolso.{0,18}(tard|tiempo|r[aá]pid)'),
    ('售后申请易通过',r'申请.{0,10}(批准|通过|拒绝)|refund approval|approv.{0,10}return|approuv.{0,10}retour|aproba.{0,12}devoluci'),
    ('推荐.*不重复|推荐.*多样',r'重复推荐|推荐.{0,10}(多样|重复|单一)|repetitive|same (products|items)|recommend.{0,20}(diverse|variety)|mêmes produits|recomenda.{0,25}(mismo|variedad|repet)'),
    ('短视频有吸引',r'短视频|short video|shoppable video|courtes vid[eé]os|videos cortos'),
    ('直播有吸引',r'直播|live(stream| shopping| sale| commerce)|en vivo'),
    ('退.*运费', r'退.{0,8}(运费|免邮)|return (shipping|postage|fee)|frais de retour|devoluci[oó]n gratis'),
    ('运费|配送费', r'运费|免邮|包邮|shipping (fee|cost)|free (delivery|shipping)|frais de (port|livraison)|livraison gratuite|env[ií]o(s)? (grat|car|barat)|costo de env'),
    ('预估|预计', r'预估|预计|承诺.{0,6}送达|estimated (delivery|arrival)|delivery (estimate|window)|\beta\b|date (pr[eé]vue|estim[eé]e)|fecha (estimada|prometida)'),
    ('准时|按时送达',r'按时|准时|迟到|延误|on time|late delivery|delayed|[àa] temps|retard|a tiempo|retras'),
    ('追踪|查询订单',r'追踪|跟踪|查单|查询订单|track(ing)?|suivi|rastreo|seguimiento'),
    ('送货速度|配送速度',
     r'次日达|当日达|送货速度|配送速度|配送时效|配送时长|时效提升|加快配送|极速达|更快收到|收到订单.{0,8}更长|'
     r'(?:配送|快递|派送|物流|包裹).{0,8}(?:延误|延迟|中断|停派|变慢|缓慢|提速|加快)|暂停.{0,10}(?:派送|配送|揽收)|停派|'
     r'翌日配送|即日配送|配送(?:速度|遅延|遅れ)|配達(?:速度|遅延|遅れ)|遅配|荷受け停止|配送.{0,10}遅く|早く届く|'
     r'next.day|same.day|fast(?:er)? (?:shipping|delivery)|slow(?:er)? (?:shipping|delivery)|'
     r'delivery (?:speed|time|delay\w*|disruption\w*)|shipping delay\w*|delayed (?:shipping|delivery)|'
     r'livraison rapide|d[eé]lai\w* de livraison|retard\w* de livraison|'
     r'entrega r[aá]pida|retraso\w* en (?:la )?entrega|demora\w* en (?:la )?entrega|atraso\w* na entrega|'
     r'consegn\w* (?:veloc\w*|rapid\w*)|ritard\w* (?:nelle |di )?consegn\w*|sciopero.{0,16}(?:pacchi|poste|corrier\w*)|'
     r'lieferzeit\w*|schnelle\w* lieferung|lieferverz[öo]gerung\w*'),
    ('包裹|丢包',r'破损|丢包|丢件|损坏|damage|lost parcel|colis perdu|paquete (perdido|dañado)'),
    ('价格.*(可信|真实)|促销.*可信',r'虚假(促销|折扣|价格)|先涨后降|价格.*(欺诈|透明|真实|误导)|fake (discount|price)|misleading (deal|price)|faux prix|precio(s)? (falso|engañoso|real)'),
    ('促销.*规则|优惠券.*规则',r'优惠.*(门槛|规则|条款)|促销规则|(?:coupon|discount|promo) (terms|rules|explanations|conditions)|conditions des offres|reglas de promoci'),
    ('价格|折扣|促销',r'折扣|优惠|黑五|大促|降价|涨价|价格|便宜|贵|black friday|discount|% off|coupon|pric(e|ing)|cheap|expensive|prix|r[eé]duction|cher\b|precio|barat|descuento|caro'),
    ('发现以前|探索新|发现新',r'发现新|探索新|新品发现|discover (new|unknown)|d[eé]couvr.{0,12}nouve|descubr.{0,12}nuev'),
    ('推荐',r'推荐|个性化商品|recommend|personali[sz]|recommand|recomend|sugerenci'),
    ('搜索|搜寻',r'搜索|搜索框|search|recherche|busca|b[uú]squeda'),
    ('品类|商品品牌丰富|商品新潮|新品丰富',r'品类|上新|新品|种类|商品丰富|品牌入驻|assortment|variety|selection|categories|gamme|choix|vari[eé]t[eé]|variedad|surtido'),
    ('商家正规|可靠商家|旗舰店',r'认证商家|店铺认证|官方店|商家治理|旗舰店|可信商家|verified (seller|shop)|official store|vendeur v[eé]rifi|tienda oficial'),
    ('正品|保真',r'正品|假货|仿冒|打假|authentic|counterfeit|fake product|contrefa|falsific|originales'),
    ('商品质量|产品质量',r'商品质量|产品质量|质检|品控|货不对板|质量|quality|defective|qualit[eé]|calidad|defectuoso'),
    ('评论|评级',r'评论|评价|评分|评级|reviews?|rating|avis|reseña|calificaci'),
    ('会员',r'会员|订阅|membership|subscription|\bprime\b|abonnement|membres[ií]a'),
    ('支付.*安全',r'支付安全|欺诈|盗刷|安全支付|secure payment|fraud|paiement s[eé]curis|pago seguro'),
    ('支付|付款',r'支付|付款|分期|payment|instalment|paiement|pago|cuotas'),
    ('客服|解决问题',r'客服|投诉|售后服务|customer (service|support)|service client|atenci[oó]n al cliente'),
    ('退款|退货|退换货|售后|权益',r'退款|退货|退换货|售后|消费者保障|refund|returns?\b|rembourse|retour|devoluci|reembolso'),
    ('创作者专业',r'培训|创作者认证|创作者专业|creator training|creator academy|formation des cr[eé]ateurs'),
    ('真实|夸大',r'虚假宣传|夸大|内容真实|误导|misleading|exaggerat|trompeu|engaños'),
    ('商品介绍|讲解',r'讲解|商品介绍|产品演示|product (demo|description)|descripci[oó]n|d[eé]monstration'),
    ('直播|短视频|内容.*吸引',r'直播|短视频|轮播|互动工具|live(stream| shopping| sale| commerce)|shoppable video|vid[eé]o|en vivo'),
]
RULES = [(re.compile(k),re.compile(v,re.I)) for k,v in _RULES]
@lru_cache(maxsize=2048)
def topic(label):
    return next((pattern for key,pattern in RULES if key.search(label)),None)

def matches(label, text):
    pattern=topic(label)
    return bool(pattern and pattern.search(text))

def wave(value):
    m=re.fullmatch(r'(?:20)?(\d\d)\s*[Qq]([1-4])',str(value).strip())
    return int(m[1])*4+int(m[2]) if m else None

def comparison(row):
    a,b=row.get('prev_period'),row.get('curr_period')
    if not a or not b:
        return '较上期'
    delta=wave(b)-wave(a) if None not in (wave(a),wave(b)) else None
    return {1:'环比',4:'同比'}.get(delta,f'较{a}')

def scope(row):
    a,b=row.get('prev_period'),row.get('curr_period')
    return f'{a} → {b}' if a and b else '上期 → 本期'

def crossing(prev,curr):
    if prev*curr>=0:
        return ''
    return ('由落后转领先' if curr>0 else '由领先转落后')+f'，相对变化 {curr-prev:+.1f}pt'

_DISCOUNT=re.compile(r'(?:(up to|as much as)\s+)?(\d{1,3}(?:\.\d+)?)\s*%\s*off\b',re.I)
_NUM=r'(?:[一二三四五六七八九十两]+|\d+(?:\.\d+)?)'
_CN_DISCOUNT=re.compile(r'(?:最高可享|最高|最低|低至|可享|享受|享|打)?'+_NUM+r'折(?!扣)')
def _discounts(source):
    source=source or ''
    deals=set(_DISCOUNT.findall(source))
    for pct in re.findall(r"(?:descuentos?|rebajas?|réductions?|remises?)\s+(?:de |allant )?(?:hasta (?:el )?|jusqu[’']à\s*-?)(\d{1,3})\s*(?:%|por ciento)",source,re.I):
        deals.add(('up to',pct))
    for pct in re.findall(r'hasta (\d{1,3})\s*(?:%|por ciento) de descuento',source,re.I):
        deals.add(('up to',pct))
    return deals

def normalize_discount(text,source):
    deals=_discounts(source)
    if len(deals)!=1:
        return text
    qualifier,pct=deals.pop()
    if not 0<float(pct)<=100:
        return text
    cleaned=re.sub(r'(最高可享|最高|低至|可享|享受|享|打)\s+(?=\d+\s*折)',r'\1',text or '')
    return _CN_DISCOUNT.sub(('最高' if qualifier else '')+f'减{pct}%',re.sub(r'(\d)\s+折',r'\1折',cleaned))

def discount_note(source):
    deals=_discounts(source)
    if len(deals)==1:
        qualifier,pct=deals.pop()
        if 0<float(pct)<=100:
            return ('最高' if qualifier else '')+f'减{pct}%'
    return ''

def survey_readout(line, siblings):
    """Use measured contrasts when the cause remains unknown. Keep the comparison base explicit."""
    if line.get('horizon')=='long' or line.get('sign') not in ('up','down'):
        return ''
    focus=[x for x in line.get('items') or [] if x.get('gap') is not None and x.get('label')]
    if not focus:
        return ''
    def key(x):
        return (bool(x.get('significant')),abs(x['gap']))
    main=max(focus,key=key)
    other=[x for l in siblings if l.get('dimension')==line.get('dimension')
           and l.get('period')==line.get('period') and l.get('horizon')==line.get('horizon')
           and l.get('segment')==line.get('segment') for x in l.get('items') or []
           if x.get('gap') is not None and x['gap']*main['gap']<0 and x.get('label')]
    def move(x):
        return '“'+x['label']+'”'+('上升' if x['gap']>0 else '下降')+f"{abs(x['gap']):.1f}pt"
    if other:
        contrast=max(other,key=key)
        return move(main)+'，同期'+move(contrast)+'。两项走势分化，建议分别核实'
    if len(focus)>1:
        distinct={x['label']:x for x in sorted(focus,key=key)}
        top=sorted(distinct.values(),key=key,reverse=True)[:2]
        if len(top)>1:
            return '，'.join(move(x) for x in top)+'。'+('两项均达显著水平' if all(x.get('significant') for x in top) else '仅作趋势观察')
    return ''

def number_conflict(text,source):
    if not source:
        return False
    def amounts(t):
        # Compare within units. Unknown conversions are left for review, never guessed.
        result=set()
        for v,u in re.findall(r'(\d+(?:\.\d+)?)\s*(%|％|美元|欧元|英镑|比索|USD|GBP|EUR|MXN)',t,re.I):
            result.add((float(v),{'％':'%','美元':'USD','英镑':'GBP','欧元':'EUR','比索':'MXN'}.get(u,u.upper())))
        for u,v in re.findall(r'([$£€])\s*(\d+(?:\.\d+)?)',t):
            if u!='$':
                result.add((float(v),{'£':'GBP','€':'EUR'}[u]))
        return result
    known=amounts(source)
    return any((v,u) not in known and any(k==u for _,k in known) for v,u in amounts(text))

MARKETS = {
    'france':r'法国|\bfrance\b|french', 'gb':r'英国|\buk\b|united kingdom|british',
    'mx':r'墨西哥|m[eé]xico|mexican', 'br':r'巴西|bra[sz]il',
    'japan':r'日本|japan', 'us':r'美国|united states|纽约州',
    'germany':r'德国|germany|deutschland','italy':r'意大利|italy|italia\b',
}
def check_card(card,items,brand,market=''):
    c=dict(card)
    src=str(c.get('evidence_excerpt') or '')
    for key in ('key_fact','excerpt','mechanism','news_detail','title'):
        if c.get(key):
            c[key]=normalize_discount(c[key],src)
    fact=c.get('key_fact') or c.get('title') or ''
    reason=''
    market={'fr':'france','uk':'gb','jp':'japan','de':'germany','it':'italy'}.get(market,market)
    local_text=fact+' '+str(c.get('geo_label') or '')
    scope=c.get('geo_scope')
    foreign=any(k!=market and re.search(v,fact,re.I) for k,v in MARKETS.items())
    if market in MARKETS and foreign and not re.search(MARKETS[market],local_text,re.I):
        reason='非目标市场'
    if re.search(r'将上线|拟推出|计划推出|计划上线|将推出|即将发布|plans to (launch|roll out)',fact,re.I):
        reason='仅有计划，未核实落地'
    if c.get('geo_scope') in ('other_country','global') or c.get('geo_label') in ('其他国家','全球'):
        reason='非目标市场'
    elif c.get('before_period') or c.get('after_fieldwork'):
        reason='事件超出比较期'
    elif number_conflict(fact,src) or number_conflict(c.get('mechanism') or '',src):
        reason='金额或百分比与原文不一致'
    elif c.get('platform') and brand and c['platform'].lower()!=brand.lower() and brand.lower() not in (fact+' '+src).lower():
        # News publisher names are sometimes stored in platform. Only block explicit rivals.
        if c['platform'].lower() in ('tiktok shop','amazon','temu','shein','vinted','ebay','mercado libre','instagram'):
            reason='平台不符'
    topic_extra = ' '.join(str(c.get(k) or '') for k in ('evidence_excerpt', 'news_detail', 'excerpt'))
    if brand:
        name=r'tik\s*tok\s*shop|tiktok商城|\btts\b' if brand.lower()=='tiktok shop' else re.escape(brand)
        rival = r'(?<![a-z])(?:TikTok\s*Shop|Amazon|TEMU|SHEIN|Vinted|eBay|Instagram|Mercado Libre|Rakuten|Qoo10|Dailymotion)(?![a-z])'
        def scoped(value):
            parts=re.split(r'[；;。]|[，,]\s*(?='+rival+')',value,flags=re.I)
            kept=[]
            for part in parts:
                if not re.search(rival,part,re.I):
                    kept.append(part)
                    continue
                # A comparison target is not evidence of the target taking action.
                if re.search(rival,re.sub(name,' ',part,flags=re.I),re.I):
                    continue
                if re.search(r'(挑战|对标|相比|追赶|赶超|超越|竞争对手|against|versus|vs\.?)\s*(?:'+name+')',part,re.I):
                    continue
                kept.append(part)
            if len(kept)==len(parts):
                return value
            return '。'.join(x for x in kept if re.search(name,x,re.I))
        fact=scoped(fact)
        if not fact:
            reason='新闻主体不符'
        for field in ('key_fact','title','evidence_excerpt','news_detail','excerpt','mechanism'):
            if c.get(field):
                c[field]=scoped(str(c[field]))
        topic_extra=' '.join(str(c.get(k) or '') for k in ('evidence_excerpt','news_detail','excerpt')) if fact else ''
    known=[x for x in items if topic(x.get('label') or '')]
    hit=[x for x in known if matches(x['label'],fact+' '+topic_extra)]
    if re.search(r'物流中心|仓储|出货能力|运力|仓库|分拣中心|配送中心|fulfil[l]?ment cent',fact,re.I):
        unsupported = []
        for item in items:
            label = item.get('label','')
            if re.search('包裹完好|包装完好|无破损', label) and not re.search('破损|损坏|完好|包装保护|破損|damage',fact,re.I):
                unsupported.append(item)
            if re.search('订单状态|追踪|跟踪|物流可视', label) and not re.search('订单状态|追踪|跟踪|轨迹|物流可视|追跡|tracking',fact,re.I):
                unsupported.append(item)
        hit = [item for item in hit if item not in unsupported]
        if unsupported and not hit:
            reason = reason or '产能信息未说明包裹保护或订单追踪'
    c['matched_qids']=[x.get('question_id') for x in hit]
    if known and len(known)==len(items) and not hit and not reason and c.get('role') != 'background':
        reason='与具体题意不符'
    if c.get('role')=='contradict' and re.search(r'成交|销售额|卖出|销量|GMV|交易额',fact,re.I):
        if not any(re.search(r'成交|销售额|销量|GMV|交易额',x.get('label',''),re.I) for x in items):
            reason='交易规模不能反驳体验指标'
    if reason:
        c.update(exclusion=reason,role='background',role_label='仅供复核',role_reason=reason)
    return c

def prepare(cards,targets,expired,market=''):
    result=[]
    for card in cards:
        target=targets.get(card.get('anomaly_id')) or {}
        if not target:
            result.append(card)
            continue
        brands=target.get('brands') or ['']
        platform=str(card.get('platform') or '').lower()
        brand=next((b for b in brands if b.lower() in platform),brands[0] if len(brands)==1 else '')
        items=[x for x in target.get('items') or [] if not brand or not x.get('brand') or x['brand']==brand]
        c=check_card(card,items,brand,market)
        if expired(card):
            c.update(exclusion='事件超出比较期',role='background',role_label='仅供复核',role_reason='事件超出比较期')
        result.append(c)
    return result

_NEG=re.compile(r'虚假|不准|太贵|难以|不好|糟糕|缺少|太慢|不够|失望|不符|不足|昂贵|退步|\b(bad|poor|worse|slow|expensive|misleading|disappoint\w*|late|inaccurate|lack\w*|hard|difficult|delayed|unreliable|limited|never|not|should|needs?|manque|mauvais\w*|cher|trop|retard|difficile|lent\w*|incertain\w*|il serait|pas|deber[ií]a\w*|falt\w*|mala?|caro\w*|lento\w*|poco\w*|dif[ií]cil|peor|tarda\w*|empeor\w*|engaños\w*|menos|complicad\w*)\b',re.I)
_POS=re.compile(r'丰富|喜欢|方便|清晰|便宜|准确|提升|改善|满意|可靠|很好|\b(great|good|faster|easy|improved|excellent|reliable|better|love|wide|variety|accurate|affordable|cheap|bon\w*|fiable|rapide|facile|bien|mejor\w*|bueno\w*|barat\w*|r[aá]pido\w*|f[aá]cil|amplia|aime|appr[eé]cie|satisfait\w*|parfait\w*|me gusta|encanta|satisfech\w*)\b',re.I)
# More precise than news topic matching. A quote about creators recommending a
# product does not establish that the personalised feed became more accurate.
QUOTE_CONTEXT = [(re.compile(label),re.compile(context,re.I)) for label,context in [
    ('内容.*吸引|直播有吸引|短视频有吸引',r'有趣|好看|无聊|吸引|互动|观看|engag|fun\b|interesting|entertain|watch|boring|attract|int[eé]ress|amusant|diverti|regarder|atractiv|entreten|aburrid'),
    ('推荐.*相关|准确.*推荐|推荐.*准确',r'算法|个性化|感兴趣|符合.*(喜好|需求)|algorith|personaliz|personnalis|personalis|precise|relevant|accurate|tailored|preference|my interests|mes goûts|mes int[eé]r[eê]ts|mis gustos|mis intereses|preferenci|acertad'),
    ('商品价格有竞争力',r'便宜|价格|更贵|比价|price|cheaper|affordable|expensive|prix|cher\b|precio|barat|caro'),
    ('付款方式多样|多种支付',r'多种|多样|选项|支付方式|methods?|options?|choices?|moyens?|modes?|opciones|m[eé]todos|formas de pago'),
    ('按时送达|准时|送货速度',r'物流|包裹|到货|送达|配送|发货|delivery|parcel|shipping|courier|arriv|livraison|colis|entrega|paquete|llega|env[ií]o'),
    ('退款有保障|消费者权益|消费者保障',r'保障|保护|guarantee|protection|covered|prot[eé]g|garanti|protecci[oó]n|garant[ií]a'),
    ('退款.*政策|退换货政策',r'政策|条款|规则|policy|rules|terms|conditions|politique|pol[ií]tica|reglas'),
    ('卖家高效|客服高效',r'处理|响应|解决|resolv|respond|reply|resolution|r[eé]pond|r[eé]sol|atenci[oó]n|respuest|soluci'),
    ('新品丰富|商品新潮',r'新品|新款|潮流|new (products|items|release)|trendy|latest|nouveau|novedad|nuevos productos'),
    ('商品品牌丰富',r'品牌|brands?\b|marque|marca'),
    ('直播价格',r'直播|\blives?\b|livestream|en vivo|en direct'),
]]

def quote_labels(text,items,sign,polarity):
    if not items:
        return []
    labels=[]
    for clause in re.split(r'[。；;！？!?]|\.\s+|但是|不过|但|\b(?:but|yet|however|mais|pourtant|par contre|pero|aunque|sin embargo)\b',text,flags=re.I):
        neg=bool(_NEG.search(clause) or re.search(r'\b(no|nunca|sin|pas|jamais)\s+(?:me\s+)?(?:gusta|aime|satisfait|fiable|funciona)|不(?:喜欢|满意|方便|准确)',clause,re.I))
        pos=bool(_POS.search(clause)) and not neg
        # A critical survey prompt can elicit praise. Require an explicit
        # complaint before using an answer to illustrate a declining metric.
        neg = neg or bool(re.search(r'延误|不满|麻烦|差劲|收费|误导|\b(missing|wrong|damaged|confusing|delays?|retras\w*|complicad\w*|peor|no era|quejad\w*|déception|déçu\w*|compliqu\w*)\b',clause,re.I))
        if (sign=='up' and neg) or (sign=='down' and not neg):
            continue
        if not (pos or neg) and polarity=='neutral':
            continue
        for item in items:
            label=item.get('label','')
            if any(k.search(label) and not v.search(clause) for k,v in QUOTE_CONTEXT):
                continue
            if matches(label,clause) and label not in labels:
                labels.append(label)
    return labels

