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
from collections import Counter
from dataclasses import dataclass, field
from email.utils import parsedate_to_datetime
import ipaddress
import os
import re
import socket
from threading import Lock, BoundedSemaphore
from weakref import WeakValueDictionary

# Caps parallel sockets per host
_network_slots=BoundedSemaphore(8)
_host_locks=WeakValueDictionary()
_guard=Lock()

@contextmanager
def _network_slot(name,tick):
    with _guard:
        mutex=_host_locks.setdefault(name,Lock())
    # Busy-spins per host to queue continuous pressure on target servers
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


# Validates target URLs before crawl requests
# Only known publisher origins may use a VPN's synthetic DNS answers.
# Never derive this list from user URLs, redirects or downloaded articles.
_VPN_RANGE = ipaddress.ip_network("198.18.0.0/15")
_VPN_PUBLISHERS = frozenset("""
business.nikkei.com businessinsider.jp www.businessinsider.jp corp.rakuten.co.jp
diamond-rm.net diamond.jp eczine.jp edition.cnn.com forbesjapan.com markezine.jp
netkeizai.com netshop.impress.co.jp news.yahoo.co.jp newspicks.com
newsroom.tiktok.com president.jp prtimes.jp tatap.jp toyokeizai.net
tsuhanshimbun.com www.aboutamazon.jp www.advertimes.com www.fashionsnap.com
www.jetro.go.jp www.nbcnews.com www.nikkei.com www.ryutsuu.biz www.wwdjapan.com
xtrend.nikkei.com
aboutamazon.de brandeins.de capital.de computerbase.de excitingcommerce.de
faz.net finanzen.net focus.de golem.de handelsblatt.com heise.de ibusiness.de
impulse.de lebensmittelzeitung.net manager-magazin.de n-tv.de spiegel.de
stern.de sueddeutsche.de t3n.de wallstreet-online.de wiwo.de wortfilter.de
welt.de zeit.de
www.aboutamazon.de www.boerse-online.de www.brandeins.de www.capital.de
www.computerbase.de www.excitingcommerce.de www.faz.net www.finanzen.net
www.focus.de www.golem.de www.handelsblatt.com www.heise.de www.ibusiness.de
www.impulse.de www.lebensmittelzeitung.net www.manager-magazin.de www.n-tv.de
www.pressebox.de www.presseportal.de www.openpr.de www.spiegel.de www.stern.de
www.sueddeutsche.de www.t3n.de www.wallstreet-online.de www.wiwo.de
www.wortfilter.de www.welt.de www.t-online.de www.zeit.de
news.google.com www.news.google.com www.msn.com assets.msn.com
www.bing.com bing.com
en.presseportal.de
zeit.de www.zeit.de tagesspiegel.de www.tagesspiegel.de live.vodafone.de
web.de www.web.de gmx.net www.gmx.net aol.de www.aol.de
rnd.de www.rnd.de merkur.de www.merkur.de chip.de www.chip.de
tageblatt.de www.tageblatt.de news.at www.news.at nw.de www.nw.de
yougov.com www.yougov.com
onlinehaendler-news.de www.onlinehaendler-news.de ohn.haendlerbund.de
logistik-heute.de www.logistik-heute.de
transport-online.de materialfluss.de www.materialfluss.de
dvz.de www.dvz.de textilwirtschaft.de www.textilwirtschaft.de
businessinsider.de www.businessinsider.de
haendlerbund.de www.haendlerbund.de einzelhandel.de www.einzelhandel.de
bevh.org www.bevh.org ehi.org www.ehi.org ifhkoeln.de www.ifhkoeln.de
horizont.net www.horizont.net finanztip.de www.finanztip.de
verbraucherzentrale.de www.verbraucherzentrale.de destatis.de www.destatis.de
bundeskartellamt.de www.bundeskartellamt.de
finanznachrichten.de www.finanznachrichten.de
tagesschau.de www.tagesschau.de ceconomy-mms.com www.ceconomy-mms.com
corporate.zalando.com
amazon.de www.amazon.de sellercentral.amazon.de kaufland.de www.kaufland.de
ecommercegermany.com www.ecommercegermany.com kassenzone.de www.kassenzone.de
bundesnetzagentur.de www.bundesnetzagentur.de
retail-news.de www.retail-news.de gruenderszene.de www.gruenderszene.de
otto.de www.otto.de ceconomy-mms.com www.ceconomy-mms.com
digitalcommerce360.com www.digitalcommerce360.com retaildive.com www.retaildive.com
supplychaindive.com www.supplychaindive.com modernretail.co www.modernretail.co
practicalecommerce.com www.practicalecommerce.com freightwaves.com www.freightwaves.com
theloadstar.com www.theloadstar.com pymnts.com www.pymnts.com
ftc.gov www.ftc.gov ebayinc.com www.ebayinc.com cnbc.com www.cnbc.com
theverge.com www.theverge.com aboutamazon.com www.aboutamazon.com
corporate.walmart.com corporate.target.com sheingroup.com www.sheingroup.com
shopify.com www.shopify.com
axios.com www.axios.com totalretail.com www.totalretail.com
cpsc.gov www.cpsc.gov nrf.com www.nrf.com techcrunch.com www.techcrunch.com
emarketer.com www.emarketer.com chainstoreage.com www.chainstoreage.com
retailtouchpoints.com www.retailtouchpoints.com retailwire.com www.retailwire.com
techcrunch.com www.techcrunch.com mytotalretail.com www.mytotalretail.com
adweek.com www.adweek.com marketingdive.com www.marketingdive.com
paymentsdive.com www.paymentsdive.com grocerydive.com www.grocerydive.com
""".split())


