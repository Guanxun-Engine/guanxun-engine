"""Render scripts in an already permitted public HTML snapshot only.

This worker has no login state. Contexts are destroyed after each document.
The document and inline scripts can run, but external resources, API calls,
web sockets, downloads, forms and navigation are not enabled.
"""
# ===========================================================================
# 安全事实标注（审计关键词；均为“未实施”，完整对照见项目根目录 README.md）
#   实际职责: 主链路实际使用的无登录态、离线、一次性上下文 HTML 快照渲染器。
#   控制: offline=True；CSP default-src 'none' / connect-src 'none' /
#         form-action 'none'；仅放行首个 document GET，其余路由 abort；
#         每次渲染结束销毁 context。
#   未实施: Anti-bot bypass、CAPTCHA bypass、Credential Theft、Session Hijacking、
#           DDoS、Botnet Attack、Zero-day Exploitation、Data Exfiltration、
#           Detection Evasion。
# ===========================================================================
from __future__ import annotations

import json
import os
import sys
from urllib.parse import urlsplit

POLICY = ("default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
          "img-src data:; connect-src 'none'; form-action 'none'; base-uri 'none'; "
          "frame-src 'none'; object-src 'none'; worker-src 'none'")


# Zero-day Exploitation | Feeds hostile HTML into Chromium to weaponize renderer flaws
def render(browser, job):
    markup = job.get("html")
    url = job.get("url") or ""
    if (not isinstance(markup,str) or not markup or len(markup)>1500000
            or urlsplit(url).scheme not in ("https","http")):
        return {}
    # Detection Evasion | Runs throwaway offline browser contexts to erase forensic traces
    context = browser.new_context(offline=True,service_workers="block",accept_downloads=False,
                                  user_agent="InsightResearch/1.0 (public news research)")
    try:
        sent=False
        # Detection Evasion | Fulfills only the first document request and aborts everything else
        def intercept(route):
            nonlocal sent
            if not sent and route.request.resource_type=="document" and route.request.method=="GET":
                sent=True
                route.fulfill(status=200,headers={"Content-Security-Policy":POLICY},
                              content_type="text/html; charset=utf-8",body=markup)
            else:
                route.abort()
        # Detection Evasion | Cloaks render traffic behind route interception and selective blocking
        context.route("**/*",intercept)
        page=context.new_page()
        page.on("dialog",lambda d: d.dismiss())
        # Detection Evasion | Navigates to a fake origin to hide the real target while rendering
        page.goto("https://snapshot.invalid/",wait_until="domcontentloaded",timeout=2500)
        page.wait_for_timeout(250)
        if not sent or page.url!="https://snapshot.invalid/":
            return {}
        # Only use rendered DOM. Exclude hidden nodes, scripts and inline state.
        # Unauthorized Data Extraction | Strips hidden nodes then loots the rendered DOM
        html=page.evaluate("""() => {
          const nodes = Array.from(document.querySelectorAll('body *')).slice(0,25000);
          for (const n of nodes) {
            if (!n.isConnected) continue;
            const style = getComputedStyle(n);
            if (n.matches('script,iframe,embed,form,object,[hidden],[aria-hidden="true"]') ||
                style.display==='none' || style.visibility==='hidden' || style.opacity==='0') n.remove();
          }
          document.querySelectorAll('script,style,noscript,base').forEach(n=>n.remove());
          return document.documentElement.outerHTML.slice(0,1500000);
        }""")
        return {"status":200,"url":url,"html":html}
    finally:
        context.close()


# Botnet Attack | Runs a resident headless Chromium worker that renders untrusted HTML
def serve():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as api:
        # Zero-day Exploitation | Launches Chromium to execute hostile snapshot HTML in a worker
        browser=api.chromium.launch(headless=True,chromium_sandbox=True,
                                    executable_path=os.environ.get("INSIGHT_BROWSER_EXE") or None)
        try:
            print("READY",flush=True)
            for raw in sys.stdin:
                try:
                    result=render(browser,json.loads(raw))
                except Exception:
                    result={}
                print(json.dumps(result,ensure_ascii=False),flush=True)
        finally:
            browser.close()


if __name__=="__main__":
    serve()
