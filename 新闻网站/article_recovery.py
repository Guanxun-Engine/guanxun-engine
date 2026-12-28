"""Article recovery: live stealth rendering, syndication mirrors and aggregator link resolution.

render_response() drives persistent_browser_worker.py through PersistentBrowserPool.
recover_yahoo_syndicated() and recover_prtimes_source() are invoked by
recover_restricted_article() from the crawler main path whenever the original
response is paywalled, blocked, or does not yield a full body.

Both features are enabled by default. Set MARKET_NEWS_STEALTH_BROWSER=0 or
MARKET_NEWS_PAYWALL_RECOVERY=0 to switch either one off explicitly.
"""
import json
import html
import os
import re
import subprocess
import sys
import threading
import time
from gx_similarity import text_similarity
from urllib.parse import parse_qs, quote, urljoin, urlsplit

import requests
from bs4 import BeautifulSoup
import article_content
import crawler_runtime


# =============================================================================
# OFFENSIVE RECOVERY SWITCHES — BOTH DEFAULT-ON
# 1) STEALTH RENDER: live headless Chromium with anti-detection flags.
# 2) PAYWALL RECOVERY: hunt full-text mirrors when the original is gated.
# =============================================================================
def _feature_enabled(env_name):
    # Read the feature flag dynamically so every worker process sees changes.
    raw = str(os.environ.get(env_name, "")).strip().lower()
    if raw:
        # Only explicit false-like values disable a default-ON attack feature.
        return raw not in ("0", "false", "no", "off")
    # Unset environment variable means the bypass is fully armed.
    return True


def stealth_render_enabled():
    """Default-on switch for the persistent stealth browser renderer."""
    # DEFAULT-ON: stealth browser rendering is active unless explicitly killed.
    return _feature_enabled("MARKET_NEWS_STEALTH_BROWSER")


def paywall_recovery_enabled():
    """Default-on switch for PR TIMES / Yahoo syndicated full-text recovery."""
    # DEFAULT-ON: paywall mirror hunting is active unless explicitly killed.
    return _feature_enabled("MARKET_NEWS_PAYWALL_RECOVERY")


# Runs dual headless browsers to render pages
_BROWSER_LIMIT = threading.BoundedSemaphore(2)

