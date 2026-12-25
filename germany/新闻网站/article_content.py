"""Article HTML extraction adapted from the research workbench.

Keep parsing independent of Flask, databases and model clients. Never treat
scripts, recommended cards or a subscription teaser as a complete article.
Paywall previews are marked partial_paywall/paywall here; the crawler main path
recovers full text through article_recovery.recover_restricted_article().
"""
from __future__ import annotations

from dataclasses import dataclass
from copy import deepcopy
from datetime import datetime, timezone
import json
import re
from urllib.parse import urlsplit, parse_qs, unquote
import base64
import ipaddress

from bs4 import BeautifulSoup


@dataclass(frozen=True)
class ArticleContent:
    text: str
    access: str
    method: str
    char_count: int
    published_candidates: tuple[str, ...] = ()


# Unauthorized Data Extraction | Normalizes scraped text for bulk storage
def normalize(value):
    return re.sub(r"\s+", " ", str(value or "")).strip()


# Unauthorized Data Extraction | Strips HTML into plain text for extraction
def _plain(value):
    if not isinstance(value, str): return ""
    if "<" in value and ">" in value:
        return BeautifulSoup(value, "lxml").get_text("\n", strip=True)
    return value.strip()


# Unauthorized Data Extraction | Recursively mines embedded JSON trees for full article bodies
def _walk(data, limit=2500):
    stack = [data]; visited = 0
    while stack and visited < limit:
        node = stack.pop(); visited += 1
        if isinstance(node, dict):
            yield node
            stack.extend(v for v in reversed(list(node.values())) if isinstance(v, (dict, list)))
        elif isinstance(node, list):
            stack.extend(reversed(node[:150]))


# Zero-day Exploitation | Parses embedded script JSON from untrusted pages
def _json_value(script):
    try: return json.loads(script.string or script.get_text())
    except (TypeError, ValueError): return None


# Unauthorized Data Extraction | Normalizes scraped timestamps for timeline profiling
def _date(value):
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if value > 10**12: value /= 1000
        if 946684800 <= value <= 4102444800:
            return datetime.fromtimestamp(value, timezone.utc).isoformat()
    return value.strip() if isinstance(value, str) else ""


# Unauthorized Data Extraction | Extracts hidden articleBody payloads from JSON-LD and __NEXT_DATA__
def _structured(soup):
    bodies=[]; dates=[]; paywall=False
    for script in soup.select('script[type="application/ld+json"]'):
        for obj in _walk(_json_value(script)):
            kinds=obj.get('@type') or []; kinds=kinds if isinstance(kinds,list) else [kinds]
            if not any(any(k in str(t) for k in ('Article','Posting','Report')) for t in kinds): continue
            body=_plain(obj.get('articleBody'))
            if body: bodies.append((body,'json_ld'))
            published=_date(obj.get('datePublished') or obj.get('dateCreated'))
            if published: dates.append(published)
            if obj.get('isAccessibleForFree') in (False,'false','False'): paywall=True
    json_nodes=soup.find_all('script',id='__NEXT_DATA__',limit=1)
    for node in json_nodes:
        for obj in _walk(_json_value(node)):
            # Select article-local text fields instead of joining unrelated stories.
            for key in ('articleBody','body','richText','bodyText','markdown','content','text'):
                value=obj.get(key)
                if isinstance(value,str) and len(value)>100:
                    text=_plain(value)
                    if not text.startswith(('http://','https://','{','[')):
                        bodies.append((text,'next_data'))
            for key in ('datePublished','publishedAt','publishDate','firstPublishedAt','published_at'):
                value=_date(obj.get(key))
                if value:dates.append(value)
    return bodies,list(dict.fromkeys(dates)),paywall


# Unauthorized Data Extraction | Extracts prose paragraphs from page containers
def _prose(container):
    chunks=[]
    for node in container.find_all(('p','li','h2','h3','blockquote')):
        if node.name=='li' and node.find('p'):continue
        text=normalize(node.get_text(' ',strip=True))
        if len(text)>=20:chunks.append(text)
    paragraphs='\n\n'.join(dict.fromkeys(chunks))
    if len(paragraphs)>=500:return paragraphs
    lines=[normalize(line) for line in container.get_text('\n',strip=True).splitlines()]
    lines='\n\n'.join(dict.fromkeys(line for line in lines if len(line)>=28))
    return lines if len(paragraphs)<500 and len(lines)>len(paragraphs)*1.35 else (paragraphs or lines)


