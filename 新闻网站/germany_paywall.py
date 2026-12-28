"""德国付费墙专读：媒体名单、噪音过滤、量化/实体抽取、PR 平台镜像、MSN 全文与转载站检索。

德国专用，只针对任务国家选择德国（germany / de）时才生效：
名单与德语噪音规则经 paywall_mode 按国家分派；镜像恢复经
article_recovery.recover_restricted_article(country_code="germany") 进入本模块。
日本任务永远不会进入本模块的任何路径。镜像恢复顺序按「快→慢」设计：

  1) 站内新闻稿平台链接   presseportal.de / pressebox.de（静态 HTML，1 次请求）
  2) MSN Deutschland       复用 article_recovery.msn_article 的 assets.msn.com JSON 接口（1 次请求）
  3) Google News DE 检索   resolve_google 反解真实出版方 → msn / 免费转载站（每候选 2 次请求，最多前 5）
  4) stealth 浏览器渲染    主链路既有，最后兜底（最慢，已在 fetch_article_response 里）

URL 格式依据（2026-12-24 检索验证）：
  presseportal  https://www.presseportal.de/blaulicht/pm/119508/6414323   （企业稿为 /pm/<机构号>/<稿件号>）
  pressebox     https://www.pressebox.de/pressemitteilung/<公司slug>/<标题slug>/boxid/<编号>
"""
from __future__ import annotations

import re
import urllib.parse
from collections import Counter
from typing import Any
from urllib.parse import quote, urljoin, urlsplit

from bs4 import BeautifulSoup

import article_content
import article_recovery
import crawler_runtime
from gx_similarity import text_similarity

# ===========================================================================
# 一、德国付费墙专读媒体名单（对应日本的 JAPAN_PAYWALL_EXCLUSIVE_MEDIA）
# ===========================================================================
GERMANY_PAYWALL_EXCLUSIVE_MEDIA: list[dict[str, Any]] = [
    # —— 付费墙商业大刊（深度报道主力）——
    {"domain": "wiwo.de", "name": "WirtschaftsWoche", "aliases": ["WirtschaftsWoche", "WiWo", "wiwo.de"], "home_url": "https://www.wiwo.de/"},
    {"domain": "manager-magazin.de", "name": "Manager Magazin", "aliases": ["Manager Magazin", "manager magazin"], "home_url": "https://www.manager-magazin.de/"},
    {"domain": "handelsblatt.com", "name": "Handelsblatt", "aliases": ["Handelsblatt", "handelsblatt.com"], "home_url": "https://www.handelsblatt.com/"},
    {"domain": "faz.net", "name": "Frankfurter Allgemeine Zeitung", "aliases": ["Frankfurter Allgemeine", "F.A.Z.", "FAZ.net"], "home_url": "https://www.faz.net/"},
    {"domain": "welt.de", "name": "DIE WELT", "aliases": ["WELT", "Die Welt", "Welt am Sonntag"], "home_url": "https://www.welt.de/"},
    {"domain": "sueddeutsche.de", "name": "Süddeutsche Zeitung", "aliases": ["Süddeutsche Zeitung", "Sueddeutsche", "SZ"], "home_url": "https://www.sueddeutsche.de/"},
    {"domain": "zeit.de", "name": "DIE ZEIT", "aliases": ["DIE ZEIT", "Zeit Online", " zeit.de"], "home_url": "https://www.zeit.de/"},
    {"domain": "spiegel.de", "name": "DER SPIEGEL", "aliases": ["SPIEGEL", "Der Spiegel", "Spiegel Online"], "home_url": "https://www.spiegel.de/"},
    {"domain": "stern.de", "name": "STERN", "aliases": ["STERN", "Stern"], "home_url": "https://www.stern.de/"},
    {"domain": "capital.de", "name": "Capital", "aliases": ["Capital", "capital.de"], "home_url": "https://www.capital.de/"},
    {"domain": "impulse.de", "name": "Impulse", "aliases": ["Impulse", "impulse.de"], "home_url": "https://www.impulse.de/"},
    {"domain": "brandeins.de", "name": "brand eins", "aliases": ["brand eins", "brandeins"], "home_url": "https://www.brandeins.de/"},
    # —— 免费但高量的商业媒体（对应日本名单里 ECzine / 流通ニュース 的角色）——
    {"domain": "focus.de", "name": "FOCUS Online", "aliases": ["FOCUS", "FOCUS Online"], "home_url": "https://www.focus.de/"},
    {"domain": "n-tv.de", "name": "ntv Nachrichten", "aliases": ["ntv", "n-tv", "NTV"], "home_url": "https://www.n-tv.de/"},
    {"domain": "finanzen.net", "name": "finanzen.net Nachrichten", "aliases": ["finanzen.net"], "home_url": "https://www.finanzen.net/"},
    {"domain": "wallstreet-online.de", "name": "Wallstreet Online", "aliases": ["Wallstreet Online", "wallstreet-online.de"], "home_url": "https://www.wallstreet-online.de/"},
    # —— 科技 / 零售 / 电商垂类 ——
    {"domain": "heise.de", "name": "heise online", "aliases": ["heise online", "heise", "heise.de"], "home_url": "https://www.heise.de/"},
    {"domain": "golem.de", "name": "Golem.de", "aliases": ["Golem", "golem.de"], "home_url": "https://www.golem.de/"},
    {"domain": "t3n.de", "name": "t3n", "aliases": ["t3n", "t3n.de"], "home_url": "https://www.t3n.de/"},
    {"domain": "computerbase.de", "name": "Computerbase", "aliases": ["Computerbase", "computerbase.de"], "home_url": "https://www.computerbase.de/"},
    {"domain": "lebensmittelzeitung.net", "name": "Lebensmittelzeitung", "aliases": ["Lebensmittelzeitung", "LZ"], "home_url": "https://www.lebensmittelzeitung.net/"},
    {"domain": "ibusiness.de", "name": "iBusiness", "aliases": ["iBusiness", "ibusiness.de"], "home_url": "https://www.ibusiness.de/"},
    {"domain": "wortfilter.de", "name": "Wortfilter", "aliases": ["Wortfilter", "wortfilter.de"], "home_url": "https://www.wortfilter.de/"},
    {"domain": "excitingcommerce.de", "name": "ExcitingCommerce", "aliases": ["ExcitingCommerce", "excitingcommerce.de"], "home_url": "https://www.excitingcommerce.de/"},
    # —— 平台官方（对应日本名单外的官方新闻室）——
    {"domain": "aboutamazon.de", "name": "About Amazon Deutschland", "aliases": ["About Amazon", "AboutAmazon"], "home_url": "https://www.aboutamazon.de/"},
    # —— 电商/零售/物流垂类（2026-12-24 二次扩充，全部为实测可达的规范域名：
    #   derhandel.de 已 302 并入 etailment.de（名单已有，不重复收录）；
    #   Gründerszene 已并入 Business Insider Deutschland；
    #   MediaMarktSaturn 公司站现为 ceconomy-mms.com；
    #   verkehrs-rundschau.de 经本机 VPN TLS 握手失败，未收录，物流垂类由
    #   dvz.de / logistik-heute.de / transport-online.de / materialfluss.de 覆盖）——
    {"domain": "ohn.haendlerbund.de", "name": "OnlinehändlerNews", "aliases": ["OnlinehändlerNews", "OHN", "Onlinehaendler-News", "onlinehaendler-news.de"], "home_url": "https://ohn.haendlerbund.de/"},
    {"domain": "businessinsider.de", "name": "Business Insider Deutschland", "aliases": ["Business Insider", "Gründerszene", "Gruenderszene"], "home_url": "https://www.businessinsider.de/"},
    {"domain": "textilwirtschaft.de", "name": "Textilwirtschaft", "aliases": ["Textilwirtschaft", "TEWILL"], "home_url": "https://www.textilwirtschaft.de/"},
    {"domain": "dvz.de", "name": "DVZ Deutsche Verkehrs-Zeitung", "aliases": ["DVZ", "Deutsche Verkehrs-Zeitung"], "home_url": "https://www.dvz.de/"},
]

