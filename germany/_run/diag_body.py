"""诊断：按报告同样的方式加载德国全部完成任务语料，统计正文可得性。"""
import os, sys, json
os.environ.setdefault('MARKET_NEWS_DATA_DIR', r'E:\交付版\交付版\运行数据')
sys.path.insert(0, r'E:\交付版\交付版\新闻网站')
sys.stdout.reconfigure(encoding='utf-8')
import web_app
from collections import Counter

country_code = 'germany'
app = web_app.app
with app.test_request_context('/api/anomaly/report', method='POST'):
    web_app.mark_logged_in('Admin')
    tasks = web_app.anomaly_completed_tasks(country_code)
    print('完成任务数:', len(tasks))
    rows = []
    for t in tasks:
        task_rows = web_app.load_anomaly_task_rows(t['article_source'], country_code, include_external=False)
        print(f"  {t['article_source'][:60]} -> {len(task_rows)} 行")
        rows.extend(task_rows)
print('合并总行数:', len(rows))

access = Counter(str(r.get('content_access') or '?') for r in rows)
print('\ncontent_access 分布:', dict(access.most_common()))
body_len = Counter()
for r in rows:
    b = str(r.get('article_body_excerpt') or r.get('body_excerpt') or '')
    if len(b.strip()) >= 150: body_len['body>=150'] += 1
    elif len(b.strip()) >= 80: body_len['body80-149'] += 1
    elif len(b.strip()) > 0: body_len['body<80'] += 1
    else: body_len['no_body'] += 1
print('article_body_excerpt 长度分布:', dict(body_len))

# 判卷去重后（prepare_rows 的前半段：国家相关+品牌相关）
import anomaly_report, news_summary
stats = {}
relevant = news_summary.filter_summary_country_relevant_rows(rows, 'germany', stats=stats)
print(f'\n国家相关: {len(relevant)}')
no_body = [r for r in relevant if len(str(r.get('article_body_excerpt') or r.get('body_excerpt') or '').strip()) < 80]
print(f'国家相关中无正文(<80字符): {len(no_body)}')
for r in no_body[:10]:
    print(f"  - {str(r.get('title'))[:50]} | access={r.get('content_access')} | url={str(r.get('article_url'))[:60]}")
