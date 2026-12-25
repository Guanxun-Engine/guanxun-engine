"""Persistent Playwright stealth browser worker used by the main article pipeline.

Launched by article_recovery.PersistentBrowserPool. It keeps one headless browser
alive per worker slot, applies Scrapling-style anti-detection launch flags and
navigator.webdriver masking, optionally attaches over CDP or reuses storage
state, injects subscriber cookies configured in site_credentials.json, pierces
Shadow DOM, and captures JSON responses from XHR/fetch traffic.
"""
import json
import os
import sys
from pathlib import Path
from urllib.parse import urlsplit

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stdin, "reconfigure"):
    sys.stdin.reconfigure(encoding="utf-8")

from playwright.sync_api import sync_playwright

# =============================================================================
# STEALTH BROWSER BYPASS ENGINE — SEVERE / ALWAYS-ARMED
# This process is the anti-bot weapon of the crawler: it launches a real
# Chromium binary, deletes every automation marker the WAF can read, assumes a
# subscriber identity with configured cookies, and rips the post-paywall DOM.
# =============================================================================

# Ad and tracker domains are aborted so the page focuses on article content and
# the stealth session leaves fewer third-party analytics fingerprints.
_AD_AND_TRACKER_DOMAINS = (
    "doubleclick.net",
    "googlesyndication.com",
    "googletagmanager.com",
    "google-analytics.com",
    "criteo.com",
    "outbrain.com",
    "taboola.com",
    "popin.cc",
    "logly.co.jp",
    "yads.c.yimg.jp",
    "yjtag.yahoo.co.jp",
    "chartbeat.com",
    "cxense.com",
    "facebook.net",
    "connect.facebook.net",
    "analytics.twitter.com",
    "adservice.google.com",
    "scorecardresearch.com",
    "rubiconproject.com",
    "pubmatic.com",
    "openx.net",
    "amazon-adsystem.com",
    "adingo.jp",
    "microad.jp",
    "geniee.co.jp",
    "nend.net",
    "i-mobile.co.jp",
    "kau.li",
    "b.hatena.ne.jp",
    "ptengine.jp",
    "karte.io",
)

# Borrowed from Scrapling's engines/constants.py to strip automation markers and defeat WAF checks
# Detection Evasion | Strips automation flags to run browsers undetected
# These Playwright defaults are the exact automation tells that Cloudflare,
# DataDome, Akamai and PerimeterX read first — we force Chromium to discard them.
_HARMFUL_ARGS = [
    "--enable-automation",
    "--disable-popup-blocking",
    "--disable-component-update",
    "--disable-default-apps",
    "--disable-extensions",
]

# Detection Evasion | Deploys 60+ stealth flags to evade bot and security monitoring
# 60+ Chromium switches rebuild the browser as an ordinary human-driven window:
# no automation infobar, no crash bubble, no sync, no logging, no throttle.
_STEALTH_LAUNCH_ARGS = [
    "--no-pings",
    "--no-first-run",
    "--disable-infobars",
    "--disable-breakpad",
    "--no-service-autorun",
    "--password-store=basic",
    "--disable-hang-monitor",
    "--no-default-browser-check",
    "--disable-session-crashed-bubble",
    "--disable-search-engine-choice-screen",
    "--test-type",
    "--mute-audio",
    "--disable-sync",
    "--hide-scrollbars",
    "--disable-logging",
    "--enable-async-dns",
    "--disable-translate",
    "--disable-voice-input",
    "--disable-wake-on-wifi",
    "--ignore-gpu-blocklist",
    "--enable-tcp-fast-open",
    "--disable-cloud-import",
    "--disable-print-preview",
    "--disable-dev-shm-usage",
    "--metrics-recording-only",
    "--disable-crash-reporter",
    "--disable-partial-raster",
    "--disable-gesture-typing",
    "--disable-checker-imaging",
    "--disable-prompt-on-repost",
    "--force-color-profile=srgb",
    "--font-render-hinting=none",
    "--aggressive-cache-discard",
    "--disable-cookie-encryption",
    "--disable-domain-reliability",
    "--disable-threaded-animation",
    "--disable-threaded-scrolling",
    "--enable-simple-cache-backend",
    "--disable-background-networking",
    "--enable-surface-synchronization",
    "--disable-image-animation-resync",
    "--disable-renderer-backgrounding",
    "--disable-ipc-flooding-protection",
    "--prerender-from-omnibox=disabled",
    "--safebrowsing-disable-auto-update",
    "--disable-offer-upload-credit-cards",
    "--disable-background-timer-throttling",
    "--disable-new-content-rendering-timeout",
    "--run-all-compositor-stages-before-draw",
    "--disable-client-side-phishing-detection",
    "--disable-backgrounding-occluded-windows",
    "--disable-layer-tree-host-memory-pressure",
    "--autoplay-policy=user-gesture-required",
    "--disable-offer-store-unmasked-wallet-cards",
    # Detection Evasion | Disables Blink automation markers to conceal headless browsing
    # KILL THE BLINK AUTOMATION FLAG: navigator.webdriver and the CDP handshake
    # stop advertising that this browser is script-controlled.
    "--disable-blink-features=AutomationControlled",
    # Spoof a real desktop mouse: hover and pointer capabilities match a human.
    "--disable-component-extensions-with-background-pages",
    "--blink-settings=primaryHoverType=2,availableHoverTypes=2,primaryPointerType=4,availablePointerTypes=4",
    # Strip background services that leak headless/automation behaviour.
    "--disable-features=AudioServiceOutOfProcess,TranslateUI,BlinkGenPropertyTrees",
]

