import json, sys
from collections import Counter
sys.stdout.reconfigure(encoding='utf-8')
d = r'E:\交付版\交付版\运行数据\outputs\germany_xlsx_sources_media_buyer_seller_run_20261224_214037_range_20260917_20261224_a16af2ecff63'
meta = json.load(open(d + r'\metadata.json', encoding='utf-8'))
diag = meta.get('promo_search_task_diagnostics') or []
print(f'诊断任务数: {len(diag)}')
for k in ('promo_search_task_count','promo_search_article_count'):
    print(f'  {k}: {meta.get(k)}')
total_feed = sum(t.get('feed_count') or 0 for t in diag)
total_kept = sum(t.get('kept_count') or 0 for t in diag)
print(f'feed 总数: {total_feed} | kept 总数: {total_kept}')
skip_c = Counter()
for t in diag:
    for r, n in (t.get('skipped_reason_count') or {}).items():
        skip_c[r] += n
print('skip 理由:', dict(skip_c.most_common(10)))
