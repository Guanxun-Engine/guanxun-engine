"""Read reference Word tables locally and bind research focus to specific survey items."""

import io
import re
import zipfile
from xml.etree import ElementTree as ET

import kpi_anomaly as kpi

TOPICS = {
    "物流配送": r"物流|配送|送货|送達|派送|台风|暴雨|暴雪|大雪|洪水|快递|爆仓|延误|送达|仓储|delivery|logistics|entrega|livraison|配達",
    "售后服务": r"售后|客服|退款|退货|换货|拒退|退换|refund|return|reembolso|remboursement|返品|返金",
    "价格与促销": r"价格|运费|免邮|折扣|补贴|关税|优惠|促销|price|coupon",
    "内容": r"直播|短视频|内容|同质化|AIGC|AI视频|主播|livestream",
    "搜索与发现": r"搜索|检索|查找|推荐|search",
    "支付与安全": r"支付|盗刷|隐私|诈骗|信息安全|payment",
    "商品质量": r"商品质量|品质|质量|正品|假货|召回|quality",
    "商家质量": r"商家|店铺|卖家|评价|评论|seller",
    "商品丰富度": r"丰富度|品类|选品|上新|商品种类|assortment",
    "会员权益": r"会员|积分|membership",
}
ALIASES = {
    "TikTok Shop": ["TTS", "TikTok"],
    "Amazon": ["AMZ", "亚马逊"],
    "Shopee": ["SHP", "虾皮"],
    "Mercado Libre": ["MELI", "Mercado Livre"],
}
MARKETS = {
    "BR": "br",
    "MX": "mx",
    "JP": "japan",
    "FR": "france",
    "UK": "gb",
    "DE": "germany",
    "ES": "es",
    "IT": "italy",
    "US": "us",
}


MARKETS.update({code.upper(): code for code in "au cn gb id kr my nl ph pl sg th tr vn".split()})
_CODES = "|".join(MARKETS)
MARKET_NAMES = dict(
    zip(
        "au br cn es france gb germany id italy japan kr mx my nl ph pl sg th tr us vn".split(),
        "澳大利亚 巴西 中国 西班牙 法国 英国 德国 印度尼西亚 意大利 日本 韩国 墨西哥 马来西亚 荷兰 菲律宾 波兰 新加坡 泰国 土耳其 美国 越南".split(),
    )
)
NAME_MAP = {v: k for k, v in MARKET_NAMES.items()}
NAME_MAP.update({"印尼": "id", "澳洲": "au", "马来": "my", "巴西站": "br", "墨西哥站": "mx"})
NAME_MAP.update(
    dict(
        zip(
            "Australia Brazil China Spain France Britain Germany Indonesia Italy Japan Korea Mexico Malaysia Netherlands Philippines Poland Singapore Thailand Turkey USA Vietnam".split(),
            MARKET_NAMES,
        )
    )
)
_NAMES = "|".join(sorted(NAME_MAP, key=len, reverse=True))
KNOWN = {key.casefold(): value for key, value in {**MARKETS, **NAME_MAP}.items()}


def market_choices(text):
    tokens = re.findall(rf"(?<![a-z])({_NAMES}|{_CODES})(?![a-z])", text, re.I)
    return {KNOWN[token.casefold()] for token in tokens}


def country_heading(text):
    # A running paragraph that happens to mention a market is not a section break.
    if len(text) > 82 or not re.search(r"summary|总结|归因|小结|概览|市场表现", text, re.I):
        return ""
    matches = market_choices(text)
    return next(iter(matches)) if len(matches) == 1 else ""


def dimensions(text):
    return [name for name, pat in TOPICS.items() if re.search(pat, text, re.I)]


def brand_match(text, brand):
    canonical = kpi.canonical_brand(brand)
    names = [brand, canonical, *ALIASES.get(canonical, [])]
    if kpi.canonical_brand(text) == canonical and canonical:
        return True
    return any(re.search(r"(?<![a-z0-9])" + re.escape(n) + r"(?![a-z0-9])", text, re.I) for n in names if n)


def focus_matches(note, options):
    eligible = [o for o in options if o["question"] != "NPS"]
    brands = {o["brand"] for o in eligible}
    known = brands | set(ALIASES) | set(kpi.BRAND_SEARCH_ALIASES)
    ids = set()
    topics = []
    active = set()
    for clause in re.split(r"[，,。；;\n]|以及|同时", note):
        named = {b for b in known if brand_match(clause, b)}
        if named:
            active = {kpi.canonical_brand(b) for b in named}
        dims = dimensions(clause)
        qids = set(re.findall(r"(?<![A-Z0-9])[A-Z]\d+_\d+(?!\d)", clause.upper(), re.ASCII))
        if not dims and not qids and not named:
            continue
        down = bool(re.search("下滑|下降|降低|变慢|恶化|回落", clause))
        up = bool(re.search("上升|提升|改善|提高|增长|好转", clause))
        for o in eligible:
            if active and kpi.canonical_brand(o["brand"]) not in active:
                continue
            if o["horizon"] == "long" and not re.search("长线|长期|同比|全年", note):
                continue
            if qids and o["question"].upper() not in qids:
                continue
            if (
                dims
                and not qids
                and o["dimension"] not in dims
                and not set(dimensions(o["label"])) & set(dims)
            ):
                continue
            if down != up and (o["gap"] >= 0 if down else o["gap"] <= 0):
                continue
            ids.add(o["id"])
            if o["dimension"] not in topics:
                topics.append(o["dimension"])
    return {"ids": sorted(ids), "topics": topics}


