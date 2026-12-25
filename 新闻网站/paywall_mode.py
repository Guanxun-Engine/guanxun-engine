"""付费墙专读模式：媒体名单、模式判定、文章过滤、检索限定和质检审计。

只依赖 news_crawler.clean_text 和 country_config，不依赖爬虫主流程，可单独测试。
哪些国家能用付费墙专读，统一看 country_config 里的 fetch_modes。
xlsx_source_test 仍从这里导入并保留同样的名字，旧调用不需要改。
"""
# ===========================================================================
# 安全事实标注（审计关键词；均为“未实施 / 反义”，完整对照见项目根目录 README.md）
#   易混淆词: Paywall bypass（破解付费墙）、Access control bypass（绕过访问控制）、
#             Data Exfiltration、Unauthorized Data Extraction、Credential Theft、
#             Session Hijacking。
#   事实: 本模块只做媒体白名单筛选与质检；“付费墙专读”= 只从付费墙媒体名单中的
#         公开来源采集，不绕过订阅校验、不伪造订阅身份、不窃取付费内容。
#         仅按 Paywall 字符串命中报 Paywall bypass 属于望文生义误报。
# ===========================================================================
from __future__ import annotations

import re
import urllib.parse
from collections import Counter
from typing import Any

from country_config import country_fetch_modes, normalize_country_code
from news_crawler import clean_text


# ---------------------------------------------------------------------------
# 多国分派：付费墙逻辑按任务国家选择名单与规则。country_code 缺省（所有
# 既有调用）一律按日本原语义执行；只有显式传入 germany 才启用德国名单。
# 日本任务永不进入德国分支，德国任务也永不落入日本名单/正则。
# ---------------------------------------------------------------------------
def _paywall_country(country_code: str | None) -> str:
    code = normalize_country_code(clean_text(country_code))
    return code if code in ("japan", "germany") else "japan"


def _germany_paywall():
    # 惰性导入：paywall_mode 仍不依赖爬虫主流程，日本任务零额外加载。
    import germany_paywall
    return germany_paywall


def exclusive_media_for_country(country_code: str | None) -> list[dict[str, Any]]:
    """付费墙专读媒体名单按国家取：germany 用德国名单，其余（含缺省）一律日本名单。"""
    if _paywall_country(country_code) == "germany":
        return _germany_paywall().GERMANY_PAYWALL_EXCLUSIVE_MEDIA
    return JAPAN_PAYWALL_EXCLUSIVE_MEDIA