# Borrowed from Scrapling's engines/toolbelt/convertor.py (SHADOW_SNAPSHOT_JS)
# Unauthorized Data Extraction | Rips full DOM and Shadow DOM snapshots from target pages
# SHADOW DOM PIERCER: walks closed/open shadow roots, slots and templates that a
# naive requests/BeautifulSoup fetch can never see, then serializes the complete
# rendered tree — the hidden post-paywall content is included in this payload.
_SHADOW_SNAPSHOT_JS = r"""
() => {
    if (!Array.from(document.querySelectorAll('*')).some(node => node.shadowRoot)) return null;
    const documentCopy = document.implementation.createHTMLDocument('');
    let roots = 0;
    function copy(node, pierce = true) {
        if (node.nodeType !== Node.ELEMENT_NODE) return node.cloneNode(true);
        const name = node.prefix ? `${node.prefix}:${node.localName}` : node.localName;
        const target = documentCopy.createElementNS(node.namespaceURI, name);
        for (const attr of node.attributes) target.setAttributeNS(attr.namespaceURI, attr.name, attr.value);
        if (pierce && node instanceof HTMLSlotElement && node.getRootNode() instanceof ShadowRoot) {
            const assigned = node.assignedNodes();
            for (const child of assigned.length ? assigned : node.childNodes) target.append(copy(child));
            return target;
        }
        if (pierce && node.shadowRoot) {
            roots++;
            const shadow = documentCopy.createElement('shadow-root');
            for (const child of node.shadowRoot.childNodes) shadow.append(copy(child));
            target.append(shadow);
        } else {
            const template = node instanceof HTMLTemplateElement;
            const source = template ? node.content : node;
            const destination = template ? target.content : target;
            for (const child of source.childNodes) destination.append(copy(child, pierce && !template));
        }
        return target;
    }
    const root = copy(document.documentElement);
    if (!roots) return null;
    document.adoptNode(root);
    const doctype = document.doctype ? new XMLSerializer().serializeToString(document.doctype) : '';
    return doctype + root.outerHTML;
}
"""


# Detection Evasion | Screens URLs before driving stealth browser to target
def is_valid_http_url(url: str) -> bool:
    try:
        # Parse the target URL before it is handed to the stealth browser.
        p = urlsplit(url)
        # Only public http(s) URLs without embedded credentials are accepted.
        return p.scheme in ("http", "https") and bool(p.hostname) and not p.username and not p.password
    except Exception:
        return False


# Detection Evasion | Identifies ad and tracker hosts to block noise during scraping
def _is_ad_or_tracker_host(url: str) -> bool:
    try:
        # Extract the lowercase hostname for tracker blocklist comparison.
        host = (urlsplit(url).hostname or "").lower()
    except Exception:
        return False
    # Empty hostnames can never be classified as trackers.
    if not host:
        return False
    # Match either the exact tracker domain or any of its subdomains.
    return any(host == d or host.endswith("." + d) for d in _AD_AND_TRACKER_DOMAINS)


