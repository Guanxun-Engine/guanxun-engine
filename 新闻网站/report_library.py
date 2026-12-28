"""Optional, curated public news input. Never publishes users' own news or survey data."""
from datetime import date, timedelta
import json
import os
from pathlib import Path
from urllib.parse import urlsplit, urldefrag


def public_articles(market, start, end):
    path = os.environ.get('GX_PUBLIC_NEWS_JSONL')
    if not path or not market or not start or not end:
        return []
    try:
        first, last = date.fromisoformat(str(start)), date.fromisoformat(str(end))
        stream = Path(path).open(encoding='utf-8-sig')
    except (OSError, ValueError):
        return []
    articles = {}
    try:
        with stream:
            for raw in stream:
                try:
                    item = json.loads(raw)
                    if not isinstance(item, dict) or item.get('public') is not True or item.get('market') != market:
                        continue
                    day = date.fromisoformat(str(item.get('published_at')))
                    if not first <= day <= last:
                        continue
                    url = urldefrag(str(item.get('article_url') or '').strip()).url
                    parsed = urlsplit(url)
                    if (parsed.scheme != 'https' or not parsed.hostname or parsed.username is not None
                            or parsed.port not in (None, 443) or any(c.isspace() for c in url)):
                        continue
                    title = item.get('title')
                    if not isinstance(title, str) or not title.strip():
                        continue
                    # Whitelist fields even for administrator-supplied feeds.
                    articles[url] = dict(article_url=url, published_at=str(day), title=title.strip()[:500],
                                         summary=str(item.get('summary') or '')[:1500], source_name=parsed.hostname)
                except (TypeError, ValueError):
                    continue
    except (UnicodeError, OSError):
        return []
    return list(articles.values())


def merge(rows, shared, url_of):
    # Keep the user's record, filling only missing public text from the same URL.
    seen = {urldefrag(url_of(row)).url:row for row in rows if url_of(row)}
    for article in shared:
        url = urldefrag(article['article_url']).url
        if url not in seen:
            seen[url]=article
            rows.append(article)
        elif not seen[url].get('summary') and article.get('summary'):
            seen[url]['summary']=article['summary']


def attach_context(deep, sources, market, period, end):
    """Display reviewed same-market announcements separately from causal evidence."""
    import deep_dive as dd
    if not deep or not period or not end:return 0
    count=0
    for platform in deep.get('platforms',[]):
        for row in platform.get('rows',[]):
            if row.get('editor_locked') or row.get('manual') or row.get('horizon')=='long':continue
            for s in sources:
                if (s.get('market')!=market or s.get('brand')!=platform['platform']
                    or s.get('period')!=period or s.get('period')!=row.get('period')
                    or s.get('question') not in row.get('qids',[]) or s.get('sign')!=row.get('sign')
                    or s.get('reviewed') is not True or not s.get('fact')):continue
                try:
                    when=date.fromisoformat(s['event_date'])
                    url=urlsplit(s['url'])
                    if (when>date.fromisoformat(end) or when<date.fromisoformat(s['window_start'])
                        or url.scheme!='https' or not url.hostname or url.username or url.password):continue
                except (KeyError,ValueError,TypeError):continue
                policy=row['columns'].get('policy') or []
                if any(x.get('url') for p in policy for x in p):continue
                row['columns']['policy']=[
                    dd.para(dd.seg('同期背景 · '+s['fact'],'bold')),
                    dd.para(dd.seg(f"{when}  {url.hostname}  ",'ref',),dd.seg('原文','link',s['url']))]
                row['policy_context']=True
                count+=1
    return count


def uncovered(first, last, intervals):
    """Request a single bounded gap only if it covers all missing dates."""
    cursor, gaps = first, []
    for start, end in sorted(intervals):
        if cursor < start:
            gaps.append((cursor, start - timedelta(days=1)))
        cursor = max(cursor, end + timedelta(days=1))
    if cursor <= last:
        gaps.append((cursor, last))
    return gaps[0] if len(gaps) == 1 else None