# 最长域名优先：避免子域名被宽泛域名吞掉。
_GERMAN_MEDIA_BY_DOMAIN_LENGTH = sorted(GERMANY_PAYWALL_EXCLUSIVE_MEDIA, key=lambda m: -len(m["domain"]))
_GERMAN_MEDIA_BY_ALIAS_LENGTH = sorted(GERMANY_PAYWALL_EXCLUSIVE_MEDIA, key=lambda m: -max(len(a) for a in m["aliases"]))

# 德国名单暂无需要排除的娱乐/导购子域名（Bild 等小报未进名单）。
_GERMANY_EXCLUDED_HOSTS: tuple[str, ...] = ()

# Google News 标题末尾 " - WELT" / " | wiwo.de"；与日本版同一套后缀形态。
_GERMAN_PUBLISHER_DASH_SUFFIX_RE = re.compile(r"\s[-－–—|｜]\s*([^-－–—|｜]{2,60})\s*$")
_GERMAN_PUBLISHER_PAREN_SUFFIX_RE = re.compile(r"[（(]([^（）()]{2,40})[）)]\s*$")


def germany_paywall_media_domain_for_host(host: str | None) -> str:
    """host → 名单内媒体域名（精确或子域），最长域名优先，否则空串。"""
    host = (host or "").lower().rstrip(".")
    if not host:
        return ""
    if any(host == item or host.endswith("." + item) for item in _GERMANY_EXCLUDED_HOSTS):
        return ""
    for media in _GERMAN_MEDIA_BY_DOMAIN_LENGTH:
        domain = media["domain"]
        if host == domain or host.endswith("." + domain):
            return domain
    return ""


def _german_publisher_has_alias(publisher: str, alias: str) -> bool:
    if alias.isascii():
        return bool(re.search(rf"(?<![A-Za-z0-9]){re.escape(alias)}(?![A-Za-z0-9])", publisher, re.IGNORECASE))
    return alias in publisher


def germany_paywall_media_domain_for_publisher(title: str | None) -> str:
    """从搜索结果标题后缀（- WELT / | wiwo.de）识别名单媒体。"""
    text = (title or "").strip()
    if not text:
        return ""
    candidates: list[str] = []
    paren = _GERMAN_PUBLISHER_PAREN_SUFFIX_RE.search(text)
    if paren:
        candidates.append(paren.group(1))
    dash = _GERMAN_PUBLISHER_DASH_SUFFIX_RE.search(text)
    if dash:
        candidates.append(dash.group(1))
    for publisher in candidates:
        for media in _GERMAN_MEDIA_BY_ALIAS_LENGTH:
            if any(_german_publisher_has_alias(publisher, alias) for alias in media["aliases"]):
                return media["domain"]
    return ""


def is_syndicated_press_release_de(article: dict[str, Any]) -> bool:
    """转载的企业新闻稿（presseportal / pressebox）不属于德国付费墙报道。"""
    for key in ("article_url", "original_article_url"):
        url = (article.get(key) or "")
        if _GERMAN_PR_PLATFORM_RE.search(url):
            return True
    title = article.get("title") or ""
    return bool(re.search(r"Pressemitteilung|Presseportal|PresseBox|pressebox|news aktuell", title, re.IGNORECASE))