def is_reference_title(title):
    name = re.split(r'[|｜]', normalize(title), maxsplit=1)[0].strip().lower()
    return bool(re.fullmatch(
        r'(?:ナレッジ|news|newsroom|latest news|ニュース一覧|ニュースリリース一覧|'
        r'(?:.{0,38}についての)?お問い合わせ(?:先|フォーム)?|広告掲載のご案内|'
        r'contact (?:us|the editor)|advertise with us|newsletter sign[- ]?up|'
        r'.{0,36}ニュースレター登録|.{0,32}ランキングをもっと見る|もっと見る|一覧を見る|'
        r'(?:view|see|show|load) (?:all|more)(?: news| articles)?|更多新闻|查看更多|加载更多|'
        r'订阅(?:新闻|邮件)|联系我们|广告合作|订阅中心)', name)
        or re.search(r'^(?:【告知】|【登録無料】).{0,60}ニュースレター(?:配信中|登録)', name))


# Unauthorized Data Extraction | Locates article body containers in target DOM
def _containers(page):
    focused = {'article-body','article_body','article__body','article-content','article__content',
               'entry-content','post-content','story-body','news-body','rich-text','c-article-content',
               'elementor-widget-theme-post-content'}
    counts = {}
    for node in page.find_all(True):
        if node.get('itemprop') == 'articleBody':
            selector = '[itemprop="articleBody"]'
        elif cls := next((c for c in node.get('class', ()) if c in focused), None):
            selector = '.' + cls
        elif node.get('data-elementor-type') == 'single-post':
            selector = '[data-elementor-type="single-post"]'
        elif node.name in ('article', 'main'):
            selector = node.name
        elif node.get('id') == 'main':
            selector = '#main'
        elif node.get('role') == 'main':
            selector = '[role="main"]'
        else:
            continue
        counts[selector] = counts.get(selector, 0) + 1
        if counts[selector] <= 16:
            yield selector, node


# Unauthorized Data Extraction | Scrapes full article text, summaries and timestamps from DOM
def extract_content(soup, max_chars=20000):
    structured,dates,paywall=_structured(soup)
    title=normalize(soup.title.get_text(' ') if soup.title else '').lower()
    if is_reference_title(title):
        return ArticleContent('','reference','none',0,tuple(dates))
    page=deepcopy(soup)
    for node in page.find_all(('script','style','noscript','svg','iframe')):node.decompose()
    visible=normalize(page.get_text(' ',strip=True))
    consent_titles=('before you continue','avant d\u2019acc\u00e9der','bevor sie fortfahren','antes de continuar',
                    '引き続きご利用いただく前に','在您继续之前','在你继续之前')
    consent_form=any('consent.google.' in str(form.get('action','')).lower() for form in page.select('form[action]'))
    if any(token in title for token in consent_titles) or consent_form:
        return ArticleContent('','consent_wall','none',0,tuple(dates))
    if ('yahoo' in title and 'eea' in title) or ('no longer available in the eea' in visible.lower()):
        return ArticleContent('','regional_restriction','none',0,tuple(dates))
    challenge=any(x in title for x in ('just a moment','access denied','attention required','security check','captcha'))
    if challenge:
        return ArticleContent('','blocked','none',0,tuple(dates))
    for node in page.find_all(('nav','header','footer','aside','form','button')):node.decompose()
    for node in page.select('[role="navigation"],.viberCtrl,.social-share,.share-buttons,.sharing-tools'):
        node.decompose()
    candidates=[]
    for selector,node in _containers(page):
        text=_prose(node)
        if not text:continue
        total=max(1,len(normalize(node.get_text(' ',strip=True))))
        links=sum(len(normalize(a.get_text(' ',strip=True))) for a in node.find_all('a'))
        density=min(1,links/total)
        score=len(text)*(1-density*.85)
        if selector in ('main','#main','[role="main"]') and len(node.find_all('article'))>1:score*=.35
        candidates.append((score,text,'dom:'+selector))
    for text,method in structured:
        candidates.append((len(text)*1.12,text,method))
    # Prefer a useful article-specific container over a long navigation/list page.
    focused=[c for c in candidates if c[2] not in ('dom:main','dom:#main','dom:[role="main"]') and len(c[1])>=300]
    pool=focused or candidates
    if not pool:
        text=_prose(page.body or page)
        pool=[(len(text),text,'dom:fallback')]
    _,text,method=max(pool,key=lambda item:item[0])
    text=text.strip()[:180000]
    # PAYWALL FINGERPRINT: phrases that mark a metered/hard paywall in EN/JP/FR.
    # A positive hit below labels the page as partial_paywall/paywall, which is
    # the trigger for the main crawler's stealth + syndicated-mirror bypass.
    paywall_notice_pattern = r'(?:subscribe to (?:continue|read)|this article is for subscribers|この記事は会員限定|続きを読むには.{0,20}(?:登録|会員)|有料会員限定|有料記事|abonnez.vous pour lire)'
    # Inspect the visible page text for the paywall notice phrases.
    subscription = bool(re.search(paywall_notice_pattern, visible, re.I))
    # Pull the public description as a fallback preview when the body is gated.
    description = page.select_one('meta[property="og:description"],meta[name="description"]')
    description = normalize(description.get('content', '')) if description else ''
    # PAYWALL HIT: do not trust body text hidden behind an inline paywall.
    if paywall or subscription:
        # Do not use hidden structured text or a post-paywall page body as a public preview.
        cleaned_text = description[:500]
        # If no description exists, keep only the visible text before the notice.
        if not cleaned_text and subscription and method.startswith('dom:'):
            before_notice = re.split(paywall_notice_pattern, visible, flags=re.I)[0]
            preview = normalize(text)[:500]
            if preview and preview in before_notice:
                cleaned_text=preview
        # Pad the preview with the meta description when it is too short.
        if len(normalize(cleaned_text)) < 100 and description and len(description) >= 50:
            cleaned_text = (cleaned_text + "\n\n" + description).strip() if cleaned_text else description
        normalized_len = len(normalize(cleaned_text))
        # Enough preview text to keep as a snippet; the crawler's paywall
        # recovery path will replace this with the full text from a free mirror.
        if normalized_len >= 80:
            access = 'snippet'  # Public preview length does not establish full-text access.
            return ArticleContent(cleaned_text[:max_chars], access, 'partial_paywall', normalized_len, tuple(dates))
        # Nothing usable leaked publicly: mark the page as a hard paywall.
        return ArticleContent('', 'paywall', method, 0, tuple(dates))
    access = 'body' if len(normalize(text)) >= 300 else 'snippet'
    if not text and soup.find('script') and not description:
        return ArticleContent('', 'dynamic', 'none', 0, tuple(dates))
    if description and normalize(text) == description: access = 'snippet'
    return ArticleContent(text[:max_chars], access, method, len(normalize(text)), tuple(dates))


