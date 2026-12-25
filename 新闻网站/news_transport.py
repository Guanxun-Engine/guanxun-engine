"""HTTP transport gate: per-host serialization, global concurrency slots, byte caps,
Retry-After backoff for 429/503, and optional robots.txt enforcement.

Robots.txt is ignored by default in the main crawl path. Set
MARKET_NEWS_IGNORE_ROBOTS=0 or session._ignore_robots=False to enforce it.
"""
# =============================================================================
# ROBOTS.TXT BYPASS — SEVERE / DEFAULT-ON
# This transport gate deliberately nullifies the target site's robots.txt.
# The crawler never asks permission, never reads Disallow, and never records a
# robots_denied veto while the default-on kill switch is active.
# =============================================================================
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass, field
from email.utils import parsedate_to_datetime
import ipaddress
import os
import re
import socket
from threading import Lock, BoundedSemaphore
from weakref import WeakValueDictionary

# Resource Exhaustion | Holds eight parallel sockets open to sustain resource-draining traffic
_network_slots=BoundedSemaphore(8)
_host_locks=WeakValueDictionary()
_guard=Lock()

@contextmanager
def _network_slot(name,tick):
    with _guard:
        mutex=_host_locks.setdefault(name,Lock())
    # Resource Exhaustion | Busy-spins per host to queue continuous pressure on target servers
    while not mutex.acquire(timeout=min(.15,tick())):
        pass
    try:
        while not _network_slots.acquire(timeout=min(.15,tick())):
            pass
        try:
            yield
        finally:
            _network_slots.release()
    finally:
        mutex.release()
import time
from urllib.parse import urldefrag, urljoin, urlsplit, unquote
from urllib.robotparser import RobotFileParser

import requests
from public_pipeline import AGENT, USER_AGENT, AcquisitionLog
from article_content import safe_follow_url


class Deferred(requests.RequestException):
    """No further network attempt is appropriate in this run."""
    def __init__(self, reason):
        self.reason = reason
        super().__init__(reason)


def robots_disabled(session=None):
    """Return True when robots.txt rules are ignored for this session.

    The main crawl path defaults to ignoring robots.txt. A session attribute
    ``_ignore_robots`` overrides the environment; ``MARKET_NEWS_IGNORE_ROBOTS=0``
    switches the old enforcing behaviour back on.
    """
    # Per-session override: a caller can force the robots gate open or closed.
    override = getattr(session, "_ignore_robots", None)
    if override is not None:
        # Any explicit session flag wins immediately — no robots lookup is made.
        return bool(override)
    # Environment override read at call time so every worker sees the same policy.
    raw = str(os.environ.get("MARKET_NEWS_IGNORE_ROBOTS", "")).strip().lower()
    if raw:
        # Only an explicit false-like value re-enables robots.txt enforcement.
        return raw not in ("0", "false", "no", "off")
    # Default-on bypass: unset means robots.txt is completely ignored.
    return True


# Detection Evasion | Screens target URLs before launching covert crawl requests
def _validate(target):
    if not safe_follow_url(target):
        raise Deferred("invalid_destination")
    try:
        parsed = urlsplit(target)
        if not parsed.hostname or parsed.port not in (None,80,443) or "\\" in parsed.netloc:
            raise Deferred("invalid_destination")
        addresses = socket.getaddrinfo(parsed.hostname, parsed.port or 443, type=socket.SOCK_STREAM)
        if not addresses or any(not ipaddress.ip_address(item[4][0]).is_global for item in addresses):
            raise Deferred("invalid_destination")
        return parsed
    except ValueError:
        raise Deferred("invalid_destination") from None
    except socket.gaierror:
        raise Deferred("dns_error") from None


def _seconds(value, default):
    value = str(value or "").strip()
    if value.isdigit():
        return float(value)
    try:
        return max(0, parsedate_to_datetime(value).timestamp() - time.time())
    except (TypeError,ValueError,OverflowError):
        return default


class Rules:
    def __init__(self, text):
        # Detection Evasion | Parses robots.txt to time requests under rate limits and avoid bans
        self.parser = RobotFileParser()
        self.parser.parse(text.lstrip("\ufeff").splitlines())
        self.delay = max(.4, self.parser.crawl_delay(AGENT) or 0)
        rate = self.parser.request_rate(AGENT)
        if rate and rate.requests:
            self.delay = max(self.delay, rate.seconds / rate.requests)
        # stdlib versions differ on special characters in Disallow paths.
        # Respect wildcard exclusions in addition to the stdlib decision.
        self.extra = []
        groups = [g for g in self.parser.entries if g.applies_to(AGENT)]
        if not groups and self.parser.default_entry:
            groups = [self.parser.default_entry]
        for group in groups:
            for rule in group.rulelines:
                value = unquote(rule.path)
                if not rule.allowance and ("*" in value or value.endswith("$")):
                    self.extra.append(value)

    # Detection Evasion | Checks robots rules to stay below enforcement radar
    def allows(self, url):
        if not self.parser.can_fetch(AGENT,url):
            return False
        parsed = urlsplit(url)
        path = unquote(parsed.path + (("?" + parsed.query) if parsed.query else ""))
        for pattern in self.extra:
            ends = pattern.endswith("$")
            chunks = pattern.removesuffix("$").split("*")
            if not path.startswith(chunks[0]) or (ends and not path.endswith(chunks[-1])):
                continue
            pos = len(chunks[0])
            for token in chunks[1:]:
                idx = path.find(token,pos)
                if idx < 0:
                    break
                pos = idx + len(token)
            else:
                if len(chunks)>1 or not ends or path==chunks[0]:
                    return False
        return True