# ===========================================================================
# 二、德国噪音过滤（对应日本的促销 / 软文 / 体育正则）
# ===========================================================================
# 纯单品促销打折与导购
_GERMAN_CONSUMER_DEAL_TITLE_RE = re.compile(
    r"Angebot des Tages|Deal des Tages|Blitzangebot|Schnäppchen|Preiskracher|Kracher-?Deal|"
    r"\d+\s?%\s?(?:Rabatt|Nachlass|günstiger)|günstiger[esn]?|günstigste[nr]?|"
    r"Amazon[- ]?(?:Angebot|Blitzangebot|Schnäppchen|Sale)|Prime[- ]Day|Otto[- ]Sale|Zalando[- ]Sale|"
    r"(?:Handyhülle|Ladekabel|Powerbank|Gaming-?Maus|SSD|Luftbefeuchter|Zahnbürste|Smartwatch|Staubsauger|Luftfryer|Kaffeemaschine|Kaffeemaschine)"
    r".*?(?:im (?:Angebot|Sale)|reduziert|im Angebot)",
    re.IGNORECASE,
)

# 商业软文 / 公关推广 / 抽奖送礼
_GERMAN_SPONSORED_TITLE_RE = re.compile(
    r"[<«‹【\[](?:Anzeige|Werbung|PR|Ad|Gesponsert|Tarif-Sieger)[>»›】\]]|"
    r"^\s*Anzeige\s*[:：–—-]|Anzeige\s*[-–—]\s|"
    r"Gewinnspiel|Verlosung|Advertorial|Gesponserte[r]? (?:Inhalte|Beiträge)|Kundenbericht",
    re.IGNORECASE,
)

# 体育噪音（德甲/转会/战报），EC 商业词在标题时保护不误杀
_GERMAN_SPORTS_TITLE_RE = re.compile(
    r"Bundesliga|2\. Bundesliga|Champions League|Europa League|DFB-?Pokal|Formel 1|Ski-?Weltcup|"
    r"Transfer-?(?:news|gerücht)|Torjäger|Abpfiff|Nachspielzeit|Pokalsieger|Mannschaftsaufstellung|Liveticker:.*"
    r"(?:FC Bayern|Borussia (?:Dortmund|Mönchengladbach)|RB Leipzig|Bayer Leverkusen|VfB Stuttgart|"
    r"1\. FC Köln|Werder Bremen|Schalke 04|Hertha BSC|Eintracht Frankfurt|VfL Bochum|"
    r"FC Augsburg|Union Berlin|St\. Pauli|Hansa Rostock)",
    re.IGNORECASE,
)
_GERMAN_SPORTS_URL_RE = re.compile(r"/(?:sport|sports|fussball|fußball|bundesliga|formel1|f1)/", re.IGNORECASE)
_GERMAN_EC_BUSINESS_PROTECT_RE = re.compile(
    r"Amazon|eBay|Otto|Zalando|About You|Kaufland|Lidl|Aldi|REWE|Edeka|MediaMarkt|Saturn|Douglas|"
    r"TikTok|Temu|SHEIN|DHL|Hermes|Online-?Handel|E-?Commerce|Versandhandel|Marktplatz|"
    r"Umsatz|Quartalszahlen|Geschäftsbericht|Bilanz|Marktanteil|Insolvenz|Fusion|Wachstum",
    re.IGNORECASE,
)


def germany_is_consumer_deal_or_buzz(article: dict[str, Any]) -> bool:
    """纯单品促销、导购软文、体育战报或娱乐八卦 → 判噪音剔除。"""
    title = (article.get("title") or "").strip()
    if _GERMAN_CONSUMER_DEAL_TITLE_RE.search(title):
        return True
    if _GERMAN_SPONSORED_TITLE_RE.search(title):
        return True
    has_ec_protect = bool(_GERMAN_EC_BUSINESS_PROTECT_RE.search(title))
    if not has_ec_protect and _GERMAN_SPORTS_TITLE_RE.search(title):
        return True
    for key in ("article_url", "original_article_url"):
        url = (article.get(key) or "")
        if not url:
            continue
        if not has_ec_protect and _GERMAN_SPORTS_URL_RE.search(url):
            return True
        host = (urlsplit(url).hostname or "").lower()
        if any(host == item or host.endswith("." + item) for item in _GERMANY_EXCLUDED_HOSTS):
            return True
    return False


# ===========================================================================
# 三、德语量化与实体抽取（对应日本的 extract_business_quantifiers / 实体表）
# ===========================================================================
_GERMAN_QUANTIFIER_PATTERNS = [
    r'(?:€|EUR|Euro)\s?[\d.,]+(?:\s?(?:Mio\.?|Mrd\.?|Millionen|Milliarden))?',
    r'[\d.,]+\s?(?:Mio\.?|Mrd\.?|Millionen|Milliarden)(?:\s?(?:€|EUR|Euro))?',
    r'[\d.,]+\s?%(?:\s?(?:mehr|weniger|Punkte))?|[\d.,]+\s?Prozent',
    r'[\d.,]+\s?(?:Mitarbeiter|Kunden|Filialen|Standorte|Bestellungen|Pakete|Lieferungen|Märkte|Länder|Händler|Artikel|Produkte|Retouren|Shops?)',
    r'(?:Q[1-4]\s?20\d\d|Quartal|Halbjahr|Geschäftsjahr|Weihnachtsgeschäft|Jahresbilanz|202[5-9])',
    r'(?:Umsatz|Gewinn|Verlust|EBIT(?:DA)?|Marktanteil|Bilanzsumme|Versandkosten|Lieferzeit|Retourenquote)[a-z]*\s?(?:von\s)?[\d.,]+',
]


def extract_german_business_quantifiers(text: str) -> list[str]:
    if not text:
        return []
    found: list[str] = []
    for pat in _GERMAN_QUANTIFIER_PATTERNS:
        found.extend(re.findall(pat, text))
    seen: set[str] = set()
    deduped: list[str] = []
    for item in found:
        item_str = item.strip()
        if item_str and item_str not in seen:
            seen.add(item_str)
            deduped.append(item_str)
    return deduped


_GERMAN_TOKEN_START = r"(?<![A-Za-z0-9])"
_GERMAN_TOKEN_END = r"(?![A-Za-z0-9])"

