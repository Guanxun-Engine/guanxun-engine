"""Narrow, query-driven BM25 features for local multilingual E5 retrieval."""
import re
import math
from rank_bm25 import BM25Okapi

# A concept contributes only if present in the question AND the passage.
# Do not add a whole category's vocabulary to every question.
_TOPICS = tuple(re.compile(x, re.I) for x in (
    r'评价|评论|差评|口コミ|レビュー|reviews?\b|reseñas?|avis clients?|avaliaç|bewertungen',
    r'人工客服|客服人员|human agent|human support|真人|atendente|falar com uma pessoa|オペレーター',
    r'客服|customer (?:service|support)|service client|atención al cliente|atendimento|カスタマーサービス',
    r'机器人|chatbot|robot|robô|ボット',
    r'退款|返金|refund|reembolso|rembourse|rückerstattung',
    r'退货|返品|returns?\b|retours?\b|devolu|devolver|rückgabe',
    r'折扣|打折|优惠|discount|rabais|réduction|descuento|offres?|promoci|割引',
    r'价格|price|prix|precio|preço|価格|preis',
    r'虚假|误导|欺诈|诈骗|骗术|scam|fraud|deceiv|decepti|mislead|arnaque|engaño|詐欺',
    r'免运费|包邮|free (?:delivery|shipping)|livraison gratuite|envíos? gratis|送料無料',
    r'优惠券|优惠码|折扣码|coupon|cupones|cupón|voucher|promo code|クーポン',
    r'支付|付款|payment|checkout|paiement|pago|pagar|決済',
    r'先买后付|分期|buy now.{0,15}pay later|pagar después|plazos|plusieurs fois|後払い|bnpl',
    r'追踪|跟踪|tracking|rastreo|seguimiento|suivi|追跡',
    r'配送|派送|快递|物流|送达|deliver|logistic|logístic|livraison|entrega|envío|配達',
    r'当日|当天|当日达|same.day|mismo día|jour même|即日',
    r'次日|隔天|翌日|next.day|día siguiente|lendemain',
    r'延误|延迟|delay|delayed|retraso|retard|遅延',
    r'仓库|仓储|配送中心|物流中心|warehouse|fulfil[l]?ment cent|distribution cent|centro logístico|centro de distribución|centre de distribution|entrepôt|物流センター',
    r'直播|ライブ配信|live shopping|livestream|\blives?\b|en vivo|en direct',
    r'商家|卖家|sellers?|merchants?|vendedores|vendeurs?|出店者',
    r'隐私|privacy|données personnelles|privacidad|個人情報',
    r'安全|safety|secure|segur[oa]|sécurité|安心',
    r'假货|仿冒|counterfeit|fake products|falsific|contrefaçon|偽物',
    r'人工智能|智能助手|artificial intelligence|inteligencia artificial|\b(?:AI|IA)\b|intelligence artificielle',
    r'会员|membership|abonnement|membresía|会員',
    r'跨境|cross.border|transfrontal|越境',
    r'关税|进口税|import dut|customs|tariffs?|impuestos?|douane|arancel|関税',
    r'品牌|brands?\b|marques?\b|marcas?\b|ブランド',
    r'退订|取消|cancel[l]?ation|cancelar|annulation|キャンセル',
    r'黑五|黑色星期五|black friday|ブラックフライデー',
    r'真实可信|真实性|虚标|先涨后降|虚假折扣|price history|crossed.out price|fake deal|not real deals|false discount|prix de référence|fausses promotions|descuentos? falsos?',
    r'利润|亏损|盈利|\bprofit\w*|margins?\b|lose money|losses|bénéfice|ganancias?|rentabili',
    r'创作者|网红|creator|creador|influencer|créateur|クリエイター',
    r'销量|销售额|销售增长|sales|ventas|ventes|売上',
))
def features(text):
    return [f't:{j}' for j,rx in enumerate(_TOPICS) if rx.search(text)]

def query_parts(anomaly,focus):
    labels = list(dict.fromkeys(str(i.get('label') or '').strip() for i in anomaly.get('items') or []))
    brands = list(dict.fromkeys(str(b).strip() for b in anomaly.get('brands') or [] if b))
    parts=[]
    for t in [*brands,str(anomaly.get('title') or '').strip(),*labels,focus]:
        if t and not any(t.casefold() in p.casefold() for p in parts):
            parts=[p for p in parts if p.casefold() not in t.casefold()]
            parts.append(t)
    full=' '.join(parts)
    subject=' '.join([*labels,focus]).strip() or full
    for b in brands:
        subject=re.sub(re.escape(b),' ',subject,flags=re.I)
    return full,' '.join(subject.split())

class TopicIndex:
    def __init__(self, passages, tokens):
        self.tokens=[words+features(text) for words,text in zip(tokens,passages)]
        self.index=BM25Okapi(self.tokens) if any(self.tokens) else None

    def weights(self,subject,ngrams):
        if not self.index or not subject:
            return None
        # Avoid Latin substrings matching unrelated words, repeated expansions or platform names.
        # Broad concepts (e.g. price or brand) cannot by themselves establish a narrow intent.
        concepts=features(subject)
        keys=concepts+[x for x in ngrams(subject) if x.startswith(('w:','z2:','z3:'))]
        keys=[k for k in keys if self.index.idf.get(k,0)>0]
        if not keys:return None
        scores=self.index.get_scores(keys)
        peak=float(max(scores,default=0))
        if not math.isfinite(peak) or peak<=0:return None
        return (scores/peak) * min(1., peak / 2.0)


def title_matches(subject, vectors, encoder, count):
    """Optional title channel. A failed auxiliary model must not disable passage E5."""
    if not subject or vectors is None:
        return None
    try:
        values = encoder.similarities(subject, vectors)
        if len(values) == count and all(math.isfinite(float(x)) for x in values):
            return values
    except Exception:
        return None
    return None


def ranking_score(dense, topic, title):
    """Bound changes from the original retrieval score to 0.02 cosine units."""
    title_delta = 0.0 if title is None else .12 * (title - dense)
    delta = max(-.02, min(.02, title_delta - .011 * topic))
    return 15.0 * (dense - .65 + .023 * topic + delta)
