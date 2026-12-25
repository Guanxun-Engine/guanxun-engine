"""最终一轮检查：语料构成 + 搜索文章进库量 + 判卷细节。"""
import json, sys
from collections import Counter
from urllib.parse import urlsplit
sys.stdout.reconfigure(encoding='utf-8')

# 1) 新输出目录构成
for d in [r'E:\交付版\交付版\运行数据\outputs\germany_xlsx_sources_media_buyer_seller_run_20261224_222256_range_20260917_20261224_f57936cf972d',
          r'E:\交付版\交付版\运行数据\outputs\germany_xlsx_sources_media_buyer_seller_run_20261224_223054_range_20260917_20261224_7ffb6c9d47ed']:
    rows = json.load(open(d + r'\after.json', encoding='utf-8-sig'))
    strat = Counter(str(r.get('search_query_strategy') or '')[:28] for r in rows)
    hosts = Counter(urlsplit(str(r.get('article_url') or '')).hostname or '?' for r in rows)
    meta = json.load(open(d + r'\metadata.json', encoding='utf-8'))
    diag = meta.get('promo_search_task_diagnostics') or []
    feed = sum(t.get('feed_count') or 0 for t in diag)
    kept = sum(t.get('kept_count') or 0 for t in diag)
    skip = Counter()
    for t in diag:
        for r, n in (t.get('skipped_reason_count') or {}).items():
            skip[r] += n
    print('=' * 62)
    print(d.split('run_')[-1][:22])
    print(f'  after {len(rows)} 条 | 搜索任务 feed={feed} kept={kept}')
    print('  策略:', dict(strat.most_common(5)))
    print('  skip:', dict(skip.most_common(8)))
    print('  域名 top8:', dict(hosts.most_common(8)))
    search_rows = [r for r in rows if str(r.get('search_query_strategy') or '')]
    for r in search_rows[:12]:
        print(f"    [{r.get('platform')}] {str(r.get('title'))[:58]}")
