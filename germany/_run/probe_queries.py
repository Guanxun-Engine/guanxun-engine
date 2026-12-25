"""实测：Google News RSS 对不同压缩形态德语查询的产出（找 Zalando/TikTok 能出粮的形态）。"""
import os, sys, re
sys.stdout.reconfigure(encoding='utf-8')
os.environ.setdefault('MARKET_NEWS_DATA_DIR', r'E:\交付版\交付版\运行数据')
sys.path.insert(0, r'E:\交付版\交付版\新闻网站')
import news_crawler
from urllib.parse import quote

session = news_crawler.build_session()
QUERIES = [
    'Zalando Mode Rabatt Aktion',           # focused promo 压缩形态
    'Zalando Logistik Retoure Versand',
    'Zalando',                               # 最小形态
    'Zalando Deutschland',
    'Zalando Quartalszahlen',
    'Zalando Retoure',
    'TikTok Shop Deutschland',
    'TikTok Shop',
    'Amazon Deutschland Lieferung',
    'Amazon Retoure',
    'Temu Zoll',
    'Temu Deutschland',
    'Zalando Outlet Newsletter',            # 具体事件词
    'Zalando Black Friday',
]
for q in QUERIES:
    url = f'https://news.google.com/rss/search?q={quote(q)}&hl=de&gl=DE&ceid=DE:de'
    r = news_crawler.fetch(session, url)
    items = re.findall(r'<item>', r.text or '')
    titles = re.findall(r'<title>([^<]{1,60})', r.text or '')
    print(f'{q:42s} -> {len(items):3d} 条 | {titles[0] if titles else ""}')

# 看 _compact_google_rss_query 对典型 focused 查询的输出
import xlsx_source_test as x
for orig in ['(Zalando OR "zalando.de") (Mode OR Rabatt OR Aktion OR Lounge OR Plus OR Trend)',
             '("TikTok Shop") (Logistik OR Fulfillment OR Versand OR Verkäufer OR Gebühren OR Retoure)',
             '(Temu OR TEMU) (Zoll OR Einfuhrumsatzsteuer OR Paketgebühr OR Bearbeitungsgebühr OR Import)']:
    print(f'压缩: {x._compact_google_rss_query(orig)!r}')
