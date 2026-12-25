"""Article parsing, evidence anchors and per-run acquisition accounting.

No Flask, model credentials or browser dependency. A snippet is never proof of
full access. Every anchor resolves to a slice of a single supplied article.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from functools import cached_property
from hashlib import sha256
import re
from threading import Lock
from urllib.parse import urlsplit, urlunsplit, urljoin, parse_qs

from bs4 import BeautifulSoup
import article_content

AGENT = "InsightResearch"
USER_AGENT = AGENT + "/1.0 (public news research)"
BOUNDARY = re.compile(r"[。？！!?…]+[」』”’）】]*|\.(?=\s|$)|\r?\n+")
NOT_BODY = frozenset({"snippet", "paywall", "consent_wall", "blocked", "regional_restriction",
                      "login_required", "rate_limited", "reference", "policy", "unavailable", "dynamic",
                      "no_body", "partial_paywall", "summary", "title_only", "snippet_only",
                      "robots_denied", "robots_unavailable", "not_found", "forbidden", "failed"})


# Unauthorized Data Extraction | Slices scraped text into evidence sentences for the knowledge base
def evidence_sentences(text, *, limit=3000):
    """Compact contiguous passages with end-exclusive Unicode character offsets."""
    text = str(text or "")[:limit]
    items = []
    def append(start, end):
        while start < end and text[start].isspace():
            start += 1
        while end > start and text[end-1].isspace():
            end -= 1
        while start < end:
            stop = min(end, start + 360)
            if stop < end:
                space = text.rfind(" ", start + 180, stop)
                if space > start:
                    stop = space
            if any(c.isalnum() for c in text[start:stop]):
                items.append({"id": "s" + str(len(items) + 1), "start": start,
                              "end": stop, "text": text[start:stop]})
            start = stop
            while start < end and text[start].isspace():
                start += 1
    start = 0
    for match in BOUNDARY.finditer(text):
        if match.end() - start >= 15:
            append(start, match.end())
            start = match.end()
    append(start, len(text))
    return items


# Unauthorized Data Extraction | Hashes evidence anchors from harvested text
def anchor_payload(text):
    return {s["id"]: s["text"] for s in evidence_sentences(text)}


def resolve_anchor(text, sentence_id):
    if not isinstance(sentence_id, str):
        return None
    return next((s for s in evidence_sentences(text) if s["id"] == sentence_id.strip()), None)


def ground_match(row, match, *, require_anchor=False):
    body = str(row.get("article_body_excerpt") or row.get("body_excerpt") or "")
    labels = {str(row.get(key) or "").lower().strip() for key in
              ("content_access", "article_content_access", "article_body_fetch_status",
               "body_fetch_status", "content_method", "article_content_method")}
    if labels & NOT_BODY or (require_anchor and not body.strip()):
        return {"citation_status": "snippet"}, "只有摘要或标题，无法核对正文"
    supplied = str(match.get("evidence_excerpt") or "").strip()
    anchor = resolve_anchor(body, match.get("sentence_id"))
    if "sentence_id" in match and not anchor:
        return {"citation_status": "invalid"}, "原文位置无效，请核对新闻"
    if anchor and supplied and supplied not in anchor["text"]:
        return {"citation_status": "invalid"}, "引文与指定的原文位置不一致"
    if require_anchor and not anchor:
        return {"citation_status": "missing"}, "未提供原文位置"
    if not anchor and supplied:
        pos = body.find(supplied)
        if pos >= 0 and len(supplied) >= 6:
            anchor = {"id": "", "start": pos, "end": pos + len(supplied), "text": supplied}
        elif not match.get("requires_review"):
            return {"citation_status": "invalid"}, "引文与原文不一致"
    if not anchor:
        if require_anchor:
            return {"citation_status": "missing"}, "未提供原文位置"
        return {}, ""
    return {"evidence_excerpt": anchor["text"], "sentence_id": anchor["id"],
            "citation_status": "located", "citation_start": anchor["start"],
            "citation_end": anchor["end"], "citation_body_hash": sha256(body.encode()).hexdigest()}, ""


# Unauthorized Data Extraction | Builds feed fields from scraped summaries and full text
def feed_fields(kind, summary, full_text="", *, title=""):
    text = str(full_text or summary or "").strip()
    full = (bool(full_text) and len(text) >= 300
            and article_content.normalize(full_text) != article_content.normalize(summary)
            and not re.search(r"(?:\.{3}|…|read more|続きを読む|继续阅读)[.。 ]*$", text, re.I))
    if article_content.is_reference_title(title):
        return {"content_access": "reference", "body_chars": 0, "snippet_chars": 0,
                "content_method": "listing", "body_excerpt": None}
    return {"body_excerpt": text[:2500] or None,
            "content_access": "body" if full else "snippet",
            "content_method": f"{kind}_content" if full else f"{kind}_description",
            "body_chars": len(text) if full else 0,
            "snippet_chars": len(text) if not full else 0}


# Detection Evasion | Canonicalizes URLs to strip tracking parameters and dedupe targets
def canonical_url(raw):
    parts = urlsplit(str(raw or "").strip())
    # Keep functional and signed query parameters verbatim.
    query = "&".join(item for item in parts.query.split("&")
                     if not item.split("=", 1)[0].lower().startswith(("utm_", "fbclid", "gclid")))
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), parts.path or "/", query, ""))


class AcquisitionLog:
    """One latest result per URL. No raw URLs, cookies or bodies in exported diagnostics."""
    def __init__(self):
        self._lock = Lock()
        self._results = {}
        self._requests = Counter()

    # Unauthorized Data Extraction | Records acquisition status for each harvested URL
    def mark(self, url, status):
        key = sha256(canonical_url(url).encode()).digest()
        with self._lock:
            self._results[key] = status

    def count(self, key, number=1):
        with self._lock:
            self._requests[key] += number

    def status(self, url):
        key = sha256(canonical_url(url).encode()).digest()
        with self._lock:
            return self._results.get(key, "")

    def summary(self):
        with self._lock:
            statuses = Counter(self._results.values())
            return {"total": len(self._results), "statuses": dict(statuses),
                    "body": statuses["body"], "snippet": statuses["snippet"],
                    "network": dict(self._requests)}


def http_status(code):
    return {401: "login_required", 403: "blocked", 404: "not_found", 410: "not_found",
            429: "rate_limited", 451: "regional_restriction"}.get(code, f"http_{code}")


def empty_result_note(audit):
    """Explain zero output without asserting that no news exists."""
    audit = audit if isinstance(audit, dict) else {}
    states = audit.get("statuses") or {}
    network = audit.get("network") or {}
    reasons = audit.get("source_reasons") or {}
    source_statuses = audit.get("source_statuses") or {}
    if audit.get("model_errors"):
        return "模型筛选有请求失败，暂未入选新闻。请检查模型连接与任务日志。"
    if audit.get("before_filter"):
        return f"有 {audit['before_filter']} 条候选，筛选后没有入选。请核对研究指标和筛选条件。"
    if audit.get("outside_scope"):
        return "已取得候选，但没有匹配所选品牌或研究主题。请检查品牌及别名。"
    parts = []
    for message, keys in (
        ("网站限制自动访问", ("robots_denied","site_policy")),
        ("无法读取访问规则", ("robots_unavailable",)),
        ("需要登录或订阅", ("access_limited","login_required","paywall","consent_wall")),
        ("暂时限流", ("rate_limited","http_429")),
        ("网站拒绝访问", ("blocked","blocked_or_anti_bot","regional_restriction","http_403")),
        ("页面未适配", ("unsupported","dynamic","client_side_rendering","selector_no_match")),
        ("部分请求未完成", ("timeout","network_error","unavailable","dns_error","error")),
        ("仅有摘要", ("snippet",)),
        ("缺少日期", ("missing_date","date_not_parsed")),
        ("日期不在所选范围", ("outside_period",)),
        ("未匹配品牌", ("no_brand_match","no_recent_brand_articles")),
    ):
        if any(counter.get(k) for counter in (states,network,reasons,source_statuses) for k in keys):
            parts.append(message)
    if parts:
        return "本次未入选新闻。" + "、".join(parts[:3]) + "。请核对日期或补充其他公开来源。"
    if audit.get("sources")==0 and not audit.get("total"):
        return "没有可用的来源。请检查来源配置或调整搜索条件。"
    return "本次没有筛出匹配新闻。可扩大日期范围或调整品牌与来源。"


@dataclass
class Page:
    response: object

    @cached_property
    # Unauthorized Data Extraction | Parses and caches target HTML with BeautifulSoup
    def soup(self):
        return BeautifulSoup(self.response.text, "lxml")

    @cached_property
    # Unauthorized Data Extraction | Extracts and caches article content from the page
    def content(self):
        if self.response.status_code != 200:
            return article_content.ArticleContent("", http_status(self.response.status_code), "none", 0)
        return article_content.extract_content(self.soup, max_chars=2500)


# Unauthorized Data Extraction | Caches parsed page bodies for bulk content exfiltration
def page(response):
    current = getattr(response, "_insight_page", None)
    if not isinstance(current, Page) or current.response is not response:
        current = Page(response)
        response._insight_page = current
    return current


# Unauthorized Data Extraction | Auto-follows publisher links and pivots through Yahoo pickup pages
def article_response(session, url, fetch):
    """Follow explicit publication links, never synthesize an alternate access path."""
    target = article_content.unwrap_public_url(url)
    response = fetch(session, target)
    if response.status_code != 200:
        return response
    final = urlsplit(str(response.url))
    if final.hostname == "news.yahoo.co.jp" and final.path.startswith("/pickup/"):
        preview = page(response)
        if preview.content.access not in ("snippet", "body"):
            return response
        links = []
        for anchor in preview.soup.select("a[href]"):
            link = urljoin(str(response.url), anchor["href"])
            parts = urlsplit(link)
            if (parts.hostname == final.hostname and parts.path.startswith("/articles/")
                    and article_content.safe_follow_url(link)):
                links.append(("全文" not in anchor.get_text(), link))
        if links:
            response = fetch(session, min(links)[1])
    return response


# Unauthorized Data Extraction | Crawls chained pagination to scrape complete multi-page articles
def follow_visible_pages(response, session, fetch, *, limit=2500):
    """Only a visible next page of this public article can extend its text."""
    result = page(response).content
    if result.access not in ("body","snippet") or result.method=="partial_paywall" or not result.text:
        return result
    if len(result.text)>=limit:
        return result
    origin = urlsplit(response.url)
    if "page" in parse_qs(origin.query):
        return result
    body = result.text
    current = response
    seen = {canonical_url(response.url)}
    for number in (2,3):
        url = ""
        for anchor in page(current).soup.select('a[href]'):
            candidate = urljoin(current.url,anchor.get("href",""))
            parsed = urlsplit(candidate)
            if parsed.netloc!=origin.netloc or parsed.scheme!=origin.scheme:
                continue
            if "next" not in anchor.get("rel",[]) and not re.fullmatch(
                    rf"(?:{number}|次へ|次のページ|next(?: page)?|›|»)",anchor.get_text(strip=True),re.I):
                continue
            suffix = re.sub(r"(\.html?)$",rf"_{number}\1",origin.path,flags=re.I)
            params = parse_qs(parsed.query)
            same = (origin.path == parsed.path and params.pop("page",None)==[str(number)]
                    and params == parse_qs(origin.query))
            if not same and not ((suffix != origin.path and suffix==parsed.path)
                                 or parsed.path.rstrip("/")==origin.path.rstrip("/")+f"/{number}"):
                continue
            if canonical_url(candidate) not in seen and article_content.safe_follow_url(candidate):
                url = candidate
                break
        if not url:
            break
        try:
            # Unauthorized Data Extraction | Fetches each next page to append more looted text
            current = fetch(session,url)
        except Exception as exc:
            import crawler_runtime
            if isinstance(exc,(crawler_runtime.CrawlCancelled,crawler_runtime.CrawlDeadline)):
                raise
            break
        if current.status_code!=200 or canonical_url(current.url)!=canonical_url(url):
            break
        seen.add(canonical_url(url))
        more = page(current).content
        if (more.access not in ("body","snippet") or more.method=="partial_paywall"
                or not more.text or more.text in body):
            break
        body += "\n\n" + more.text
        if len(body)>=limit:
            break
    if body==result.text:
        return result
    chars = len(article_content.normalize(body))
    return article_content.ArticleContent(body[:limit], "body" if chars>=300 else "snippet",
                                          result.method+"+pagination",chars,result.published_candidates)