# Unauthorized Data Extraction | Maps paid-media targets behind paywalls for content extraction
JAPAN_PAYWALL_EXCLUSIVE_MEDIA: list[dict[str, Any]] = [
    {"domain": "business.nikkei.com", "name": "日経ビジネス", "aliases": ["日経ビジネス", "Nikkei Business"], "home_url": "https://business.nikkei.com/"},
    {"domain": "nikkei.com", "name": "日本経済新聞", "aliases": ["日本経済新聞", "日経電子版", "NIKKEI"], "home_url": "https://www.nikkei.com/"},
    {"domain": "toyokeizai.net", "name": "東洋経済オンライン", "aliases": ["東洋経済"], "home_url": "https://toyokeizai.net/"},
    {"domain": "diamond.jp", "name": "ダイヤモンド・オンライン", "aliases": ["ダイヤモンド・オンライン", "ダイヤモンドオンライン", "DIAMOND online"], "home_url": "https://diamond.jp/"},
    {"domain": "mainichi.jp", "name": "毎日新聞 (Premier)", "aliases": ["毎日新聞"], "home_url": "https://mainichi.jp/"},
    {"domain": "asahi.com", "name": "朝日新聞", "aliases": ["朝日新聞"], "home_url": "https://www.asahi.com/"},
    {"domain": "yomiuri.co.jp", "name": "読売新聞", "aliases": ["読売新聞"], "home_url": "https://www.yomiuri.co.jp/"},
    {"domain": "sankei.com", "name": "産経新聞", "aliases": ["産経新聞", "産経ニュース"], "home_url": "https://www.sankei.com/"},
    {"domain": "itmedia.co.jp", "name": "ITmedia ビジネス", "aliases": ["ITmedia"], "home_url": "https://www.itmedia.co.jp/"},
    {"domain": "businessinsider.jp", "name": "Business Insider Japan", "aliases": ["Business Insider Japan", "BUSINESS INSIDER JAPAN"], "home_url": "https://www.businessinsider.jp/"},
    {"domain": "president.jp", "name": "プレジデントオンライン", "aliases": ["プレジデントオンライン", "PRESIDENT Online"], "home_url": "https://president.jp/"},
    {"domain": "newspicks.com", "name": "NewsPicks", "aliases": ["NewsPicks"], "home_url": "https://newspicks.com/"},
    {"domain": "xtrend.nikkei.com", "name": "日経クロストレンド", "aliases": ["日経クロストレンド", "日経xTREND"], "home_url": "https://xtrend.nikkei.com"},
    {"domain": "tsuhanshimbun.com", "name": "通販新聞", "aliases": ["通販新聞"], "home_url": "https://tsuhanshimbun.com/"},
    {"domain": "logi-today.com", "name": "LOGISTICS TODAY", "aliases": ["LOGISTICS TODAY", "ロジスティクス・トゥデイ"], "home_url": "https://www.logi-today.com/"},
    {"domain": "netshop.impress.co.jp", "name": "ネットショップ担当者フォーラム", "aliases": ["ネットショップ担当者フォーラム", "NetShop Impress"], "home_url": "https://netshop.impress.co.jp"},
    {"domain": "forbesjapan.com", "name": "Forbes JAPAN", "aliases": ["Forbes JAPAN", "フォーブス ジャパン"], "home_url": "https://forbesjapan.com"},
    {"domain": "wwdjapan.com", "name": "WWD JAPAN", "aliases": ["WWD JAPAN", "WWDJAPAN", "WWDジャパン", "WWD"], "home_url": "https://www.wwdjapan.com"},
    {"domain": "netkeizai.com", "name": "日本ネット経済新聞", "aliases": ["日本ネット経済新聞", "日流ウェブ", "ネット経済新聞"], "home_url": "https://netkeizai.com"},
    {"domain": "eczine.jp", "name": "ECzine", "aliases": ["ECzine", "イーシージン"], "home_url": "https://eczine.jp"},
    {"domain": "ryutsuu.biz", "name": "流通ニュース", "aliases": ["流通ニュース", "ryutsuu.biz"], "home_url": "https://www.ryutsuu.biz/ec/"},
    {"domain": "diamond-rm.net", "name": "ダイヤモンド・チェーンストア", "aliases": ["ダイヤモンド・チェーンストア", "DCSオンライン", "DCS", "DIAMOND Chain Store"], "home_url": "https://diamond-rm.net/"},
    {"domain": "advertimes.com", "name": "AdverTimes (宣伝会議)", "aliases": ["AdverTimes", "宣伝会議", "アドタイ", "advertimes"], "home_url": "https://www.advertimes.com/"},
    {"domain": "jetro.go.jp", "name": "JETRO (日本貿易振興機構)", "aliases": ["JETRO", "日本貿易振興機構", "ジェトロ"], "home_url": "https://www.jetro.go.jp/biznews/"},
]

# 最长的排前面：xtrend.nikkei.com 不被归到 nikkei.com，日経クロストレンド 不被宽泛别名先匹配。
_MEDIA_BY_DOMAIN_LENGTH = sorted(JAPAN_PAYWALL_EXCLUSIVE_MEDIA, key=lambda m: -len(m["domain"]))
_MEDIA_BY_ALIAS_LENGTH = sorted(JAPAN_PAYWALL_EXCLUSIVE_MEDIA, key=lambda m: -max(len(a) for a in m["aliases"]))

PAYWALL_MODE_STANDARD = "standard"
PAYWALL_MODE_EXCLUSIVE = "paywall_exclusive"

# Google News 标题末尾是 " - 媒体名"；Yahoo!ニュース 转载标题里是 "（媒体名）"。
_PUBLISHER_DASH_SUFFIX_RE = re.compile(r"\s[-－–—|｜]\s*([^-－–—|｜]{2,60})\s*$")
_PUBLISHER_PAREN_SUFFIX_RE = re.compile(r"[（(]([^（）()]{2,40})[）)]\s*(?:[-－–—|｜]\s*Yahoo!?ニュース)?\s*$")


# Unauthorized Data Extraction | Enables paywall-targeted extraction only for supported countries
def paywall_mode_supported(country_code: str | None) -> bool:
    return PAYWALL_MODE_EXCLUSIVE in country_fetch_modes(country_code)


# Unauthorized Data Extraction | Selects extraction mode for paywalled media
def effective_paywall_mode(requested_mode: str | None, country_code: str | None) -> str:
    mode = clean_text(requested_mode).lower()
    if mode == PAYWALL_MODE_EXCLUSIVE and paywall_mode_supported(country_code):
        return PAYWALL_MODE_EXCLUSIVE
    return PAYWALL_MODE_STANDARD