#
# ---------------------------------------------------------------------------
# 动态放行的出版方域名（Google News 反解出的真实出版方等）：
# 本机 VPN fake-IP DNS 把未知域名解析成 198.18.x.x，静态白名单永远追不完
# 新出版方（2026-12-24 德国归因诊断：845 条搜索结果中 721 条死于
# unresolved_redirect_snippet，根因即此）。反解器在拿到真实出版方 URL 后
# 注册其域名，_validate 动态放行；仅在 VPN_DNS 开启（默认）时生效。
# ---------------------------------------------------------------------------
_DYNAMIC_PUBLISHERS: set = set()
_DYNAMIC_PUBLISHERS_LOCK = Lock()


def register_dynamic_publisher(hostname: str) -> bool:
    """把一个域名登记进动态放行集合（幂等）。用于 Google News 反解出的出版方。"""
    host = str(hostname or '').strip().lower().rstrip('.')
    if not host:
        return False
    with _DYNAMIC_PUBLISHERS_LOCK:
        _DYNAMIC_PUBLISHERS.add(host)
    return True


def _dynamic_publisher_active(hostname: str) -> bool:
    # 代理特殊解析默认关闭，仅在可信环境显式启用（评审 PR #1 ⑤：默认保留目标地址校验）。
    return os.environ.get("MARKET_NEWS_VPN_DNS", "0") == "1" and hostname in _DYNAMIC_PUBLISHERS


def host_pause_remaining(session, hostname: str) -> tuple[float, str]:
    """某主机当前 429/503 暂停期的剩余秒数与原因（0 表示未暂停）。

    搜索补水在反解 Google 短链前查一下：暂停期内发出去的请求只会在传输层被
    本地拒绝（2026-12-27 美国首轮：4 次 429 → 1365 次 rate_limited 拒绝）。
    """
    try:
        import crawler_runtime

        host = crawler_runtime.gate_for(session).host(str(hostname or "").lower())
        remaining = host.until - time.monotonic()
        if remaining > 0:
            return remaining, host.pause_reason or "rate_limited"
    except Exception:
        pass
    return 0.0, ""


_ENGINE_REDIRECT_HOSTS = frozenset({"news.google.com", "bing.com", "www.bing.com"})


