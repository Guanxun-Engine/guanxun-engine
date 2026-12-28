"""本地 NLI 对照新闻正文和指标的两种变化方向，供归因复核。"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from threading import Lock

REVISION = "8adb042d524ecd5c26d3e3ba0e3fbcf7e2d0864c"
MODEL = "MoritzLaurer/mDeBERTa-v3-base-mnli-xnli"
MODEL_DIR = (
    Path(__file__).resolve().parent / "models" / "mdeberta-v3-base-xnli" / REVISION
)
LABELS = {
    "aligned": "方向一致",
    "opposite": "方向相反",
    "unclear": "证据不足",
    "flat": "指标持平",
    "no_body": "缺少正文",
    "brand_unknown": "品牌未核实",
    "unavailable": "本地核查不可用",
}
LABELS.update(
    limited_offer="原文有条件免运费",
    other_market="其他市场的限定优惠",
    item_offer="限定商品或时段的价格条款",
    terms_review="优惠条款待核实",
)

# 仅关注直接影响消费者体验的事实性表述；纯基建扩容/尚未调整/仅移除但未提消费者感知等保持 unclear
_NON_EVENT_GUARD = re.compile(
    r"没有改变|保持不变|保持原价|未变|没有提及|未提及|未公布|尚未公布|尚未调整|没有披露|未调查|据え置|据えお|"
    r"no change|unchanged|no customer sentiment|not mentioned|"
    r"(?:增设|增加)[^，。]{0,12}(?:装卸泊位|车辆).{0,20}$|"
    r"招募.{0,10}司机|"
    r"管理画面.{0,12}変更|"
    r"仅[^，。]{0,10}(?:移除|下架).{0,15}未调查",
    re.I,
)
_SPECULATIVE_GUARD = re.compile(
    r"尚未|拟推出|拟增加|可能导致|might cause|may cause|見込み|目前.{0,8}仍按时",
    re.I,
)

# Pass 2 领域表：(指标匹配正则, 主题锚点正则, 中文简洁事实假设, 英文简洁事实假设, 正向结果线索, 负向结果线索)
FACT_DOMAINS = [
    (
        r"配送速度|送货速度|配送.*快|送货.*快|delivery speed|fast delivery",
        r"配送|送达|送货|到货|次日达|当日达|数小时达|翌日|翌々日|即日|遅延|遅配|遅れ|短縮|履约|物流|delivery|shipping|deliveries|entrega|entregas|envío|atraso|rápid[ao]|demora|洪水|台风|暴雪",
        ("配送速度加快，包裹更快或当日次日送达。", "配送延误、停运、中断或到货变慢。"),
        ("Delivery speed is faster with quicker or same-day arrival.", "Delivery is delayed, disrupted, or slower."),
        r"提速|加快|缩短|次日达|当日达|数小时达|翌日配送|即日配送|更快收到|缩短到|小时内送达|扩区|扩大配送|无人配送|無人配送|自动配送|自動配送|翌々日.{0,20}翌日|faster|same-day|next-day|entrega (?:en horas|em|rápida)|mismo día|más rápido",
        r"延误|延迟|停运|中断|荷受け停止|遅延|遅配|遅れ|延长|变慢|推迟|积压|爆仓|罢工|slow(?:er|ed)|delay(?:ed|s)?|atraso|demora|retraso|huelga|greve",
    ),
    (
        r"包裹完好|配送可靠|指定方式放置|按指示配送|parcel.*(?:intact|reliable)",
        r"置き配|誤配|配送|配達|包裹|投递|盗难|盗窃|擅自|损坏|parcel|delivery|deliveries|misdeliver|drop-off",
        ("包裹投递准确可靠，按指定方式安全送达。", "包裹出现误配、擅自放置、丢失被盗或损坏投诉。"),
        ("Parcels are delivered reliably according to customer instructions.", "Parcels suffer misdelivery, theft, damage, or placement complaints."),
        r"准确可靠|安全送达|改善投递|配送可靠性提升|无人配送|無人配送|自动配送|自動配送|扩大区域|reliable delivery",
        r"误配|誤配|盗难|盗窃|擅自(?:放置|置配|置き配)|勝手(?:に|の)置き配|损坏|破损|丢件|投诉|不満噴出|原则必须化|原則必須化|misdeliver|theft|damaged|complaint",
    ),
    (
        r"运费|配送费|shipping fee|delivery fee",
        r"运费|配送费|免邮|包邮|免运费|送料|配達料|shipping fee|delivery fee|free shipping|frete|envío gratis",
        ("运费降低或提供免运费包邮优惠。", "运费上涨、免邮门槛提高或取消免邮。"),
        ("Shipping fees are lowered or free shipping is offered.", "Shipping fees rose or free shipping thresholds increased."),
        r"免运费|包邮|免费配送|运费补贴|下调.*配送费|降低.*运费|送料(?:が|は)?無料|free (?:shipping|delivery)|frete grátis|envío gratis|envío gratuito",
        r"运费上涨|送料.*(?:値上げ|引き上げ)|配送费.*(?:提高|上涨|增加)|免邮门槛提高|取消包邮|higher shipping|twice the previous standard fee",
    ),
    (
        r"退款|返金|售后.*(?:体验|服务)|客服|refund|customer service",
        r"退款|返金|退赔|入账|到账|客服|机器人|工单|refund|payout|reembolso|estorno|atendimento|chatbot|customer service",
        ("退款更快到账或售后服务顺畅。", "退款变慢、延迟或客服售后受阻。"),
        ("Refunds are faster and customer service works smoothly.", "Refunds take longer, are delayed, or customer service fails."),
        r"极速退款|即时退款|退款.*(?:提速|更快|缩短|减半|改善)|reembolso (?:rápido|instantâneo)|Pix|faster refund|sooner",
        r"退款.*(?:延迟|延误|变慢|延长|拖延|迟缓)|入账.*延长|(?:time|wait).*(?:increased|longer)|refund delay|机器人循环|难以转接人工|投诉|complaint|demora|reembolso.*retraso",
    ),
    (
        r"退货|返品|return",
        r"退货|返品|退换货|退货仓|取货点|return|devolución|devolução",
        ("退货流程方便，或新增退货仓库与网点。", "退货手续麻烦、门槛提高或退货遭到拒绝。"),
        ("Returning items is easier or more return drop-offs opened.", "Returning items is difficult, restricted, or rejected."),
        r"退货仓|退货点|取货点|退货.*(?:方便|便捷|顺畅|简化)|免费退货|返品倉庫|return (?:warehouse|drop-off)|free return|devolución gratis|ponto de coleta",
        r"退货.*(?:难|麻烦|被拒|受阻|投诉|门槛提高)|拒退|返品拒否|rejected return",
    ),
    (
        r"价格|促销|折扣|积分|优惠券|会员|price|promo|discount|point|coupon|member",
        r"价格|降价|涨价|低价|售价|结账|折扣|促销|优惠券|优惠|满减|补贴|积分|返还|关税|免税|税率|五折|半价|折|大促|黑五|感谢祭|値下げ|値上げ|セール|割引|クーポン|ポイント|会員|Prime|price|discount|coupon|tariff|tax|promo|preço|desconto|cupom|arancel|meses sin intereses|promoci|oferta|rebaja",
        ("价格实惠，或推出了折扣、优惠券和补贴。", "价格上涨、加税或优惠吸引力下降。"),
        ("Prices are cheaper or discounts and subsidies are offered.", "Prices increased due to tariffs or reduced discounts."),
        r"折扣|最高[一二三四五六七八九]?五?折|半价|优惠券|满减|补贴|降价|低价|极低售价|实现低价|积分返还|分期免息|大促|周年大促|感谢祭|黒五|黑五|Prime Day|Hot Sale|Buen Fin|安く買える|paid less|discount|coupon|subsidy|cheap|descuento|cupón|meses sin intereses|promoción|promociones|oferta|ofertas|rebaja|más barato|menos de \d",
        r"涨价|加价|更贵|价格上升|推高成本|推高售价|税负|加税|关税逆风|撤销小额免税|小额免税.*取消|免税取消|値上げ|高くな|price.*(?:hike|increase)|tariff|import tax|de minimis|arancel|subida de precios|aument[ao].*costos",
    ),
    (
        r"商品质量|货描相符|quality|description|authentic|正品",
        r"质量|品质|品控|检验|质检|有害|甲醛|铅|危险品|危险物品|危険物品|假货|伪物|偽物|召回|不良|货描|合规|quality|counterfeit|recall|safety|hazardous|defect",
        ("商品品质可靠合规，或平台加强质检提升安全性。", "商品被检出有害物质、危险品、假货或质量缺陷。"),
        ("Quality inspections and safety checks protect products.", "Counterfeits, hazardous substances, or defects were found."),
        r"导入.*检验室|入库预检|加强质检|品质管控|官方正品|质量.*(?:提升|改善)|検査室|品質管理",
        r"有害物质|有害物質|致癌|甲醛|重金属|超标|危险品|危险物品|危険物品|假货|伪物|偽物|劣质|粗悪品|召回|缺陷|抽检不合格|安全隐患|被检出|counterfeit|hazardous|formaldehyde|lead|recall|defect",
    ),
    (
        r"搜索|检索|查找|推荐|search",
        r"搜索|检索|查找|推荐|AI搜索|语义搜索|ChatGPT|算法|search|recommendation|búsqueda",
        ("搜索匹配与个性化推荐更加准确方便。", "搜索杂乱、广告过多或推荐重复不准确。"),
        ("Search matching and personalized recommendations improved.", "Search results are cluttered, misleading, or repetitive."),
        r"智能搜索|AI搜索|ChatGPT|精准推荐|搜索优化|查找方便|búsqueda con IA",
        r"广告过多|搜索不准|推荐重复|虚假商品|误导|cluttered|misleading",
    ),
    (
        r"商家.*(?:正规|可信)|卖家.*(?:认证|可信|服务|信用|违规|治理)|评价|评论|\bseller\b.*(?:trust|verif|reput)|merchant|\breview\b",
        r"商家|卖家|店铺|出店|入驻|评价|评论|刷单|认证|违规|清退|信任|信頼|seller|merchant|verified|review|trust|vendedor|tienda oficial",
        ("平台加强店铺认证与治理，提升卖家可信度。", "存在不良商家、提高卖家成本、刷评造假或信任度下降。"),
        ("Seller verification improves merchant trustworthiness.", "Seller misconduct or declining buyer trust occurred."),
        r"店铺认证|官方店铺|优质商家|合规门槛|强化治理|更信任|信頼して|verified seller|tienda oficial",
        r"信任.*(?:低|下降|下滑|低下)|提高卖家成本|加大压力|sube los costos|不良商家|刷单|虚假评价|やらせ|欺诈|投诉|scam|fake review",
    ),
    (
        r"直播|短视频|内容|发现新品牌|engaging content|content|discovery",
        r"直播|短视频|视频|带货|创作者|达人|发现式|内容|AI音声|语音|LIVE|ライブ|ショート動画|コンテンツ|creator|live commerce|video|en vivo",
        ("直播带货、创作者内容或发现式购物丰富且有吸引力。", "直播或视频存在AI克隆滥用或低质同质化问题。"),
        ("Live commerce and creator content engage shoppers.", "AI misuse, fake claims, or spam harms content quality."),
        r"品牌日|达人直播|LIVE拍卖|创作者|发现式购物|发现新商品|热门|走红|大赏|热销|好评|点赞|魅力|live commerce|creator",
        r"音声クローン|AI(?:生成)?(?:语音|视频).{0,10}(?:规制|投诉|批评|滥用|同质)|被指|商业化.*饱和|过度美化|同质化|模板化|虚假|误导|やらせ|DSA違反|spam",
    ),
    (
        r"支付|隐私|个人信息|安全|payment|privacy|security|safety",
        r"支付|钱包|隐私|个人信息|泄露|诈骗|詐欺|欺诈|防骗|风控|保护|担保|security|privacy|fraud|scam|breach|payment|fraude|estafa|seguridad|Mercado Pago",
        ("支付保障、风控或隐私保护措施得到加强。", "发生数据泄露、诈骗、虚假链接或安全风险。"),
        ("Payment security or privacy protection improved.", "Data leaks, scams, or payment risks occurred."),
        r"支付安全|交易担保|数字钱包|反诈|防诈骗|保护隐私|风控升级|金融普惠|inclusión financiera|セキュリティ強化|buyer protection|Modo Blindado",
        r"泄露|漏えい|诈骗|詐欺|欺诈|盗刷|虚假|违规|诉讼|scam|fraud|breach|leak|fraude|estafa|golpe|ciberestafa",
    ),
]
_LOCK = Lock()

FEE_METRIC = re.compile(
    r"运费|配送费|shipping (?:fees?|costs?)|delivery (?:fees?|charges?)|送料|配送料",
    re.I,
)
FEE_WAIVER = re.compile(
    r"(?:送料|配送料|配達料)(?:が|は|を)?無料|免(?:除)?(?:运费|配送费)|(?:运费|配送费)(?:全免|免费|减免至零)|包邮"
    r"|free (?:shipping|delivery)|(?:shipping|delivery) (?:is |will be )?free",
    re.I,
)
ELIGIBILITY = re.compile(
    r"会員|会员|メンバー|members?\b|対象注文|対象商品|满\s*\d|以上|指定(?:订单|地区|商品)|"
    r"eligible|qualifying|orders? (?:over|above|of at least)|or more",
    re.I,
)
UNCERTAIN_TERMS = re.compile(
    r"終了|廃止|取りやめ|無料に(?:は)?ならない|無料ではない|対象外|検討|予定|かもしれ|"
    r"取消|不再|尚未|拟推出|计划|不适用|不包邮|不免运费|并非|"
    r"no longer|not (?:eligible|free|available)|cancel(?:led|ed)?|discontinu|considering|propos|may offer|ended|will end",
    re.I,
)
# 仅将明确限定受益人的表述用于跨市场判断。报道语言、美元和美国时间都不说明受益人所在地。
BENEFICIARY_MARKETS = {
    "us": re.compile(
        r"米国のみで提供|仅在美国提供|available only in the (?:US|United States)|(?:米国|アメリカ)の(?:プライム|Prime)?会員|美国(?:的)?(?:Prime\s*)?会员|"
        r"(?:US|U\.S\.) (?:Prime )?members|members in the (?:US\b|United States)",
        re.I,
    ),
    "japan": re.compile(
        r"日本(?:国内)?の(?:プライム|Prime)?会員|日本(?:的)?(?:Prime\s*)?会员|"
        r"(?:Japanese (?:Prime )?members|members in Japan)",
        re.I,
    ),
}


def scoped_item_price(body, label):
    if FEE_METRIC.search(label) or not re.search(
        "价格|価格|competitive price|affordable price", label, re.I
    ):
        return {}
    for sentence in re.split(r"(?<=[。！？!?])|[\r\n]+", body):
        qualifier = re.search(
            r"対象商品|特定商品|対象機種|「[^」]{2,70}」を|期間中|指定商品|部分商品|指定机型|select(?:ed)? (?:items|products)|during the sale",
            sentence,
            re.I,
        )
        price = re.search(
            r"値下げ|値上げ|％引き|%引き|降价|涨价|折扣|price (?:cut|increase)|discount",
            sentence,
            re.I,
        )
        if qualifier and price:
            status = (
                "terms_review" if UNCERTAIN_TERMS.search(sentence) else "item_offer"
            )
            return dict(
                status=status,
                scope_quote=sentence.strip(),
                assessment_method="原文价格适用范围",
            )
    return {}


def scoped_shipping_offer(body, label, target_market):
    if not FEE_METRIC.search(label):
        return {}
    # 保留整句里的商家、门槛、币种和渠道，不把另一项优惠的数字拼进来。
    sentences = re.split(
        r"(?<=[。！？!?])|(?<![A-Z]\.)(?<=\.)\s+(?=[A-Z])|[\r\n]+", body
    )
    sentences = [part for part in sentences if part.strip()]
    for i, raw in enumerate(sentences):
        sentence = raw.strip()
        if not (FEE_WAIVER.search(sentence) and ELIGIBILITY.search(sentence)):
            continue
        market = {
            code
            for code, pattern in BENEFICIARY_MARKETS.items()
            if pattern.search(sentence)
        }
        target = {"jp": "japan", "usa": "us"}.get(target_market, target_market)
        status = "limited_offer"
        following = sentences[i + 1].strip() if i + 1 < len(sentences) else ""
        if UNCERTAIN_TERMS.search(sentence) or (
            following and UNCERTAIN_TERMS.search(following)
        ):
            status = "terms_review"
            if following and UNCERTAIN_TERMS.search(following):
                start = body.find(sentence)
                end = body.find(following, start + len(sentence)) + len(following)
                sentence = body[start:end]
        elif (
            len(market) == 1
            and target
            and target not in market
            and not re.search(
                r"(?:米国|美国|日本|Japan|United States|US)\s*(?:和|と|及び|及|、|and|&)\s*"
                r"(?:米国|美国|日本|Japan|the US|United States|US)",
                sentence,
                re.I,
            )
        ):
            status = "other_market"
        return dict(
            status=status,
            scope_quote=sentence,
            offer_market=",".join(sorted(market)),
            assessment_method="原文条款抽取",
            target_market=target,
        )
    return {}


# 用指标原文选假设，以免跨国家复用同一题号时把它解释成不同指标。
STATEMENTS = [
    (
        r"配送速度|配送.*更?快|送货.*快|delivery speed|fast delivery",
        "订单送达消费者的时间缩短了。",
        "订单送达消费者的时间变长了。",
        "配送が以前より速くなった。",
        "配送が以前より遅くなった。",
    ),
    (
        r"运费.*(?:竞争力|便宜|实惠)|shipping fees?.*(?:competitive|affordable)",
        "消费者支付的运费降低了。",
        "消费者支付的运费提高了。",
        "利用者が支払う配送料が以前より安くなった。",
        "利用者が支払う配送料が以前より高くなった。",
    ),
    (
        r"商家.*(?:正规|可信)|sellers?.*(?:legitimate|trustworthy)",
        "平台上的商家更值得消费者信任了。",
        "平台上的商家更不值得消费者信任了。",
        "販売者の信頼性が向上した。",
        "販売者の信頼性が低下した。",
    ),
    (
        r"内容.*吸引力|engaging content",
        "平台内容对用户更有吸引力了。",
        "平台内容对用户的吸引力下降了。",
        "コンテンツが利用者にとって魅力的になった。",
        "コンテンツの魅力が低下した。",
    ),
]


# Observable hypothesis pairs are kept separate from the survey interpretation.
DOMAIN_PAIRS = [
    (
        r"退款.*(?:到账|快|速度)|返金.*(?:早|速)|refund.*(?:time|speed|fast)",
        r"退款|返金|refund|口座|payout",
        ("退款到消费者账户的时间缩短了。", "退款到消费者账户的时间变长了。"),
        (
            "購入者への返金にかかる時間が短くなった。",
            "購入者への返金にかかる時間が長くなった。",
        ),
        (
            "Buyers receive refunds sooner than before.",
            "It takes longer for buyers to receive refunds.",
        ),
    ),
    (
        r"(?<!运费)价格.*(?:竞争力|便宜|实惠)|competitive pric|affordable price|販売価格",
        r"价格|结账|售价|販売価格|支払額|小売価格|price|checkout|basket",
        ("消费者购买商品的实际价格降低了。", "消费者购买商品的实际价格提高了。"),
        (
            "消費者が商品を買う価格が安くなった。",
            "消費者が商品を買う価格が高くなった。",
        ),
        ("Shoppers pay less for the goods.", "Shoppers pay more for the goods."),
    ),
    (
        r"退货.*(?:方便|顺畅)|便捷退货|售后.*(?:易|方便)|easy return",
        r"退货|返品|售后|返金|return|refund",
        ("消费者办理退货比以前更方便了。", "消费者办理退货比以前更困难了。"),
        ("利用者が返品しやすくなった。", "利用者が返品しにくくなった。"),
        ("It became easier for buyers to return items.", "It became harder for buyers to return items."),
    ),
    (
        r"商品质量|货描相符|product quality",
        r"质量|品質|有害|假货|偽物|quality|defect",
        ("平台商品的质量和可靠性提高了。", "平台商品出现了质量问题或安全风险。"),
        ("商品の品質や安全性が向上した。", "商品の品質問題や有害物質リスクが指摘された。"),
        ("Product quality improved.", "Product quality issues or risks were reported."),
    ),
    (
        r"促销折扣|积分奖励|优惠券|discount|point",
        r"折扣|促销|积分|セール|割引|ポイント|クーポン|discount|sale|point",
        ("平台提供了更有吸引力的促销折扣或积分优惠。", "平台缩减了促销折扣或积分优惠。"),
        ("セール割引やポイント還元が充実した。", "セール割引やポイント還元が縮小した。"),
        ("The platform offered more attractive discounts or points.", "The platform reduced discounts or points."),
    ),
    (
        r"包裹完好|配送可靠|指定方式放置|按指示配送",
        r"置き配|誤配|配送|配達|荷物|parcel|delivery",
        ("包裹投递和按指示放置更加准确可靠了。", "包裹出现了误配、擅自放置或投递不可靠的问题。"),
        ("置き配や配達がより確実になった。", "誤配や無断置き配など配達トラブルが増えた。"),
        ("Parcel placement and delivery became more reliable.", "Parcel misdelivery or placement complaints increased."),
    ),
]
LEGACY_DOMAINS = [
    (
        r"配送|送货|包裹|注文|配達|届|delivery|deliveries|parcels?",
        "Customers receive their orders faster.",
        "Customers receive their orders more slowly.",
    ),
    (
        r"运费|配送费|送料|配達料|shipping fee|delivery fee",
        "Customers pay less for delivery.",
        "Customers pay more for delivery.",
    ),
    (
        r"商家|卖家|信任|販売者|信頼|seller|merchant|trust",
        "Buyers trust sellers more than before.",
        "Buyers trust sellers less than before.",
    ),
    (
        r"内容|コンテンツ|content",
        "Users find the content more appealing.",
        "Users find the content less appealing.",
    ),
]
for (pattern, up, down, up_ja, down_ja), (anchor, up_en, down_en) in zip(
    STATEMENTS, LEGACY_DOMAINS
):
    DOMAIN_PAIRS.insert(
        0, (pattern, anchor, (up, down), (up_ja, down_ja), (up_en, down_en))
    )

CALIBRATION = Path(__file__).with_name("nli_calibration.json")


def domain_input(label, brand, body):
    domain = next((d for d in DOMAIN_PAIRS if re.search(d[0], label, re.I)), None)
    if not domain:
        return (
            body[:1000],
            (
                f"{brand}的消费者更认同“{label}”了。",
                f"{brand}的消费者对“{label}”的认同下降了。",
            ),
            False,
        )
    matches = list(re.finditer(domain[1], body, re.I))
    start = max(0, matches[0].start() - 120) if matches else 0
    premise = body[start : start + 1000]
    lang_index = (
        3
        if re.search(r"[ぁ-んァ-ン]", premise)
        else (2 if re.search(r"[一-龥]", premise) else 4)
    )
    return premise, domain[lang_index], True


@lru_cache(maxsize=1)
def calibration():
    cfg = json.loads(CALIBRATION.read_text("utf-8"))
    if cfg["model_revision"] != REVISION:
        raise ValueError("方向分类头与模型版本不匹配")
    return cfg


@lru_cache(maxsize=1)
def runtime():
    import onnxruntime as ort
    from tokenizers import Tokenizer

    import os

    opts = ort.SessionOptions()
    # 原来固定 3 个线程；多核机器上多给一些，留一半核给网页和其他任务
    opts.intra_op_num_threads = max(3, min(8, (os.cpu_count() or 4) // 2))
    session = ort.InferenceSession(
        str(MODEL_DIR / "model_quantized.onnx"),
        opts,
        providers=["CPUExecutionProvider"],
    )
    tokenizer = Tokenizer.from_file(str(MODEL_DIR / "tokenizer.json"))
    tokenizer.enable_truncation(max_length=384)
    tokenizer.enable_padding(pad_id=0, pad_token="[PAD]")
    labels = json.loads((MODEL_DIR / "config.json").read_text("utf-8"))["label2id"]
    return tokenizer, session, labels


def infer(premise, up, down):
    # 同一段正文配同一组假设句只算一次：同一条新闻常对应多个现象、多个人群，以前约一半是重复计算
    features, scores, excerpt = _infer_cached(premise, up, down)
    return features.copy(), scores.copy(), excerpt


@lru_cache(maxsize=4096)
def _infer_cached(premise, up, down):
    import numpy as np

    with _LOCK:
        tokenizer, session, labels = runtime()
        pairs = tokenizer.encode_batch([(premise, up), (premise, down)])
        inputs = {
            "input_ids": np.asarray([p.ids for p in pairs], dtype=np.int64),
            "attention_mask": np.asarray(
                [p.attention_mask for p in pairs], dtype=np.int64
            ),
        }
        logits = session.run(None, inputs)[0]
    weights = np.exp(logits - logits.max(axis=1, keepdims=True))
    probs = weights / weights.sum(axis=1, keepdims=True)
    features = np.tanh(
        (
            logits[:, [labels["entailment"], labels["contradiction"]]]
            - logits[:, [labels["neutral"]]]
        )
        / 4
    ).ravel()
    end = max(
        (
            end
            for seq, (_, end) in zip(pairs[0].sequence_ids, pairs[0].offsets)
            if seq == 0
        ),
        default=0,
    )
    return features, probs[:, labels["entailment"]], premise[:end]


# 归因说明（mechanism）本身说的是好消息还是坏消息。只在词表规则看不出方向时用；
# 2026-11-17 用三组共 117 句核过：阈值 1.5 时没有判反的，看不出就返回空串。
_GOOD_NEWS = ("对消费者来说这是好消息。", "对消费者来说这是坏消息。")
TEXT_POLARITY_THRESHOLD = 1.5


@lru_cache(maxsize=512)
def text_polarity(text, threshold=TEXT_POLARITY_THRESHOLD):
    text = str(text or "").strip()
    if not text:
        return ""
    try:
        import numpy as np

        with _LOCK:
            tokenizer, session, labels = runtime()
            enc = tokenizer.encode_batch([(text, _GOOD_NEWS[0]), (text, _GOOD_NEWS[1])])
            logits = session.run(
                None,
                {
                    "input_ids": np.asarray([e.ids for e in enc], dtype=np.int64),
                    "attention_mask": np.asarray([e.attention_mask for e in enc], dtype=np.int64),
                },
            )[0]
    except Exception:
        return ""
    e_id, c_id = labels["entailment"], labels["contradiction"]
    diff = float((logits[0, e_id] - logits[0, c_id]) - (logits[1, e_id] - logits[1, c_id]))
    return "up" if diff >= threshold else ("down" if diff <= -threshold else "")


def _focus_premise(body, anchor_re, max_chars=460):
    sentences = [s.strip() for s in re.split(r"(?<=[。！？!?])|(?<![A-Z]\.)(?<=\.)\s+(?=[A-Z])|[\r\n]+", body) if s.strip()]
    if not sentences:
        return body[:max_chars]
    pat = re.compile(anchor_re, re.I)
    scored = [(len(pat.findall(s)), i == 0, -i, s) for i, s in enumerate(sentences) if pat.search(s) or i == 0]
    scored.sort(reverse=True)
    picked, total_len = [], 0
    for _, _, _, sent in scored:
        if total_len and total_len + len(sent) > max_chars:
            continue
        picked.append(sent)
        total_len += len(sent) + 1
        if total_len >= max_chars:
            break
    return "\n".join(picked)[:max_chars] or body[:max_chars]


def _factual_judge(body, label, gap):
    dom = next((d for d in FACT_DOMAINS if re.search(d[0], label, re.I)), None)
    if not dom:
        return None
    _, anchor_re, zh_pair, en_pair, up_cue_re, dn_cue_re = dom
    prem = _focus_premise(body, anchor_re)
    if not re.search(anchor_re, prem, re.I):
        return None
    if _NON_EVENT_GUARD.search(prem) or _SPECULATIVE_GUARD.search(prem):
        return None
    pair = zh_pair if re.search(r"[\u4e00-\u9fff\u3040-\u30ff]", prem) else en_pair
    import numpy as np

    with _LOCK:
        tokenizer, session, labels = runtime()
        enc = tokenizer.encode_batch([(prem, pair[0]), (prem, pair[1])])
        logits = session.run(
            None,
            {
                "input_ids": np.asarray([p.ids for p in enc], dtype=np.int64),
                "attention_mask": np.asarray([p.attention_mask for p in enc], dtype=np.int64),
            },
        )[0]
    w = np.exp(logits - logits.max(axis=1, keepdims=True))
    probs = w / w.sum(axis=1, keepdims=True)
    e_id, c_id = labels["entailment"], labels["contradiction"]
    nli_diff = float((logits[0, e_id] - logits[0, c_id]) - (logits[1, e_id] - logits[1, c_id]))
    up_hits = len(re.findall(up_cue_re, prem, re.I))
    dn_hits = len(re.findall(dn_cue_re, prem, re.I))
    cue_sign = 1 if (up_hits > 0 and dn_hits == 0) else (-1 if (dn_hits > 0 and up_hits == 0) else 0)
    pred_sign = 0
    method = "factual-domain-nli"
    if cue_sign:
        cue_hits = up_hits if cue_sign > 0 else dn_hits
        veto_limit = -2.2 if cue_hits >= 2 else -1.35
        if nli_diff * cue_sign >= veto_limit:
            pred_sign = cue_sign
            method = "factual-domain-cue+nli"
    elif abs(nli_diff) >= 1.15:
        pred_sign = 1 if nli_diff > 0 else -1
    if not pred_sign:
        return None
    return dict(
        status="aligned" if (pred_sign > 0) == (gap > 0) else "opposite",
        decision_method=method,
        premise=prem,
        up=pair[0],
        down=pair[1],
        up_score=round(float(probs[0, e_id]), 4),
        down_score=round(float(probs[1, e_id]), 4),
    )


def judge(body, label, brand, gap, target_market=""):
    if gap == 0:
        return {"status": "flat"}
    if not body or not body.strip():
        return {"status": "no_body"}
    import numpy as np

    clean_body = body.strip()
    premise, (up, down), known = domain_input(label, brand, clean_body)
    features, scores, excerpt = infer(premise, up, down)
    status = "unclear"
    method = "原始蕴含分"
    if known:
        method = "domain-head-v1"
        cfg = calibration()
        logits = features @ np.array(cfg["weights"]) + np.array(cfg["bias"])
        weights = np.exp(logits - logits.max())
        prob = weights / weights.sum()
        best = int(prob.argmax())
        if (
            best < 2
            and prob[best] >= cfg["minimum"]
            and max(scores) >= cfg["min_entailment"]
        ):
            status = "aligned" if (best == 0) == (gap > 0) else "opposite"
    elif max(scores) >= 0.65 and abs(scores[0] - scores[1]) >= 0.25:
        status = "aligned" if (scores[0] > scores[1]) == (gap > 0) else "opposite"
    # An explicit unchanged outcome or a forecast is kept for review.
    if re.search(
        r"没有改变|保持不变|保持原价|据え置|据えお|no change|unchanged|尚未|可能导致|might cause|may cause|見込み",
        excerpt,
        re.I,
    ):
        status = "unclear"
    result = dict(
        status=status,
        decision_method=method,
        premise=excerpt,
        up=up,
        down=down,
        up_score=round(float(scores[0]), 4),
        down_score=round(float(scores[1]), 4),
    )
    if status == "unclear":
        factual = _factual_judge(clean_body, label, gap)
        if factual:
            result.update(factual)
    scope = scoped_shipping_offer(clean_body, label, target_market) or scoped_item_price(
        clean_body, label
    )
    if scope:
        result["nli_status"] = result["status"]
        result.update(scope)
    return result


# 只有这几类用途的新闻会用到方向核查结果；背景、排除的新闻不再逐条跑模型。
# 以前每条新闻都跑，新闻一多（上千条）“核对证据”这一步要在 CPU 上算二三十分钟，看起来像卡住。
CHECKED_ROLES = {"main", "support", "contradict", "review"}

# 本地模型没装（onnxruntime / 模型文件缺失）时，适用范围规则照常执行：
# 只面向其他市场的限定优惠不能因为模型缺失而留作主要证据（issue #7）
# onnxruntime 找不到模型文件时抛的是它自己的 NoSuchFile，不是 FileNotFoundError
# 只有“依赖没装 / 模型文件缺失或损坏”这类持续不可用才对整批走规则兜底；
# 单条推理异常（InvalidArgument、RuntimeException 等）只记录该条，下一条照常跑模型
MODEL_MISSING = {"ModuleNotFoundError", "FileNotFoundError", "NoSuchFile", "InvalidProtobuf", "InvalidGraph"}


def model_missing_failure(exc: BaseException) -> bool:
    return type(exc).__name__ in MODEL_MISSING


def scoped_without_model(body, label, target_market):
    result = {"status": "unavailable"}
    scope = scoped_shipping_offer(body, label, target_market) or scoped_item_price(
        body, label
    )
    if scope:
        result["nli_status"] = result["status"]
        result.update(scope)
    return result


def review_cards(cards, rows_by_id, targets, brand_matches, target_market="", progress=None):
    cached = lru_cache(maxsize=256)(judge)
    counts = {}
    failure = ""
    model_broken = False
    to_check = [card for card in cards if card.get("role") in CHECKED_ROLES]
    for card in cards:
        if card.get("role") not in CHECKED_ROLES:
            card["local_nli"] = []
    total = len(to_check)
    if progress is not None:
        progress(0, total)
    for done, card in enumerate(to_check, start=1):
        if progress is not None and (done == total or done % 5 == 0):
            progress(done, total)
        row = rows_by_id[card["article_id"]]
        checks = []
        for item in targets[card["anomaly_id"]].get("items", []):
            brand, label = item["brand"], item["label"]
            body = str(row.get("article_body_excerpt") or row.get("body_excerpt") or "")
            is_paywall = row.get("content_access") in {"paywall", "partial_paywall"} or row.get("content_method") in {"paywall", "partial_paywall"}
            if row.get("article_body_fetch_status") == "snippet" or row.get("content_access") in {"snippet", "paywall", "partial_paywall"}:
                body = ""
            if not body and not is_paywall:
                for cand in (row.get("summary_translated"), row.get("summary"), card.get("news_detail")):
                    cand_text = str(cand or "").strip()
                    if len(cand_text) >= 55:
                        body = cand_text
                        break
            if body:
                lead_parts = [
                    str(card.get("key_fact") or "").strip(),
                    str(row.get("title_display_zh") or row.get("title_translated") or "").strip(),
                    str((row.get("_rag_paragraphs_by_target") or {}).get(card.get("anomaly_id")) or "").strip(),
                ]
                prefix = "\n".join(p for p in dict.fromkeys(lead_parts) if p and p not in body[:350])
                if prefix:
                    body = f"{prefix}\n{body}"
            try:
                if not brand_matches(row, brand):
                    result = {"status": "brand_unknown"}
                elif (
                    model_broken
                    and body
                    and item["gap"]
                ):
                    result = scoped_without_model(body, label, target_market)
                else:
                    result = cached(body, label, brand, item["gap"], target_market)
            except Exception as exc:
                failure = type(exc).__name__
                model_broken = model_broken or model_missing_failure(exc)
                result = (
                    scoped_without_model(body, label, target_market)
                    if model_broken and body and item["gap"]
                    else {"status": "unavailable", "error": failure}
                )
            counts[result["status"]] = counts.get(result["status"], 0) + 1
            checks.append(
                dict(
                    result,
                    brand=brand,
                    question=item["question_id"],
                    label=label,
                    gap=item["gap"],
                    segment=item.get("segment") or "Total",
                )
            )
        card["local_nli"] = checks
        if card["role"] in {"main", "support", "contradict"} and checks:
            if all(check["status"] == "other_market" for check in checks):
                card["candidate_role"] = card["role_label"]
                card.update(
                    role="background",
                    role_label="背景",
                    role_reason="优惠受益人位于其他市场",
                )
                continue
            # 只在本地模型明确判出相反方向、或新闻里找不到任何相关品牌时降级。
            # “证据不足”只记录：小模型对西语、葡语等正文配中文假设句基本给不出判断，
            # 以前要求每项都判“一致”，结果墨西哥的报告里所有新闻都被降为待复核。
            # 没有正文（只有标题）的仍然待复核，因为无法核对。
            expected = "opposite" if card["role"] == "contradict" else "aligned"
            undecided = {expected, "unclear", "unavailable", "flat", "brand_unknown"}
            if any(check["status"] not in undecided for check in checks) or all(
                check["status"] == "brand_unknown" for check in checks
            ):
                card["candidate_role"] = card["role_label"]
                card["role"] = "review"
                card["role_label"] = "待复核"
                card["role_reason"] = "本地方向核查：" + "、".join(
                    dict.fromkeys(LABELS[c["status"]] for c in checks)
                )
        elif card["role"] == "review" and checks:
            if any(c.get("status") == "opposite" for c in checks):
                card["role_reason"] = "本地方向核查：" + "、".join(
                    dict.fromkeys(LABELS[c["status"]] for c in checks)
                )
    return {
        "model": MODEL,
        "revision": REVISION,
        "calibration": "domain-head-v1",
        "counts": counts,
        "error": failure,
    }
