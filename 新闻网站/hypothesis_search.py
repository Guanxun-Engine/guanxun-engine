"""Additional event searches. Match a trigger AND an observable outcome."""

import re

RULES = {
    "logistics": (
        "仓储积压、道路中断、罢工或极端天气 → 配送延迟",
        "扩仓、复工或线路恢复 → 时效改善",
        "仓库积压|爆仓|罢工|台风|暴雪|交通管制;快递延迟|配送延误|停运;新仓|复工|恢复通行;配送提速|恢复派送",
        "倉庫混雑|滞留|ストライキ|台風|大雪;配送遅延|集配停止;新物流拠点|復旧;配送短縮|集配再開",
        "warehouse backlog|strike|typhoon|snowstorm;delivery delay|suspended deliveries;new hub|reopening;faster delivery|service restored",
        "acúmulo de encomendas|greve|enchentes;atraso nas entregas|suspensão das entregas;novo centro logístico|retomada;entrega rápida|redução de prazo",
        "saturación de almacenes|huelga|inundaciones;retrasos en entregas|suspensión de envíos;nuevo centro logístico|reapertura;entrega rápida|menor plazo",
    ),
    "refund": (
        "客服罢工、系统故障或退货高峰 → 等待和退款积压",
        "增派客服、简化审核 → 退款提速",
        "客服罢工|系统故障|退货高峰;客服排队|退款延迟;增派客服|简化审核;极速退款|响应提速",
        "ストライキ|システム障害|返品急増;返金遅延|窓口混雑;増員|審査簡素化;即時返金|待ち時間短縮",
        "staff strike|system outage|return surge;refund delay|customer service backlog;more agents|streamlined returns;instant refund|shorter wait",
        "greve|falha no sistema;atraso no reembolso|fila de atendimento;reforço no atendimento|devolução simplificada;reembolso imediato|menor espera",
        "huelga|caída del sistema;demora del reembolso|espera en atención;refuerzo de personal|devoluciones simplificadas;reembolso inmediato|menos espera",
    ),
    "price": (
        "税费、汇率或补贴退出 → 到手价上升",
        "减税或新增补贴 → 到手价下降",
        "关税|汇率|取消补贴;涨价|到手价上涨;减税|新增补贴;降价|到手价下降",
        "関税|円安|補助終了;値上げ|価格上昇;減税|補助金;値下げ|価格低下",
        "tariff|currency depreciation|subsidy cuts;price hike|higher checkout prices;tax cut|new subsidy;price cut|lower prices",
        "imposto|câmbio;alta de preços|reajuste;isenção|subsídio;queda de preços|desconto",
        "arancel|tipo de cambio;aumento de precios|alza;exención|subsidio;precios bajos|descuento",
    ),
    "seller": (
        "假货曝光或监管处罚 → 商家信任受损",
        "商家认证或打假行动 → 交易保障加强",
        "假货|监管处罚;商家投诉|下架;商家认证|打假;消费者保障|清退",
        "偽物|行政処分;出品停止|苦情;本人確認|模倣品対策;購入者保護|排除",
        "counterfeit|regulatory fine;seller complaints|product recall;merchant verification|enforcement;buyer protection|seller removal",
        "falsificação|multa;reclamações|recall;verificação de vendedores|fiscalização;proteção ao consumidor|remoção",
        "falsificación|multa;quejas|retiro;verificación de vendedores|inspección;protección del comprador|eliminación",
    ),
}
LANG = ["zh", "ja", "en", "pt", "es"]
# Local external-event investigations are independent of retailer name.
LOCAL = {
    "fr": (
        "saturation des entrepôts|grève|neige|inondations;retards de livraison|colis bloqués;nouvel entrepôt|reprise;livraison rapide|délais réduits",
        "grève|panne informatique|pic des retours;retard de remboursement|attente au service client;renfort du service client|retours simplifiés;remboursement immédiat|attente réduite",
    ),
    "de": (
        "Lagerstau|Streik|Schneefall|Hochwasser;Lieferverzögerungen|Zustellstopp;neues Verteilzentrum|Wiederaufnahme;schnellere Lieferung|kürzere Lieferzeit",
        "Streik|Systemausfall|Retourenwelle;verzögerte Erstattung|Wartezeit beim Kundenservice;mehr Personal|vereinfachte Retoure;sofortige Erstattung|kürzere Wartezeit",
    ),
    "it": (
        "sciopero|maltempo|magazzini saturi;ritardi nelle consegne|spedizioni sospese;nuovo polo logistico|riapertura;consegna rapida|tempi ridotti",
        "sciopero|guasto informatico;ritardo nei rimborsi|attesa al servizio clienti;resi semplificati|nuovi operatori;rimborso immediato|attesa ridotta",
    ),
    "nl": (
        "staking|sneeuw|overstroming;bezorgvertraging|pakketvertraging;nieuw distributiecentrum|heropening;snellere levering|kortere levertijd",
        "staking|storing;terugbetaling vertraagd|wachttijd klantenservice;extra personeel|eenvoudiger retourneren;directe terugbetaling|kortere wachttijd",
    ),
    "pl": (
        "strajk|śnieżyca|powódź;opóźnienia dostaw|wstrzymanie dostaw;nowe centrum logistyczne|wznowienie;szybsza dostawa|krótszy czas dostawy",
        "strajk|awaria;opóźnienie zwrotu pieniędzy|kolejka do konsultanta;dodatkowi konsultanci|łatwiejsze zwroty;natychmiastowy zwrot|krótszy czas oczekiwania",
    ),
    "tr": (
        "grev|kar yağışı|sel;kargo gecikmesi|teslimat gecikmesi;yeni lojistik merkezi|yeniden açılış;hızlı teslimat|teslimat süresi kısaldı",
        "grev|sistem arızası;para iadesi gecikmesi|müşteri hizmetleri bekleme;ek personel|kolay iade;anında iade|kısa bekleme",
    ),
    "ko": (
        "폭설|태풍|택배 파업|물류센터 적체;배송 지연|배송 중단;물류센터 신설|운행 재개;배송 단축|당일 배송",
        "파업|시스템 장애|반품 급증;환불 지연|상담 대기;상담원 증원|반품 간소화;즉시 환불|대기시간 단축",
    ),
    "id": (
        "mogok|banjir|gudang penuh;keterlambatan pengiriman|paket tertunda;gudang baru|operasi kembali;pengiriman cepat|waktu pengiriman berkurang",
        "mogok|gangguan sistem;pengembalian dana terlambat|antrean layanan pelanggan;penambahan agen|retur mudah;pengembalian dana instan|antrean berkurang",
    ),
    "th": (
        "น้ำท่วม|พายุ|ประท้วง;จัดส่งล่าช้า|หยุดส่งพัสดุ;คลังสินค้าใหม่|กลับมาให้บริการ;จัดส่งเร็วขึ้น|ส่งไว",
        "ประท้วง|ระบบขัดข้อง;คืนเงินล่าช้า|รอเจ้าหน้าที่;เพิ่มพนักงาน|คืนสินค้าง่าย;คืนเงินทันที|ลดเวลารอ",
    ),
    "vi": (
        "đình công|bão|lũ lụt;giao hàng chậm|ngừng giao hàng;kho mới|hoạt động trở lại;giao hàng nhanh|rút ngắn thời gian giao hàng",
        "đình công|lỗi hệ thống;chậm hoàn tiền|chờ hỗ trợ;tăng nhân viên|đổi trả dễ dàng;hoàn tiền ngay|giảm thời gian chờ",
    ),
    "ms": (
        "mogok|banjir|ribut;penghantaran lewat|penghantaran tertangguh;gudang baharu|dibuka semula;penghantaran pantas|masa penghantaran lebih singkat",
        "mogok|gangguan sistem;bayaran balik lewat|menunggu khidmat pelanggan;kakitangan tambahan|proses mudah;bayaran balik segera|masa menunggu lebih singkat",
    ),
}
# These hypotheses require a platform mention. They must not be routed to the
# unbranded external-events channel.
BRAND = {
    "content": (
        "批量生成、重复分发 → 内容吸引力下降",
        "原创激励、创作者扩容 → 内容更多样",
        "AI视频|重复直播;同质化|内容投诉;原创激励|创作者计划;内容多样性|原创视频",
        "AI動画|繰り返し配信;類似動画|苦情;クリエイター支援|新企画;多様化|オリジナル動画",
        "AI videos|repetitive livestreams;repetitive content|viewer complaints;creator incentives|new creators;original content|content diversity",
        "vídeos de IA|lives repetitivas;conteúdo repetitivo|reclamações;incentivo a criadores|novos criadores;conteúdo original|diversidade",
        "videos de IA|transmisiones repetidas;contenido repetitivo|quejas;incentivos a creadores|nuevos creadores;contenido original|diversidad",
    ),
    "search": (
        "广告挤占、排序调整 → 搜索相关性下降",
        "搜索改版、语义匹配 → 查找更方便",
        "竞价广告|排序调整;结果不相关|搜索投诉;搜索改版|语义搜索;匹配精度|搜索效率",
        "広告枠|順位変更;検索精度低下|不満;検索機能改善|AI検索;検索精度|利便性",
        "sponsored listings|ranking change;irrelevant results|search complaints;search update|semantic search;relevant results|product discovery",
        "resultados patrocinados|ranking;resultados irrelevantes|reclamações;busca por IA|nova busca;resultados relevantes|descoberta de produtos",
        "anuncios patrocinados|ranking;resultados irrelevantes|quejas;nueva búsqueda|búsqueda semántica;resultados relevantes|búsqueda de productos",
    ),
    "payment": (
        "支付通道故障、风控拦截 → 交易失败",
        "新增支付渠道、验证优化 → 结账改善",
        "支付故障|风控拦截;支付失败|重复扣款;新增支付方式|验证优化;结账提速|支付成功率",
        "決済障害|認証エラー;決済失敗|二重請求;決済手段追加|認証改善;決済時間短縮|利便性",
        "payment outage|fraud checks;failed payments|double charges;new payment method|authentication update;faster checkout|payment success",
        "falha no Pix|instabilidade;pagamento recusado|cobrança duplicada;novo meio de pagamento|Pix;pagamento rápido|facilidade",
        "fallo de pago|bloqueo;pago rechazado|doble cobro;nuevo método de pago|autenticación;pago rápido|facilidad",
    ),
    "quality": (
        "抽检不合格、召回 → 商品质量受质疑",
        "质量抽检、验真机制 → 商品保障加强",
        "抽检不合格|召回;质量投诉|下架;验真|质量抽检;正品保障|质量提升",
        "検査不合格|リコール;品質問題|販売停止;鑑定|品質検査;品質向上|正規品保証",
        "safety recall|failed inspection;product quality|delisting;authentication|inspection;quality assurance|genuine products",
        "recall|fiscalização;problema de qualidade|retirada;autenticação|inspeção;garantia de qualidade|produtos originais",
        "retiro de productos|inspección;problemas de calidad|prohibición;autenticación|control de calidad;garantía|productos originales",
    ),
    "range": (
        "品牌退出、库存短缺 → 可选商品减少",
        "新品牌入驻、本地招商 → 品类扩充",
        "品牌退出|供货中断;缺货|下架;品牌入驻|本地招商;新品上市|扩充品类",
        "ブランド撤退|供給停止;品切れ|販売終了;新規出店|新ブランド;品揃え拡大|新商品",
        "brand exit|supply disruption;out of stock|delisted;new brands|seller onboarding;new products|wider selection",
        "saída de marcas|falta de estoque;indisponível|menos opções;novas marcas|novos vendedores;novos produtos|variedade",
        "salida de marcas|desabasto;agotado|menos opciones;nuevas marcas|nuevos vendedores;nuevos productos|variedad",
    ),
    "membership": (
        "会员涨价、权益收紧 → 会员价值下降",
        "扩展会员权益、积分兑换 → 会员价值提升",
        "会员涨价|权益缩水;取消续订|会员投诉;会员权益升级|积分兑换;会员折扣|专属优惠",
        "会費値上げ|特典縮小;解約|苦情;会員特典拡大|ポイント交換;会員割引|限定特典",
        "membership fee increase|benefit cuts;cancellations|member complaints;new benefits|points redemption;member discounts|member offers",
        "aumento da assinatura|corte de benefícios;cancelamentos|reclamações;novos benefícios|resgate de pontos;descontos|ofertas exclusivas",
        "aumento de cuota|recorte de beneficios;cancelaciones|quejas;nuevos beneficios|canje de puntos;descuentos|ofertas exclusivas",
    ),
}
BY_DIM = {
    "物流配送": "logistics",
    "售后服务": "refund",
    "价格与促销": "price",
    "商家质量": "seller",
    "内容": "content",
    "搜索与发现": "search",
    "支付与安全": "payment",
    "商品质量": "quality",
    "商品丰富度": "range",
    "会员权益": "membership",
    "产品功能与支付": "payment",
}