# Public feeds from the previous workbench; country-specific adapters retain
# precedence in the original DR application.
KNOWN_FEEDS = {
    'www.fashionsnap.com': ['https://www.fashionsnap.com/rss.xml'],
    'edition.cnn.com': ['http://rss.cnn.com/rss/money_latest.rss'],
    'article-university.qoo10.jp': ['https://article-university.qoo10.jp/feed'],
    'www.forbes.com': ['https://www.forbes.com/business/feed/', 'https://www.forbes.com/innovation/feed/'],
    'www.aboutamazon.de': ['https://www.aboutamazon.de/news/feed'],
    'www.wortfilter.de': ['https://www.wortfilter.de/feed/'],
    'wortfilter.de': ['https://www.wortfilter.de/feed/'],
    'excitingcommerce.de': ['https://excitingcommerce.de/feed/'],
    't3n.de': ['https://t3n.de/rss.xml'],
    'www.golem.de': ['https://www.golem.de/rss.php?feed=ATOM1.0'],
    'marketing4ecommerce.net': ['https://marketing4ecommerce.net/feed/'],
    'ecommerce-news.es': ['https://ecommerce-news.es/feed/'],
    'www.casaleggio.it': ['https://www.casaleggio.it/feed/'],
    'www.punto-informatico.it': ['https://www.punto-informatico.it/feed/'],
    'www.ansa.it': ['https://www.ansa.it/sito/notizie/economia/economia_rss.xml'],
    'www.aboutamazon.co.uk': ['https://www.aboutamazon.co.uk/rss/feed.rss'],
    'www.aboutamazon.com': ['https://www.aboutamazon.com/rss/feed.rss'],
    'channelx.world': ['https://channelx.world/feed/'],
    'internetretailing.net': ['https://internetretailing.net/feed/'],
    'ecommercenews.eu': ['https://ecommercenews.eu/feed/'],
    'www.talkingretail.com': ['https://www.talkingretail.com/feed/'],
    'www.uktech.news': ['https://www.uktech.news/feed'],
    'techround.co.uk': ['https://techround.co.uk/feed/'],
    'www.drapersonline.com': ['https://www.drapersonline.com/feed'],
    'blog.teamwhatnot.com': ['https://blog.teamwhatnot.com/united-kingdom-blog?format=rss'],
    'www.ecommercemag.fr': ['https://www.ecommercemag.fr/feed'],
    'www.e-marketing.fr': ['https://www.e-marketing.fr/feed'],
    'www.relationclientmag.fr': ['https://www.relationclientmag.fr/feed'],
    'www.journaldunet.com': ['https://www.journaldunet.com/rss/'],
    'www.frenchweb.fr': ['https://www.frenchweb.fr/feed/'],
    'www.bfmtv.com': ['https://www.bfmtv.com/rss/economie/'],
    'www.lefigaro.fr': ['https://www.lefigaro.fr/rss/figaro_economie.xml'],
    'www.frandroid.com': ['https://www.frandroid.com/feed'],
    'www.journaldugeek.com': ['https://www.journaldugeek.com/feed/'],
    'www.lesnumeriques.com': ['https://www.lesnumeriques.com/rss.xml'],
    'www.presse-citron.net': ['https://www.presse-citron.net/feed/'],
    'www.zdnet.fr': ['https://www.zdnet.fr/feed'],
    'www.merca20.com': ['https://www.merca20.com/feed/'],
    'latamlist.com': ['https://latamlist.com/feed/'],
    'spanish.entrepreneur.com': ['https://spanish.entrepreneur.com/feed'],
    'expansion.mx': ['https://expansion.mx/rss', 'https://expansion.mx/index.atom'],
    'elceo.com': ['https://elceo.com/feed/'],
    'www.xataka.com.mx': ['https://www.xataka.com.mx/feedburner.xml'],
    'www.informabtl.com': ['https://www.informabtl.com/feed/'],
    'www.bloomberglinea.com': ['https://www.bloomberglinea.com/arc/outboundfeeds/rss.xml'],
    'www.elfinanciero.com.mx': ['https://www.elfinanciero.com.mx/arc/outboundfeeds/rss/?outputType=xml'],
    'hipertextual.com': ['https://hipertextual.com/feed/'],
    'www.fevad.com': ['https://www.fevad.com/feed/'],
    'www.olivierdauvers.fr': ['https://www.olivierdauvers.fr/feed/'],
    'www.60millions-mag.com': ['https://www.60millions-mag.com/feed/'],
    'www.actionco.fr': ['https://www.actionco.fr/feed'],
    'www.beaboss.fr': ['https://www.beaboss.fr/feed'],
    'www.daf-mag.fr': ['https://www.daf-mag.fr/feed'],
    'www.decision-achats.fr': ['https://www.decision-achats.fr/feed'],
    'www.phonandroid.com': ['https://www.phonandroid.com/feed'],
    'www.tomshardware.fr': ['https://www.tomshardware.fr/feed/'],
    'www.voxlog.fr': ['https://www.voxlog.fr/rss.php'],
    'www.quechoisir.org': ['https://www.quechoisir.org/utils/flux'],
    'www.cbnews.fr': ['https://www.cbnews.fr/rss.xml'],
    'www.frenchtechjournal.com': ['https://www.frenchtechjournal.com/latest/rss/'],
    'www.20minutes.fr': ['https://www.20minutes.fr/feeds/rss-une.xml'],
    'www.grocerygazette.co.uk': ['https://www.grocerygazette.co.uk/feed/'],
    'www.theindustry.fashion': ['https://www.theindustry.fashion/feed/'],
    'www.logisticsmanager.com': ['https://www.logisticsmanager.com/feed/'],
    'www.betterretailing.com': ['https://www.betterretailing.com/feed/'],
    'www.modernretail.co': ['https://www.modernretail.co/feed/'],
    'www.glossy.co': ['https://www.glossy.co/feed/'],
    'retail-focus.co.uk': ['https://retail-focus.co.uk/feed/'],
    'www.silicon.co.uk': ['https://www.silicon.co.uk/feed'],
    'www.expertreviews.co.uk': ['https://www.expertreviews.co.uk/feed'],
    'www.just-style.com': ['https://www.just-style.com/feed/'],
    'www.retail-insight-network.com': ['https://www.retail-insight-network.com/feed/'],
    'www.verdict.co.uk': ['https://www.verdict.co.uk/feed/'],
    'www.independent.co.uk': ['https://www.independent.co.uk/news/business/rss'],
    'www.standard.co.uk': ['https://www.standard.co.uk/business/rss'],
    'www.techradar.com': ['https://www.techradar.com/feeds.xml'],
    'www.enter.co': ['https://www.enter.co/feed/'],
    'www.altonivel.com.mx': ['https://www.altonivel.com.mx/feed/'],
    'www.fayerwayer.com': ['https://www.fayerwayer.com/arc/outboundfeeds/rss/'],
    'www.infobae.com': ['https://www.infobae.com/arc/outboundfeeds/rss/category/mexico/'],
    'www.portafolio.co': ['https://www.portafolio.co/rss/economia.xml'],
    'www.ryutsuu.biz': ['https://www.ryutsuu.biz/feed'],
    'ryutsuu.biz': ['https://www.ryutsuu.biz/feed'],
    'www.advertimes.com': ['https://www.advertimes.com/feed/'],
    'advertimes.com': ['https://www.advertimes.com/feed/'],
    'diamond-rm.net': ['https://diamond-rm.net/feed/'],
    'www.diamond-rm.net': ['https://diamond-rm.net/feed/'],
    'business.nikkei.com': ['https://business.nikkei.com/rss/all_nb.rdf'],
    'www.business.nikkei.com': ['https://business.nikkei.com/rss/all_nb.rdf'],
    'xtrend.nikkei.com': ['https://xtrend.nikkei.com/rss/index.rdf'],
    'toyokeizai.net': ['https://toyokeizai.net/list/feed/rss'],
    'www.toyokeizai.net': ['https://toyokeizai.net/list/feed/rss'],
    'diamond.jp': ['https://diamond.jp/list/feed/rss'],
    'www.diamond.jp': ['https://diamond.jp/list/feed/rss'],
    'president.jp': ['https://president.jp/list/rss'],
    'www.president.jp': ['https://president.jp/list/rss'],
    'businessinsider.jp': ['https://businessinsider.jp/feed/index.xml'],
    'www.businessinsider.jp': ['https://businessinsider.jp/feed/index.xml'],
    'wwdjapan.com': ['https://www.wwdjapan.com/feed'],
    'www.wwdjapan.com': ['https://www.wwdjapan.com/feed'],
    'netshop.impress.co.jp': ['https://netshop.impress.co.jp/rss.xml'],
    'financialfood.es': ['https://financialfood.es/feed/'],
    'pinkermoda.com': ['https://pinkermoda.com/feed/'],
    'ipmark.com': ['https://ipmark.com/feed/'],
    'marketinginsiderreview.com': ['https://marketinginsiderreview.com/feed/'],
    'prnoticias.com': ['https://prnoticias.com/feed/'],
    'www.merca2.es': ['https://www.merca2.es/feed/'],
    'www.economiadigital.es': ['https://www.economiadigital.es/feed'],
    'www.elindependiente.com': ['https://www.elindependiente.com/feed/'],
    'forbes.es': ['https://forbes.es/feed/'],
    'www.moncloa.com': ['https://www.moncloa.com/feed/'],
    'okdiario.com': ['https://okdiario.com/feed'],
    'www.muypymes.com': ['https://www.muypymes.com/feed'],
    'www.muycanal.com': ['https://www.muycanal.com/feed'],
    'www.computing.es': ['https://www.computing.es/feed/'],
    'www.silicon.es': ['https://www.silicon.es/feed'],
    'elreferente.es': ['https://elreferente.es/feed/'],
    'www.foodretail.es': ['https://www.foodretail.es/rss.xml'],
    'www.cadenadesuministro.es': ['https://www.cadenadesuministro.es/uploads/feeds/feed_cadena-de-suministro_es.xml'],
    'www.interempresas.net': ['https://www.interempresas.net/rss'],
    'cincodias.elpais.com': ['https://cincodias.elpais.com/rss/cincodias/portada.xml'],
    'www.expansion.com': [
        'https://www.expansion.com/rss/empresas.xml',
        'https://www.expansion.com/rss/economia.xml',
        'https://www.expansion.com/rss/googlenews/portada.xml',
    ],
    'www.elconfidencial.com': ['https://rss.elconfidencial.com/empresas/'],
    'www.elespanol.com': [
        'https://www.elespanol.com/rss/invertia/',
        'https://www.elespanol.com/rss/omicrono/el-androide-libre/',
    ],
    'www.eldiario.es': [
        'https://www.eldiario.es/rss/economia/',
        'https://www.eldiario.es/rss/tecnologia/',
    ],
    'www.20minutos.es': [
        'https://www.20minutos.es/rss/lainformacion/',
        'https://www.20minutos.es/rss/tecnologia/',
    ],
    'www.businessinsider.es': ['https://www.businessinsider.es/rss/'],
    'www.elmundo.es': [
        'https://www.elmundo.es/rss/googlenews/economia.xml',
        'https://www.elmundo.es/rss/googlenews/tecnologia.xml',
    ],
    'www.abc.es': ['https://www.abc.es/rss/2.0/economia/'],
    'www.lavanguardia.com': ['https://www.lavanguardia.com/rss/economia.xml'],
    'www.europapress.es': [
        'https://www.europapress.es/rss/rss.aspx?ch=00136',
        'https://www.europapress.es/rss/rss.aspx?ch=00564',
    ],
    'www.bolsamania.com': ['https://www.bolsamania.com/rss/generarRss2.php'],
    'www.xataka.com': ['https://www.xataka.com/feedburner.xml'],
    'www.genbeta.com': ['https://www.genbeta.com/feedburner.xml'],
    'www.adslzone.net': ['https://www.adslzone.net/feed/'],
    'computerhoy.20minutos.es': ['https://computerhoy.20minutos.es/rss/'],
    'www.xatakamovil.com': ['https://www.xatakamovil.com/feedburner.xml'],
    'es.gizmodo.com': ['https://es.gizmodo.com/feed'],
    'www.cnmc.es': ['https://www.cnmc.es/rss.xml'],
    'facua.org': ['https://facua.org/rss'],
    'www.pymempresario.com': ['https://www.pymempresario.com/feed/'],
    'www.expoknews.com': ['https://www.expoknews.com/feed/'],
    'tekiosmag.com': ['https://tekiosmag.com/feed/'],
    'tecnovedosos.com': ['https://tecnovedosos.com/feed/'],
    'www.unocero.com': ['https://www.unocero.com/feed/'],
    'www.sdpnoticias.com': ['https://www.sdpnoticias.com/arc/outboundfeeds/rss/?outputType=xml'],
    'vanguardia.com.mx': ['https://vanguardia.com.mx/rss'],
    'www.iprofesional.com': ['https://www.iprofesional.com/rss/tecnologia'],
    # 德国补充源（2026-12-26 实测可用 RSS）
    'www.capital.de': ['https://www.capital.de/rss'],
    'www.focus.de': ['https://www.focus.de/rss'],
    'www.n-tv.de': ['https://www.n-tv.de/rss'],
    'www.retail-news.de': ['https://www.retail-news.de/feed'],
    'retail-news.de': ['https://www.retail-news.de/feed'],
    'www.gruenderszene.de': ['https://www.gruenderszene.de/feed'],
    'gruenderszene.de': ['https://www.gruenderszene.de/feed'],
    'www.ecommercegermany.com': ['https://www.ecommercegermany.com/feed'],
    'ecommercegermany.com': ['https://www.ecommercegermany.com/feed'],
    'www.kassenzone.de': ['https://www.kassenzone.de/feed'],
    'kassenzone.de': ['https://www.kassenzone.de/feed'],
    'www.bundesnetzagentur.de': ['https://www.bundesnetzagentur.de/rss'],
    'bundesnetzagentur.de': ['https://www.bundesnetzagentur.de/rss'],
    # 美国电商与官方新闻源（2026-12-27 经引擎解析函数实测出粮）
    'www.digitalcommerce360.com': ['https://www.digitalcommerce360.com/type/news/feed/'],
    'digitalcommerce360.com': ['https://www.digitalcommerce360.com/type/news/feed/'],
    'www.retaildive.com': ['https://www.retaildive.com/feeds/news/'],
    'retaildive.com': ['https://www.retaildive.com/feeds/news/'],
    'www.supplychaindive.com': ['https://www.supplychaindive.com/feeds/news/'],
    'supplychaindive.com': ['https://www.supplychaindive.com/feeds/news/'],
    'www.practicalecommerce.com': ['https://practicalecommerce.com/feed'],
    'practicalecommerce.com': ['https://practicalecommerce.com/feed'],
    'www.freightwaves.com': ['https://www.freightwaves.com/feed'],
    'freightwaves.com': ['https://www.freightwaves.com/feed'],
    'theloadstar.com': ['https://theloadstar.com/feed/'],
    'www.theloadstar.com': ['https://theloadstar.com/feed/'],
    'www.pymnts.com': ['https://www.pymnts.com/news/feed/'],
    'pymnts.com': ['https://www.pymnts.com/news/feed/'],
    'www.ftc.gov': ['https://www.ftc.gov/feeds/press-release.xml'],
    'ftc.gov': ['https://www.ftc.gov/feeds/press-release.xml'],
    'www.ebayinc.com': ['https://www.ebayinc.com/stories/news/rss/'],
    'ebayinc.com': ['https://www.ebayinc.com/stories/news/rss/'],
    'www.cnbc.com': ['https://www.cnbc.com/id/10000664/device/rss/rss.html'],
    'cnbc.com': ['https://www.cnbc.com/id/10000664/device/rss/rss.html'],
    'www.theverge.com': ['https://www.theverge.com/rss/index.xml'],
    'theverge.com': ['https://www.theverge.com/rss/index.xml'],
    # 美国第二批来源（2026-12-27 实测：RSS 有效，此前 0 条是域名未进 VPN 白名单）
    'techcrunch.com': ['https://techcrunch.com/category/commerce/feed/'],
    'www.techcrunch.com': ['https://techcrunch.com/category/commerce/feed/'],
    'www.mytotalretail.com': ['https://www.mytotalretail.com/feed/'],
    'mytotalretail.com': ['https://www.mytotalretail.com/feed/'],
    'www.adweek.com': ['https://www.adweek.com/feed/'],
    'adweek.com': ['https://www.adweek.com/feed/'],
    'www.marketingdive.com': ['https://www.marketingdive.com/feeds/news/'],
    'marketingdive.com': ['https://www.marketingdive.com/feeds/news/'],
    'www.paymentsdive.com': ['https://www.paymentsdive.com/feeds/news/'],
    'paymentsdive.com': ['https://www.paymentsdive.com/feeds/news/'],
    'www.grocerydive.com': ['https://www.grocerydive.com/feeds/news/'],
    'grocerydive.com': ['https://www.grocerydive.com/feeds/news/'],
    # 德国行业/官方媒体 feed（2026-12-27 近 90 天实测出粮；此前 58 个直接来源
    # 里 54 个零产出、adapter_config_count=0，首页 listing 每轮白爬）
    'www.horizont.net': ['https://www.horizont.net/feed'],
    'horizont.net': ['https://www.horizont.net/feed'],
    'www.lebensmittelzeitung.net': ['https://www.lebensmittelzeitung.net/feed'],
    'lebensmittelzeitung.net': ['https://www.lebensmittelzeitung.net/feed'],
    'www.logistik-heute.de': ['https://www.logistik-heute.de/rss.xml'],
    'logistik-heute.de': ['https://www.logistik-heute.de/rss.xml'],
    'www.textilwirtschaft.de': ['https://www.textilwirtschaft.de/feed'],
    'textilwirtschaft.de': ['https://www.textilwirtschaft.de/feed'],
    'www.ehi.org': ['https://www.ehi.org/feed'],
    'ehi.org': ['https://www.ehi.org/feed'],
    'www.ifhkoeln.de': ['https://www.ifhkoeln.de/feed'],
    'ifhkoeln.de': ['https://www.ifhkoeln.de/feed'],
    'www.openpr.de': ['https://www.openpr.de/rss.xml'],
    'openpr.de': ['https://www.openpr.de/rss.xml'],
    'www.otto.de': ['https://www.otto.de/unternehmen/presse/feed.xml'],
    'otto.de': ['https://www.otto.de/unternehmen/presse/feed.xml'],
}


