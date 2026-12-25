"""External research leads, scoped to the indicators and competitors in the survey."""

import re
from collections import defaultdict

import logistics_context

NAMES = dict(
    logistics="物流外部事件",
    price="结账价格与成本",
    refund="退货与退款",
    seller="商家治理与信任",
    rival="竞品服务变化",
)
# The cause and the consumer-facing outcome are deliberately searched together.
SPECS = {
    "price": (
        r"关税|関税|tariff|import duty|补贴|補助金|subsid|免税|de minimis",
        r"价格|結帳|结账|支払|販売価格|售价|checkout|retail price|precio|prix",
        {
            "ja": "(関税 OR 免税 OR 補助金) (販売価格 OR 支払額 OR 値上げ)",
            "zh": "(关税 OR 免税 OR 补贴) (到手价 OR 结账 OR 零售价)",
            "en": '(tariff OR "de minimis" OR subsidy) (checkout OR "retail prices")',
        },
    ),
    "refund": (
        r"退货|退貨|返品|refunds?|(?:parcel|order|product|item|customer|shopper|online|ecommerce)\s+returns?|return\s+polic|退款|返金",
        r"积压|到账|入账|高峰|処理|入金|遅延|殺到|backlog|credit|processing|waiting|到账",
        {
            "ja": "(返品 OR 返金) (滞留 OR 処理日数 OR 入金 OR 遅延)",
            "zh": "(退货 OR 退款) (积压 OR 到账 OR 高峰)",
            "en": '("refund delays" OR "return policy" OR refunds) (ecommerce OR marketplace OR orders OR shoppers)',
        },
    ),
    "seller": (
        r"假货|售假|召回|清退|处罚|假冒|偽造|模倣品|排除|行政処分|counterfeit|recall|sanction",
        r"商家|卖家|店铺|出店|販売者|店舗|購入者|seller|merchant|buyer|marketplace",
        {
            "ja": "(模倣品 OR 行政処分 OR リコール) (販売者 OR 出店者 OR 購入者保護)",
            "zh": "(售假 OR 召回 OR 清退) (商家 OR 卖家 OR 买家保障)",
            "en": '(counterfeit OR recall OR sanctions) (seller OR marketplace OR "buyer protection")',
        },
    ),
    "rival": (
        r"次日达|次日送达|翌日配送|翌日配達|next.day delivery|免邮|送料無料|free shipping|客服|サポート時間|support hours",
        r"取消|提高|调整|延长|缩短|終了|変更|引き上げ|短縮|reduc|rais|end|chang|withdraw",
        {
            "ja": "(翌日配送 OR 送料無料 OR サポート時間) (終了 OR 変更 OR 短縮)",
            "zh": "(次日达 OR 免邮 OR 客服时间) (取消 OR 提高 OR 缩短)",
            "en": '("next-day delivery" OR "free shipping" OR "support hours") (ends OR raises OR changes)',
        },
    ),
}
DIRECT_OUTCOME = {
    "price": re.compile(
        r"到手价|结账金额|零售价|小売価格|支払額|retail price|checkout price", re.I
    ),
    "refund": re.compile(
        r"退款到账|退款入账|入金まで|返金まで|口座に|refund.*(?:credit|arriv)|days to refund",
        re.I,
    ),
    "seller": re.compile(
        r"消费者.*信任|买家.*信任|利用者.*信頼|消費者.*信頼|buyers?.*trust|consumer confidence",
        re.I,
    ),
}
# Local cause/outcome terms are also used to recognise the results of these queries.
LOCAL_TERMS = {
    "es": [
        ("aranceles|subsidios", "precio|pago"),
        ("devoluciones|reembolsos", "demora|plazo|abono"),
        ("falsificaciones|sanciones", "vendedores|compradores"),
        ("envío gratis|entrega al día siguiente", "cambia|sube|cancela"),
    ],
    "fr": [
        ("droits de douane|subvention", "prix|paiement"),
        ("retours colis|remboursement commande|retours e-commerce", "délai|retard|client"),
        ("contrefaçon|sanction", "vendeurs|acheteurs"),
        ("livraison gratuite|livraison le lendemain", "modifie|supprime|relève"),
    ],
    "de": [
        ("Zoll|Subvention", "Preis|Kasse"),
        ("Retoure|Erstattung", "Wartezeit|Gutschrift|Verzögerung"),
        ("Fälschung|Sanktion", "Händler|Käufer"),
        ("Gratisversand|Lieferung am nächsten Tag", "erhöht|beendet|ändert"),
    ],
    "pt": [
        ("tarifa de importação|subsídio", "preço|pagamento"),
        ("devoluções|reembolso", "prazo|atraso|crédito"),
        ("falsificação|sanção", "vendedores|compradores"),
        ("frete grátis|entrega no dia seguinte", "encerra|aumenta|altera"),
    ],
    "it": [
        ("dazi|sussidi", "prezzo|pagamento"),
        ("resi|rimborso", "ritardi|tempi|accredito"),
        ("contraffazione|sanzione", "venditori|acquirenti"),
        ("spedizione gratuita|consegna il giorno dopo", "aumenta|termina|modifica"),
    ],
    "nl": [
        ("invoerrechten|douane|subsidie", "prijs|betaling"),
        ("retourneren|terugbetaling", "vertraging|wachttijd|doorlooptijd"),
        ("namaak|sanctie|boete", "verkopers|kopers"),
        ("gratis verzending|volgende dag", "verhoogt|beëindigt|wijzigt"),
    ],
    "pl": [
        ("cło|podatek|dotacja", "cena|płatność"),
        ("zwroty|zwrot pieniędzy", "opóźnienie|czas oczekiwania"),
        ("podróbki|kara|UOKiK", "sprzedawcy|kupujący"),
        ("darmowa dostawa|dostawa następnego dnia", "podnosi|kończy|zmienia"),
    ],
    "tr": [
        ("gümrük|vergi|destek", "fiyat|ödeme"),
        ("iade|para iadesi", "gecikme|süre|hesaba"),
        ("sahte|ceza|yaptırım", "satıcılar|alıcılar"),
        ("ücretsiz kargo|ertesi gün", "artırır|sona erer|değiştirir"),
    ],
    "ko": [
        ("관세|세금|보조금", "가격|결제"),
        ("반품|환불", "지연|처리 기간|입금"),
        ("가품|제재|과징금", "판매자|구매자"),
        ("무료배송|익일배송|로켓배송", "인상|종료|변경"),
    ],
    "id": [
        ("bea masuk|pajak impor|subsidi", "harga|pembayaran"),
        ("pengembalian|refund|retur", "keterlambatan|antrean|waktu"),
        ("barang palsu|sanksi|denda", "penjual|pembeli"),
        ("gratis ongkir|pengiriman besok", "menaikkan|mengakhiri|mengubah"),
    ],
    "th": [
        ("ภาษีนำเข้า|ภาษี|เงินอุดหนุน", "ราคา|ชำระเงิน"),
        ("คืนสินค้า|คืนเงิน", "ล่าช้า|ระยะเวลา|รอเงิน"),
        ("ของปลอม|ค่าปรับ|ลงโทษ", "ผู้ขาย|ผู้ซื้อ"),
        ("ส่งฟรี|ส่งวันถัดไป", "ปรับขึ้น|ยกเลิก|เปลี่ยนแปลง"),
    ],
    "vi": [
        ("thuế nhập khẩu|thuế|trợ cấp", "giá|thanh toán"),
        ("trả hàng|hoàn tiền", "chậm trễ|thời gian xử lý"),
        ("hàng giả|xử phạt", "người bán|người mua"),
        ("miễn phí vận chuyển|giao ngày mai", "tăng|kết thúc|thay đổi"),
    ],
    "ms": [
        ("cukai import|cukai|subsidi", "harga|bayaran"),
        ("pemulangan|bayaran balik", "kelewatan|masa"),
        ("barang tiruan|denda", "penjual|pembeli"),
        ("penghantaran percuma|hari berikutnya", "menaikkan|tamat|menukar"),
    ],
}