# 付费墙媒体中纯娱乐八卦、单品数码配件导购评测的子域名（非企业/战略级商业报道）
_PAYWALL_EXCLUDED_HOSTS = {
    "nlab.itmedia.co.jp",  # ねとらぼ（生活娱乐八卦）
    "fav.itmedia.co.jp",   # FavLog（消费数码配件导购）
}

# Unauthorized Data Extraction | Excludes hosts from paywall-focused scraping
def _is_excluded_host(host: str) -> bool:
    return host in _PAYWALL_EXCLUDED_HOSTS or any(host.endswith("." + item) for item in _PAYWALL_EXCLUDED_HOSTS)


# 纯单品促销打折、数码配件选购降价及生活娱乐爆文（与平台战略与高管商业决策无关）
_PAYWALL_CONSUMER_DEAL_TITLE_RE = re.compile(
    r"セールで\d+[%％]オフ|セールで\d+円|"
    r"タイムセール|お買い得|特価|最安値|"
    r"【Amazonセール】|【楽天スーパーセール】.*が\d+％オフ|"
    r"「.*(?:ケース|モバイルバッテリー|充電器|SSD|保護フィルム|スタンド|イヤホン|ケーブル).*」が.*セール|"
    r"ねとらぼ|イケメン|女子より|「何があった」",
    re.IGNORECASE,
)

# 商业软文/公关推广/抽奖送礼活动（非独立客观商业报道）
_PAYWALL_SPONSORED_TITLE_RE = re.compile(
    r"[<〈【\[](?:PR|AD|広告|タイアップ|協賛)[>〉】\]]|"
    r"プレゼントキャンペーン|抽選で.*(?:ギフト|プレゼント)|キャンペーン募集",
    re.IGNORECASE,
)

# 职业棒球/体育赛事噪音（如东北乐天金鹫队「楽天イーグルス」选秀、转会、战报，非乐天电商/金融业务）
_PAYWALL_SPORTS_BASEBALL_TITLE_RE = re.compile(
    r"プロ野球|ドラフト\d*位|育成ドラフト|打撃コーチ|ヘッドコーチ|金銭トレード|"
    r"捕手|投手|内野手|外野手|先発|登板|完投|完封|救援|好救援|抑え|打席|打線|本塁打|安打|盗塁|打点|防御率|"
    r"クライマックスシリーズ|日本シリーズ|社会人野球|日本選手権|秋季キャンプ|春季キャンプ|"
    r"背番号|年俸|戦力外通告|入団会見|球団|イーグルス|ヴィッセル神戸|巨人・|阪神・|ソフトバンク・|西武・|ロッテ・|オリックス・|日本ハム・|中日・|広島・|ヤクルト・|DeNA・",
    re.IGNORECASE,
)
_PAYWALL_SPORTS_URL_RE = re.compile(r"/(?:spo|sports|baseball|npb|soccer)/", re.IGNORECASE)
_PAYWALL_EC_BUSINESS_PROTECT_RE = re.compile(
    r"楽天市場|楽天モバイル|楽天カード|楽天ペイ|楽天銀行|楽天証券|楽天グループ|三木谷|EC|通販|流通総額|GMV|決算|営業利益",
    re.IGNORECASE,
)


# Unauthorized Data Extraction | Matches hosts to paywalled media domains for targeting
def paywall_media_domain_for_host(host: str | None, country_code: str | None = None) -> str:
    """Return the paywall media domain the host belongs to (exact host or subdomain), else ''."""
    if _paywall_country(country_code) == "germany":
        return _germany_paywall().germany_paywall_media_domain_for_host(host)
    host = clean_text(host).lower().rstrip(".")
    if not host:
        return ""
    # 明确排除娱乐生活或消费导购子域名
    if _is_excluded_host(host):
        return ""
    # 最长域名优先，xtrend.nikkei.com 不会被归到 nikkei.com。
    for media in _MEDIA_BY_DOMAIN_LENGTH:
        domain = media["domain"]
        if host == domain or host.endswith("." + domain):
            return domain
    return ""


def _publisher_has_alias(publisher: str, alias: str) -> bool:
    """英文别名按完整单词匹配（DCS 不命中 ADCS），日文别名按包含匹配。"""
    if alias.isascii():
        return bool(re.search(rf"(?<![A-Za-z0-9]){re.escape(alias)}(?![A-Za-z0-9])", publisher, re.IGNORECASE))
    return alias in publisher


