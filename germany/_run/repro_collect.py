"""复现搜索采集：打印 skipped_reasons——600+ 篇搜索文章死在哪一关。"""
import json, os, sys, time
from datetime import datetime, timedelta
sys.stdout.reconfigure(encoding='utf-8')
os.environ.setdefault('MARKET_NEWS_DATA_DIR', r'E:\交付版\交付版\运行数据')
sys.path.insert(0, r'E:\交付版\交付版\新闻网站')
import xlsx_source_test as x

run = json.load(open(r'E:\交付版\交付版\运行数据\outputs\anomaly_runs\20261224_190138_0497d9.json', encoding='utf-8'))
blocks = (run.get('keyword_plan') or {}).get('blocks') or []

# 与主链路同参（只跑前 20 组控制时长）
match_labels = x.list_available_platform_labels('germany')
tasks = x.build_anomaly_search_tasks(blocks[:10], 'both', match_labels, [], {}, 'germany')
tasks = [t for t in tasks if t.get('engine') == 'google'][:10]
print(f'用 {len(tasks)} 个 google 任务复现（原任务 187 组的子集）')

from zoneinfo import ZoneInfo
start = datetime(2026, 9, 17, tzinfo=ZoneInfo('Europe/Berlin'))
end = datetime(2026, 12, 24, tzinfo=ZoneInfo('Europe/Berlin'))

t0 = time.monotonic()
articles, stats = x.collect_search_engine_promo_articles(
    ['TikTok Shop', 'Amazon', 'Zalando', 'TEMU', 'Instagram'],
    engine_mode='both',
    keyword_blocks_text='',
    survey_indicators=[],
    related_news_enabled=True,
    related_news_keywords_text='',
    report_ranking_enabled=False,
    report_keywords_text='',
    country_code='germany',
    recall_mode='global',
    start=start, end=end,
    progress_callback=None,
    total_sites=10, completed_sites=0,
    site_domains=None,
    anomaly_blocks=blocks[:10],
)
print(f'耗时 {time.monotonic()-t0:.0f}s')
print('产出文章:', len(articles))
print('promo_search_stats:', json.dumps(stats, ensure_ascii=False))
for r in articles[:8]:
    print('  [', r.get('platform'), ']', str(r.get('title'))[:70])