def _query_term(term):
    # 多词短语要加引号，否则搜索引擎会拆成几个单词分别检索
    return f'"{term}"' if " " in term else term


def localized_spec(kind):
    cause, effect, queries = SPECS[kind]
    queries = dict(queries)
    pos = tuple(SPECS).index(kind)
    for lang, specs in LOCAL_TERMS.items():
        left, right = specs[pos]
        cause += "|" + left
        effect += "|" + right
        queries[lang] = (
            "("
            + " OR ".join(map(_query_term, left.split("|")))
            + ") ("
            + " OR ".join(map(_query_term, right.split("|")))
            + ")"
        )
    return re.compile(cause, re.I), re.compile(effect, re.I), queries


LOCALIZED = {kind: localized_spec(kind) for kind in SPECS}


def topics(target):
    import hypothesis_search
    kind=hypothesis_search.BY_DIM.get(target.get('metric_dimension'))
    if kind:
        return {kind} if kind in hypothesis_search.RULES else set()
    dirs = set(target.get("directions", []))
    items = target.get("items") or []
    labels = " ".join(str(r.get("label", "")) for r in items)
    kinds = set()
    if "logistics" in dirs:
        kinds.add("logistics")
    if "price_promo" in dirs or re.search("价格|価格|price", labels, re.I):
        kinds.add("price")
    if "after_sales" in dirs or re.search("售后|退款|返金|refund", labels, re.I):
        kinds.add("refund")
    if "trust_safety" in dirs or re.search("商家|卖家|seller|販売者", labels, re.I):
        kinds.add("seller")
    return kinds