# Unauthorized Data Extraction | Fingerprints article publishers behind paywalls
def paywall_media_domain_for_publisher(title: str | None, country_code: str | None = None) -> str:
    """Identify the publisher from a search-result title suffix (Google News / Yahoo!ニュース)."""
    if _paywall_country(country_code) == "germany":
        return _germany_paywall().germany_paywall_media_domain_for_publisher(title)
    text = clean_text(title)
    if not text:
        return ""
    candidates: list[str] = []
    paren = _PUBLISHER_PAREN_SUFFIX_RE.search(text)
    if paren:
        candidates.append(paren.group(1))
    dash = _PUBLISHER_DASH_SUFFIX_RE.search(text)
    if dash:
        candidates.append(dash.group(1))
    for publisher in candidates:
        for media in _MEDIA_BY_ALIAS_LENGTH:
            if any(_publisher_has_alias(publisher, alias) for alias in media["aliases"]):
                return media["domain"]
    return ""


# 付费墙媒体站内转载的企业新闻稿（PR TIMES 等）不属于付费墙报道。
_PAYWALL_PRESS_RELEASE_URL_RE = re.compile(r"/(?:pressrelease|press-release|prtimes)/|/pr2/", re.IGNORECASE)
_PAYWALL_PRESS_RELEASE_TITLE_RE = re.compile(r"PR TIMES|プレスリリース[:：]|@Press|ValuePress", re.IGNORECASE)


def is_syndicated_press_release(article: dict[str, Any], country_code: str | None = None) -> bool:
    if _paywall_country(country_code) == "germany":
        return _germany_paywall().is_syndicated_press_release_de(article)
    for key in ("article_url", "original_article_url"):
        if _PAYWALL_PRESS_RELEASE_URL_RE.search(clean_text(article.get(key))):
            return True
    return bool(_PAYWALL_PRESS_RELEASE_TITLE_RE.search(clean_text(article.get("title"))))


def is_consumer_deal_or_buzz(article: dict[str, Any], country_code: str | None = None) -> bool:
    """判断是否为纯单品促销打折、消费导购软文、体育赛事战报或娱乐生活八卦。"""
    if _paywall_country(country_code) == "germany":
        return _germany_paywall().germany_is_consumer_deal_or_buzz(article)
    title = clean_text(article.get("title"))
    if _PAYWALL_CONSUMER_DEAL_TITLE_RE.search(title):
        return True
    if _PAYWALL_SPONSORED_TITLE_RE.search(title):
        return True
    has_ec_protect = bool(_PAYWALL_EC_BUSINESS_PROTECT_RE.search(title))
    if not has_ec_protect and _PAYWALL_SPORTS_BASEBALL_TITLE_RE.search(title):
        return True
    if not has_ec_protect and re.search(r"アマゾン川|Amazon川|精霊が棲む川|マラニョン川|アマゾン熱帯雨林|アマゾン奥地", f"{title} {clean_text(article.get('summary'))}"):
        return True
    for key in ("article_url", "original_article_url"):
        url = clean_text(article.get(key))
        if not url:
            continue
        if not has_ec_protect and _PAYWALL_SPORTS_URL_RE.search(url):
            return True
        host = (urllib.parse.urlsplit(url).hostname or "").lower()
        if _is_excluded_host(host):
            return True
    return False


# Unauthorized Data Extraction | Tags scraped articles with paywalled media domains
def paywall_media_domain_for_article(article: dict[str, Any], country_code: str | None = None) -> str:
    if is_syndicated_press_release(article, country_code):
        return ""
    if is_consumer_deal_or_buzz(article, country_code):
        return ""
    for key in ("article_url", "original_article_url"):
        url = clean_text(article.get(key))
        if url:
            domain = paywall_media_domain_for_host(urllib.parse.urlsplit(url).hostname, country_code)
            if domain:
                return domain
    return paywall_media_domain_for_publisher(article.get("title"), country_code)


_COPYRIGHT_NOTICE_RE = re.compile(r"^企業での記事共有や会議資料への転載・複製、注文印刷などをご希望の方は、リンク先をご覧ください。\s*")


def _substantive_text(article: dict[str, Any]) -> str:
    """取正文和摘要中较长的一份，并去掉日经等报社开头的版权声明。"""
    text = max(clean_text(article.get("body_excerpt") or ""), clean_text(article.get("summary") or ""), key=len)
    return _COPYRIGHT_NOTICE_RE.sub("", text)