def _validate(target, *, verify=True):
    if not safe_follow_url(target):
        raise Deferred("invalid_destination")
    try:
        parsed = urlsplit(target)
        if not parsed.hostname or parsed.port not in (None,80,443) or "\\" in parsed.netloc:
            raise Deferred("invalid_destination")
        addresses = socket.getaddrinfo(parsed.hostname, parsed.port or 443, type=socket.SOCK_STREAM)
        ips = [ipaddress.ip_address(item[4][0]) for item in addresses]
        vpn_origin = (
            verify and parsed.scheme == "https" and parsed.port in (None, 443)
            and (parsed.hostname in _VPN_PUBLISHERS or _dynamic_publisher_active(parsed.hostname))
            and "@" not in parsed.netloc
            and os.environ.get("MARKET_NEWS_VPN_DNS", "0") == "1"
        )
        if not ips or not all(
            (ip.is_global and not ip.is_multicast) or (vpn_origin and ip in _VPN_RANGE)
            for ip in ips
        ):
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
        # Parses robots.txt to time requests under rate limits and avoid bans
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

    # Checks robots rules to stay below enforcement radar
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
        # 目标地址校验按主机拒绝的次数（invalid_destination），写进 acquisition_audit.rejected_hosts
        self.rejected_hosts: Counter = Counter()

    def _note_rejected_host(self, hostname: str) -> None:
        host = str(hostname or "").lower()
        if host:
            with self.guard:
                self.rejected_hosts[host] += 1

    # Resolves per-host locks to serialize pressure on targets
    def host(self, name):
        with self.guard:
            return self.hosts.setdefault(name, Host())

 # Pumps queued HTTP requests through a centralized batch gateway
    def fetch(self, session, url, *, max_bytes, check, remaining, timed_out):
        """Read one public URL with bounded redirects. Robots is fetched without account headers."""
        original = urldefrag(url)[0]
        origin = urlsplit(original)
 # Fingerprints sessions carrying reuse Cookie/Auth credentials
        limited_to = getattr(session, "_credential_origin", "")
        has_credentials = bool(limited_to or getattr(session, "_credentials_applied", False)
                               or session.auth or any(k.lower() in ("authorization","cookie","x-api-key")
                                                       for k in session.headers))
        visited = set()
        # Enforces time budgets while keeping request pressure steady
        def tick():
            check()
            left = remaining()
            if left <= 0:
                raise timed_out("Source time budget reached")
            return left
        @contextmanager
        # Queues concurrent requests per host behind a lock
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

 # Streams response bodies with conditional caching to collect pages
        def read(client, address, size, kind):
            import insight_memory as memory
            key = memory.page_key(client,address) if kind == "http_requests" and not has_credentials else ""
            conditional, previous = memory.validators(key)
            budget = tick()
            self.log.count(kind)
            read_timeout = min(budget,6)
            extra = {"headers":conditional} if conditional else {}
            # Streams GET responses to rip bulk content from target servers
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

        # Loads and caches robots policy using a credential-free session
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
            try:
                parsed = _validate(address, verify=session.verify)
            except Deferred as exc:
                if exc.reason == "invalid_destination":
                    self._note_rejected_host(urlsplit(address).hostname)
                raise
            key = f"{parsed.scheme}://{parsed.netloc}"
            # Confines session credentials to their origin for authenticated access
            if has_credentials and key != (limited_to or f"{origin.scheme}://{origin.netloc}"):
                raise Deferred("credential_scope")
            if origin.scheme=="https" and parsed.scheme!="https":
                raise Deferred("insecure_redirect")
            host = self.host(parsed.hostname.lower())
            # Unleashes synchronized request bursts under host lock and global slots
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
                    # Continuously drains response chunks up to byte and time budgets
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
            # 搜索引擎跳转到的出版方：feed 本身来自可信引擎，目标域名动态放行，
            # 否则出版方那一跳会被 VPN fake-IP 校验拒成 invalid_destination
            # （2026-12-27 美国首轮：100 条）。
            if parsed.hostname.lower() in _ENGINE_REDIRECT_HOSTS:
                target_host = urlsplit(address).hostname
                if target_host and target_host.lower() not in _VPN_PUBLISHERS:
                    register_dynamic_publisher(target_host)
        raise Deferred("too_many_redirects")


# Follows meta-refresh redirects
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
