"""快速验证新噪音正则（用 trace 时看到的真实标题）+ 反解缓存节流。"""
import os, sys, time
sys.stdout.reconfigure(encoding='utf-8')
os.environ.setdefault('MARKET_NEWS_DATA_DIR', r'E:\交付版\交付版\运行数据')
sys.path.insert(0, r'E:\交付版\交付版\新闻网站')
import germany_paywall as gw

NOISE = [
    {'title': 'RBC-Zalando-buy', 'article_url': 'https://www.boerse.de/nachrichten/RBC-Zalando-buy/38780735'},
    {'title': 'EQS-DD-Zalando-SE-Dr-Astrid-Arndt-Verkauf-von...', 'article_url': 'https://www.boerse.de/x'},
    {'title': 'Zalando-Aktie stürzt ab – Einstieg oder Crash?', 'article_url': 'https://aktiencheck.de/artikel/x'},
    {'title': 'DAX sackt wieder ab: Zalando stellt...', 'article_url': 'https://www.boerse-online.de/x'},
    {'title': 'BlackRock baut Beteiligung an Zalando ab', 'article_url': 'https://de.marketscreener.com/x'},
    {'title': 'Zalando installiert neue Chefin', 'article_url': 'https://de.fashionnetwork.com/x'},
    {'title': 'Amazon eröffnet Logistikzentrum in Bayern', 'article_url': 'https://www.tagesschau.de/x'},
    {'title': 'EU-Kommission hält Kontrollen bei Temu für unwirksam', 'article_url': 'https://www.t-online.de/x'},
]
ok = True
for n in NOISE:
    r = gw.germany_is_noise_article(n)
    expected_noise = 'boerse' in n['article_url'] or 'marketscreener' in n['article_url'] or 'aktiencheck' in n['article_url'] or 'Aktie' in n['title']
    flag = '✓' if r == expected_noise else '✗ MISMATCH'
    if r != expected_noise: ok = False
    print(f"{flag} noise={r} | {n['title'][:52]} | {n['article_url'][:46]}")
print('\n噪音门:', '全部通过' if ok else '有误判')

# 反解缓存验证
import news_crawler, article_recovery
from urllib.parse import quote
session = news_crawler.build_session()
feed_url = f'https://news.google.com/rss/search?q={quote("Amazon Deutschland Logistik")}&hl=de&gl=DE&ceid=DE:de'
r = news_crawler.fetch(session, feed_url)
import re
links = [l for l in re.findall(r'<link>(https://news\.google\.com/rss/articles/[^<]+)</link>', r.text or '') if '/articles/' in l][:3]
t0 = time.monotonic()
first = [article_recovery.resolve_google(session, u, news_crawler.fetch) for u in links]
t1 = time.monotonic()
second = [article_recovery.resolve_google(session, u, news_crawler.fetch) for u in links]
t2 = time.monotonic()
print(f'\n反解缓存验证: 首轮 {t1-t0:.2f}s, 复用缓存 {t2-t1:.3f}s (应显著变快)')
print('结果一致:', first == second)
for u, f in zip(links, first):
    print('  ', (f or '')[:80])