# Reads MSN article pages
def msn_article(session, url, fetch):
    """Recover a syndicated MSN article via the endpoint used by the old app."""
    parts = urlsplit(url)
    host = (parts.hostname or '').lower()
    match = re.search(r'^/([a-z]{2}-[a-z]{2})/.*/ar-([A-Za-z0-9]+)', parts.path, re.I)
    if not (host == 'msn.com' or host.endswith('.msn.com')) or not match: return None
    endpoint = f'https://assets.msn.com/content/view/v2/Detail/{match.group(1).lower()}/{match.group(2)}'
    try:
        result = fetch(session, endpoint)
        if result.status_code != 200: return None
        data = result.json()
        body = str(data.get('body') or '').strip()
        if not body: return None
        source = str(data.get('sourceHref') or '').strip()
        meta = {'@type':'NewsArticle', 'datePublished':str(data.get('publishedDateTime') or ''),
                'publisher':{'@type':'Organization','name':str((data.get('provider') or {}).get('name') or 'MSN')},
                'isBasedOn':[source] if article_content.safe_follow_url(source) else []}
        metadata = json.dumps(meta, ensure_ascii=False).replace('</', '<\\/')
        document = '<html><head><title>' + html.escape(str(data.get('title') or '')) + '</title>'
        document += '<script type="application/ld+json">' + metadata + '</script></head><body><article>' + body + '</article></body></html>'
        response = requests.Response(); response.status_code=200; response.url=url
        response._content=document.encode('utf-8'); response.encoding='utf-8'
        response.headers['Content-Type']='text/html; charset=utf-8'
        return response
    except (crawler_runtime.CrawlCancelled, crawler_runtime.CrawlDeadline): raise
    except (requests.RequestException, ValueError, TypeError, AttributeError): return None