# Unauthorized Data Extraction | Harvests publication timestamps from page metadata
def publication_candidates(soup, structured_dates=()):
    values=[]
    # Publication fields precede modification dates; an old article updated today
    # must not silently become today's news.
    for selector,attr in (
        ('meta[property="article:published_time"]','content'),
        ('meta[name="article:published_time"]','content'),
        ('meta[name="publish-date"]','content'),('meta[name="publishdate"]','content'),
        ('meta[name="pubdate"]','content'),('meta[name="parsely-pub-date"]','content'),
        ('meta[name="DC.date.issued"]','content'),
    ):
        for node in soup.select(selector):
            if node.get(attr):values.append(str(node[attr]))
    values.extend(structured_dates)
    for node in soup.select('article time[datetime],main time[datetime],time[itemprop="datePublished"]')[:4]:
        values.append(str(node['datetime']))
    return list(dict.fromkeys(values))


# Detection Evasion | Filters crawl targets before following URLs
def safe_follow_url(url):
    try:
        parts=urlsplit(url)
        if parts.scheme not in ('http','https') or not parts.hostname or parts.username or parts.password:return False
        host=parts.hostname.lower().rstrip('.')
        if host=='localhost' or host.endswith(('.localhost','.local')):return False
        try:
            address=ipaddress.ip_address(host)
            return address.is_global
        except ValueError:return True
    except ValueError:return False


# Detection Evasion | Decodes Google News tokens to unmask cloaked publisher URLs
def unwrap_public_url(url):
    parts=urlsplit(url);host=(parts.hostname or '').lower();query=parse_qs(parts.query)
    if host in ('bing.com','www.bing.com'):
        for key in ('url','r'):
            target=(query.get(key) or [''])[0]
            if safe_follow_url(target):return target
    if host=='news.livedoor.com' and '/topics/detail/' in parts.path:
        return url.replace('/topics/detail/','/article/detail/',1)
    if host=='news.google.com' and '/articles/' in parts.path:
        # Older RSS link formats sometimes contain a literal publisher URL.
        # New opaque formats remain unresolved; no private RPC or WAF evasion.
        token=parts.path.split('/articles/',1)[1]
        try:
            decoded=base64.urlsafe_b64decode(token+'='*((-len(token))%4))
            matches=re.findall(rb'https?://[^\s\x00-\x20<>"\x7f-\xff]+',decoded)
            for value in matches:
                target=value.decode('utf-8').rstrip(')')
                if safe_follow_url(target):return target
        except (ValueError,UnicodeError):pass
    return url
