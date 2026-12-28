"""Full-pool, question-specific retrieval. A candidate is never proof of causality."""
from collections import defaultdict
from functools import lru_cache
from datetime import date
from urllib.parse import urlsplit
import re
import metric_review as mr

# Words in the local article. Narrow concepts take priority over generic matches.
FACETS = [
 ('评论|评级',r'star ratings?|customer reviews?|product reviews?|buyer reviews?|avis (?:des? )?(?:clients?|acheteurs?)|reseñas de (productos|clientes)|商品评价|买家评论|星级评分'),
 ('追踪|查询订单',r'order tracking|parcel tracking|tracking (?:information|number|updates)|suivi (?:de |des |du )?(?:votre |la |votre )?(?:colis|livraison|commande)|(?:rastreo|seguimiento) de (?:los |tu |su )?(?:pedidos?|envíos?|paquetes?)|物流追踪|订单跟踪'),
 ('支付.*安全|信息安全',r'payment fraud|secure (payments?|checkout)|card fraud|data (?:breach|leak)|paiements? sécuris|fraude.{0,12}(banc|paiement)|données personnelles|pagos? seguros?|datos personales|隐私泄露|支付安全'),
 ('客服|卖家高效',r'customer (?:support|service)|service client|atención al cliente|联系客服|售后客服'),
 ('直播价格',r'live.{0,25}(price display|hidden price|precio oculto|prix affiché)|直播.{0,10}(隐藏价格|标价)'),
 ('直播|短视频|内容丰富',r'\blive shopping\b|\blivestream\w*|shoppable video|\blive commerce\b|vente en direct|vidéos? courtes?|compras en vivo|transmisiones en vivo|直播购物|直播带货|短视频'),
 ('预估|预计',r'promised date|delivery (?:estimate|window)|estimated (?:arrival|delivery)|ETA\b|fecha (?:estimada|prevista)|délais annoncés|date de livraison prévue|预计送达'),
 ('退.*运费',r'free returns?|returns? (fee|cost|postage|shipping)|retours? gratuits?|frais de retour|devoluci[oó]n gratuita|免费退货|退货运费'),
 ('运费券',r'shipping coupon|cup[oó]n.{0,16}env[ií]o|bon de livraison|运费券'),
 ('运费',r'free (delivery|postage|shipping)|shipping (cost|subsid|fees?)|delivery charges?|frais de (port|livraison)|livraison (gratuite|offerte)|env[ií]os? (?:gratis|gratuitos?)|costos? de env[ií]o|包邮|免运费|运费'),
 ('促销.*可信|价格.*可信',r'fake deals?|price (history|transparency)|misleading (?:price|discount)|false discount|réductions? trompeuses?|fausses promotions|prix de référence|descuentos? (?:falsos?|engañosos?)|虚假折扣|价格透明|先涨后降'),
 ('优惠券.*规则|促销.*规则',r'discount rules|coupon terms|voucher (?:terms|rules)|discount stacking|rules? of cumul|cumul des promotions|règles de cumul|reglas.{0,12}cup[oó]n|优惠叠加|优惠券规则|促销规则'),
 ('付款方式|多种支付',r'payment methods?|buy now.{1,10}pay later|paypal|klarna|apple pay|google pay|pago a plazos|m[eé]todos de pago|formas de pago|meses sin intereses|pago en efectivo|paiement en plusieurs|moyens de paiement|支付方式|分期付款'),
 ('送货速度|配送速度',r'(?:next|same|one)[- ]day (?:shipping|delivery|deliveries)|faster deliver|express shipping|entregas? (?:en (?:24|48) horas|al d[ií]a siguiente|el mismo d[ií]a)|recibir al día siguiente|livraison (?:sous \d|en \d|express|le lendemain)|次日达|当日达|物流提速'),
 ('正品|保真',r'authenticity|authentication|counterfeit|authentification|contrefaçon|falsificaciones|鉴定|假货|正品'),
 ('品牌丰富|品类丰富|新品丰富',r'new (brands|categories|range|collection)|joins? (?:the )?(?:platform|marketplace|tiktok shop)|launch(?:ed|es)? on|nouvelles? (?:gammes?|marques?|catégories?)|arrive sur|nuevas (?:marcas|categorías)|入驻|新品|新增品牌|新品类'),
 ('推荐.*不重复|推荐.*多样',r'repetitive|recommendation diversity|repeated recommendations|recomendaciones repetidas|diversidad de recomendaciones|重复推荐|推荐多样'),
 ('推荐',r'personalised recommendations?|recommendation algorithm|product recommendations?|recommandations? personnalisées?|recomendaciones personalizadas|recomendar productos|个性化推荐|推荐算法'),
 ('搜索',r'\bsearch (bar|tool|results|engine|feature|by)\b|visual search|shopping assistant|recherche (visuelle|de produits)|buscador de productos|búsqueda visual|encontrar productos|购物助手|商品搜索|图搜'),
 ('会员',r'prime (?:day|big deal|members|subscription|benefits)|loyalty programme|membership|abonnement|membres prime|suscripci[oó]n|membres[ií]a|会员'),
 ('商家正规|可靠商家|旗舰店',r'verified (seller|store|merchant)|seller verificat|official (shop|store)|boutique officielle|vendeur vérifié|tienda oficial|认证卖家|旗舰店'),
 ('按时|准时',r'late deliver|delayed shipments?|on.time deliver|retards? de livraison|retrasos? en la entrega|配送延误'),
 ('包裹',r'parcel (theft|loss)|lost (?:parcels?|packages?)|colis (?:perdus?|volés?|endommagés?)|paquetes? (?:extraviados?|perdidos?)|包裹丢失'),
 ('售后|客服|退货|退款',r'refund|returns? (?:policy|window|period|process|service)|customer support|rembourse|retour (?:facile|gratuit)|service client|reembolso|devoluciones|atención al cliente|退货|退款|客服'),
 ('创作者专业',r'creator training|expert advice|expert demonstration|training.{0,20}creators|formation des créateurs|capacitación.{0,15}creadores|创作者培训'),
 ('促销|折扣|价格有竞争',r'black friday|prime day|prime big deal|% off|price cut|coupon|discount|voucher|réduction|promotions?|ofertas|descuentos|buen fin|黑五|折扣|优惠'),
]
FACETS=[(re.compile(k),re.compile(p,re.I))for k,p in FACETS]
@lru_cache(maxsize=1000)
def pattern(label, country=''):
    if country=='japan':
        term=next((r for k,_,r in JP_TERMS if re.search(k,label)),None)
        if term:
            base=pattern(label)
            return re.compile('(?:'+term+')'+('|(?:'+base.pattern+')' if base else ''),re.I)
    if re.search('退款速度|退款有保障|申请与退款速度|售后申请易通过|发现以前|商品有吸引力',label):
        return mr.topic(label)
    return next((p for k,p in FACETS if k.search(label)),mr.topic(label))

