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
    seen = {urldefrag(url_of(row)).url for row in rows if url_of(row)}
    for article in shared:
        url = article['article_url']
        if url not in seen:
            seen.add(url)
            rows.append(article)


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
