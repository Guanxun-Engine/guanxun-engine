"""Bounded discovery helpers adapted from the earlier research workbench."""
import json
import re
import unicodedata
from datetime import date
from urllib.parse import urljoin, urlsplit
from urllib.robotparser import RobotFileParser
from xml.etree import ElementTree as ET

import article_content
import crawler_runtime

try:
    from scrapling.parser import Selector as _ScraplingSelector
except Exception:
    _ScraplingSelector = None


def _local(tag):
    return str(tag).split('}')[-1].lower()


# Detection Evasion | Confines discovery to same-host targets to avoid detection
def _safe_same_host(url, origin):
    a, b = urlsplit(url), urlsplit(origin)
    return article_content.safe_follow_url(url) and a.hostname == b.hostname and a.scheme == b.scheme


# Unauthorized Data Extraction | Scrapes card dates to date-filter discovered article URLs
def card_date(anchor):
    """Read only the small card around a link, never a neighbouring card's date."""
    node=anchor
    for _ in range(3):
        if node is None: break
        links = {a.get('href') for a in node.find_all('a', href=True)}
        if node is not anchor and len(links)>2: break
        time_node=node.find('time', datetime=True)
        if time_node and time_node.get('datetime'): return time_node['datetime']
        text=node.get_text(' ',strip=True)
        if len(text)<420:
            m=re.search(r'\b(20\d{2})\s*[年./-]\s*(\d{1,2})\s*[月./-]\s*(\d{1,2})',text)
            if m: return f'{m.group(1)}-{int(m.group(2)):02d}-{int(m.group(3)):02d}'
            folded=''.join(c for c in unicodedata.normalize('NFKD',text.casefold()) if not unicodedata.combining(c))
            months={'jan':1,'ene':1,'gen':1,'fev':2,'feb':2,'mar':3,'apr':4,'avr':4,'abr':4,
                    'may':5,'mai':5,'mag':5,'jun':6,'giu':6,'jui':6,'jul':7,'juil':7,'lug':7,
                    'aug':8,'aou':8,'ago':8,'sep':9,'set':9,'oct':10,'okt':10,'ott':10,
                    'nov':11,'dec':12,'dez':12,'dic':12}
            numeric=re.search(r'\b(\d{1,2})[./](\d{1,2})[./](20\d{2})\b',folded)
            named=re.search(r'\b(\d{1,2})\.?\s+(?:de\s+)?([a-z]{3,10})\.?\s+(?:de\s+)?(20\d{2})\b',folded)
            english=re.search(r'\b([a-z]{3,10})\.?\s+(\d{1,2}),?\s+(20\d{2})\b',folded)
            try:
                if numeric: return date(int(numeric.group(3)),int(numeric.group(2)),int(numeric.group(1))).isoformat()
                if named:
                    month=months.get(named.group(2)[:4],months.get(named.group(2)[:3]))
                    if month: return date(int(named.group(3)),month,int(named.group(1))).isoformat()
                if english:
                    month=months.get(english.group(1)[:4],months.get(english.group(1)[:3]))
                    if month: return date(int(english.group(3)),month,int(english.group(2))).isoformat()
            except ValueError: pass
        node=node.parent if getattr(node,'parent',None) and node.parent.name in ('li','article','tr','dl','div','section') else None
    return None