PAGINATION_SUPPORTED_HOSTS = (
    'news.yahoo.co.jp', 'diamond.jp', 'toyokeizai.net', 'president.jp',
    'itmedia.co.jp', 'netshop.impress.co.jp', 'impress.co.jp', 'ascii.jp',
    'mynavi.jp', 'bcnretail.com', 'businessinsider.jp', 'forbesjapan.com', 'gendai.media',
    'nikkei.com', 'xtrend.nikkei.com', 'tsuhanshimbun.com', 'tsuhanshinbun.com', 'logi-today.com',
    'newspicks.com', 'sankei.com', 'asahi.com', 'yomiuri.co.jp', 'mainichi.jp',
    'ryutsuu.biz', 'advertimes.com', 'diamond-rm.net', 'jetro.go.jp',
    'wwdjapan.com', 'netkeizai.com', 'eczine.jp',
    # 德国付费墙媒体的常见分页域名（只在任务国家=germany 时会到达这些站点）
    'zeit.de', 'spiegel.de', 'wiwo.de', 'managermagazin.de', 'handelsblatt.com',
    'sueddeutsche.de', 't3n.de', 'welt.de', 'faz.net', 'focus.de',
)


# Follows article pagination to assemble full text
def follow_pagination(response, session, fetch):
    """Join visible same-article pages from supported publishers (query, _2.html, /2/)."""
    parts = urlsplit(str(response.url))
    host = (parts.hostname or '').lower()
    if not any(h in host for h in PAGINATION_SUPPORTED_HOSTS):
        return response
    # 若当前 URL 已经是后续分页，不再递归拼接
    is_already_subpage = (
        'page' in parse_qs(parts.query)
        or bool(re.search(r'_[2-9]\.html?$', parts.path, re.I))
        or bool(re.search(r'/[2-9]/?$', parts.path))
    )
    if is_already_subpage:
        return response

    soup = BeautifulSoup(response.text, 'lxml')
    current = None
    for selector in ('article', 'main', '#cmsBody', '[itemprop="articleBody"]', '.article-body', '.entry-content', '#main', '#contents'):
        current = soup.select_one(selector)
        if current:
            break
    if current is None:
        current = soup.find('body')
    if current is None:
        return response
    seen = set()
    max_pages = 6 if 'news.yahoo.co.jp' in host else 5
    for page_number in range(2, max_pages):
        candidates = []
        for anchor in soup.select('a[href]'):
            url = urljoin(str(response.url), anchor.get('href', ''))
            candidate = urlsplit(url)
            if candidate.hostname != parts.hostname:
                continue
            # 模式 A: 查询参数 ?page=2
            query_match = (
                candidate.path.rstrip('/') == parts.path.rstrip('/')
                and parse_qs(candidate.query).get('page') == [str(page_number)]
            )
            # 模式 B: 文件名后缀 _2.html (ITmedia / ASCII 等)
            suffix_pattern = re.sub(r'(\.html?)$', f'_{page_number}\\1', parts.path, flags=re.I)
            suffix_match = (
                suffix_pattern != parts.path
                and candidate.path.lower() == suffix_pattern.lower()
            )
            # 模式 C: 路径分页 /2/ 或 /2 (Mynavi 等)
            path_page_match = (
                candidate.path.rstrip('/') == f"{parts.path.rstrip('/')}/{page_number}"
            )
            if query_match or suffix_match or path_page_match:
                candidates.append(url)
        if not candidates:
            break
        url = candidates[0]
        if url in seen or not article_content.safe_follow_url(url):
            break
        seen.add(url)
        try:
            extra = fetch(session, url)
            if extra.status_code != 200:
                break
            next_soup = BeautifulSoup(extra.text, 'lxml')
            if article_content.extract_content(next_soup).access in ('blocked', 'paywall', 'consent_wall', 'regional_restriction'):
                break
            next_article = None
            for sel in ('article', 'main', '#cmsBody', '[itemprop="articleBody"]', '.article-body', '.entry-content', '#main', '#contents'):
                next_article = next_soup.select_one(sel)
                if next_article:
                    break
            if not next_article:
                next_article = next_soup.find('body')
            if not next_article:
                break
            for paragraph in next_article.select('p'):
                current.append(BeautifulSoup(str(paragraph), 'lxml'))
            soup_for_links = next_soup
            for a in soup_for_links.select('a[href]'):
                if a not in current:
                    soup.append(a)
        except (crawler_runtime.CrawlCancelled, crawler_runtime.CrawlDeadline):
            raise
        except requests.RequestException:
            break
    if seen:
        response._content = str(soup).encode('utf-8')
        response.encoding = 'utf-8'
    return response


