"""德国 NPS 归因全链路驱动：复用 web_app 真实路由（crawl 双任务 + report），以 Admin 身份跑。

等价于在界面上：选德国 run → 点「查找依据并生成归因稿」→ 等双任务完成 → 生成报告。
"""
import json, os, sys, time

os.environ.setdefault('MARKET_NEWS_DATA_DIR', r'E:\交付版\交付版\运行数据')
# 搜索反解（Google News 短链 → 出版方 URL）按 0.45s/条节流；默认 90s 的
# 单任务时限装不下几百条反解，超时整批判 unresolved（2026-12-24 诊断）。
os.environ['MARKET_NEWS_SEARCH_TASK_TIMEOUT'] = '300'
sys.path.insert(0, r'E:\交付版\交付版\新闻网站')
sys.stdout.reconfigure(encoding='utf-8')

RUN_ID = '20261224_190138_0497d9'
POLL_SECONDS = 5
JOB_TIMEOUT = 30 * 60  # 30 分钟

import web_app
app = web_app.app


def wait_jobs(job_ids, label):
    deadline = time.monotonic() + JOB_TIMEOUT
    while time.monotonic() < deadline:
        time.sleep(POLL_SECONDS)
        states = {}
        done = True
        for jid in job_ids:
            with web_app.JOB_STORE_LOCK:
                job = web_app.JOB_STORE.get(jid) or web_app.load_persisted_job(jid) or {}
            status = str(job.get('status') or 'unknown')
            states[jid] = job
            if status not in ('completed', 'failed', 'cancelled'):
                done = False
        if done:
            print(f'\n[{label}] 全部任务结束：')
            for jid, job in states.items():
                print(f"  {jid[:10]} status={job.get('status')} articles={job.get('article_count')} "
                      f"source={job.get('article_source')} note={str(job.get('progress_message'))[:60]}")
            return states
        lead = states[job_ids[0]]
        print(f"[{label}] {time.strftime('%H:%M:%S')} "
              f"主任务 {lead.get('stage')} {lead.get('progress_percent')}% "
              f"({lead.get('completed_sites')}/{lead.get('total_sites')}) {str(lead.get('current_site'))[:40]} "
              f"| 已检 {((lead.get('acquisition') or {}).get('total'))}", flush=True)
    raise TimeoutError(f'{label} 超时')


# ---------- 第一阶段：发起归因抓取（标准 + 付费墙双任务） ----------
with app.test_request_context('/api/anomaly/crawl', method='POST',
                               json={'run_id': RUN_ID}):
    web_app.mark_logged_in('Admin')
    resp = web_app.api_anomaly_crawl()
    data = resp.get_json()
    print('== 归因抓取启动 ==')
    print(json.dumps(data, ensure_ascii=False)[:400])
    if not data.get('ok'):
        print('启动失败：', data)
        sys.exit(1)
    job_id = data['job_id']
    paywall_job_id = data.get('paywall_job_id') or ''
    jobs = [job_id] + ([paywall_job_id] if paywall_job_id else [])
    t0 = time.monotonic()
    states = wait_jobs(jobs, '抓取')
    print(f'抓取耗时 {(time.monotonic()-t0)/60:.1f} 分钟')

ok_jobs = [j for j in states.values() if j.get('status') == 'completed']
if not ok_jobs:
    print('所有抓取任务都失败了！')
    for jid, job in states.items():
        print(job.get('output'))
    sys.exit(1)

# ---------- 第二阶段：生成归因报告（合并该国全部完成任务 __auto__） ----------
form = {
    'run_id': RUN_ID,
    'article_source': '__auto__',
    'audit_survey': '1',
    'auto_synthesis': '1',
}
with app.test_request_context('/api/anomaly/report', method='POST', data=form):
    web_app.mark_logged_in('Admin')
    t1 = time.monotonic()
    resp = web_app.api_anomaly_report()
    payload = resp.get_json(silent=True) or {}
    print('\n== 归因报告生成 ==')
    print('ok:', payload.get('ok'), '| 错误:', payload.get('error'))

print(f'报告耗时 {(time.monotonic()-t1)/60:.1f} 分钟')

# ---------- 第三阶段：读取结果并汇总 ----------
run = json.load(open(rf'E:\交付版\交付版\运行数据\outputs\anomaly_runs\{RUN_ID}.json', encoding='utf-8'))
report = run.get('last_report') or {}
stats = report.get('stats') or {}
print('\n== 核心统计 ==')
for k in ('article_count', 'card_count', 'main_count', 'support_count', 'review_count',
          'unused_count', 'attribution_card_count', 'attribution_review_count',
          'claim_group_count', 'claim_written_count', 'headline_written_count',
          'imported_quote_count', 'question_lead_groups'):
    print(f'  {k}: {stats.get(k)}')
print('  local_nli:', json.dumps(stats.get('local_nli') or {}, ensure_ascii=False)[:200])
print('  word:', report.get('word_download_url'))
print('  excel:', report.get('excel_download_url'))
print('  news_sources:', json.dumps(report.get('news_sources'), ensure_ascii=False)[:300])
print('\n== 平台归因摘要 ==')
for b in report.get('platform_briefs') or []:
    text = ''
    attr = b.get('attribution')
    if isinstance(attr, dict):
        text = str(attr.get('text') or attr.get('summary') or '')
    else:
        text = str(attr or '')
    print(f"--- {b.get('platform')} ---")
    print('   ', text[:400].replace('\n', ' | '))
