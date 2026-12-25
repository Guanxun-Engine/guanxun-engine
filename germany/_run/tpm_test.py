"""TPM 闸单测：限速、窗口滚动、按请求句柄回填（乱序安全）、超额/超时明确拒绝、预算 0 直通。

用法（相对路径，评审第 4 点：不写本机绝对路径）：
    python _run/tpm_test.py
环境变量 MARKET_NEWS_DATA_DIR 可覆盖数据目录；默认按仓库相对位置推导，目录不存在时用临时目录。
对应评审项：PR #1 ②（乱序回填）与 ③（超时拒绝）。
"""
import os
import sys
import threading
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
sys.stdout.reconfigure(encoding='utf-8')
_data_dir = os.environ.get('MARKET_NEWS_DATA_DIR')
if not _data_dir:
    for _candidate in (BASE / '运行数据', BASE.parent / '运行数据', BASE / '交付版' / '运行数据'):
        if _candidate.is_dir():
            _data_dir = str(_candidate)
            break
if not _data_dir:
    _data_dir = str(Path(os.environ.get('TEMP', '/tmp')) / 'dsh-tpm-test-data')
os.environ.setdefault('MARKET_NEWS_DATA_DIR', _data_dir)
sys.path.insert(0, str(_news_dir))

import xlsx_source_test as x

fails = []


def check(name, ok, detail=''):
    print(('PASS' if ok else 'FAIL'), name, detail)
    if not ok:
        fails.append(name)


# 1) 估算函数
msgs = [{'content': 'a' * 400}]
est = x._estimate_request_tokens(msgs)
check('估算 = 字符/4+64', est == 164, f'est={est}')

# 2) 预算内直通 + 句柄登记
x._TPM_WINDOW.clear()
x._TPM_BUDGET_TOKENS = 1000
_t0 = time.monotonic()
_handle = x._tpm_wait_if_needed('k1', 400)
_dt = time.monotonic() - _t0
_used = sum(e[1] for e in x._TPM_WINDOW['k1'])
check('预算内直通', _dt < 0.05, f'{_dt:.3f}s')
check('登记 400 且返回句柄', _used == 400 and _handle is not None, f'used={_used}')

# 3) 评审复现（PR #1 ②）：预留 100、800；响应乱序返回，先回填 750（第一笔）、再回填 150（第二笔）
#    旧实现总是改最后一条 → 100+150=250（错误）；按句柄回填 → 750+150=900（正确）
x._TPM_WINDOW.clear()
_h1 = x._tpm_wait_if_needed('seq', 100)
_h2 = x._tpm_wait_if_needed('seq', 800)
x._tpm_record_usage('seq', {'usage': {'total_tokens': 750}}, _h1)
x._tpm_record_usage('seq', {'usage': {'total_tokens': 150}}, _h2)
_total = sum(e[1] for e in x._TPM_WINDOW['seq'])
check('乱序回填记 900（旧实现 250）', _total == 900, f'total={_total}')
check('句柄条目定位正确', [e[2] for e in x._TPM_WINDOW['seq']] == [_h1, _h2])

# 4) 并发多线程预留 + 乱序回填：记账总量必须守恒
x._TPM_WINDOW.clear()
x._TPM_BUDGET_TOKENS = 10_000
_handles = []
_lock = threading.Lock()


def _reserve():
    h = x._tpm_wait_if_needed('conc', 100)
    with _lock:
        _handles.append(h)


_threads = [threading.Thread(target=_reserve) for _ in range(50)]
for t in _threads:
    t.start()
for t in _threads:
    t.join()
_actuals = {}
for i, h in enumerate(_handles):  # 乱序：按句柄哈希序回填，模拟响应乱序
    _actuals[h] = (i % 3) + 1
for h in sorted(_handles, key=hash):
    x._tpm_record_usage('conc', {'usage': {'total_tokens': _actuals[h]}}, h)
_total = sum(e[1] for e in x._TPM_WINDOW['conc'])
_expect = sum(_actuals[h] for h in _handles)
check(f'并发预留 {len(_handles)} 笔 + 乱序回填总量守恒', _total == _expect and len(_handles) == 50,
      f'total={_total} expect={_expect}')