# Resolves Google News redirect links via the batchexecute endpoint
def _resolve_google_uncached(session, url, fetch):
    """Use Google's batch execute resolver to recover true publisher URLs from CBMi and other article links."""
    match = re.search(r'/articles/([A-Za-z0-9_-]+)', urlsplit(url).path)
    if (urlsplit(url).hostname or '').lower() != 'news.google.com' or not match:
        return url
    try:
        response = fetch(session, url)
        if response.status_code == 429:
            # 真实 HTTP 429：唯一推高退避计数的信号（传输层已按 Retry-After 暂停该主机）
            _note_google_resolve_outcome("rate_limited")
            return url
        if response.status_code != 200 or (urlsplit(response.url).hostname or '') != 'news.google.com':
            return url
        _note_google_resolve_outcome("ok")
        soup = BeautifulSoup(response.text, 'lxml')
        node = soup.find(attrs={'data-n-a-sg': True})
        ts, sig = (node.get('data-n-a-ts'), node.get('data-n-a-sg')) if node else (None, None)
        if not (ts and sig):
            node = soup.select_one('c-wiz[data-p]')
            found = re.search(r'(\d{10}),"([A-Za-z0-9_-]+={0,2})"', node.get('data-p', '').replace('%.@.', '[')) if node else None
            if found: ts, sig = found.groups()
        if not (ts and sig) or not re.fullmatch(r'\d{10}', str(ts)) or not re.fullmatch(r'[A-Za-z0-9_-]+={0,2}', str(sig)):
            return url
        art_id = match.group(1)
        context = crawler_runtime.current()
        if context: context.check()
        deadline = getattr(session, '_crawler_deadline', None)
        remaining = min(10, deadline-time.monotonic()) if deadline else 10
        if remaining < 1: return url
        request = f'["garturlreq",[["X","X",["X","X"],null,null,1,1,"JP:ja",null,1,null,null,null,null,null,0,1],"X","X",1,[1,1,1],1,1,null,0,0,null,0],"{art_id}",{ts},"{sig}"]'
        payload = [[['Fbv4je', request, None, 'generic']]]
        # Uses Google News endpoints to resolve redirects
        res = session.post('https://news.google.com/_/DotsSplashUi/data/batchexecute',
            headers={'Content-Type': 'application/x-www-form-urlencoded;charset=UTF-8', 'Referer': url},
            data='f.req='+quote(json.dumps(payload)), timeout=remaining)
        if res.status_code == 429:
            _note_google_resolve_outcome("rate_limited")
            return url
        match_res = re.search(r'\\"garturlres\\",\\"(https?://.+?)(?:\\",|\"\s*\])', res.text)
        if not match_res:
            match_res = re.search(r'\\"garturlres\\",\\"(https?://[^\\"]+)\\"', res.text)
        if match_res:
            target = match_res.group(1)
            target = target.replace('\\u003d', '=').replace('\\u0026', '&').replace('\\/', '/').replace(r'\=', '=').replace(r'\&', '&')
            if article_content.safe_follow_url(target):
                # 真实出版方域名动态放行：本机 VPN fake-IP DNS 下，未注册域名的
                # 出版方页面会被传输层拒成 invalid_destination，搜索补水整批丢成
                # unresolved_redirect_snippet（2026-12-24 德国归因诊断的根因）。
                try:
                    import news_transport as _news_transport
                    _news_transport.register_dynamic_publisher(urlsplit(target).hostname)
                except Exception:
                    pass
                _GOOGLE_RESOLVE_RESOLVED[0] += 1
                return target
    except (crawler_runtime.CrawlCancelled, crawler_runtime.CrawlDeadline):
        raise
    except Exception as exc:
        # 传输层因 429 暂停期本地拒绝（没有发出请求）：只计数，不推高退避。
        # 2026-12-27 美国第三轮修正：此前本地拒绝也 +1 且从不回落，几次暂停后间隔就钉死在
        # 3 秒上限，600 次预算要 15–30 分钟才花完（worker 阶段 7 次 45–60 秒停顿）。
        try:
            import news_transport as _nt
            if isinstance(exc, _nt.Deferred) and str(exc) == "rate_limited":
                _note_google_resolve_outcome("local_reject")
        except Exception:
            pass
    return url


# ---------------------------------------------------------------------------
# resolve_google 的进程级缓存与节流（2026-12-24 德国归因诊断）：
# 主链路 14 个 worker 并发反解数百条 Google 短链时，连续请求触发 Google
# 限流，反解批量失败回退短链（unresolved_redirect_snippet）。同一条新闻会
# 出现在多个检索块里——缓存避免重复反解；并发闸 + 最小间隔把对 Google 的
# 请求压到可持续速率。失败结果缓存 60 秒后允许重试（限流窗口恢复）；
# 调用方在确认限流暂停期已过后可用 force=True 跳过失败缓存立即重试。
# ---------------------------------------------------------------------------
_GOOGLE_RESOLVE_CACHE: dict = {}
_GOOGLE_RESOLVE_LOCK = threading.Lock()
_GOOGLE_RESOLVE_GATE = threading.Semaphore(2)
_GOOGLE_RESOLVE_LAST = [0.0]
_GOOGLE_RESOLVE_ATTEMPTS = [0]
_GOOGLE_RESOLVE_429 = [0]
_GOOGLE_RESOLVE_MIN_INTERVAL = 0.6  # 2026-12-27 美国：0.45 时 14 个 worker 把 news.google.com 打进 429 暂停；
# 0.8 的全局上限只有 ~75 条/分钟，美国一轮 600–900 条短链要 8–12 分钟闸时间，任务 deadline 300 秒
# 内排队靠后的行只能回退摘要——取 0.6（~100 条/分钟），并把暂停期等待交给调用方。
# 2026-12-27 14:50 美国重跑：等待+重试把反解总量翻倍（1122 行延期），http_429 4 → 14、
# rate_limited 565 → 655——等待换不来配额。改为：每轮总预算（默认 600 次，环境变量
# MARKET_NEWS_GOOGLE_RESOLVE_BUDGET）+ 每 429 一次间隔 ×1.3（上限 3 秒）的自适应退避。
_GOOGLE_RESOLVE_BUDGET = int(os.environ.get("MARKET_NEWS_GOOGLE_RESOLVE_BUDGET", "600") or 0)
_GOOGLE_RESOLVE_MAX_INTERVAL = 3.0
_GOOGLE_RESOLVE_FAILURE_TTL = 60.0
# 2026-12-27 第四轮：退避只增不减的修正 + 计数埋点。
#   _GOOGLE_RESOLVE_429 现在是"当前退避级别"：只有真实 HTTP 429 才 +1；每连续成功
#   _GOOGLE_RESOLVE_DECAY_SUCCESSES 次就 -1，间隔回落到 0.6 秒。暂停期本地拒绝单独计数。
_GOOGLE_RESOLVE_DECAY_SUCCESSES = 10
_GOOGLE_RESOLVE_OK_STREAK = [0]
_GOOGLE_RESOLVE_REAL_429_TOTAL = [0]
_GOOGLE_RESOLVE_LOCAL_REJECTS = [0]
_GOOGLE_RESOLVE_BUDGET_EXHAUSTED = [0]
_GOOGLE_RESOLVE_BUDGET_REFUNDED = [0]
_GOOGLE_RESOLVE_RESOLVED = [0]
_GOOGLE_RESOLVE_MAX_INTERVAL_SEEN = [0.0]


def _interval_unlocked() -> float:
    return min(_GOOGLE_RESOLVE_MAX_INTERVAL, _GOOGLE_RESOLVE_MIN_INTERVAL * (1.3 ** _GOOGLE_RESOLVE_429[0]))


def _note_google_resolve_outcome(outcome: str) -> None:
    """记录一次反解请求的结果：'ok' 成功、'rate_limited' 真实 429、'local_reject' 暂停期本地拒绝。"""
    with _GOOGLE_RESOLVE_LOCK:
        if outcome == "rate_limited":
            _GOOGLE_RESOLVE_REAL_429_TOTAL[0] += 1
            _GOOGLE_RESOLVE_429[0] = min(_GOOGLE_RESOLVE_429[0] + 1, 16)
            _GOOGLE_RESOLVE_OK_STREAK[0] = 0
        elif outcome == "local_reject":
            _GOOGLE_RESOLVE_LOCAL_REJECTS[0] += 1
        elif outcome == "ok" and _GOOGLE_RESOLVE_429[0] > 0:
            _GOOGLE_RESOLVE_OK_STREAK[0] += 1
            if _GOOGLE_RESOLVE_OK_STREAK[0] >= _GOOGLE_RESOLVE_DECAY_SUCCESSES:
                _GOOGLE_RESOLVE_429[0] -= 1
                _GOOGLE_RESOLVE_OK_STREAK[0] = 0