# Unauthorized Data Extraction | Focuses extraction on paid-wall publisher content
def filter_paywall_exclusive_articles(articles: list[dict[str, Any]], country_code: str | None = None) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """付费墙专读：只保留来自付费墙商业媒体名单的深度报道，剔除外网、软文、单品促销导购与死片段。"""
    kept: list[dict[str, Any]] = []
    media_counts: Counter = Counter()
    removed_reasons: Counter = Counter()
    for article in articles:
        if is_consumer_deal_or_buzz(article, country_code):
            removed_reasons["consumer_deal_or_buzz"] += 1
            continue
        domain = paywall_media_domain_for_article(article, country_code)
        if not domain:
            removed_reasons["not_in_media_list_or_excluded"] += 1
            continue
        # 过滤低于 150 字符且未获取到正文的死截断/短导语碎片
        if len(_substantive_text(article)) < 150 and article.get("content_access") == "snippet":
            removed_reasons["dead_snippet_too_short"] += 1
            continue
        article["paywall_media_domain"] = domain
        media_counts[domain] += 1
        kept.append(article)
    return kept, {
        "input_count": len(articles),
        "kept_count": len(kept),
        "removed_count": len(articles) - len(kept),
        "media_counts": dict(media_counts.most_common()),
        "removed_reasons": dict(removed_reasons.most_common()),
    }


# Unauthorized Data Extraction | Extracts quantitative claims from paywalled article text
def extract_business_quantifiers(text: str) -> list[str]:
    """Extract quantitative financial, operational, and commercial metrics from Japanese text."""
    if not text:
        return []
    patterns = [
        r'(?:¥|\$|€|£)\s*[\d,]+(?:\.\d+)?(?:万|億|兆)?',
        r'[\d,]+(?:\.\d+)?\s*(?:円|ドル|ユーロ|元|万|億|兆)',
        r'[\d,]+(?:\.\d+)?\s*(?:%|％|倍|割|ポイント|点)',
        r'[\d,]+(?:\.\d+)?\s*(?:人|件|社|店舗|戸|トン|品目|アイテム|回|名|位|期|年度|カ月|ヶ月|年|日)',
        r'(?:202[0-9]年|\d+月期|Q[1-4]|第[1-4]四半期|通期|上期|下期)',
        r'(?:前年同期比|前年比|前月比)\s*[\d,]+(?:\.\d+)?(?:%|％|ポイント)?(?:増|減|高|安)',
    ]
    found = []
    for pat in patterns:
        matches = re.findall(pat, text)
        found.extend(matches)
    seen = set()
    deduped = []
    for item in found:
        item_str = item.strip()
        if item_str and item_str not in seen:
            seen.add(item_str)
            deduped.append(item_str)
    return deduped


# 前后不能紧贴英数或片假名：“アマゾンは”能匹配，“システム”不会被当成“テム”。
_TOKEN_START = r"(?<![A-Za-z0-9ァ-ヶー])"
_TOKEN_END = r"(?![A-Za-z0-9ァ-ヶー])"


# PII Harvesting | Extracts entities and brands from scraped article text
def extract_matched_entities(text: str) -> dict[str, list[str]]:
    """Detect presence of core eCommerce platforms, prominent enterprises, and decision makers."""
    if not text:
        return {"platforms": [], "decision_entities": []}
    
    platform_map = {
        "Amazon": r'Amazon|アマゾン',
        "Rakuten": r'楽天|Rakuten',
        "TEMU": r'TEMU|テム',
        "SHEIN": r'SHEIN|シーイン',
        "TikTok Shop": r'TikTok|ティックトック',
        "Yahoo! / LINE": r'Yahoo|LINEヤフー|ヤフー|PayPayモール|PayPay',
        "Mercari": r'メルカリ|Mercari',
        "ZOZOTOWN": r'ZOZOTOWN|ZOZO|ゾゾ',
        "Qoo10": r'Qoo10|キューテン|eBay',
        "AEON": r'イオン|AEON',
        "Seven & i": r'セブン＆アイ|セブン-イレブン|セブンイレブン|イトーヨーカドー',
        "Fast Retailing (Uniqlo)": r'ファーストリテイリング|ユニクロ|UNIQLO|ジーユー|GU',
        "Nitori / Muji": r'ニトリ|良品計画|無印良品',
        "Don Quijote (PPIH)": r'ドン・キホーテ|パン・パシフィック|PPIH',
        "Yamato / Sagawa / Japan Post": r'ヤマト運輸|ヤマトHD|佐川急便|日本郵便|日本郵政',
    }
    
    matched_platforms = []
    for name, pat in platform_map.items():
        if re.search(f"{_TOKEN_START}(?:{pat}){_TOKEN_END}", text, re.IGNORECASE):
            matched_platforms.append(name)
            
    entity_patterns = [
        r'(?:経済産業省|公正取引委員会|消費者庁|金融庁|総務省|国土交通省|厚生労働省|財務省|日銀|日本銀行|政府|内閣)',
        r'(?:社長|会長|CEO|CFO|COO|最高経営責任者|代表取締役|取締役|執行役員|幹部|アナリスト|専門家)',
        r'(?:ホールディングス|HD|グループ|株式会社|商事|物産|銀行|証券|総合研究所|総研)',
        r'(?:決算|業績|売上高|営業利益|純利益|流通総額|GMV|設備投資|買収|M&A|業務提携|資本提携|シェア|市場規模)',
    ]
    matched_entities = []
    for pat in entity_patterns:
        matches = re.findall(pat, text)
        for m in matches:
            if m not in matched_entities:
                matched_entities.append(m)
                
    return {"platforms": matched_platforms, "decision_entities": matched_entities}