def preview(options):
    ideas = []
    for o in options:
        kind = BY_DIM.get(o["dimension"])
        if not kind or not o.get("gap") or o.get("question") == "NPS":
            continue
        description = (RULES.get(kind) or BRAND[kind])[int(o["gap"] > 0)]
        if description not in ideas:
            ideas.append(description)
    return ideas


def brand_blocks(targets, languages):
    lang = next((x for x in languages if x in LANG), "en")
    grouped = {}
    for t in targets:
        kind = BY_DIM.get(t.get("metric_dimension"))
        if kind not in BRAND:
            continue
        for i in t.get("items", []):
            if i.get("gap"):
                grouped.setdefault((kind, i["gap"] > 0), set()).add(t["anomaly_id"])
    for (kind, up), ids in grouped.items():
        yield dict(
            label=f"anomaly_cause_{kind}_{'up' if up else 'down'}_{lang}",
            direction=kind,
            direction_label=BRAND[kind][int(up)],
            language=lang,
            block=build_query(kind, lang, up),
            anomaly_ids=sorted(ids),
        )


def terms(kind, lang, up):
    if lang in LOCAL and kind in ("logistics", "refund"):
        seq = LOCAL[lang][int(kind == "refund")].split(";")
    else:
        seq = (RULES.get(kind) or BRAND[kind])[2 + LANG.index(lang if lang in LANG else "en")].split(";")
    return seq[2:4] if up else seq[:2]