def rival_pairs(targets, tracked):
    pairs = defaultdict(set)
    for t in targets:
        for item in t.get("items", []):
            if item.get("gap", 0) > 0:
                pairs[item["brand"]].update(
                    b for b in tracked if b and b != item["brand"]
                )
    return {b: sorted(others) for b, others in pairs.items() if others}


def query_blocks(targets, tracked, languages):
    usage = defaultdict(list)
    pairs = rival_pairs(targets, tracked)
    for target in targets:
        kinds = topics(target)
        if any(
            r["brand"] in pairs and r.get("gap", 0) > 0 for r in target.get("items", [])
        ):
            kinds.add("rival")
        for kind in kinds:
            usage[kind].append(target["anomaly_id"])
    result = []
    for kind, name in NAMES.items():
        if kind not in usage:
            continue
        queries = (
            logistics_context.QUERIES if kind == "logistics" else LOCALIZED[kind][2]
        )
        for lang in dict.fromkeys([*languages, "en"]):
            if lang not in queries:
                continue
            query = queries[lang]
            if kind == "rival":
                # 竞品块只放“别的平台”：正在解释上升的平台本身（pairs 的键）不放进去
                brands = sorted(
                    {other for others in pairs.values() for other in others} - set(pairs)
                )
                if not brands:
                    continue
                brand_block = " OR ".join(
                    '"' + re.sub(r'["\r\n]', " ", b) + '"' for b in brands
                )
                query = "(" + brand_block + ") " + query
            result.append(
                dict(
                    label=f"external_{kind}_{lang}",
                    direction=kind,
                    direction_label=name,
                    language=lang,
                    block=query,
                    anomaly_ids=list(dict.fromkeys(usage[kind])),
                )
            )
    import hypothesis_search
    result.extend(hypothesis_search.blocks(targets,languages,topics))
    return result


def strategy(label):
    return next(
        (f"external_{kind}" for kind in NAMES if label.startswith(f"external_{kind}_")),
        "",
    )


_NON_RETAIL_REFUND_NOISE_RE = re.compile(
    r"\b(?:EPS|FY\d{2}|Q[1-4]\s+20\d{2}\s+(?:results|earnings)|shareholder\s+returns?|pre-market|project\s+backlog|order\s+backlog|Vélib|Navigo)\b",
    re.I,
)


def evidence(row, kinds):
    found = []
    if "logistics" in kinds:
        hit = logistics_context.classify(row)
        if hit:
            found.append(("logistics", *hit))
    body = row.get("article_body_excerpt") or row.get("body_excerpt") or ""
    if row.get("article_body_fetch_status") == "snippet" or row.get(
        "content_access"
    ) in {"snippet", "partial_paywall", "paywall"}:
        body = ""
    head_meta = f"{row.get('title_original') or ''} {row.get('title') or ''} {row.get('summary') or ''}"
    for kind in SPECS:
        if kind not in kinds:
            continue
        if kind == "refund" and _NON_RETAIL_REFUND_NOISE_RE.search(head_meta):
            continue
        a, b, _ = LOCALIZED[kind]
        for source, text in [
            ("正文线索", body),
            ("线索待核实", row.get("title_original") or row.get("title")),
            ("线索待核实", row.get("summary")),
        ]:
            match = next(
                (
                    s.strip()
                    for s in re.split(
                        r"(?<=[。！？!?])|(?<=\.)\s+|[\r\n]+", str(text or "")
                    )
                    if a.search(s) and b.search(s)
                ),
                None,
            )
            if match:
                found.append((kind, source, match))
                break
    if body:
        import hypothesis_search
        for kind,excerpt in hypothesis_search.signals(body,kinds):
            if not any(v[0]==kind for v in found):
                found.append((kind,'待核实',excerpt))
    return found