def read_reference(data, filename):
    stream = io.BytesIO(data) if isinstance(data, bytes) else data
    with zipfile.ZipFile(stream) as archive:
        info = archive.getinfo("word/document.xml")
        if info.file_size > 32 * 1024 * 1024:
            raise ValueError("报告正文过大，请拆分后导入。")
        xml = archive.read(info)
    if b"<!DOCTYPE" in xml.upper():
        raise ValueError("不支持带文档类型声明的文件。")
    body = ET.fromstring(xml).find("{*}body")
    if body is None:
        raise ValueError("未找到 Word 正文。")

    def text(node):
        return "".join(t.text or "" for t in node.findall(".//{*}t")).strip()

    periods = re.findall(r"(?i)(\d{2})[ _-]*Q([1-4])", filename)
    period = "Q".join(periods[-1]) if periods else ""
    codes = market_choices(filename)
    market = next(iter(codes)) if len(codes) == 1 else ""
    source = re.split(r"[/\\]", filename)[-1][:150]
    cases = []
    table_index = 0
    for node in body:
        if node.tag.split("}")[-1] == "p":
            heading = text(node)
            market = country_heading(heading) or market
            if not period and len(heading) < 100:
                found = re.search(r"(\d{2})[ _-]*Q([1-4])", heading, re.I)
                if found:
                    period = "Q".join(found.groups())
            continue
        if node.tag.split("}")[-1] != "tbl":
            continue
        rows = node.findall("{*}tr")
        table_index += 1
        if not rows:
            continue
        header = [text(c).strip().lower() for c in rows[0].findall("{*}tc")]
        bi = next(
            (i for i, h in enumerate(header) if h in ("平台", "品牌", "brand", "platform", "平台名称")), None
        )
        ai = next((i for i, h in enumerate(header) if re.search("归因|总结|attribution|summary", h)), None)
        if bi is None or ai is None or bi == ai:
            continue
        brand = ""
        for row_n, row in enumerate(rows[1:], 2):
            cells = row.findall("{*}tc")
            if len(cells) <= max(ai, bi):
                continue
            if text(cells[bi]) or cells[bi].find(".//{*}vMerge") is None:
                brand = text(cells[bi])[:60]
            long = False
            heading = ""
            for paragraph_n, paragraph in enumerate(cells[ai].findall("{*}p"), 1):
                line = text(paragraph)
                section = re.match(
                    r"^[✅✔☑\s]*(本季度变化|本季变化|本期变化|本季度表现|长线看|长期趋势|长期变化|长线变化)",
                    line,
                )
                if section:
                    heading = section[1]
                    long = heading.startswith("长")
                    continue
                sign = re.match(r"^[•·\s]*[\[【]\s*([+＋−\-－])\s*[\]】]", line)
                if not sign or not brand:
                    continue
                lead = re.sub(
                    r"^[•·\s]*[\[【]\s*([+＋−\-－])\s*[\]】]\s*(?:[A-Z]{2}\s*做平行\s*[:：]\s*)?", "", line
                )
                metric = re.split(r"[：:]|(?<=pt)\s*[\)）]\s*[A-Za-z]{2,}", lead, maxsplit=1)[0][:160]
                cases.append(
                    dict(
                        brand=brand,
                        market=market,
                        heading=heading,
                        period=period,
                        source=source,
                        location=f"表 {table_index} · 第 {row_n} 行 · 第 {paragraph_n} 段",
                        metric=metric,
                        direction=1 if sign[1] in "+＋" else -1,
                        long=long,
                        topics=dimensions(metric),
                        text=line[:350],
                    )
                )
                if len(cases) >= 500:
                    return cases
    return cases


def retrieve(cases, options, country):
    hits = []
    for case in cases:
        if case["market"] and case["market"] != country:
            continue
        for item in options:
            if not brand_match(case["brand"], item["brand"]) or case["direction"] * item["gap"] <= 0:
                continue
            if case["long"] != (item["horizon"] == "long") or item["dimension"] not in case["topics"]:
                continue
            label = item["label"]
            score = sum(label[i : i + 2] in case["text"] for i in range(len(label) - 1))
            hits.append((score, case))
            break
    return [c for _, c in sorted(hits, key=lambda pair: -pair[0])[:6]]


def style_guidance(run, brand):
    """Only bounded formatting choices can enter the report prompt."""
    lines = [
        c["text"]
        for c in run.get("writing_cases", [])
        if c["market"] == run["country_code"] and brand_match(c["brand"], brand)
    ]
    if not lines:
        return ""
    lengths = sorted(len(re.split("[（(①]", re.split("[：:]", line, maxsplit=1)[-1])[0]) for line in lines)
    typical = min(110, max(40, lengths[len(lengths) // 2]))
    style = (
        "先写用户反馈，再写体验变化"
        if sum("用户反馈" in s or "用户提及" in s for s in lines) > len(lines) / 2
        else "先写具体举措或事件，再写用户感受"
    )
    return f"在本期材料支持时，沿用往期行文习惯，{style}，归因句约{typical}字。"