# Broaden Japanese discovery without changing the stricter direction checks in signals().
_JP_DISCOVERY = {
    'price': (('価格改定|割引条件','値上げ|対象外'),('クーポン|会員セール|キャンペーン','ポイント還元|特別価格|割引')),
    'logistics': (('海外発送|発送予定日','発送遅延|配送遅延'),('自動同梱|国内発送|配送状況','物流センター|出荷|追跡')),
    'refund': (('返品申請|返品送料','審査|返金遅延'),('返品ポリシー|キャンセル申請','自動承認|返金|持ち込み')),
    'seller': (('店舗情報|出品者','不正レビュー|偽造品'),('公式ショップ|レビュー|出店審査','認証|不正対策|信頼')),
    'search': (('検索結果','広告|重複'),('AIコンシェルジュ|絞り込み','商品探し|レコメンデーション')),
    'quality': (('安全性|模倣品','回収|違反'),('知的財産|製品安全誓約|模倣品','保護|加盟|監視')),
    'range': (('在庫','欠品|品切れ'),('特設ページ|公式ストア','公開|出店|セレクト')),
    'content': (('商品紹介','誤解|不正確'),('コラボレーション|試着','コーデ|ショート動画')),
}

def build_query(kind, lang, up):
    parts = terms(kind, lang, up)
    if lang == 'ja' and kind in _JP_DISCOVERY:
        parts = [base + '|' + extra for base,extra in zip(parts, _JP_DISCOVERY[kind][int(up)])]
    return " ".join(
        "(" + " OR ".join('"' + w + '"' for w in part.split("|")) + ")" for part in parts
    )