REGION_NAMES = [
    ("九州", "Kyushu"),
    ("关东", "関東", "Kanto"),
    ("关西", "関西", "Kansai"),
    ("北海道", "Hokkaido"),
    ("冲绳", "沖縄", "Okinawa"),
    ("四国", "Shikoku"),
    ("东北", "東北", "Tohoku"),
]


def mentions_segment(name, text):
    forms = next(
        (
            names
            for names in REGION_NAMES
            if name.casefold() in {n.casefold() for n in names}
        ),
        (name,),
    )
    return any(
        (
            bool(re.search(r"(?<![a-z])" + re.escape(f) + r"(?![a-z])", text, re.I))
            if f.isascii()
            else f in text
        )
        for f in forms
        if len(f) > 1
    )


def segment_comparisons(rows, leads):
    groups = defaultdict(dict)
    for row in rows:
        seg = str(row.get("segment") or "").strip()
        if not seg or seg.lower() in {"total", "all", "全体"}:
            continue
        group = str(row.get("segment_group") or "")
        prefix, sep, name = (
            re.split(r"([:：])", seg, maxsplit=1)
            if re.search(r"[:：]", seg)
            else ("", "", seg)
        )
        if not group:
            group = prefix
        if not group:
            for kind, pattern in [
                ("地区", r"九州|关东|関東|关西|関西|北海道|四国|沖縄|冲绳|東北|中部|核心地区|其他地区|core|others"),
                ("年龄", r"\d{1,2}\s*[-–~]\s*\d{1,2}|\d{1,2}\+"),
                ("性别", r"male|female|man|woman|男|男性|女|女性"),
                ("新老用户", r"old user|new user|老用户|新用户"),
                ("收入", r"low income|mid\+high income|high income|低收入|中高收入|高收入"),
                ("使用情况", r"user|nonuser|users|nonusers|平台用户|非用户"),
                ("售后状态", r"P3M (?:Not )?Initiate|近\s*3\s*个月(?:未)?发起过?售后"),
            ]:
                if re.fullmatch(pattern, seg, re.I):
                    group = kind
                    break
        if not group:
            continue
        for horizon, previous, base in [
            ("本期", row.get("prev_period"), row.get("prev")),
            ("长线", row.get("baseline_period"), row.get("baseline")),
        ]:
            current = row.get("curr_period")
            if base is None or row.get("curr") is None or not previous or not current:
                continue
            key = (
                row["brand"],
                row["question_id"],
                row["label"],
                group,
                horizon,
                previous,
                current,
            )
            groups[key][seg] = dict(
                name=name,
                display=row.get("segment_label") or seg,
                delta=round(row["curr"] - base, 2),
                base=row.get("n_prev") if horizon == "本期" else None,
                n=row.get("n_curr"),
            )
    summaries = []
    for (brand, qid, label, group, horizon, prev, curr), members in groups.items():
        if len(members) < 2:
            continue
        deltas = [m["delta"] for m in members.values()]
        values = "；".join(
            f"{m['display']} {m['delta']:+g} pt（n={m['base'] or '?'}→{m['n'] or '?'}）"
            for m in members.values()
        )
        references = []
        for lead in leads:
            if brand not in lead.get("targets", []):
                continue
            if qid not in lead.get("questions", []):
                continue
            names = [
                m["name"]
                for m in members.values()
                if len(m["name"]) >= 2 and mentions_segment(m["name"], lead["excerpt"])
            ]
            if names:
                named = [m for m in members.values() if m["name"] in names]
                other = [m for m in members.values() if m["name"] not in names]
                comparisons = [
                    f"{left['display']} 相对 {right['display']} 的变化差 {left['delta'] - right['delta']:+g} pt"
                    for left in named
                    for right in other
                ]
                context = (
                    "；".join(comparisons) if comparisons else "该材料提及全部所列组"
                )
                references.append(
                    "、".join(names)
                    + "见于原文。"
                    + context
                    + "。各组实际暴露范围待核对。"
                    + lead["title"]
                    + " "
                    + lead["url"]
                )
        summaries.append(
            dict(
                brand=brand,
                question=qid,
                label=label,
                group=group,
                period=f"{horizon} {prev} → {curr}",
                values=values,
                spread=round(max(deltas) - min(deltas), 2),
                references=references,
            )
        )
    return summaries