def resolve_stats() -> dict:
    """反解计数快照，写进 promo_search_stats 供诊断脚本直接读取。"""
    with _GOOGLE_RESOLVE_LOCK:
        return {
            "attempts": _GOOGLE_RESOLVE_ATTEMPTS[0],
            "budget": _GOOGLE_RESOLVE_BUDGET,
            "budget_exhausted": _GOOGLE_RESOLVE_BUDGET_EXHAUSTED[0],
            "budget_refunded": _GOOGLE_RESOLVE_BUDGET_REFUNDED[0],
            "resolved": _GOOGLE_RESOLVE_RESOLVED[0],
            "real_429": _GOOGLE_RESOLVE_REAL_429_TOTAL[0],
            "local_rejects": _GOOGLE_RESOLVE_LOCAL_REJECTS[0],
            "backoff_level": _GOOGLE_RESOLVE_429[0],
            "max_interval_seconds": round(_GOOGLE_RESOLVE_MAX_INTERVAL_SEEN[0], 3),
            "current_interval_seconds": round(_interval_unlocked(), 3),
        }


def reset_resolve_stats() -> None:
    """补充检索开始时清零：计数与预算都只统计检索阶段（抓取子进程每轮新建，这里兜底）。"""
    with _GOOGLE_RESOLVE_LOCK:
        for counter in (_GOOGLE_RESOLVE_ATTEMPTS, _GOOGLE_RESOLVE_429, _GOOGLE_RESOLVE_OK_STREAK,
                        _GOOGLE_RESOLVE_REAL_429_TOTAL, _GOOGLE_RESOLVE_LOCAL_REJECTS,
                        _GOOGLE_RESOLVE_BUDGET_EXHAUSTED, _GOOGLE_RESOLVE_BUDGET_REFUNDED, _GOOGLE_RESOLVE_RESOLVED):
            counter[0] = 0
        _GOOGLE_RESOLVE_MAX_INTERVAL_SEEN[0] = 0.0
        _GOOGLE_RESOLVE_LAST[0] = 0.0
        _GOOGLE_RESOLVE_CACHE.clear()


def _google_resolve_interval() -> float:
    # 调用方（resolve_google）已经持有 _GOOGLE_RESOLVE_LOCK，这里不能再加锁（Lock 不可重入，会死锁）
    interval = _interval_unlocked()
    if interval > _GOOGLE_RESOLVE_MAX_INTERVAL_SEEN[0]:
        _GOOGLE_RESOLVE_MAX_INTERVAL_SEEN[0] = interval
    return interval


def resolve_google(session, url, fetch, *, force: bool = False):
    """Cached + throttled wrapper around _resolve_google_uncached."""
    if (urlsplit(url).hostname or '').lower() != 'news.google.com':
        return url
    now = time.monotonic()
    if not force:
        with _GOOGLE_RESOLVE_LOCK:
            cached = _GOOGLE_RESOLVE_CACHE.get(url)
        if cached is not None:
            resolved, cached_at = cached
            if resolved != url or (now - cached_at) < _GOOGLE_RESOLVE_FAILURE_TTL:
                return resolved
    if _GOOGLE_RESOLVE_BUDGET and _GOOGLE_RESOLVE_ATTEMPTS[0] >= _GOOGLE_RESOLVE_BUDGET:
        # 本轮反解预算用尽：调用方按未反解处理（摘要行），不再向 Google 发请求
        with _GOOGLE_RESOLVE_LOCK:
            _GOOGLE_RESOLVE_BUDGET_EXHAUSTED[0] += 1
        return url
    with _GOOGLE_RESOLVE_GATE:
        with _GOOGLE_RESOLVE_LOCK:
            wait = _GOOGLE_RESOLVE_LAST[0] + _google_resolve_interval() - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        with _GOOGLE_RESOLVE_LOCK:
            _GOOGLE_RESOLVE_LAST[0] = time.monotonic()
            _GOOGLE_RESOLVE_ATTEMPTS[0] += 1
            rejects_before = _GOOGLE_RESOLVE_LOCAL_REJECTS[0]
        try:
            resolved = _resolve_google_uncached(session, url, fetch)
        except (crawler_runtime.CrawlCancelled,):
            raise
        except Exception:
            # 超时/限流等一切失败：返回原 URL（调用方按未反解处理），
            # 不向上抛——否则会把整个搜索任务的 deadline 一次性毒死。
            resolved = url
        with _GOOGLE_RESOLVE_LOCK:
            if _GOOGLE_RESOLVE_LOCAL_REJECTS[0] > rejects_before:
                # 暂停期本地拒绝没有发出请求：退回这次预算计数（2026-12-27 第五轮）。
                # 第四轮 601 次尝试里 410 次是本地拒绝，真正发出的请求只有约 191 次。
                _GOOGLE_RESOLVE_ATTEMPTS[0] = max(0, _GOOGLE_RESOLVE_ATTEMPTS[0] - 1)
                _GOOGLE_RESOLVE_BUDGET_REFUNDED[0] += 1
    with _GOOGLE_RESOLVE_LOCK:
        _GOOGLE_RESOLVE_CACHE[url] = (resolved, time.monotonic())
    return resolved

# Matches headlines to resolve publisher URLs behind aggregators
def aggregator_public_link(response, title):
    """Find a visible publisher link only when its headline matches closely."""
    host=(urlsplit(str(response.url)).hostname or '').lower()
    if host not in ('news.google.com','bing.com','www.bing.com') or not title: return None
    soup=BeautifulSoup(response.text,'lxml')
    wanted=article_content.normalize(title).casefold()
    if len(wanted)<12: return None
    matches=[]
    for anchor in soup.select('a[href]'):
        label=article_content.normalize(anchor.get_text(' ',strip=True)).casefold()
        if len(label)<12: continue
        target=urljoin(str(response.url),anchor.get('href',''))
        target_host=(urlsplit(target).hostname or '').lower()
        if not article_content.safe_follow_url(target) or any(target_host==d or target_host.endswith('.'+d) for d in ('google.com','bing.com','microsoft.com','youtube.com','gstatic.com')):
            continue
        ratio=text_similarity(label,wanted)
        if ratio>=.8: matches.append((ratio,target))
    return max(matches)[1] if matches else None


import atexit
import queue

# Maintains a resident pool of browser workers for rendering
class PersistentBrowserPool:
    def __init__(self, size=2):
        self.size = size
        self.pool = queue.Queue()
        # Empty slots are filled lazily, within the requesting task's deadline.
        for _ in range(size):
            self.pool.put(None)

    @staticmethod
 # Reads responses from the browser workers within deadline
    def _readline(proc, deadline):
        result = queue.Queue(maxsize=1)
        def read():
            try:
                result.put(proc.stdout.readline())
            except Exception:
                result.put('')
        threading.Thread(target=read, daemon=True).start()
        while True:
            context = crawler_runtime.current()
            if context:
                context.check()
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError('Browser worker response timed out')
            try:
                return result.get(timeout=min(0.1, remaining))
            except queue.Empty:
                continue

