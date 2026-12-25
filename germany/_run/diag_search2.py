import json, sys
from collections import Counter
sys.stdout.reconfigure(encoding='utf-8')

d = r'E:\交付版\交付版\运行数据\outputs\germany_xlsx_sources_media_buyer_seller_run_20261224_212140_range_20260917_20261224_5e3311a6baa9'
meta = json.load(open(d + r'\metadata.json', encoding='utf-8'))
diag = meta.get('promo_search_task_diagnostics') or []
print(f'诊断任务数: {len(diag)}')
for k in ('promo_search_task_count','promo_search_article_count','related_news_search_task_count',
          'related_news_search_article_count','topic_recall_search_task_count','topic_recall_search_article_count',
          'report_ranking_search_task_count','report_ranking_search_article_count'):
    print(f'  {k}: {meta.get(k)}')

engine_c = Counter(t.get('engine') for t in diag)
print('\nengine 分布:', dict(engine_c))
total_feed = sum(t.get('feed_count') or 0 for t in diag)
total_kept = sum(t.get('kept_count') or 0 for t in diag)
print(f'feed 总数: {total_feed} | kept 总数: {total_kept}')

skip_c = Counter()
for t in diag:
    for r, n in (t.get('skipped_reason_count') or {}).items():
        skip_c[r] += n
print('\n== skip 理由汇总 ==')
for r, n in skip_c.most_common():
    print(f'  {n:4} × {r}')

allow_c = Counter()
for t in diag:
    for r, n in (t.get('allowed_reason_count') or {}).items():
        allow_c[r] += n
print('\n== allowed 理由汇总 ==')
for r, n in allow_c.most_common():
    print(f'  {n:4} × {r}')

timeout_c = sum(1 for t in diag if t.get('timed_out'))
fail_c = Counter()
for t in diag:
    for r in (t.get('skipped_reason_count') or {}):
        if r.startswith('task_failed'):
            fail_c[r] += 1
print(f'\n超时任务: {timeout_c} | 任务级失败: {dict(fail_c)}')
g = [t for t in diag if t.get('engine') == 'google']
if g:
    print(f'google 任务 {len(g)} 个：feed {sum(t.get("feed_count") or 0 for t in g)} | kept {sum(t.get("kept_count") or 0 for t in g)}')
    no_feed = sum(1 for t in g if not (t.get('feed_count') or 0) and not (t.get('skipped_reason_count') or {}).get('task_failed:CrawlDeadline'))
    print(f'  零 feed 且未失败的任务（疑似被 Google 限流）: {no_feed}')