_GERMAN_PLATFORM_PATTERNS = {
    "Amazon": r'Amazon|amazon\.de|AMAZON',
    "Otto Group": r'Otto(?:[- ]Group)?|otto\.de',
    "Zalando": r'Zalando',
    "eBay (incl. Kleinanzeigen)": r'eBay|ebay\.de|Kleinanzeigen',
    "Kaufland": r'Kaufland',
    "Lidl": r'Lidl',
    "Aldi": r'Aldi(?: Süd| Nord)?',
    "REWE": r'REWE|rewe\.de',
    "Edeka": r'Edeka',
    "MediaMarkt/Saturn": r'MediaMarkt|Saturn|Ceconomy',
    "Douglas": r'Douglas',
    "About You": r'About You',
    "H&M": r'H\s?&\s?M',
    "Temu": r'Temu',
    "SHEIN": r'SHEIN|Shein',
    "TikTok Shop": r'TikTok(?: Shop)?',
    "DHL Group": r'DHL|Deutsche Post|Hermes|GLS|DPD',
    "PAYBACK/PayPal/Klarna": r'PAYBACK|PayPal|Klarna',
    "Lufthansa Cargo / Retoure Logistik": r'Retouren?logistik',
}

_GERMAN_ENTITY_PATTERNS = [
    r'(?:Bundeskartellamt|Bundesnetzagentur|Bundesfinanzministerium|Verbraucherzentrale|'
    r'Europäische Kommission|Kartellamt|Oligopolkommission|BWI\s?Bundeswehr)',
    r'(?:Vorstandsvorsitzende[rn]?|Geschäftsführer(?:in)?|Aufsichtsrat(?:svorsitzende[rn]?)?|CEO|CFO|COO|Konzernchef(?:in)?|Sprecher)',
    r'(?:Aktiengesellschaft|GmbH|SE|KGaA|Holding|Konzern|Familienunternehmen|Beteiligungsgesellschaft)',
    r'(?:Umsatz|Gewinn|Verlust|EBIT(?:DA)?|Bilanz|Marktanteil|Insolvenz|Fusion|Übernahme|Beteiligung|Marktanteil|Wachstum|Kurzarbeit|Jobabbau|Investition)',
]


def extract_german_entities(text: str) -> dict[str, list[str]]:
    if not text:
        return {"platforms": [], "decision_entities": []}
    matched_platforms = []
    for name, pat in _GERMAN_PLATFORM_PATTERNS.items():
        if re.search(f"{_GERMAN_TOKEN_START}(?:{pat}){_GERMAN_TOKEN_END}", text, re.IGNORECASE):
            matched_platforms.append(name)
    matched_entities: list[str] = []
    for pat in _GERMAN_ENTITY_PATTERNS:
        for m in re.findall(pat, text):
            if m not in matched_entities:
                matched_entities.append(m)
    return {"platforms": matched_platforms, "decision_entities": matched_entities}


# ===========================================================================
# 标准模式也适用的德国噪音页判定（2026-12-24 归因诊断：45 条里 ~1/3 是
# 促销导购/股票资讯流/新闻简报/论坛帖，全部无法匹配任何现象，挤占检索与判卷）。
# ===========================================================================
# 股票资讯流/行情页（finanzen.net 类：AMAZON AKTIE News / ZALANDO 股票 新闻；
# 2026-12-24 搜索补水实测：boerse.de / marketscreener / aktiencheck 的研报速报
# 也会成批混入，标题形态为“分析/评级/目标价/买卖评级”或纯行情快讯）
_GERMAN_TICKER_TITLE_RE = re.compile(
    r'股票\s*新闻|资讯流|行情|AKTIE\s*News|AKTIENKURS|aktuelle Nachrichten.*Ticker|'
    r'Analysten?[- ]?(?:Kommentar|Einstufung|senkt|erh\S+t|bel\S+sst)|'
    r'(?:Kurs|B\S+rsen)-?(?:Flash|Update|Check)|Zielkurs|Trading\s+Ideen|'
    r'(?:Buy|Hold|Sell|Overweight|Underweight)\s*[:：]?\s*\d|EQS-(?:DD|NVR|AFR)|'
    r'Analysten.*[Bb]ewertung|Marketscreener|aktien\.news|deraktionaer|'
    # 2026-12-26 试点补充：目标价/评级/股价涨跌类文章曾被误配为消费者体验证据
    # （"Zalando-Aktie: RBI hebt Kursziel auf 32 Euro an" 被用作 Zalando 售后/内容/价格
    # 三个归因目标的证据）。仅匹配明确的行情语义，"Zalando-Aktie: B2B-Geschäft…"
    # 这类有实质业务内容的标题不受影响。
    r'Kursziel|目标价|Kaufempfehlung|Aktienempfehlung|Outperform|Underperform|'
    r'Aktien?\s+(?:verlier\w+|verloren|steig\w+|gewinn\w+|fällt|fallen|legt\s+zu|gibt\s+nach)|'
    r'Traders Union|Simply Wall St|MarketBeat|TipRanks|TradingView|'
    r'(?:维持|上调|下调|上调至|下调至).{0,12}(?:评级|目标价)|买入评级|卖出评级|'
    r'(?:hebt|senkt|erhöht)\s+(?:das\s+)?Kursziel|'
    r'(?:Kurs|Aktienkurs)\s+(?:steigt|fällt|verliert|gewinnt)',
    re.IGNORECASE,
)
# 新闻简报/邮件订阅落地页
_GERMAN_NEWSLETTER_TITLE_RE = re.compile(
    r'新闻简报|Newsletter[:：]?\s*$|Newsletter\s*梗概| Newsletter \d',
    re.IGNORECASE,
)
# 中文译文里出现的促销让利句式（抓取期标题多为德语原文，译文句式兜底）
_GERMAN_DEAL_ZH_RE = re.compile(
    r'仅需\s?[\d.,]+\s?欧元|只要\s?[\d.,]+\s?欧元|优惠\s?\d+\s?[%％]|半价|打折|清仓',
    re.IGNORECASE,
)
# 论坛/社区帖子（computerbase.de/forum/threads 等）
_GERMAN_FORUM_URL_RE = re.compile(r'/(?:forum|forums|thread|threads|community)/', re.IGNORECASE)
# 股票行情/研报速报站（搜索补水实测噪音大户；Kurs/EQS/Börse 速讯对 NPS 归因零信息）
_GERMAN_TICKER_HOST_RE = re.compile(
    r'(?:^|\.)'
    r'(?:boerse\.de|marketscreener\.com|aktiencheck\.de|aktien\.news|deraktionaer\.de|'
    r'sharedeals\.de|finanzen\.net|wallstreet-online\.de|boerse-online\.de|investing\.com|'
    r'capital\.com|boss\-income\.de|ariva\.de|onvista\.de|traderfox\.com|traderfox\.de'
    r')$',
    re.IGNORECASE,
)