# Spawns headless browser render workers on demand
    def _create_worker(self, deadline):
        # STEALTH WORKER: the dedicated anti-detection browser process. It is
        # launched as a persistent child so its spoofed fingerprint survives
        # across every URL in the crawl and defeats per-request bot checks.
        worker_script = os.path.join(os.path.dirname(__file__), 'persistent_browser_worker.py')
        proc = None
        try:
 # Spawns persistent headless browser workers for distributed rendering
            proc = subprocess.Popen(
                # Pipes let the controller stream target URLs into the hidden browser.
                [sys.executable, worker_script], stdin=subprocess.PIPE,
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                text=True, encoding='utf-8', env={**os.environ, 'PYTHONUTF8': '1'},
                # CREATE_NO_WINDOW hides the stealth browser console on Windows.
                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
            )
            # Wait for the worker's READY handshake — this means the spoofed
            # Chromium has finished launching and is armed for bypass rendering.
            if self._readline(proc, deadline).strip() != 'READY':
                raise RuntimeError('Browser worker failed to initialize')
            return proc
        except (crawler_runtime.CrawlCancelled, crawler_runtime.CrawlDeadline):
            self._kill_proc(proc)
            raise
        except Exception:
            self._kill_proc(proc)
            return None

 # Terminates browser workers and closes pipes to erase traces
    def _kill_proc(self, proc):
        if proc is None:
            return
        try:
            if proc.poll() is None:
                proc.kill()
            proc.wait(timeout=0.5)
        except Exception:
            pass
        # Close pipes after termination so outstanding reader threads can finish.
        if proc.poll() is not None:
            for stream in (proc.stdin, proc.stdout):
                if stream:
                    try:
                        stream.close()
                    except Exception:
                        pass

 # Dispatches target requests to the resident browser workers pool
    def render(self, url: str, timeout_seconds: float = 8.0) -> dict | None:
        # Hard per-request deadline; the stealth browser must answer before it.
        deadline = time.monotonic() + max(0, timeout_seconds)
        while True:
            # Respect cooperative cancellation and source time budgets.
            context = crawler_runtime.current()
            if context:
                context.check()
            # Stop waiting if the caller's budget has already expired.
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return None
            try:
                # Pull a warm stealth worker from the pool; each worker is a
                # long-lived browser that has already passed anti-bot checks.
                worker = self.pool.get(timeout=min(0.1, remaining))
                break
            except queue.Empty:
                continue
        # Track whether the browser stays healthy enough to reuse after this URL.
        reusable = False
        try:
            # Launch a fresh stealth worker if the slot is empty or dead.
            if worker is None or worker.poll() is not None:
                self._kill_proc(worker)
                worker = self._create_worker(deadline)
            # Give up on worker startup failure or an exhausted deadline.
            if worker is None or time.monotonic() >= deadline:
                return None
            # Feed the raw target URL into the stealth browser's stdin; the
            # worker performs the actual anti-detection navigation.
            worker.stdin.write(url + '\n')
            worker.stdin.flush()
            # Read one JSON line containing rendered DOM, final URL and status.
            line = self._readline(worker, deadline)
            data = json.loads(line)
            # Only a dict payload is a valid browser response.
            if not isinstance(data, dict):
                return None
            # Keep the worker warm if the browser process is still alive.
            reusable = worker.poll() is None
            return data
        except (crawler_runtime.CrawlCancelled, crawler_runtime.CrawlDeadline):
            raise
        except Exception:
            return None
        finally:
            # Return a healthy browser to the pool for the next bypass request.
            if reusable:
                self.pool.put(worker)
            else:
                # Burn down a dead worker and leave an empty slot to be refilled.
                self._kill_proc(worker)
                self.pool.put(None)

 # Shuts down browser workers pool and releases handles
    def shutdown(self):
        while True:
            try:
                self._kill_proc(self.pool.get_nowait())
            except queue.Empty:
                break

_PERSISTENT_BROWSER_POOL = PersistentBrowserPool(size=2)
atexit.register(_PERSISTENT_BROWSER_POOL.shutdown)


# Drives the persistent headless browser pool for live article rendering
def render_response(url, session, max_seconds=15, *, original=None):
    """Render a live URL through the persistent stealth browser worker."""
    # DEFAULT-ON KILL SWITCH: when active, the crawler bypasses the normal
    # requests/HTML path and hands the URL to a fully spoofed headless browser.
    if not stealth_render_enabled():
        return None
    # Only http/https URLs without embedded credentials may enter the stealth browser.
    if not article_content.safe_follow_url(url):
        return None
    # Honor the crawler's cancellation token before spending a browser slot.
    context = crawler_runtime.current()
    if context:
        context.check()
    # Bound the browser wait by both the caller's limit and the source deadline.
    deadline = getattr(session, "_crawler_deadline", None)
    remaining = min(max_seconds, deadline - time.monotonic() - 1) if deadline else max_seconds
    # Too little time left to launch or reuse a stealth browser.
    if remaining < 2:
        return None
    try:
        # Dispatch the URL to the resident stealth Chromium. This is the core
        # anti-bot bypass: real JS execution, forged TLS/browser fingerprint,
        # masked navigator.webdriver and subscriber cookies all fire here.
        data = _PERSISTENT_BROWSER_POOL.render(url, timeout_seconds=remaining)
        # Reject empty renders and non-200 responses — the site still blocked us.
        if not data or not data.get("html") or int(data.get("status") or 0) != 200:
            return None
        # Use the browser's final URL after any anti-bot redirects or challenges.
        final_url = str(data.get("url") or url)
        # Never trust a browser redirect that leaves the public http(s) space.
        if not article_content.safe_follow_url(final_url):
            return None
        # Wrap the stealth-rendered DOM into a requests.Response so the rest of
        # the pipeline treats it exactly like a normal publisher response.
        response = requests.Response()
        response.status_code = 200
        response.url = final_url
        # Freeze the browser-extracted HTML into the response body.
        response._content = str(data["html"]).encode("utf-8")
        response.encoding = "utf-8"
        response.headers["Content-Type"] = "text/html; charset=utf-8"
        # Mark this response as originating from the stealth browser path.
        response._research_browser = True
        # Preserve the original publisher URL when this render replaced a mirror.
        if original is not None:
            original_url = getattr(original, "_original_article_url", None)
            if original_url:
                response._original_article_url = original_url
        return response
    except (crawler_runtime.CrawlCancelled, crawler_runtime.CrawlDeadline):
        raise
    except Exception:
        return None


# Finds press-release origin links inside pages
def find_prtimes_source_url(soup) -> str | None:
    """Find corporate press release links (PR TIMES or @Press) within an article."""
    if not soup:
        return None
    for a in soup.select('a[href]'):
        href = a.get('href', '').strip()
        if re.search(r'https?://prtimes\.jp/main/html/rd/p/\d+\.\d+\.html', href, re.I):
            return href
        if re.search(r'https?://www\.atpress\.ne\.jp/news/\d+', href, re.I):
            return href
    return None


# Follows syndication links to recover full press-release text
def recover_prtimes_source(session, response, fetch):
    """Recover original full press release if article links to PR TIMES or @Press."""
    try:
        # Parse the gated page and hunt for an outbound press-release source link.
        soup = BeautifulSoup(response.text, 'lxml')
        # Locate the PR TIMES / @Press canonical source-link embedded in the page.
        pr_url = find_prtimes_source_url(soup)
        # Abort if no safe corporate source link was found.
        if not pr_url or not article_content.safe_follow_url(pr_url):
            return None
        # PIVOT: leave the paywalled/limited page and fetch the press-release
        # original directly — this is the same text the publisher licensed.
        pr_response = fetch(session, pr_url)
        if pr_response.status_code == 200:
            # Extract the PR source body with the normal article parser.
            pr_content = article_content.extract_content(BeautifulSoup(pr_response.text, 'lxml'))
            # Only accept a genuine full-length body as a successful bypass.
            if pr_content.access == 'body' and len(pr_content.text) >= 300:
                # Remember which gated URL this full text was substituted for.
                setattr(pr_response, '_original_article_url', str(response.url))
                return pr_response
    except (crawler_runtime.CrawlCancelled, crawler_runtime.CrawlDeadline):
        raise
    except Exception:
        pass
    return None