@lru_cache(maxsize=120)
def entity(brand):
    b={'TikTok Shop':r'tik\s*tok\s*shop|tiktok商城','Rakuten':r'楽天市場|楽天グループ|rakuten','Amazon':r'アマゾン|amazon','Qoo10':r'キューテン|qoo10','Mercado Libre':r'mercado\s*libre|mercadolibre'}.get(brand,re.escape(brand))
    return re.compile(r'(?<![a-z0-9])(?:'+b+r')(?![a-z0-9])',re.I)

def day(value):
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None

def scan(rows, targets, country, start, end):
    """Return bounded ranked lists, keyed by (group, question). No private data leaves the process."""
    start,end=day(start),day(end)
    index=defaultdict(lambda:defaultdict(list))
    for t in targets:
        if t.get('type')!='平台归因' or not t.get('anomaly_id'):
            continue
        for item in t.get('items') or []:
            brand=item.get('brand') or (t.get('brands') or [''])[0]
            p=pattern(item.get('label') or '',country)
            if brand and p and item.get('question_id'):
                index[brand][p].append((t['anomaly_id'],item['question_id']))
    result=defaultdict(list)
    market={'gb':'GB','france':'FR','mx':'MX','japan':'JP','germany':'DE','italy':'IT','br':'BR'}.get(country,country.upper())
    place=re.compile(mr.MARKETS.get(country,r'(?!)'),re.I)
    for j,row in enumerate(rows):
        when=day(row.get('effective_date')) or day(row.get('event_date')) or day(row.get('published_at'))
        published=day(row.get('published_at'))
        if not when or end and (when>end or (published and published>end)):
            continue
        url=str(row.get('article_url') or row.get('url') or '')
        if not url.startswith(('https://','http://')):
            continue
        title=str(row.get('title_original') or row.get('title') or '')
        body=str(row.get('article_body_excerpt') or row.get('body_excerpt') or '')[:9000]
        if len(body)<65 or row.get('content_access') in ('snippet','title','blocked'):
            continue
        lead=title+' '+body[:550]
        source=str(row.get('source_country_guess') or '').upper()
        local=bool(place.search(lead))
        if not local and source not in ('',market,'GLOBAL','UNKNOWN'):
            continue
        pieces=[x.strip() for x in re.split(r'(?<=[.!?])\s+|(?<=[。！？])\s*|[\r\n]+',body) if len(x.strip())>=20]
        for brand,queries in index.items():
            name=entity(brand)
            if not name.search(lead):
                continue
            subject=bool(name.search(title))
            # A marketplace round-up cannot lend another company's fact to this brand.
            rivals=[entity(b) for b in set(index).union(('Amazon','TikTok Shop','Temu','Vinted','eBay','SHEIN','Mercado Libre','Walmart'))
                    if b.casefold()!=brand.casefold() and entity(b).search(title+' '+body)]
            best={}
            for sentence in pieces:
                explicit=bool(name.search(sentence))
                if not explicit and (not subject or rivals):
                    continue
                if any(other.search(sentence) for other in rivals):
                    continue
                if not place.search(sentence) and any(k!=country and re.search(v,sentence,re.I) for k,v in mr.MARKETS.items()):
                    continue
                if re.search(r'cookie policy|all rights reserved|privacy policy|sign up to our newsletter',sentence,re.I):
                    continue
                for p in queries:
                    found=p.search(sentence)
                    if not found:
                        continue
                    score=2*explicit+2*subject+3*local+int(source==market)+2*bool(p.search(title))+int(bool(start and when>=start))
                    if country=="japan" and local and policy_match(brand,url):score+=1
                    if score<3 or p in best and score<=best[p][0]:
                        continue
                    left=max(0,found.start()-135)
                    best[p]=(score,sentence[left:left+350])
            for p,(score,quote) in best.items():
                for key in queries[p]:
                    result[key].append((score,j,quote))
    for key,matches in result.items():
        matches.sort(key=lambda x:(-x[0],x[1]))
    return result