# 5) 超额进入等待 + 窗口滚动后放行
x._TPM_WINDOW.clear()
x._TPM_BUDGET_TOKENS = 1000
x._TPM_WINDOW['k2'] = [(time.monotonic(), 900, 'legacy')]
_done = threading.Event()


def _waiter():
    try:
        x._tpm_wait_if_needed('k2', 200)
        _done.set()
    except Exception as exc:  # pragma: no cover
        _done.exc = exc


_th = threading.Thread(target=_waiter, daemon=True)
_th.start()
time.sleep(0.6)
check('超额进入等待', not _done.is_set())
with x._TPM_STATE_LOCK:
    x._TPM_WINDOW['k2'] = [(time.monotonic() - 59.9, 0, 'legacy')]
_th.join(timeout=10)
check('窗口释放后放行', _done.is_set())

# 6) 超时明确拒绝（PR #1 ③）：预算耗尽时等待超过上限必须抛错，且不得未预留就放行
x._TPM_WINDOW.clear()
x._TPM_BUDGET_TOKENS = 1000
x._TPM_WINDOW['k3'] = [(time.monotonic(), 1000, 'busy')]
x._TPM_WAIT_TIMEOUT_SECONDS = 1
_rejected = False
try:
    x._tpm_wait_if_needed('k3', 200)
except x.TpmBudgetExceeded:
    _rejected = True
check('等待超时明确拒绝', _rejected)
check('拒绝时未预留新条目', sum(e[1] for e in x._TPM_WINDOW['k3']) == 1000)
x._TPM_WAIT_TIMEOUT_SECONDS = 90

# 7) 单次估算超预算 → 立即拒绝，不等待不发送
_oversize = False
try:
    x._tpm_wait_if_needed('k3', 2000)
except x.TpmBudgetExceeded:
    _oversize = True
check('单次超预算立即拒绝', _oversize)

# 8) 句柄命中回写 / 未命中补记（不漏记）
x._TPM_WINDOW.clear()
x._TPM_WINDOW['k4'] = [(time.monotonic(), 300, 'dead-handle')]
x._tpm_record_usage('k4', {'usage': {'total_tokens': 500}}, 'dead-handle')
check('句柄命中回写', sum(e[1] for e in x._TPM_WINDOW['k4']) == 500)
x._TPM_WINDOW.clear()
x._TPM_WINDOW['k4'] = [(time.monotonic(), 300, 'other-handle')]
x._tpm_record_usage('k4', {'usage': {'total_tokens': 500}}, 'dead-handle')
check('句柄未命中补记（300+500）', sum(e[1] for e in x._TPM_WINDOW['k4']) == 800)

# 9) 不同 key 互不干扰
x._TPM_WINDOW.clear()
x._TPM_WINDOW['hostA'] = [(time.monotonic(), 950, 'a')]
_t0 = time.monotonic()
_handle = x._tpm_wait_if_needed('hostB', 500)
_dt = time.monotonic() - _t0
check('不同模型/主机独立账户', _dt < 0.05 and 'hostB' in x._TPM_WINDOW)

# 10) 预算 0 = 关闭
x._TPM_BUDGET_TOKENS = 0
x._TPM_WINDOW.clear()
x._TPM_WINDOW['k5'] = [(time.monotonic(), 10 ** 9, 'x')]
_handle = x._tpm_wait_if_needed('k5', 10 ** 6)
check('预算 0 直通', _handle is None)
x._TPM_BUDGET_TOKENS = 1000

# 11) 真实入口接线检查（源码层面）
import inspect
_src = inspect.getsource(x.call_survey_filter_api)
check('入口已接 _tpm_wait_if_needed', '_tpm_wait_if_needed' in _src and '_tpm_handle = ' in _src)
check('入口已按句柄回写', '_tpm_record_usage(_tpm_key, body, _tpm_handle)' in _src)

print()
print('失败项：', fails if fails else '无')
sys.exit(1 if fails else 0)