def blocks(targets, languages, topics):
    targets = list(targets)
    # Once the researcher has chosen groups, unrelated anomalies should not spawn extra searches.
    targets = [t for t in targets if t.get("type") == "平台归因"] or targets
    for kind in RULES:
        lang = next(
            (x for x in languages if x in LANG or (x in LOCAL and kind in ("logistics", "refund"))), "en"
        )
        for up in (False, True):
            ids = [
                t["anomaly_id"]
                for t in targets
                if (
                    BY_DIM.get(t.get("metric_dimension")) == kind
                    if t.get("metric_dimension") in BY_DIM
                    else kind in topics(t)
                )
                and any(i.get("gap") and (i["gap"] > 0) == up for i in t.get("items", []))
            ]
            if ids:
                query = build_query(kind, lang, up)
                yield dict(
                    label=f"external_{kind}_cause_{'up' if up else 'down'}_{lang}",
                    direction=kind,
                    direction_label=RULES[kind][int(up)],
                    language=lang,
                    block=query,
                    anomaly_ids=ids,
                )


def signals(body, kinds):
    sentences = re.split(r"(?<=[。！？!?])|(?<=\.)\s+|[\r\n]+", body[:30000])
    for kind in RULES.keys() & set(kinds):
        for up in (False, True):
            for lang in LANG + list(LOCAL) if kind in ("logistics", "refund") else LANG:
                a, b = terms(kind, lang, up)
                hit = next((s for s in sentences if re.search(a, s, re.I) and re.search(b, s, re.I)), None)
                if hit:
                    yield kind, hit.strip()[:360]
                    break