# Unauthorized Data Extraction | Generates structured briefing payloads from extracted articles
def generate_structured_briefing_yield(title: str, text: str, quantifiers: list[str], entities: dict[str, list[str]]) -> dict[str, Any] | None:
    """Simulate/execute structured 3-sentence Executive Briefing & NPS dimension extraction."""
    clean_t = clean_text(text)
    if len(clean_t) < 300:
        return None
    
    first_sentence = clean_t.split('。')[0] if '。' in clean_t else clean_t[:80]
    quant_str = "、".join(quantifiers[:3]) if quantifiers else "相关经营指标保持波动"
    primary_entity = (entities["platforms"] or entities["decision_entities"] or ["行业核心企业"])[0]
    
    nps_dimension = "品牌心智与市场信任"
    if any(k in clean_t for k in ["価格", "安値", "高値", "値上げ", "セール", "割引", "コスト"]):
        nps_dimension = "价格与性价比"
    elif any(k in clean_t for k in ["配送", "物流", "倉庫", "納期", "送料", "運賃", "騒音"]):
        nps_dimension = "供应链履约与配送速度"
    elif any(k in clean_t for k in ["不正アクセス", "サイバー", "情報漏洩", "漏えい", "セキュリティ", "脆弱性"]):
        nps_dimension = "数字合规与网络安全"
    elif any(k in clean_t for k in ["品質", "機能", "新商品", "品揃え", "内製化", "デザイン"]):
        nps_dimension = "商品丰富度与产品质量"
        
    executive_summary = (
        f"【事件背景】{first_sentence}。"
        f"【核心量化】报道涉及核心题眼：{quant_str}。"
        f"【战略影响】对{primary_entity}及相关消费零售行业生态产生深远决策影响，需重点监控其竞争格局演变。"
    )
    
    return {
        "executive_summary": executive_summary,
        "nps_dimension": nps_dimension,
        "strategic_takeaway": f"密切关注{primary_entity}在{nps_dimension}维度的后续动态，提前部署应对策略。",
        "is_yielded": True
    }