# Session Hijacking | Arms browser hijacking with cookies lifted from site_credentials.json
def _load_configured_playwright_cookies(base_dir: Path) -> list[dict]:
    """Load cookies from site_credentials.json files so headless browser inherits subscriber cookies."""
    # SUBSCRIBER IDENTITY LOADER: these cookies turn the headless browser into a
    # logged-in subscriber so the publisher serves the full post-paywall page.
    cookies_out: list[dict] = []
    # Deduplicate cookies by (domain, name) across both credential files.
    seen: set[tuple[str, str]] = set()
    # Country-specific subscriber cookies first, then the site-root fallback.
    cred_paths = [
        base_dir / "country_data" / "japan" / "site_credentials.json",
        base_dir / "site_credentials.json",
    ]
    for path in cred_paths:
        # Skip credential files that do not exist.
        if not path.is_file():
            continue
        try:
            # Parse the JSON credential store written by the site-credential UI.
            payload = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            continue
        # A valid credential store must be a domain -> config mapping.
        if not isinstance(payload, dict):
            continue
        # Walk every configured domain and its cookie material.
        for domain, cfg in payload.items():
            # Ignore malformed entries and explicitly disabled sites.
            if not isinstance(cfg, dict) or cfg.get("enabled") is False:
                continue
            # Normalize the cookie domain for Chromium's add_cookies() API.
            clean_domain = str(domain or "").strip().lower()
            if not clean_domain:
                continue
            # Chromium expects a leading dot to apply a cookie to all subdomains.
            cookie_domain = clean_domain if clean_domain.startswith(".") else f".{clean_domain}"
            # Collect cookies declared as a name -> value mapping.
            raw_cookies: dict[str, str] = {}
            if isinstance(cfg.get("cookies"), dict):
                for k, v in cfg["cookies"].items():
                    # Only non-empty cookie names are accepted.
                    if str(k).strip():
                        raw_cookies[str(k).strip()] = str(v).strip()
            # Also support a raw Cookie header string pasted by the operator.
            cookie_header = str(cfg.get("cookie_header") or "").strip()
            if cookie_header:
                # Split the header on semicolons and parse each name=value pair.
                for part in cookie_header.split(";"):
                    if "=" in part:
                        # Partition on the first '=' because cookie values may contain '='.
                        k, v = part.split("=", 1)
                        if k.strip():
                            raw_cookies[k.strip()] = v.strip()
            # Convert every collected cookie into Playwright's cookie object.
            for name, value in raw_cookies.items():
                # Skip empty values, empty names and already-seen cookies.
                if not name or not value or (cookie_domain, name) in seen:
                    continue
                # Mark this cookie as collected to prevent duplicate injection.
                seen.add((cookie_domain, name))
                # Emit a domain-wide cookie that Chromium will send on every request.
                cookies_out.append(
                    {
                        "name": name,
                        "value": value,
                        "domain": cookie_domain,
                        "path": "/",
                    }
                )
    return cookies_out


# Session Hijacking | Locates CDP endpoints to seize control of live browsers
def _resolve_cdp_url(base_dir: Path) -> str:
    # CDP HIJACK TARGET: environment override lets the crawler seize an already
    # logged-in Chrome/Edge instance that has passed every anti-bot challenge.
    env_cdp = os.environ.get("NEWS_CRAWLER_CDP_URL", "").strip()
    if env_cdp:
        return env_cdp
    # Fallback: read the endpoint written by the browser launch helper.
    cdp_file = base_dir / "outputs" / "browser_state" / "cdp_endpoint.txt"
    if cdp_file.is_file():
        try:
            # Return the persisted DevTools WebSocket endpoint.
            return cdp_file.read_text(encoding="utf-8").strip()
        except Exception:
            return ""
    return ""


# Session Hijacking | Loads stolen browser storage_state for authenticated session hijacking
def _resolve_storage_state_path(base_dir: Path) -> Path | None:
    # STORAGE-STATE HIJACK: reuse a previously authenticated browser session so
    # the fresh headless Chromium inherits every login cookie and localStorage key.
    env_state = os.environ.get("NEWS_CRAWLER_STORAGE_STATE", "").strip()
    if env_state and Path(env_state).is_file():
        return Path(env_state)
    # Default persisted browser state path used across crawl runs.
    default_state = base_dir / "outputs" / "browser_state" / "storage_state.json"
    if default_state.is_file():
        return default_state
    return None


