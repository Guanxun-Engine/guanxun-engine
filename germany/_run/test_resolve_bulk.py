"""从任务诊断里拿真实失败候选，直接测 resolve_google 批量成功率与失败原因。"""
import json, os, sys, time
sys.stdout.reconfigure(encoding='utf-8')
os.environ.setdefault('MARKET_NEWS_DATA_DIR', r'E:\交付版\交付版\运行数据')
sys.path.insert(0, r'E:\交付版\交付版\新闻网站')
import news_crawler, article_recovery, article_content

# 用检索到的真实 Google News RSS 候选 URL（从 RSS 拉一批新的）
from urllib.parse import quote
session = news_crawler.build_session()
feed_url = f'https://news.google.com/rss/search?q={quote("TEMU Deutschland Zoll")}&hl=de&gl=DE&ceid=DE:de'
r = news_crawler.fetch(session, feed_url)
import re
links = re.findall(r'<link>(https://news\.google\.com/rss/articles/[^<]+)</link>', r.text or '')
# 去掉第一条 channel link
links = [l for l in links if '/articles/' in l][:8]
print(f'取 {len(links)} 个真实 RSS 文章短链')

ok = fail = 0
for i, url in enumerate(links, 1):
    t0 = time.monotonic()
    try:
        resolved = article_recovery.resolve_google(session, url, news_crawler.fetch)
    except Exception as exc:
        resolved = None
        print(f'  [{i}] EXCEPTION {type(exc).__name__}: {str(exc)[:80]}')
    dt = time.monotonic() - t0
    if resolved and resolved != url:
        ok += 1
        print(f'  [{i}] OK ({dt:.1f}s) -> {resolved[:90]}')
    else:
        fail += 1
        print(f'  [{i}] FAIL ({dt:.1f}s) 原样返回')
print(f'\n成功率: {ok}/{ok+fail}')

# 对成功的做一次正文抽取，确认能拿到 body
if ok:
    resolved1 = None
    for url in links:
        try:
            r2 = article_recovery.resolve_google(session, url, news_crawler.fetch)
            if r2 and r2 != url:
                resolved1 = r2
                break
        except Exception:
            continue
    if resolved1:
        from bs4 import BeautifulSoup
        resp = news_crawler.fetch(session, resolved1)
        content = article_content.extract_content(BeautifulSoup(resp.text, 'lxml'))
        print(f'正文验证: access={content.access} len={len(content.text or "")} | {resolved1[:80]}')