def germany_is_noise_article(article: dict[str, Any]) -> bool:
    """标准模式通用的德国噪音页：促销导购、股票资讯流、简报落地页、论坛帖。"""
    title = str(article.get('title') or '')
    for key in ('article_url', 'url', 'original_article_url'):
        url = str(article.get(key) or '')
        if url and _GERMAN_FORUM_URL_RE.search(url):
            return True
        if url and _GERMAN_TICKER_HOST_RE.search((urlsplit(url).hostname or '')):
            return True
    if _GERMAN_TICKER_TITLE_RE.search(title):
        return True
    if _GERMAN_NEWSLETTER_TITLE_RE.search(title):
        return True
    if _GERMAN_DEAL_ZH_RE.search(title):
        return True
    if _GERMAN_CONSUMER_DEAL_TITLE_RE.search(title):
        return True
    if _GERMAN_SPONSORED_TITLE_RE.search(title):
        return True
    return False


# ===========================================================================
# 四、镜像配置：PR 平台 / MSN Deutschland / 免费转载站
# ===========================================================================
# PR TIMES / @Press 的德国对位物（站内出现的源稿链接，1 次请求拿到全文）。
_GERMAN_PR_PLATFORM_RE = re.compile(
    r'https?://(?:www\.|en\.)?presseportal\.de/(?:en/)?(?:blaulicht/)?pm/\d+/\d+'
    r'|https?://(?:www\.)?pressebox\.de/pressemitteilung/[^"\'<>\s]+/[^"\'<>\s]+/boxid/\d+'
    r'|https?://(?:www\.)?openpr\.de/(?:news/)?[^"\'<>\s]+',  # openpr 待实测，宽松放行后仍有正文验收兜底
    re.IGNORECASE,
)

# 触发镜像狩猎的德国受限域名（付费墙大刊 + 聚合器），host 精确或子域匹配。
GERMANY_MIRROR_HOSTS: tuple[str, ...] = (
    'wiwo.de', 'manager-magazin.de', 'handelsblatt.com', 'faz.net', 'welt.de',
    'sueddeutsche.de', 'zeit.de', 'spiegel.de', 'stern.de', 'capital.de',
    'impulse.de', 'brandeins.de', 'lebensmittelzeitung.net', 'ibusiness.de',
    'textilwirtschaft.de', 'dvz.de', 'businessinsider.de',
    'news.google.com',
)

# 直调路径（如报告阶段补抓正文）的国家兜底推断：仅明确德国媒体域名，
# 不含 news.google.com（它与日本的聚合器重叠，按 host 无法区分任务国家）。
GERMAN_MEDIA_HOST_HINTS: tuple[str, ...] = tuple(
    d for d in GERMANY_MIRROR_HOSTS if d != 'news.google.com'
)

# 免费全文转载站：德国通讯社（dpa / dpa-AFX / Dow Jones）稿件会被整篇转载。
# 实测（2026-12-24）：同题全文转载散布在 Tagesspiegel、zeit.de/news、live.vodafone.de、
# RND 地方报系等门户；内容门（标题匹配 + access=='body' + ≥300 字符）保证付费墙
# 文章不会被误接受，被转载方的付费稿会在正文抽取时被拒。
GERMAN_FREE_REPUBLISHERS: tuple[str, ...] = (
    'finanzen.net', 'wallstreet-online.de', 'boerse-online.de', 'n-tv.de', 't-online.de', 'msn.com',
    'zeit.de', 'live.vodafone.de', 'web.de', 'gmx.net', 'aol.de', 'focus.de', 'stern.de', 'spiegel.de',
    'tagesspiegel.de', 'rnd.de', 'merkur.de', 'heise.de', 'golem.de', 't3n.de', 'computerbase.de',
    'etailment.de', 'wortfilter.de', 'excitingcommerce.de', 'aboutamazon.de',
    'finanznachrichten.de', 'tagesschau.de', 'chip.de',
)

# Google News DE 检索（替代 news.yahoo.co.jp/search 的角色）。
# 实测（2026-12-24）：RSS 端点对引号短语和 site:/OR 算符返回 0 条，纯关键词正常；
# 因此查询用纯关键词，镜像限定改为「RSS <source> 字段优先 + resolve 后按 host 过滤」双保险。
GERMAN_MIRROR_SEARCH_URL = 'https://news.google.com/search?q={query}&hl=de&gl=DE&ceid=DE:de'

# 德语停用词：标题转检索式时剔除，保留有区分度的实词。
_GERMAN_STOPWORDS = {
    "und", "oder", "der", "die", "das", "den", "dem", "des", "ein", "eine", "einen", "einem",
    "wie", "was", "mit", "für", "auf", "von", "vom", "in", "im", "bei", "aus", "vor",
    "noch", "nun", "so", "auch", "nicht", "ist", "sind", "wird", "werden", "wurde", "war",
    "hat", "haben", "an", "am", "um", "zu", "zum", "zur", "seit", "nach", "über", "mehr",
    "heute", "jetzt", "warum", "wieder", "doch", "bei", "seine", "ihre", "sich", "man",
}