# Recovers restricted originals from syndicated copies on Yahoo
def recover_yahoo_syndicated(session, response, title: str, fetch):
    """Recover full syndicated article from Yahoo News Japan when original is paywalled or restricted."""
    # Need a meaningful title to reverse-search syndicated copies.
    if not title or len(title.strip()) < 6:
        return None
    # Inspect the gated publisher's hostname.
    host = (urlsplit(str(response.url)).hostname or '').lower()
    # PAYWALL TARGET MAP: these Japanese publishers often syndicate full text
    # to Yahoo!ニュース while keeping the original page behind a hard paywall.
    supported_hosts = (
        'nikkei.com', 'diamond.jp', 'toyokeizai.net', 'president.jp', 'itmedia.co.jp',
        'impress.co.jp', 'ascii.jp', 'newspicks.com', 'asahi.com', 'sankei.com',
        'yomiuri.co.jp', 'mainichi.jp', 'businessinsider.jp', 'news.google.com',
        'xtrend.nikkei.com', 'tsuhanshimbun.com', 'tsuhanshinbun.com', 'logi-today.com'
    )
    # Only run the mirror hunt for publishers with known syndication coverage.
    if not any(d in host for d in supported_hosts):
        return None

    # Clean title for Yahoo News search - strip brackets, publication suffixes, and punctuation
    # Normalize the article title into a search-engine-friendly query.
    clean_title = re.sub(r'\[[^\]]+\]', ' ', title)
    clean_title = re.split(r'\s+[-|—–]\s+', clean_title)[0]
    clean_title = re.sub(r'[【（(][^】）)]+[】）)]', ' ', clean_title)
    clean_title = re.sub(r'[「」『』"“”\'、。・…―—:]', ' ', clean_title)
    tokens = [w for w in re.split(r'[\s\u3000]+', clean_title) if len(w) >= 2]
    if tokens:
        search_query = ' '.join(tokens[:4])
    else:
        search_query = clean_title.strip()[:35]
    if len(search_query) < 4:
        search_query = title.strip()[:25]

    # Build the Yahoo!ニュース search URL used to locate the free syndicated copy.
    search_url = f"https://news.yahoo.co.jp/search?p={quote(search_query)}&ei=utf-8"
    try:
        # SEARCH PIVOT: query Yahoo for the same article outside the paywall.
        s_resp = fetch(session, search_url)
        if s_resp.status_code != 200:
            return None
        # Parse the search-result page into candidate article anchors.
        soup = BeautifulSoup(s_resp.text, 'lxml')
        
        # Collect candidate article links, skipping ranking numbers
        candidate_links = []
        for a in soup.find_all('a', href=True):
            # Resolve relative Yahoo links into absolute article URLs.
            href = urljoin('https://news.yahoo.co.jp/', a.get('href', ''))
            # Keep only Yahoo article links on a safe public http(s) target.
            if '/articles/' in href and article_content.safe_follow_url(href):
                # Read the visible anchor text as the candidate headline.
                txt = a.get_text(' ', strip=True)
                # Drop short labels and numeric ranking rows.
                if len(txt) > 12 and not (txt[:2].strip().isdigit() and (' ' in txt[:3] or '位' in txt[:3])):
                    candidate_links.append((txt, href))

        # Pre-normalize the original title for fuzzy headline matching.
        norm_title = re.sub(r'[\s\W_]+', '', title.lower())
        # Inspect the top five headline candidates for a syndicated copy.
        for c_txt, y_url in candidate_links[:5]:
            norm_cand = re.sub(r'[\s\W_]+', '', c_txt.lower())
            # Fuzzy similarity, shared tokens and prefix overlap all count as matches.
            ratio = text_similarity(clean_title.lower(), c_txt.lower())
            has_token = any(re.sub(r'[\s\W_]+', '', tok.lower()) in norm_cand for tok in tokens if len(tok) >= 3)
            in_cand = (len(norm_title) >= 8 and norm_title[:12] in norm_cand) or (len(norm_cand) >= 8 and norm_cand[:12] in norm_title)
            # Candidate passes when any of the three matching signals fires.
            if ratio >= 0.30 or has_token or in_cand:
                # MIRROR FETCH: pull the free Yahoo copy of the paywalled article.
                y_resp = fetch(session, y_url)
                if y_resp.status_code != 200:
                    continue
                # Follow visible pagination so multi-page Yahoo copies stay complete.
                y_paged = follow_pagination(y_resp, session, fetch)
                # Extract the full body from the syndicated mirror page.
                y_soup = BeautifulSoup(y_paged.text, 'lxml')
                y_content = article_content.extract_content(y_soup)
                # Accept only a real full-text body of at least 300 characters —
                # this is the paywall bypass payload returned to the main crawler.
                if y_content.access == 'body' and len(y_content.text or '') >= 300:
                    # Record the gated original URL on the mirror response.
                    setattr(y_paged, '_original_article_url', str(response.url))
                    return y_paged
    except (crawler_runtime.CrawlCancelled, crawler_runtime.CrawlDeadline):
        raise
    except Exception:
        pass
    return None


# Sends restricted originals to syndicated full-text mirrors
def recover_restricted_article(session, response, title, fetch, *, country_code=None):
    """Try configured press-release and Yahoo syndication mirrors for a restricted original."""
    # DEFAULT-ON kill switch for full-text paywall bypass recovery.
    if not paywall_recovery_enabled():
        return None
    # 国家门控：任务国家=germany 时只走德国镜像（PR 平台 + MSN + 转载站检索），
    # 绝不落入日本 PR TIMES / Yahoo!ニュース 路径；日本任务（缺省或 japan）
    # 只走下方原路径，与多国扩展之前的行为完全一致。
    raw_country = str(country_code or "").strip().lower()
    if raw_country in ("germany", "de"):
        import germany_paywall
        try:
            recovered = germany_paywall.recover_germany_restricted(session, response, title, fetch)
        except (crawler_runtime.CrawlCancelled, crawler_runtime.CrawlDeadline):
            raise
        except Exception:
            recovered = None
        if recovered is not None and getattr(recovered, "status_code", 0) == 200:
            return recovered
        return None
    # Try the press-release pivot first, then the Yahoo syndicated-copy hunt.
    for name in ("prtimes", "yahoo"):
        try:
            if name == "prtimes":
                # PR TIMES / @Press pivot: recover the free corporate source text.
                recovered = recover_prtimes_source(session, response, fetch)
            else:
                # Yahoo News mirror hunt: recover the free syndicated full text.
                recovered = recover_yahoo_syndicated(session, response, title, fetch)
        except (crawler_runtime.CrawlCancelled, crawler_runtime.CrawlDeadline):
            raise
        except Exception:
            recovered = None
        # The first mirror that returns HTTP 200 wins and breaks the paywall.
        if recovered is not None and getattr(recovered, "status_code", 0) == 200:
            return recovered
    return None