def reserve(rows,targets,country,start,end,limit):
    """Reserve one best passage per question first, rare topics first, then diversify sources."""
    rankings=scan(rows,targets,country,start,end)
    chosen={}
    for depth in range(2):
        for key,hits in sorted(rankings.items(),key=lambda x:(len(x[1]),x[0])):
            if len(chosen)>=limit:
                break
            sources=set()
            for score,j,text in hits:
                row=rows[j]
                try:
                    domain=urlsplit(row.get('article_url') or row.get('url') or '').hostname
                except ValueError:
                    continue
                if domain in sources:
                    continue
                sources.add(domain)
                if len(sources)<=depth:
                    continue
                chosen[j]=row
                break
    return list(chosen.values()),len(rankings)

def review_queue(rows, targets, country, start, end, briefs, cutoff):
    """Preserve strong topical hits overlooked by the synthesis step for human review only."""
    if country not in mr.MARKETS or not day(end):
        return 0
    hits=scan(rows,targets,country,start,end)
    count=0
    for brief in briefs:
        for line in brief.get('rich') or []:
            gaps=set((line.get('survey_match') or {}).get('unmatched',[]))
            partial=bool(gaps and line.get('evidence_status')=='indirect')
            if line.get('kind')!='group' or (not partial and line.get('evidence_status')!='missing'):
                continue
            lower=cutoff(start,line.get('period'))
            if not lower:
                continue
            seen={x.get('url') for x in line.get('excluded_evidence') or []}
            picks=[]
            for item in line.get('items') or []:
                q=item.get('question_id')
                if partial and q not in gaps:continue
                for score,j,text in hits.get((line.get('group_id'),q),[]):
                    if score<7:
                        break
                    row=rows[j]
                    url=row.get('article_url') or row.get('url')
                    published=day(row.get('published_at'))
                    event=day(row.get('effective_date')) or day(row.get('event_date')) or published
                    if url in seen or not published or published>day(end) or not lower<=event<=day(end):
                        continue
                    if row.get('content_access') not in ('body','full') or not re.search(mr.MARKETS[country],
                            ' '.join(str(row.get(k) or '') for k in ('title','article_body_excerpt','body_excerpt'))[:2500],re.I):
                        continue
                    if re.search('généré par une intelligence artificielle|AI.generated article',str(row.get('article_body_excerpt') or row.get('body_excerpt')),re.I):
                        continue
                    try:
                        if not urlsplit(url).hostname:
                            continue
                    except ValueError:
                        continue
                    picks.append(dict(question_id=q,label=item['label'],published_at=str(published),url=url,
                                      title=row.get('title_translated') or row.get('title') or '',passage=text))
                    seen.add(url)
                    break
            if picks:
                line['question_leads']=picks
                count+=1
    return count