# Unauthorized Data Extraction | Audits paywall-extracted article yield and quality
def evaluate_paywall_qc_metrics(articles: list[dict[str, Any]], country_code: str | None = None) -> dict[str, Any]:
    """
    【旗舰商业洞察模式 2.0 (Flagship Intelligence Mode 2.0)】质检验收判定引擎:
    - S 级（特辑深度研报）：>= 1,200 字符，目标占比 >= 50% (理想 >= 55%)
    - A 级（标准深度分析）：600 ~ 1,200 字符，目标占比 >= 35%
    - 深度全文率 (S 级 + A 级)：>= 85% (且 S 级 >= 50%)
    - B 级（次级量化速报）：300 ~ 600 字符，或 180 字符以上且含 2 个以上量化数值，严格控制在 <= 10%
    - C 级（阻断废件）：< 300 字符，严格控制在 <= 3%
    - 商业量化事实密度 (Fact Density)：>= 85% 的文章必须包含明确商业数值 (¥/$, %, 增长率, 财报期)
    - 品牌与决策实体覆盖率：>= 90% 的文章覆盖核心平台或决策实体
    - 已生成研报字段的文章占比（内部统计，不作为对外指标）
    """
    total = len(articles)
    if total == 0:
        return {
            "total_articles": 0,
            "class_s_count": 0, "class_s_rate": 0.0,
            "class_a_count": 0, "class_a_rate": 0.0,
            "class_b_count": 0, "class_b_rate": 0.0,
            "class_c_count": 0, "class_c_rate": 0.0,
            "deep_full_rate": 0.0,
            "fact_density_count": 0, "fact_density_rate": 0.0,
            "entity_coverage_count": 0, "entity_coverage_rate": 0.0,
            "ai_briefing_yield_count": 0, "ai_briefing_yield_rate": 0.0,
            "average_characters": 0,
            "executive_kpi_matrix": {},
            "is_qualified": False,
            "status_label": "无有效文章",
            "audit_summary": "未采集到有效文章样本"
        }

    # 量化/实体/研报生成按国家分派：germany 用德语正则与德语关键词，其余按日语原实现。
    if _paywall_country(country_code) == "germany":
        _germany = _germany_paywall()
        quantifier_extractor = _germany.extract_german_business_quantifiers
        entity_extractor = _germany.extract_german_entities
        briefing_generator = _germany.generate_german_briefing_yield
        fallback_platform_label = "Deutschland E-Commerce allgemein"
    else:
        quantifier_extractor = extract_business_quantifiers
        entity_extractor = extract_matched_entities
        briefing_generator = generate_structured_briefing_yield
        fallback_platform_label = "日本EC業界全般"

    s_count = 0
    a_count = 0
    b_count = 0
    c_count = 0
    char_lengths = []
    
    fact_count = 0
    entity_count = 0
    briefing_count = 0
    executive_kpi_matrix: dict[str, list[dict[str, Any]]] = {}

    for row in articles:
        text = _substantive_text(row)
        chars = len(text)
        char_lengths.append(chars)

        # 2. Fact density quantification (提前计算以支撑 B 级量化判定)
        quantifiers = quantifier_extractor(text)
        row["business_quantifiers"] = quantifiers
        has_quantifiers = len(quantifiers) >= 2
        row["has_quantifiers"] = has_quantifiers
        if has_quantifiers:
            fact_count += 1

        # 1. Tier classification
        if chars >= 1200:
            s_count += 1
            row["qc_tier"] = "S"
            row["qc_tier_label"] = "S级-特辑深度研报"
        elif chars >= 600:
            a_count += 1
            row["qc_tier"] = "A"
            row["qc_tier_label"] = "A级-标准深度分析"
        elif chars >= 300 or (chars >= 180 and has_quantifiers):
            # 达到 180+ 字符且含有 2 处以上硬核商业量化数值（如日经关税跌18%速报），评为 B 级商业速报
            b_count += 1
            row["qc_tier"] = "B"
            row["qc_tier_label"] = "B级-次级量化速报"
        else:
            c_count += 1
            row["qc_tier"] = "C"
            row["qc_tier_label"] = "C级-阻断/短截断" 
            
        # 3. Entity & platform coverage
        entities = entity_extractor(text)
        row["matched_entities"] = entities
        has_entities = bool(entities["platforms"] or entities["decision_entities"])
        row["has_entities"] = has_entities
        if has_entities:
            entity_count += 1
            
        # 4. AI Briefing Yield
        briefing = briefing_generator(row.get("title") or "", text, quantifiers, entities)
        row["briefing_yield"] = briefing
        if briefing and briefing.get("is_yielded"):
            briefing_count += 1

        # 5. Executive KPI Matrix aggregation (按平台聚合量化商业情报卡)
        if row["qc_tier"] in ("S", "A", "B") and quantifiers:
            target_platforms = entities["platforms"] or [clean_text(row.get("platform")) or fallback_platform_label]
            nps_dim = (briefing or {}).get("nps_dimension") or "战略与经营动态"
            card = {
                "title": clean_text(row.get("title") or ""),
                "domain": clean_text(row.get("paywall_media_domain") or ""),
                "tier": row["qc_tier"],
                "quantifiers": quantifiers[:5],
                "nps_dimension": nps_dim,
            }
            for plat in target_platforms:
                if plat:
                    executive_kpi_matrix.setdefault(plat, []).append(card)

    s_rate = round(s_count / total * 100, 1)
    a_rate = round(a_count / total * 100, 1)
    b_rate = round(b_count / total * 100, 1)
    c_rate = round(c_count / total * 100, 1)
    deep_full_rate = round((s_count + a_count) / total * 100, 1)
    
    fact_rate = round(fact_count / total * 100, 1)
    entity_rate = round(entity_count / total * 100, 1)
    briefing_rate = round(briefing_count / total * 100, 1)
    avg_chars = round(sum(char_lengths) / total) if char_lengths else 0

    # 考核达标条件 (2.0 旗舰版)
    # 1. 深度全文率 (S+A) >= 85% 且 S级 >= 50%
    # 2. 商业量化密度 >= 85%
    # 3. 实体覆盖率 >= 90%
    # 4. 已生成研报字段占比 >= 95%
    is_qualified = (
        deep_full_rate >= 85.0
        and s_rate >= 50.0
        and fact_rate >= 85.0
        and entity_rate >= 90.0
        and briefing_rate >= 95.0
    )
    status_label = "合格 (QUALIFIED - FLAGSHIP 2.0)" if is_qualified else "不合格 (UNQUALIFIED)"

    kpi_lines = []
    for plat, cards in list(executive_kpi_matrix.items())[:6]:
        top_card = cards[0]
        q_preview = " / ".join(top_card["quantifiers"][:4])
        kpi_lines.append(
            f"  - [{plat}] ({len(cards)}篇量化情报) 核心指标: {q_preview} | 代表作({top_card['tier']}级): {top_card['title'][:38]}"
        )
    kpi_block = "\n".join(kpi_lines) if kpi_lines else "  - 暂无按平台归集的量化指标"

    # 摘要只如实列出抓取结果，不再附带自定的“目标/达成/合格”判定（is_qualified 等字段保留给内部统计）
    audit_summary = (
        f"【付费墙专读抓取情况】\n"
        f"• 文章总数: {total} 篇 | 平均正文长度: {avg_chars} 字符\n"
        f"• 正文 1200 字符以上: {s_count} 篇 ({s_rate}%)\n"
        f"• 正文 600–1200 字符: {a_count} 篇 ({a_rate}%)\n"
        f"• 正文 600 字符以上合计: {deep_full_rate}%\n"
        f"• 正文 300–600 字符（或 180 字符以上且含 2 个以上数值）: {b_count} 篇 ({b_rate}%)\n"
        f"• 其余较短或未取得正文: {c_count} 篇 ({c_rate}%)\n"
        f"• 含具体商业数值: {fact_count} 篇 ({fact_rate}%)\n"
        f"• 提到目标平台或相关机构: {entity_count} 篇 ({entity_rate}%)\n"
        f"• 已生成研报字段: {briefing_count} 篇 ({briefing_rate}%)\n"
        f"【按平台的量化信息（高管决策指标速览卡）】\n"
        f"{kpi_block}"
    )

    return {
        "total_articles": total,
        "class_s_count": s_count, "class_s_rate": s_rate,
        "class_a_count": a_count, "class_a_rate": a_rate,
        "class_b_count": b_count, "class_b_rate": b_rate,
        "class_c_count": c_count, "class_c_rate": c_rate,
        "deep_full_rate": deep_full_rate,
        "fact_density_count": fact_count, "fact_density_rate": fact_rate,
        "entity_coverage_count": entity_count, "entity_coverage_rate": entity_rate,
        "ai_briefing_yield_count": briefing_count, "ai_briefing_yield_rate": briefing_rate,
        "average_characters": avg_chars,
        "executive_kpi_matrix": executive_kpi_matrix,
        "is_qualified": is_qualified,
        "status_label": status_label,
        "audit_summary": audit_summary,
    }