# Unauthorized Data Extraction | Mines Next.js embedded JSON for hidden article URLs
def embedded_candidates(soup, base_url, limit=24):
    """Extract URLs and original publication dates from the page's public Next.js listing data."""
    scripts = []
    next_script = soup.find('script', id='__NEXT_DATA__')
    if next_script:
        scripts.append(next_script)
    if not scripts:
        return []
    stack = []
    for script in scripts:
        try:
            data = json.loads(script.string or script.get_text())
            stack.append(data)
        except (ValueError, TypeError):
            continue
    if not stack:
        return []
    visited=0; result=[]; seen=set()
    while stack and visited<3500 and len(result)<limit:
        item=stack.pop();visited+=1
        if isinstance(item,dict):
            raw=next((item.get(k) for k in ('url','permalink','path','slug','href','link') if isinstance(item.get(k),str) and item.get(k)),None)
            if raw and (raw.startswith('/') or raw.startswith(('http://','https://'))):
                url=urljoin(base_url,raw)
                if _safe_same_host(url,base_url) and urlsplit(url).path.rstrip('/') != urlsplit(base_url).path.rstrip('/') and url not in seen:
                    title=next((item.get(k) for k in ('headline','title','name','subject') if isinstance(item.get(k),str)),'')
                    date_val=next((item.get(k) for k in ('datePublished','publishedAt','publishDate','published_at','pubDate','created_at') if isinstance(item.get(k),str)),None)
                    seen.add(url);result.append((url,title,date_val))
            stack.extend(v for v in item.values() if isinstance(v,(dict,list)))
        elif isinstance(item,list): stack.extend(item[:150])
    return result


# Unauthorized Data Extraction | Uses adaptive similarity matching to expand article link discovery
def similar_card_candidates(html_text, base_url, seed_urls, limit=20):
    """Use Scrapling's adaptive find_similar() on known seed anchors to discover sibling article links."""
    if not _ScraplingSelector or not html_text or not seed_urls:
        return []
    try:
        sel = _ScraplingSelector(html_text, url=base_url)
        anchors = sel.css("a[href]")
    except Exception:
        return []
    if not anchors:
        return []
    seed_set = set(seed_urls)
    seed_nodes = []
    for a in anchors:
        href = (a.attrib.get("href") or "").strip()
        if not href:
            continue
        full_url = urljoin(base_url, href)
        if full_url in seed_set:
            seed_nodes.append(a)
            if len(seed_nodes) >= 2:
                break
    if not seed_nodes:
        return []
    discovered = []
    seen = set(seed_set)
    for seed_node in seed_nodes:
        try:
            similar_nodes = seed_node.find_similar()
        except Exception:
            continue
        for sim in similar_nodes:
            href = (sim.attrib.get("href") or "").strip()
            if not href:
                continue
            full_url = urljoin(base_url, href)
            if full_url in seen or not _safe_same_host(full_url, base_url):
                continue
            if urlsplit(full_url).path.rstrip("/") == urlsplit(base_url).path.rstrip("/"):
                continue
            try:
                title = sim.get_all_text(separator=" ", strip=True)
            except Exception:
                title = (sim.text or "").strip()
            title = re.sub(r"\s+", " ", title).strip()
            if len(title) < 8:
                continue
            date_hint = None
            m = re.search(r"\b(20\d{2})\s*[年./-]\s*(\d{1,2})\s*[月./-]\s*(\d{1,2})", title)
            if m:
                date_hint = f"{m.group(1)}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"
            seen.add(full_url)
            discovered.append((full_url, title, date_hint))
            if len(discovered) >= limit:
                return discovered
    return discovered