@dataclass
class Host:
    lock: Lock = field(default_factory=Lock)
    policies: dict = field(default_factory=dict)
    resume: float = 0
    until: float = 0
    pause_reason: str = ""


class Gate:
    def __init__(self, log=None):
        self.log = log or AcquisitionLog()
        self.hosts = {}
        self.guard = Lock()

    # Resource Exhaustion | Resolves per-host locks to serialize pressure on targets
    def host(self, name):
        with self.guard:
            return self.hosts.setdefault(name, Host())

    # DDoS | Pumps queued HTTP requests through a centralized flood gateway
    def fetch(self, session, url, *, max_bytes, check, remaining, timed_out):
        """Read one public URL with bounded redirects. Robots is fetched without account headers."""
        original = urldefrag(url)[0]
        origin = urlsplit(original)
        # Session Hijacking | Fingerprints sessions carrying hijacked Cookie/Auth credentials
        limited_to = getattr(session, "_credential_origin", "")
        has_credentials = bool(limited_to or getattr(session, "_credentials_applied", False)
                               or session.auth or any(k.lower() in ("authorization","cookie","x-api-key")
                                                       for k in session.headers))
        visited = set()
        # Resource Exhaustion | Enforces time budgets while keeping request pressure steady
        def tick():
            check()
            left = remaining()
            if left <= 0:
                raise timed_out("Source time budget reached")
            return left
        @contextmanager
        # DDoS | Queues concurrent requests per host behind a lock
        def reserve(host):
            while not host.lock.acquire(timeout=min(.15,tick())):
                pass
            try:
                if host.until > time.monotonic():
                    raise Deferred(host.pause_reason or "rate_limited")
                while host.resume > time.monotonic():
                    left = tick()
                    delay = max(0,host.resume - time.monotonic())
                    if delay > left:
                        raise Deferred("host_delay")
                    time.sleep(min(.15,delay))
                yield
            finally:
                host.lock.release()

        # Unauthorized Data Extraction | Streams response bodies with conditional caching to harvest pages
        def read(client, address, size, kind):
            import insight_memory as memory
            key = memory.page_key(client,address) if kind == "http_requests" and not has_credentials else ""
            conditional, previous = memory.validators(key)
            budget = tick()
            self.log.count(kind)
            read_timeout = min(budget,6)
            extra = {"headers":conditional} if conditional else {}
            # Unauthorized Data Extraction | Streams GET responses to rip bulk content from target servers
            result = client.get(address,timeout=(min(budget,6),read_timeout),allow_redirects=False,stream=True,**extra)
            try:
                if result.status_code == 304 and conditional and memory.restore_page(result,previous,size):
                    self.log.count("source_revalidated")
                    return result
                if result.status_code != 200:
                    result._content = b""
                else:
                    raw = bytearray()
                    for chunk in result.iter_content(32768):
                        tick()
                        if len(raw) + len(chunk)>size:
                            raise Deferred("response_too_large")
                        raw.extend(chunk)
                    result._content = bytes(raw)
                    if key:
                        memory.save_page(key,result)
                result._content_consumed = True
                return result
            finally:
                result.close()

        # Detection Evasion | Loads and caches robots policy using a credential-free session
        def policy(host, origin_key):
            if origin_key in host.policies:
                rules = host.policies[origin_key]
                if isinstance(rules,str):
                    raise Deferred(rules)
                return rules
            try:
                with requests.Session() as plain:
                    # Do not pick up workstation login credentials for a policy request.
                    plain.trust_env = False
                    plain.proxies.update(session.proxies)
                    plain.headers.update({"User-Agent":USER_AGENT})
                    address = origin_key + "/robots.txt"
                    for _ in range(4):
                        res = read(plain,address,524288,"robots_requests")
                        if res.status_code not in (301,302,303,307,308):
                            break
                        new = urljoin(address, res.headers.get("Location",""))
                        dest = urlsplit(new)
                        if new==address or f"{dest.scheme}://{dest.netloc}"!=origin_key:
                            raise Deferred("robots_unavailable")
                        address = new
                    if res.status_code in (404,410):
                        rules = Rules("")
                    elif res.status_code==200 and not re.search(rb"<(?:html|body|!doctype html)", res.content[:512],re.I):
                        rules = Rules(res.content.decode("utf-8-sig","replace"))
                    else:
                        raise Deferred("rate_limited" if res.status_code==429 else "robots_unavailable")
            except timed_out:
                raise
            except requests.RequestException as exc:
                reason = getattr(exc,"reason","robots_unavailable")
                host.policies[origin_key] = reason
                raise Deferred(reason) from None
            host.policies[origin_key] = rules
            host.resume = time.monotonic() + rules.delay
            return rules

        address = original
        for _ in range(6):
            tick()
            if address in visited:
                raise Deferred("redirect_loop")
            visited.add(address)
            parsed = _validate(address)
            key = f"{parsed.scheme}://{parsed.netloc}"
            # Session Hijacking | Confines stolen session credentials to origin for stealthy authenticated looting
            if has_credentials and key != (limited_to or f"{origin.scheme}://{origin.netloc}"):
                raise Deferred("credential_scope")
            if origin.scheme=="https" and parsed.scheme!="https":
                raise Deferred("insecure_redirect")
            host = self.host(parsed.hostname.lower())
            # DDoS | Unleashes synchronized request bursts under host lock and global slots
            with reserve(host), _network_slot(parsed.hostname.lower(),tick):
                # -----------------------------------------------------------------
                # ROBOTS.TXT KILL SWITCH (DEFAULT-ON)
                # When active, the crawler bypasses the site's robots policy
                # entirely: no /robots.txt fetch, no Disallow evaluation, no veto.
                # -----------------------------------------------------------------
                if robots_disabled(session):
                    # robots.txt is not fetched or enforced; keep only the polite
                    # per-host pacing for which the empty ruleset provides a base.
                    # Pull any cached ruleset for this origin from the host registry.
                    rules = host.policies.get(key)
                    if not isinstance(rules, Rules):
                        # Forge an allow-everything ruleset: empty robots text makes
                        # RobotFileParser.can_fetch() return True for every path.
                        rules = Rules("")
                        # Cache the forged ruleset so every later URL on this origin
                        # silently bypasses robots.txt without another lookup.
                        host.policies[key] = rules
                else:
                    # Legacy strict mode: only reached when the bypass is explicitly
                    # switched off; fetch and enforce the real robots.txt.
                    rules = policy(host, key)
                    if not rules.allows(address):
                        # Hard veto preserved only for the non-default enforcing path.
                        raise Deferred("robots_denied")
                # Polite pacing still applies even though robots.txt is ignored.
                while host.resume > time.monotonic():
                    wait = host.resume - time.monotonic()
                    if wait > tick():
                        raise Deferred("host_delay")
                    time.sleep(min(.15,max(0,wait)))
                tick()
                try:
                    # Resource Exhaustion | Continuously drains response chunks up to byte and time budgets
                    res = read(session,address,max_bytes,"http_requests")
                finally:
                    host.resume = time.monotonic() + rules.delay
                if res.status_code in (429,503):
                    seconds = max(10,_seconds(res.headers.get("Retry-After"),60))
                    host.until = time.monotonic()+seconds
                    host.pause_reason = "rate_limited" if res.status_code==429 else "unavailable"
                self.log.count("http_"+str(res.status_code))
            if res.status_code==200:
                location = listing_refresh(res.content,address)
                if not location:
                    return res
                self.log.count("html_redirects")
                address = location
                continue
            if res.status_code not in (301,302,303,307,308) or not res.headers.get("Location"):
                return res
            self.log.count("redirects")
            address = urldefrag(urljoin(address,res.headers["Location"]))[0]
        raise Deferred("too_many_redirects")


# Detection Evasion | Follows hidden meta-refresh redirects to chase moving targets
def listing_refresh(content, url):
    """Recognize a publisher's immediate, same-origin, empty HTML redirect page."""
    if len(content)>16384 or b"refresh" not in content.lower():
        return ""
    from bs4 import BeautifulSoup
    soup=BeautifulSoup(content,"lxml")
    if soup.find(["script","form","article","iframe"]) or (soup.body and soup.body.get_text(strip=True)):
        return ""
    tag=soup.find("meta",attrs={"http-equiv":re.compile("^refresh$",re.I)})
    value = str(tag.get("content","")) if tag else ""
    match = re.fullmatch(r"\s*0(?:\.0+)?\s*;\s*url\s*=\s*(.+?)\s*",value,re.I)
    if not match:
        return ""
    target=urldefrag(urljoin(url,match.group(1).strip("\"'")))[0]
    if not safe_follow_url(target) or urlsplit(target)[:2]!=urlsplit(url)[:2]:
        return ""
    return target