# Fixed, non-identifying search vocabulary only. Do not send survey responses.
QUERIES = [
 ('退.*运费', 'return postage costs','frais de retour','costo de devolución'),
 ('运费', 'free shipping threshold','seuil livraison gratuite','envío gratis compra mínima'),
 ('价格.*可信|直播价格','misleading price','prix trompeur','precio engañoso en vivo'),
 ('价格|促销','discount rules','règles de promotion','reglas de cupones'),
 ('预计|预估','estimated delivery date','date de livraison prévue','fecha estimada de entrega'),
 ('配送|送货|物流|包裹|查询订单','delivery tracking','suivi de livraison','rastreo del envío'),
 ('退款|退货|售后','refund approval','délai remboursement','plazo de reembolso'),
 ('搜索|推荐','shopping search recommendations','recommandations produits','búsqueda de productos'),
 ('品类|新品|品牌丰富','new brands launch','nouvelles marques','nuevas marcas'),
 ('支付|付款','payment methods','moyens de paiement','métodos de pago'),
 ('商家|正品','seller verification authenticity','vendeurs vérifiés','vendedores verificados'),
 ('直播|短视频','live shopping features','vente en direct','compras en vivo'),
]
def search_terms(target,country):
    if country=='japan':
        terms=[]
        for item in target.get('items') or []:
            term=next((v for k,v,_ in JP_TERMS if re.search(k,item.get('label') or '')),None)
            if term and term not in terms:terms.append(term)
        return terms[:3]
    index={'gb':1,'france':2,'mx':3}.get(country)
    if not index:
        return []
    terms=[]
    for item in target.get('items') or []:
        phrase=next((row[index] for row in QUERIES if re.search(row[0],item.get('label') or '')),None)
        if phrase and phrase not in terms:
            terms.append(phrase)
    return terms[:3]