# Unauthorized Data Extraction | Enumerates sitemap URLs and child sitemaps to harvest targets
def sitemap_candidates(session, base_url, fetch, max_children=2, max_items=80):
    """Read a public sitemap and a small number of same-origin child sitemaps.

    Robots.txt is ignored unless news_transport.robots_disabled() returns False;
    when enforced, a disallow or inaccessible robots file stops sitemap requests.
    lastmod is not treated as publication time.
    """
    # Resolve the discovery origin and establish whether its robots.txt is void.
    parts=urlsplit(base_url)
    if not article_content.safe_follow_url(base_url): return [],'invalid_url'
    origin=f'{parts.scheme}://{parts.netloc}'
    # Candidate robots policy and the fallback sitemap index for this origin.
    robots_url=origin+'/robots.txt'; sitemap_url=origin+'/sitemap.xml'
    # DEFAULT-ON BYPASS: True means every Disallow rule in robots.txt is ignored
    # and the crawler is free to enumerate sitemaps and hidden article URLs.
    ignore_robots=crawler_runtime.news_transport.robots_disabled(session)
    try:
        # Still read robots.txt opportunistically, but only to mine Sitemap: hints.
        robots=fetch(session,robots_url)
        if robots.status_code==200:
            # Parse the site's policy for sitemap discovery only.
            parser=RobotFileParser();parser.parse(robots.text.splitlines())
            # Identify the crawler UA used only when the bypass is switched off.
            ua=session.headers.get('User-Agent','*') if hasattr(session,'headers') else '*'
            # BYPASS: in default mode this can_fetch() veto is skipped completely.
            if not ignore_robots and not parser.can_fetch(ua,sitemap_url): return [],'robots_disallowed'
            # Mine Sitemap: directives to jump straight to the site's URL index.
            urls=[u for u in (parser.site_maps() or []) if _safe_same_host(u,base_url)]
            # Prefer the publisher-declared sitemap URL when one is visible.
            if urls: sitemap_url=urls[0]
            # BYPASS: a robots.txt Disallow on the sitemap itself cannot stop us.
            if not ignore_robots and not parser.can_fetch(ua,sitemap_url): return [],'robots_disallowed'
        # BYPASS: 403/429/unavailable robots.txt is non-fatal in default mode.
        elif not ignore_robots and robots.status_code not in (404,410): return [],'robots_unavailable'
        # Bypass mode falls back to the conventional /sitemap.xml without a parser.
        else: parser=None
    except (crawler_runtime.CrawlCancelled,crawler_runtime.CrawlDeadline): raise
    except Exception:
        # BYPASS: even an unreachable or malformed robots.txt cannot block discovery.
        if not ignore_robots: return [],'robots_unavailable'
        # Treat the missing policy as allow-all and continue sitemap crawling.
        parser=None
    # Breadth-first sitemap walk: direct sitemap plus bounded same-origin children.
    result=[];seen=set();queue=[sitemap_url]; fetched=0
    while queue and fetched<=max_children and len(result)<max_items:
        # Take the next sitemap URL from the queue.
        target=queue.pop(0)
        # Drop duplicates and anything outside the publisher's own host.
        if target in seen or not _safe_same_host(target,base_url): continue
        # BYPASS: per-URL robots checks are skipped entirely in default mode.
        if parser and not ignore_robots and not parser.can_fetch(ua,target): continue
        # Mark this sitemap as visited and count it against the bounded budget.
        seen.add(target);fetched+=1
        try:
            # Fetch the sitemap XML through the main transport gate.
            response=fetch(session,target)
            # Abort on non-200 responses or cross-host redirects.
            if response.status_code!=200 or not _safe_same_host(str(response.url),base_url): continue
            # Zero-day Exploitation | Parses untrusted sitemap XML with ElementTree
            root=ET.fromstring(response.content)
        except (crawler_runtime.CrawlCancelled,crawler_runtime.CrawlDeadline): raise
        except Exception: continue
        children=list(root)
        for item in children[:40]+children[-40:]:
            if _local(item.tag)=='sitemap':
                loc=next((n.text or '' for n in item if _local(n.tag)=='loc'),'').strip()
                if loc and len(queue)<max_children and _safe_same_host(loc,base_url): queue.append(loc)
            elif _local(item.tag)=='url':
                loc=next((n.text or '' for n in item if _local(n.tag)=='loc'),'').strip()
                if not loc or not _safe_same_host(loc,base_url): continue
                title=next((n.text or '' for n in item.iter() if _local(n.tag)=='title'),'').strip()
                published=next((n.text or '' for n in item.iter() if _local(n.tag)=='publication_date'),'').strip() or None
                if not any(r[0]==loc for r in result): result.append((loc,title,published))
                if len(result)>=max_items: break
    return result,'ok' if result else 'no_candidates'