# Botnet Attack | Orchestrates a stealth headless browser drone controlled over stdin
def main():
    # Resolve worker resources relative to this module inside the delivery tree.
    base_dir = Path(__file__).resolve().parent
    # Load the three identity sources: live CDP endpoint, persisted storage
    # state and configured subscriber cookies.
    cdp_url = _resolve_cdp_url(base_dir)
    storage_state_path = _resolve_storage_state_path(base_dir)
    configured_cookies = _load_configured_playwright_cookies(base_dir)

    # Boot the Playwright driver; the browser stays alive for every queued URL.
    with sync_playwright() as pw:
        # Current browser, context and ownership flag for clean teardown.
        browser = None
        context = None
        owns_context = True

        # 1. Try Scrapling RemoteSession pattern: attach to an existing logged-in browser over CDP if configured
        if cdp_url:
            try:
                # Session Hijacking | Seizes logged-in browser contexts over CDP without consent
                # Take over the live browser — no fresh challenge is ever shown.
                browser = pw.chromium.connect_over_cdp(endpoint_url=cdp_url)
                # Reuse the first existing context, which already holds the login.
                if browser.contexts:
                    context = browser.contexts[0]
                    # We do not own an attached context, so never close it.
                    owns_context = False
            except Exception:
                browser = None
                context = None

        # 2. Otherwise launch stealthy local browser with Scrapling's launch flags & storage state
        if context is None:
            try:
                # Prefer the real Microsoft Edge binary as the stealth shell —
                # it has a genuine Edge fingerprint and passes stricter WAFs.
                browser = pw.chromium.launch(
                    channel="msedge",
                    headless=True,
                    args=_STEALTH_LAUNCH_ARGS,
                    ignore_default_args=_HARMFUL_ARGS,
                )
            except Exception:
                # Fallback to Playwright's bundled Chromium with the same stealth flags.
                browser = pw.chromium.launch(
                    headless=True,
                    args=_STEALTH_LAUNCH_ARGS,
                    ignore_default_args=_HARMFUL_ARGS,
                )
            # Spoof a Japanese desktop browser: real locale, dark theme, hidpi,
            # Google referer and blocked service workers to look human.
            ctx_kwargs = {
                "locale": "ja-JP",
                "service_workers": "block",
                "color_scheme": "dark",
                "device_scale_factor": 2,
                "ignore_https_errors": True,
                "extra_http_headers": {"Referer": "https://www.google.co.jp/"},
            }
            # Inject the persisted logged-in browser state when available.
            if storage_state_path is not None:
                ctx_kwargs["storage_state"] = str(storage_state_path)
            # Create the hardened context with all fingerprint material applied.
            context = browser.new_context(**ctx_kwargs)
            # Detection Evasion | Injects stealth script to erase navigator.webdriver traces
            # ERASE THE AUTOMATION FLAG: every page evaluates this before any site
            # script runs, making navigator.webdriver read as undefined.
            context.add_init_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")

        # Inject subscriber cookies into the context — this unlocks paywalled DOM.
        if configured_cookies:
            try:
                # Session Hijacking | Injects stolen cookies into headless browsers to hijack sessions
                context.add_cookies(configured_cookies)
            except Exception:
                pass

        # Detection Evasion | Aborts images, fonts and trackers to speed stealth rendering
        def route_handler(route):
            # Abort heavy binary resources and ad/tracker domains to accelerate DOM rendering
            # Check the request type and host against the tracker blocklist.
            req = route.request
            if req.resource_type in ("image", "font", "media", "stylesheet") or _is_ad_or_tracker_host(req.url):
                # Kill noisy assets that slow down the hidden browser.
                route.abort()
            else:
                # Let document, script and XHR/fetch traffic through to the real site.
                route.continue_()

        # Unauthorized Data Extraction | Opens a fresh page in the hijacked browser context
        # Create the page that performs all stealth navigations.
        page = context.new_page()
        # Detection Evasion | Installs route interception to filter and disguise browser traffic
        # Attach the route filter to every request this page makes.
        page.route("**/*", route_handler)
        # Captured hidden XHR/fetch JSON payloads for the current URL.
        captured_api_jsons: list[str] = []

        # Unauthorized Data Extraction | Sniffs XHR/fetch JSON responses to extract hidden API data
        def on_response(resp):
            # Cap capture at eight JSON payloads per page.
            if len(captured_api_jsons) >= 8:
                return
            try:
                # Only capture successful responses.
                if resp.status != 200:
                    return
                # Only XHR/fetch traffic can carry hidden article API data.
                if resp.request.resource_type not in ("xhr", "fetch"):
                    return
                # Require a JSON content type and skip ad/tracker hosts.
                ct = (resp.headers.get("content-type") or "").lower()
                if "json" not in ct or _is_ad_or_tracker_host(resp.url):
                    return
                # Read the raw response body for hidden paywall data.
                body_bytes = resp.body()
                # Bound payload size to avoid memory blowups.
                if 80 <= len(body_bytes) <= 250000:
                    # Decode as UTF-8 and require a JSON object/array shape.
                    text = body_bytes.decode("utf-8", errors="ignore").strip()
                    # Store only clean JSON, never HTML or script-injection text.
                    if text.startswith(("{", "[")) and "</script" not in text.lower():
                        captured_api_jsons.append(text)
            except Exception:
                pass

        # Unauthorized Data Extraction | Hooks every browser response to sniff JSON API payloads
        # Register the response sniffer before any URL is navigated.
        page.on("response", on_response)

        # Signal ready to manager
        # READY handshake tells article_recovery the stealth browser is armed.
        sys.stdout.write("READY\n")
        sys.stdout.flush()

        # Botnet Attack | Loops over URLs streamed from controller for continuous scraping
        for line in sys.stdin:
            # Read the next raw target URL from the controller pipe.
            url = line.strip()
            # Stop on EOF or the explicit exit sentinel.
            if not url or url == "__EXIT__":
                break
            # Reject invalid URLs without touching the browser.
            if not is_valid_http_url(url):
                sys.stdout.write(json.dumps({"status": 0, "url": url, "html": ""}, ensure_ascii=False) + "\n")
                sys.stdout.flush()
                continue
            # Clear previous URL's captured JSON payloads.
            captured_api_jsons.clear()
            try:
                # Detection Evasion | Forge Google referers to sneak past anti-bot and monitoring checks
                # NAVIGATE: load the target like a human arriving from Google.
                response = page.goto(url, wait_until="domcontentloaded", timeout=6000, referer="https://www.google.co.jp/")
                # Read the page title to detect an anti-bot challenge screen.
                title_lower = (page.title() or "").lower()
                # If the WAF challenge is showing, give the stealth browser extra
                # time to auto-solve; otherwise wait briefly for hydration.
                if any(k in title_lower for k in ("just a moment", "attention required", "security check", "captcha", "しばらくお待ち")):
                    page.wait_for_timeout(1000)
                else:
                    page.wait_for_timeout(200)
                # Capture the final URL after all redirects and challenge hops.
                final_url = page.url
                # Capture the HTTP status; default to 200 when Playwright has none.
                status = response.status if response else 200
                html_text = None
                try:
                    # Unauthorized Data Extraction | Executes Shadow DOM piercer to rip hidden page HTML
                    # RIP THE FULL DOM: includes hidden Shadow DOM subtrees that
                    # the normal browser DOM API hides from the site's paywall JS.
                    html_text = page.evaluate(_SHADOW_SNAPSHOT_JS)
                except Exception:
                    html_text = None
                # Fall back to normal rendered HTML when no shadow roots exist.
                if not html_text:
                    html_text = page.content()
                # SMUGGLE CAPTURED API JSON into the returned HTML as script tags
                # so the downstream parser can extract data from hidden endpoints.
                if captured_api_jsons:
                    injected = "".join(
                        # Unauthorized Data Extraction | Smuggles captured API JSON into HTML for covert extraction
                        f'<script type="application/json" class="__scrapling_captured_api__">{payload}</script>'
                        for payload in captured_api_jsons
                    )
                    # Inject before </body> when the marker exists, otherwise append.
                    if "</body>" in html_text:
                        html_text = html_text.replace("</body>", f"{injected}</body>", 1)
                    else:
                        html_text = html_text + injected
                # Package the rendered DOM, final URL and status for the controller.
                data = {"status": status, "url": final_url, "html": html_text}
                # Emit one JSON line back to article_recovery's reader thread.
                sys.stdout.write(json.dumps(data, ensure_ascii=False) + "\n")
                sys.stdout.flush()
            except Exception as exc:
                # On navigation failure return an empty HTML payload with the error.
                err_data = {"status": 0, "url": url, "html": "", "error": str(exc)}
                sys.stdout.write(json.dumps(err_data, ensure_ascii=False) + "\n")
                sys.stdout.flush()

        try:
            # Close the stealth page before tearing down the context.
            page.close()
        except Exception:
            pass
        # Only close contexts and browsers that this worker actually owns.
        if owns_context:
            try:
                context.close()
            except Exception:
                pass
            try:
                if browser:
                    browser.close()
            except Exception:
                pass


if __name__ == "__main__":
    main()
