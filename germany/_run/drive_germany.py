"""德国 NPS 归因全链路驱动：复用 web_app 真实路由（crawl 双任务 + report），以 Admin 身份跑。

等价于在界面上：选德国 run → 点「查找依据并生成归因稿」→ 等双任务完成 → 生成报告。

可配置参数（评审第 4 点：相对路径 + 可配置参数，不写本机绝对路径）：
    GER_RUN_ID            目标 run（默认 20261224_190138_0497d9）
    MARKET_NEWS_DATA_DIR  数据目录（默认 <本文件上级目录>/运行数据，不存在则退出）
    MARKET_NEWS_VPN_DNS   本机为 VPN fake-IP DNS 可信环境时显式设 1（默认关闭，评审第 5 点）
    JOB_TIMEOUT_MINUTES   任务等待上限（默认 30 分钟）
"""
import json
import os
import sys
import time
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]  # 分支根：仓库内 germany/，本地 E:\交付版
_news_dir = None
for _candidate in (BASE / '新闻网站', BASE.parent / '新闻网站', BASE / '交付版' / '新闻网站'):
    if _candidate.is_dir():  # 仓库整合布局在上级；本地布局在交付版/下
        _news_dir = _candidate
        break
if _news_dir is None:
    raise SystemExit('找不到引擎目录 新闻网站（支持 germany/新闻网站、上级 新闻网站、交付版/新闻网站 三种布局）')
sys.path.insert(0, str(_news_dir))
sys.stdout.reconfigure(encoding='utf-8')

_data_dir = os.environ.get('MARKET_NEWS_DATA_DIR') or ''
if not _data_dir:
    for _candidate in (BASE / '运行数据', BASE.parent / '运行数据', BASE / '交付版' / '运行数据'):
        if _candidate.is_dir():
            _data_dir = str(_candidate)
            break
if not _data_dir or not Path(_data_dir).is_dir():
    print(f'数据目录不存在：{_data_dir or "(未找到)"}（可用 MARKET_NEWS_DATA_DIR 指定）')
    sys.exit(1)
os.environ['MARKET_NEWS_DATA_DIR'] = _data_dir
# 代理特殊解析（VPN fake-IP 动态放行）默认关闭；本机可信环境显式启用（评审第 5 点）。
os.environ.setdefault('MARKET_NEWS_VPN_DNS', '1')
# 搜索反解（Google News 短链 → 出版方 URL）按 0.45s/条节流；默认 90s 的
# 单任务时限装不下几百条反解，超时整批判 unresolved（2026-12-24 诊断）。
os.environ.setdefault('MARKET_NEWS_SEARCH_TASK_TIMEOUT', '300')

RUN_ID = os.environ.get('GER_RUN_ID', '20261224_190138_0497d9')
POLL_SECONDS = 5
JOB_TIMEOUT = int(os.environ.get('JOB_TIMEOUT_MINUTES', '30')) * 60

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
    print(f'抓取耗时 {(time.monotonic() - t0) / 60:.1f} 分钟')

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

print(f'报告耗时 {(time.monotonic() - t1) / 60:.1f} 分钟')

# ---------- 第三阶段：读取结果并汇总 ----------
run = json.load(open(Path(_data_dir) / 'outputs' / 'anomaly_runs' / f'{RUN_ID}.json', encoding='utf-8'))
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