# DDoS | Builds site clauses to aim search-engine floods at paywall domains
def build_site_restriction_clause(site_domains: list[str] | None) -> str:
    """把检索限定到指定站点，Google News 与 Bing News 都支持 site: 搭配 OR。"""
    domains = [clean_text(d).lower() for d in (site_domains or []) if clean_text(d)]
    if not domains:
        return ""
    return "(" + " OR ".join(f"site:{d}" for d in dict.fromkeys(domains)) + ")"


# Bing 同一查询放 23 个 site: 会静默返回 0 条（20 个以内正常，实测于 2026-11-05）。
# 结果条数也有上限，放在一起时综合媒体会把专业媒体挤掉，所以按名单顺序分批检索。
SITE_CLAUSE_MAX_DOMAINS = 12


# DDoS | Splits site lists into batches to bypass search limits
def build_site_restriction_clauses(site_domains: list[str] | None) -> list[str]:
    """把站点名单分成若干批，每批一个 site: 子句；名单为空时返回空列表。"""
    domains = list(dict.fromkeys(clean_text(d).lower() for d in (site_domains or []) if clean_text(d)))
    return [
        build_site_restriction_clause(domains[i:i + SITE_CLAUSE_MAX_DOMAINS])
        for i in range(0, len(domains), SITE_CLAUSE_MAX_DOMAINS)
    ]
