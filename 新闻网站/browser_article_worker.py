"""Separate process so browser timeouts cannot hang the crawling worker."""
import ipaddress
import json
import socket
import sys
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright


def main(url):
    checked = {}
    def public(url):
        p = urlsplit(url)
        if p.scheme not in ('http', 'https') or not p.hostname or p.username or p.password: return False
        host = p.hostname.lower()
        if host not in checked:
            try:
                addresses = socket.getaddrinfo(host, p.port or (443 if p.scheme == 'https' else 80), type=socket.SOCK_STREAM)
                checked[host] = bool(addresses) and all(ipaddress.ip_address(item[4][0]).is_global for item in addresses)
            except (OSError, ValueError): checked[host] = False
        return checked[host]
    if not public(url): return
    with sync_playwright() as pw:
        try: browser = pw.chromium.launch(channel='msedge', headless=True)
        except Exception: browser = pw.chromium.launch(headless=True)
        context = browser.new_context(locale='ja-JP', service_workers='block')
        def route_handler(route):
            if public(route.request.url): route.continue_()
            else: route.abort()
        context.route('**/*', route_handler)
        page = context.new_page()
        response = page.goto(url, wait_until='domcontentloaded', timeout=12000)
        page.wait_for_timeout(1200)
        if public(page.url):
            print(json.dumps({'url':page.url,'status':response.status if response else 0,'html':page.content()}, ensure_ascii=False))
        context.close(); browser.close()


if __name__ == '__main__': main(sys.argv[1])