# Japanese customer-support and seller-policy vocabulary. Never include interview text.
JP_TERMS = [
 ('正品|假货|真伪','模倣品対策 正規品 認証','模倣品|偽造品|真贋判定|不正商品|AACD'),
 ('商家正规|卖家可信','出店審査 本人確認 強化','出店審査|出店者の本人確認|不正出店'),
 ('质量与描述|描述一致','商品説明 表示 ガイドライン','商品説明|誤認表示|不当表示'),
 ('包装|完好','梱包 破損 防止','梱包|破損対策|緩衝材'),
 ('追踪|物流信息','配送状況 追跡 通知','追跡機能|配送状況|荷物追跡'),
 ('送货速度|配送速度|送达速度','当日配送 翌日配送 エリア拡大','当日(?:お急ぎ便|配送)|翌日配送|配送時間の短縮'),
 ('支付安全|账户安全|盗刷','不正利用対策 本人認証','不正利用|本人認証|なりすまし|不正アクセス'),
 ('搜索|搜到','検索機能 改善 AI','検索機能|検索精度|商品検索|AI検索'),
 ('客服|商家响应','問い合わせ 対応時間 短縮','問い合わせ対応|応答時間|サポート体制'),
 ('海外.*(?:通知|解决)', '海外配送 遅延 補償 通知',r'配送遅延.{0,25}(通知|補償|対応)'),
 ('海外.*卖家.*发货','越境 出荷期限 発送 遅延',r'(?:越境|海外).{0,30}(出荷期限|発送期限|発送遅延)'),
 ('海外.*预计','海外発送 お届け予定日 遅延',r'(?:海外|国際|越境).{0,45}(お届け予定日|配達予定日|配送遅延)'),
 ('海外.*运送','国際配送 所要日数','(?:海外|国際|越境).{0,40}(配送日数|配送時間|輸送期間)'),
 ('运费券','送料無料クーポン 配布条件','(?:送料(?:無料|割引)|配送料).{0,10}クーポン'),
 ('申请.*获批','返品申請 承認 条件','返品.{0,12}(承認|却下|拒否)'),
 ('申请退|退货申请','返品申請 手続き 変更','返品.{0,10}(申請|手続き|リクエスト)'),
 ('退款处理速度|退款速度','返金 所要日数 変更','返金.{0,20}(営業日|日数|処理時間|遅延)'),
 ('退.*运费','返品 送料 負担','返品.{0,10}(送料|費用)'),
 ('预计.*送达|准时','お届け予定日 遅延','お届け予定日|配達予定日|納期遵守率'),
 ('推荐.*重复','おすすめ 重複 表示 改善','(?:おすすめ|推薦|レコメンド).{0,25}(重複|多様性)'),
 ('推荐','おすすめ パーソナライズ 改善','パーソナライズ|レコメンド|おすすめ商品'),
 ('感兴趣的品牌|发现产品','新ブランド 取り扱い 開始','新ブランド|ブランド.{0,8}出店'),
 ('潮流','トレンド 新作 取り扱い','トレンド商品|新作コレクション'),
 ('积分','ポイント 還元 条件 変更','ポイント還元|ポイント付与'),
 ('支付方式','決済方法 追加','決済手段|支払い方法'),
 ('运费','配送料 改定','配送料|送料改定'),
 ('退货|退款','返品 返金 ポリシー 改定','返品条件|返金ポリシー'),
 ('促销|折扣','割引 キャンペーン 条件','割引|クーポン配布'),
]
OFFICIAL_JP={'tiktok shop':'seller-jp.tiktok.com','rakuten':'ichiba.faq.rakuten.net',
             'amazon':'amazon.co.jp','temu':'temu.com/jp','shein':'jp.shein.com','qoo10':'qoo10.jp'}

def policy_match(brand,url):
    try:
        host=(urlsplit(url).hostname or '').lower()
    except ValueError:
        return False
    official=OFFICIAL_JP.get(brand.casefold(),'').split('/')[0]
    return bool(official and (host==official or host.endswith('.'+official)))