# 德国分页媒体（接线时并入 article_recovery.PAGINATION_SUPPORTED_HOSTS）。
GERMAN_PAGINATION_HOSTS: tuple[str, ...] = (
    'zeit.de', 'spiegel.de', 'wiwo.de', 'managermagazin.de', 'handelsblatt.com',
    'sueddeutsche.de', 't3n.de', 'welt.de', 'faz.net', 'focus.de',
)


def german_search_query(title: str) -> str:
    """标题 → Google News DE 纯关键词检索式（RSS 实测：引号短语和 site:/OR 会返回 0 条，
    所以只用清洗后的实词，由 <source> 字段和 host 过滤承担镜像限定）。"""
    clean_title = re.sub(r'\[[^\]]+\]', ' ', title)
    clean_title = re.split(r'\s+[-|—–]\s+', clean_title)[0]
    clean_title = re.sub(r'[【（(][^】）)]+[】）)]', ' ', clean_title)
    clean_title = re.sub(r'["„“»«\'’‘,.;:!?…()\[\]{}]', ' ', clean_title)
    tokens = [
        w for w in re.split(r'[\s\u3000]+', clean_title)
        if len(w) >= 3 and w.lower() not in _GERMAN_STOPWORDS
    ]
    if tokens:
        core = ' '.join(tokens[:5])
    else:
        core = clean_title.strip()[:35]
    if len(core) < 4:
        core = title.strip()[:25]
    return core


# —— 1) PR 平台源稿恢复（对应 recover_prtimes_source）——
def find_german_pr_source_url(soup) -> str | None:
    """受限页面里内嵌的 presseportal / pressebox / openpr 源稿链接。"""
    if not soup:
        return None
    for a in soup.select('a[href]'):
        href = a.get('href', '').strip()
        if _GERMAN_PR_PLATFORM_RE.search(href):
            return href
    return None


def recover_germany_pr_source(session, response, fetch):
    """页面内含德国新闻稿平台链接时，直接抓源稿全文（1 次请求，最快路径）。"""
    try:
        soup = BeautifulSoup(response.text, 'lxml')
        pr_url = find_german_pr_source_url(soup)
        if not pr_url or not article_content.safe_follow_url(pr_url):
            return None
        pr_response = fetch(session, pr_url)
        if pr_response.status_code == 200:
            pr_content = article_content.extract_content(BeautifulSoup(pr_response.text, 'lxml'))
            if pr_content.access == 'body' and len(pr_content.text) >= 300:
                setattr(pr_response, '_original_article_url', str(response.url))
                return pr_response
    except (crawler_runtime.CrawlCancelled, crawler_runtime.CrawlDeadline):
        raise
    except Exception:
        pass
    return None


# —— 2/3) MSN Deutschland + 免费转载站检索（对应 recover_yahoo_syndicated）——
def _german_title_match(clean_title: str, tokens: list[str], candidate_text: str) -> bool:
    """命中规则（比日本版严，因为 RSS 候选集更宽）：
    - 相似度 ≥0.55（近同题）单独通过；
    - 相似度 ≥0.30 须叠加「≥2 个共享实词、或 1 个 ≥8 字符的德语复合实词」；
    - 规整化前缀互含直接通过。
    避免只凭 Amazon/Zalando 这类高频品牌词或 SequenceMatcher 的弱相似误配无关文章。"""
    ratio = text_similarity(clean_title.lower(), candidate_text.lower())
    norm_title = re.sub(r'[\s\W_]+', '', clean_title.lower())
    norm_cand = re.sub(r'[\s\W_]+', '', candidate_text.lower())
    shared = [tok for tok in tokens if len(tok) >= 3 and re.sub(r'[\s\W_]+', '', tok.lower()) in norm_cand]
    has_token = len(shared) >= 2 or any(len(tok) >= 8 for tok in shared)
    in_cand = (len(norm_title) >= 8 and norm_title[:12] in norm_cand) or (len(norm_cand) >= 8 and norm_cand[:12] in norm_title)
    return ratio >= 0.55 or in_cand or (ratio >= 0.30 and has_token)


def _germany_news_rss_candidates(session, query, fetch, limit=10):
    """Google News DE RSS 检索：静态 XML，最稳的候选来源，无需浏览器。
    每条候选带 <source> 出版方字段，供镜像优先排序使用。"""
    import xml.etree.ElementTree as ET
    rss_url = f'https://news.google.com/rss/search?q={quote(query)}&hl=de&gl=DE&ceid=DE:de'
    try:
        resp = fetch(session, rss_url)
    except (crawler_runtime.CrawlCancelled, crawler_runtime.CrawlDeadline):
        raise
    except Exception:
        return []
    if getattr(resp, 'status_code', 0) != 200 or not (resp.text or '').strip():
        return []
    try:
        root = ET.fromstring(resp.text)
    except Exception:
        return []
    out: list[tuple[str, str, str]] = []
    for item in root.iter('item'):
        raw_title = (item.findtext('title') or '').strip()
        link = (item.findtext('link') or '').strip()
        if not link or len(raw_title) < 6:
            continue
        source_el = item.find('source')
        source_name = (source_el.text or '').strip() if source_el is not None else ''
        # RSS 标题通常是「正文标题 - 出版方」：去掉末尾出版方再参与匹配。
        display = re.sub(r'\s+[-–|]\s+[^-–|]{2,40}$', '', raw_title) or raw_title
        out.append((display, link, source_name))
        if len(out) >= limit:
            break
    return out


