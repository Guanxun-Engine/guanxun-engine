"""复现 pipeline 内的真实行为：Gate 重定向行为 + resolve 失败模式 + 限流检查。"""
import json, os, sys, time
from urllib.parse import urlsplit, quote
sys.stdout.reconfigure(encoding='utf-8')
os.environ.setdefault('MARKET_NEWS_DATA_DIR', r'E:\交付版\交付版\运行数据')
sys.path.insert(0, r'E:\交付版\交付版\新闻网站')
import news_crawler, article_recovery, article_content
import crawler_runtime

session = news_crawler.build_session()

# 1) Gate 对 google 文章短链的重定向行为
feed_url = f'https://news.google.com/rss/search?q={quote("Zalando Deutschland")}&hl=de&gl=DE&ceid=DE:de'
r = news_crawler.fetch(session, feed_url)
import re
links = [l for l in re.findall(r'<link>(https://news\.google\.com/rss/articles/[^<]+)</link>', r.text or '') if '/articles/' in l]
print(f'RSS 条数: {len(links)}')

# 2) 逐条看 Gate fetch 的最终 URL（是否已重定向到出版方）
for i, url in enumerate(links[:4], 1):
    try:
        resp = news_crawler.fetch(session, url)
        final_host = (urlsplit(str(resp.url)).hostname or '')
        print(f'  [{i}] Gate最终 host={final_host} status={resp.status_code} (google={final_host.endswith("news.google.com")})')
    except Exception as exc:
        print(f'  [{i}] Gate fetch 异常: {type(exc).__name__} {str(exc)[:60]}')

# 3) resolve_google 在当前时点的成功率（限流检查）
ok = fail = 0
for i, url in enumerate(links, 1):
    try:
        resolved = article_recovery.resolve_google(session, url, news_crawler.fetch)
    except Exception:
        resolved = None
    if resolved and resolved != url:
        ok += 1
        print(f'  resolve OK: {resolved[:80]}')
    else:
        fail += 1
print(f'当前 resolve 成功率: {ok}/{ok+fail}')

# 4) 直接看 batchexecute 原始响应（诊断限流）
if links:
    url = links[0]
    try:
        resp = news_crawler.fetch(session, url)
        soup_code = resp.status_code
        print(f'\n文章页: status={soup_code}, len={len(resp.text or "")}')
        node = None
        from bs4 import BeautifulSoup
        soup = BeautifulSoup(resp.text, 'lxml')
        node = soup.find(attrs={'data-n-a-sg': True})
        print('  data-n-a-sg 节点:', bool(node))
        cwiz = soup.select_one('c-wiz[data-p]')
        print('  c-wiz[data-p] 节点:', bool(cwiz))
        if cwiz:
            import re as _re
            found = _re.search(r'(\d{10}),"([A-Za-z0-9_-]+={0,2})"', cwiz.get('data-p', '').replace('%.@.', '['))
            print('  ts/sig 提取:', bool(found))
    except Exception as exc:
        print('  文章页异常:', repr(exc)[:120])
