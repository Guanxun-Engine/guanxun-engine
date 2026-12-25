"""验证修复：搜索文章反解后能否进库（小样本 4 个任务）。"""
import json, os, sys, time
from datetime import datetime
from zoneinfo import ZoneInfo
sys.stdout.reconfigure(encoding='utf-8')
os.environ.setdefault('MARKET_NEWS_DATA_DIR', r'E:\交付版\交付版\运行数据')
sys.path.insert(0, r'E:\交付版\交付版\新闻网站')
import xlsx_source_test as x

run = json.load(open(r'E:\交付版\交付版\运行数据\outputs\anomaly_runs\20261224_190138_0497d9.json', encoding='utf-8'))
blocks = (run.get('keyword_plan') or {}).get('blocks') or []
match_labels = x.list_available_platform_labels('germany')
tasks = x.build_anomaly_search_tasks(blocks[:4], 'both', match_labels, [], {}, 'germany')
tasks = [t for t in tasks if t.get('engine') == 'google'][:4]
print(f'{len(tasks)} 个任务')

start = datetime(2026, 9, 17, tzinfo=ZoneInfo('Europe/Berlin'))
end = datetime(2026, 12, 24, tzinfo=ZoneInfo('Europe/Berlin'))
t0 = time.monotonic()
articles, stats = x.collect_search_engine_promo_articles(
    ['TikTok Shop', 'Amazon', 'Zalando', 'TEMU', 'Instagram'],
    engine_mode='both', keyword_blocks_text='', survey_indicators=[],
    related_news_enabled=True, related_news_keywords_text='',
    report_ranking_enabled=False, report_keywords_text='',
    country_code='germany', recall_mode='global', start=start, end=end,
    progress_callback=None, total_sites=4, completed_sites=0,
    site_domains=None, anomaly_blocks=blocks[:4],
)
print(f'耗时 {time.monotonic()-t0:.0f}s | 产出文章: {len(articles)}')
td = stats.get('task_diagnostics') or []
for d in td:
    if d.get('engine') == 'google' and (d.get('feed_count') or d.get('kept_count')):
        print(f"  [{d.get('platform_label')}|{d.get('query_label')}] feed={d.get('feed_count')} kept={d.get('kept_count')} "
              f"skip={d.get('skipped_reason_count')} allowed={d.get('allowed_reason_count')}")
print('\n产出文章样例:')
for r in articles[:10]:
    from urllib.parse import urlsplit
    print(f"  [{r.get('platform')}] {str(r.get('title'))[:64]}")
    print(f"      access={r.get('content_access')} body={len(r.get('body_excerpt') or '')} | {urlsplit(str(r.get('article_url'))).hostname}")