def _mirror_source_priority(source_name: str) -> int:
    """RSS <source> 命中免费镜像来源 → 排序优先（减少对原站候选的无效 resolve）。"""
    lowered = (source_name or '').lower()
    if 'msn' in lowered:
        return 0
    # 用转载站域名去掉 TLD 的名字形态匹配（finanzen.net→finanzen，rnd.de→rnd 等）。
    tokens = [d.rsplit('.', 1)[0] for d in GERMAN_FREE_REPUBLISHERS if len(d) >= 5]
    if any(token in lowered for token in tokens):
        return 1
    return 2


def _germany_news_html_candidates(session, query, fetch, limit=10):
    """HTML 搜索页兜底（RSS 空结果或被拦时使用）。"""
    search_url = GERMAN_MIRROR_SEARCH_URL.format(query=quote(query))
    try:
        s_resp = fetch(session, search_url)
    except (crawler_runtime.CrawlCancelled, crawler_runtime.CrawlDeadline):
        raise
    except Exception:
        return []
    if getattr(s_resp, 'status_code', 0) != 200:
        return []
    soup = BeautifulSoup(s_resp.text, 'lxml')
    out: list[tuple[str, str]] = []
    for a in soup.find_all('a', href=True):
        href = urljoin('https://news.google.com/', a.get('href', ''))
        if '/articles/' not in href or not article_content.safe_follow_url(href):
            continue
        txt = a.get_text(' ', strip=True)
        if len(txt) > 12:
            out.append((txt, href))
        if len(out) >= limit:
            break
    return out


def recover_germany_syndicated(session, response, title: str, fetch):
    """原站受限时：Google News DE 同题检索（RSS 优先、HTML 兜底）→ resolve_google 反解真实
    URL → MSN 走 JSON 接口、通讯社转载站走静态抓取，正文 ≥300 字符才接受。"""
    title = (title or '').strip()
    if len(title) < 6:
        return None
    host = (urlsplit(str(response.url)).hostname or '').lower()
    if not any(host == d or host.endswith('.' + d) for d in GERMANY_MIRROR_HOSTS):
        return None

    query = german_search_query(title)
    if len(query) < 4:
        return None

    clean_title = re.sub(r'\[[^\]]+\]', ' ', title)
    clean_title = re.split(r'\s+[-|—–]\s+', clean_title)[0]
    tokens = [w for w in re.split(r'[\s\u3000]+', clean_title) if len(w) >= 3]

    try:
        rss_candidates = _germany_news_rss_candidates(session, query, fetch)
        if rss_candidates:
            # RSS <source> 命中免费镜像来源的候选排前面，减少无效 resolve。
            candidates: list[tuple[str, str]] = [
                (display, link)
                for display, link, _source in sorted(rss_candidates, key=lambda c: _mirror_source_priority(c[2]))
            ]
        else:
            candidates = _germany_news_html_candidates(session, query, fetch)

        for c_txt, cand_url in candidates[:6]:
            if not _german_title_match(clean_title, tokens, c_txt):
                continue
            # 反解 Google News 短链 → 真实出版方 URL（复用已有 resolve_google）。
            try:
                target = article_recovery.resolve_google(session, cand_url, fetch)
            except (crawler_runtime.CrawlCancelled, crawler_runtime.CrawlDeadline):
                raise
            except Exception:
                continue
            if not target or target == cand_url:
                continue
            target_host = (urlsplit(str(target)).hostname or '').lower()
            # 反解回原付费墙站没有意义，跳过。
            if not article_content.safe_follow_url(target) or target_host == host:
                continue

            # MSN Deutschland：assets.msn.com JSON 接口直接拿全文（最快镜像）。
            if target_host == 'msn.com' or target_host.endswith('.msn.com'):
                try:
                    recovered = article_recovery.msn_article(session, target, fetch)
                except (crawler_runtime.CrawlCancelled, crawler_runtime.CrawlDeadline):
                    raise
                except Exception:
                    recovered = None
                if recovered is not None:
                    setattr(recovered, '_original_article_url', str(response.url))
                    return recovered

            # 通讯社免费转载站：静态抓取 + 正文抽取。
            if any(target_host == d or target_host.endswith('.' + d) for d in GERMAN_FREE_REPUBLISHERS):
                try:
                    mirror_resp = fetch(session, target)
                    if mirror_resp.status_code != 200:
                        continue
                    paged = article_recovery.follow_pagination(mirror_resp, session, fetch)
                    content = article_content.extract_content(BeautifulSoup(paged.text, 'lxml'))
                    if content.access == 'body' and len(content.text or '') >= 300:
                        setattr(paged, '_original_article_url', str(response.url))
                        return paged
                except (crawler_runtime.CrawlCancelled, crawler_runtime.CrawlDeadline):
                    raise
                except Exception:
                    continue
    except (crawler_runtime.CrawlCancelled, crawler_runtime.CrawlDeadline):
        raise
    except Exception:
        pass
    return None


# —— 德语版结构化研报生成（对应 paywall_mode.generate_structured_briefing_yield）——
def generate_german_briefing_yield(title: str, text: str, quantifiers: list[str], entities: dict[str, list[str]]) -> dict[str, Any] | None:
    clean_t = (text or "").strip()
    if len(clean_t) < 300:
        return None

    first_sentence = clean_t.split('.')[0] if '.' in clean_t else clean_t[:80]
    quant_str = "、".join(quantifiers[:3]) if quantifiers else "相关经营指标保持波动"
    primary_entity = (entities.get("platforms") or entities.get("decision_entities") or ["行业核心企业"])[0]

    nps_dimension = "品牌心智与市场信任"
    lowered = clean_t.lower()
    if any(k in lowered for k in ("preis", "preise", "rabatt", "teurer", "günstiger", "kosten", "sale", "black friday")):
        nps_dimension = "价格与性价比"
    elif any(k in lowered for k in ("versand", "lieferung", "lieferzeit", "logistik", "paket", "retoure", "rücksendung")):
        nps_dimension = "供应链履约与配送速度"
    elif any(k in lowered for k in ("datenschutz", "hack", "datenleck", "betrug", "sicherheitslücke", "cyber")):
        nps_dimension = "数字合规与网络安全"
    elif any(k in lowered for k in ("qualität", "sortiment", "produktpalette", "neuheit", "design", "nachhaltigkeit")):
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
        "is_yielded": True,
    }


# —— 总调度（由 article_recovery.recover_restricted_article 在国家=germany 时调用）——
def recover_germany_restricted(session, response, title, fetch):
    """按快→慢顺序尝试：站内 PR 链接 → MSN / 转载站检索。首个 200 响应胜出。"""
    for fn in (recover_germany_pr_source, recover_germany_syndicated):
        try:
            if fn is recover_germany_pr_source:
                recovered = fn(session, response, fetch)
            else:
                recovered = fn(session, response, title, fetch)
        except (crawler_runtime.CrawlCancelled, crawler_runtime.CrawlDeadline):
            raise
        except Exception:
            recovered = None
        if recovered is not None and getattr(recovered, "status_code", 0) == 200:
            return recovered
    return None


# ===========================================================================
# 已接线（全部带国家门控，日本路径零改动）：
#  - paywall_mode.py:   名单/噪音/QC 生成器按 country_code 分派，缺省=日本原语义
#  - article_recovery.py: recover_restricted_article(country_code) 命中 germany
#    才走 recover_germany_restricted；PR/分页主机表并入德国站点
#  - xlsx_source_test.py: 专读名单按国家取值；镜像恢复传入任务国家
#  - country_config.py: germany 增加 fetch_modes（UI 与模式判定用）
# ===========================================================================


if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(encoding="utf-8")
    failures = []

    def check(name, ok, detail=""):
        print(("PASS" if ok else "FAIL"), name, detail)
        if not ok:
            failures.append(name)

    # 名单完整性
    domains = [m["domain"] for m in GERMANY_PAYWALL_EXCLUSIVE_MEDIA]
    check("名单域名唯一", len(domains) == len(set(domains)), f"{len(domains)} 家")
    check("名单别名齐全", all(m["aliases"] for m in GERMANY_PAYWALL_EXCLUSIVE_MEDIA))

    # host 匹配
    check("host 匹配 wiwo", germany_paywall_media_domain_for_host("www.wiwo.de") == "wiwo.de")
    check("host 匹配 heise", germany_paywall_media_domain_for_host("www.heise.de") == "heise.de")
    check("host 不误伤", germany_paywall_media_domain_for_host("www.zeitung-beispiel.de") == "")
    check("出版方后缀识别", germany_paywall_media_domain_for_publisher("Amazon eröffnet Logistikzentrum - WELT") == "welt.de")
    check("出版方竖线后缀", germany_paywall_media_domain_for_publisher("Otto Umsatz steigt | wiwo.de") == "wiwo.de")

    # 噪音过滤
    check("促销噪音", germany_is_consumer_deal_or_buzz({"title": "Amazon-Blitzangebot: Diese Powerbank ist im Angebot"}))
    check("软文噪音", germany_is_consumer_deal_or_buzz({"title": "Anzeige: Die besten Tarife im Vergleich"}))
    check("体育噪音", germany_is_consumer_deal_or_buzz({"title": "Bundesliga: FC Bayern schlägt Borussia Dortmund 3:1"}))
    check("体育URL噪音", germany_is_consumer_deal_or_buzz({"title": "Spielerwechsel", "article_url": "https://www.focus.de/sport/fussball/x"}))
    check("商业报道不误杀", not germany_is_consumer_deal_or_buzz({"title": "Amazon eröffnet neues Logistikzentrum in Bayern"}))
    check("乐天式保护", not germany_is_consumer_deal_or_buzz({"title": "Bundesliga-Quartalszahlen: Amazon Umsatz im Weihnachtsgeschäft"}))

    # 量化与实体
    text = "Der Umsatz stieg um 12,5 Prozent auf 3,4 Mrd. € im Q1 2026. 5.000 Mitarbeiter betroffen."
    q = extract_german_business_quantifiers(text)
    check("量化抽取", len(q) >= 3, str(q[:4]))
    ent = extract_german_entities("Bundeskartellamt untersucht Amazon und die Otto Group, sagt Vorstandsvorsitzender.")
    check("平台实体", "Amazon" in ent["platforms"] and "Otto Group" in ent["platforms"], str(ent["platforms"]))
    check("决策实体", "Bundeskartellamt" in ent["decision_entities"], str(ent["decision_entities"]))

    # PR 平台链接（今日检索验证过的真实格式）
    check("presseportal 格式", bool(_GERMAN_PR_PLATFORM_RE.search("https://www.presseportal.de/blaulicht/pm/119508/6414323")))
    check("presseportal 企业稿", bool(_GERMAN_PR_PLATFORM_RE.search("https://www.presseportal.de/pm/197304/5177763")))
    check("pressebox 格式", bool(_GERMAN_PR_PLATFORM_RE.search("https://www.pressebox.de/pressemitteilung/deutsche-industrie-und-handelskammer/georg-dettendorfer-gibt-vorsitz-des-dihk-verkehrsausschusses-ab/boxid/1325828")))

    # 检索式构造（纯关键词，无引号无 site: 子句——RSS 实测引号短语会返回 0 条）
    qy = german_search_query("Zalando steigert Umsatz im Weihnachtsgeschäft - WELT")
    check("检索式构造", "Zalando" in qy and "Weihnachtsgeschäft" in qy and "site:" not in qy, qy)

    # 镜像 host 门槛
    check("镜像触发门槛", any("www.handelsblatt.com".endswith("." + d) for d in GERMANY_MIRROR_HOSTS))
    check("非德国站不触发", not any("www.nikkei.com".endswith("." + d) for d in GERMANY_MIRROR_HOSTS))

    print()
    print("失败项：" + (", ".join(failures) if failures else "无"))
    sys.exit(1 if failures else 0)
