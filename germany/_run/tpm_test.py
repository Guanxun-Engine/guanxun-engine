"""TPM 闸单测：限速、窗口滚动、真实 usage 回写、预算为 0 时直通。"""
import os, sys, time
sys.stdout.reconfigure(encoding='utf-8')
os.environ.setdefault('MARKET_NEWS_DATA_DIR', r'E:\交付版\交付版\运行数据')
os.environ['MARKET_NEWS_TPM_BUDGET'] = '1000'  # 小预算便于测试
sys.path.insert(0, r'E:\交付版\交付版\新闻网站')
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

# 2) 预算内直通（无等待）
x._TPM_WINDOW.clear()
t0 = time.monotonic()
x._tpm_wait_if_needed('k1', 400)
dt = time.monotonic() - t0
check('预算内直通', dt < 0.05, f'{dt:.3f}s')
with x._TPM_STATE_LOCK:
    used = sum(e[1] for e in x._TPM_WINDOW.get('k1', []))
check('登记 400', used == 400, f'used={used}')

# 3) 挤满后阻塞：再登记 700（400+700 > 1000）应等待
x._TPM_WINDOW.clear()
x._TPM_WINDOW['k2'] = [(time.monotonic(), 900)]
t0 = time.monotonic()
# 手动缩短：直接看函数是否会进入等待（5s 一段）
import threading
done = threading.Event()
def waiter():
    x._tpm_wait_if_needed('k2', 200)
    done.set()
th = threading.Thread(target=waiter, daemon=True)
th.start()
time.sleep(0.6)
still_waiting = not done.is_set()
check('超额进入等待', still_waiting)
# 往前挪窗口让等待线程放行
with x._TPM_STATE_LOCK:
    x._TPM_WINDOW['k2'] = [(time.monotonic() - 59.9, 0)]
th.join(timeout=10)
check('窗口释放后放行', done.is_set(), f'{time.monotonic()-t0:.1f}s')

# 4) usage 回写：把估算 400 替换为实际 500
x._TPM_WINDOW.clear()
x._TPM_WINDOW['k3'] = [(time.monotonic(), 400)]
x._tpm_record_usage('k3', {'usage': {'total_tokens': 500}})
with x._TPM_STATE_LOCK:
    used = sum(e[1] for e in x._TPM_WINDOW['k3'])
check('usage 回写修正', used == 500, f'used={used}')

# 5) 不同 key 互不干扰
x._TPM_WINDOW.clear()
x._TPM_WINDOW['hostA'] = [(time.monotonic(), 950)]
t0 = time.monotonic()
x._tpm_wait_if_needed('hostB', 500)
dt = time.monotonic() - t0
check('不同模型/主机独立账户', dt < 0.05 and 'hostB' in x._TPM_WINDOW)

# 6) 预算 0 = 关闭
x._TPM_BUDGET_TOKENS = 0
x._TPM_WINDOW.clear()
x._TPM_WINDOW['k5'] = [(time.monotonic(), 10**9)]
t0 = time.monotonic()
x._tpm_wait_if_needed('k5', 10**6)
dt = time.monotonic() - t0
check('预算 0 直通', dt < 0.05)
x._TPM_BUDGET_TOKENS = 1000

# 7) 真实入口接线检查（源码层面）
import inspect
src = inspect.getsource(x.call_survey_filter_api)
check('入口已接 _tpm_wait_if_needed', '_tpm_wait_if_needed' in src)
check('入口已接 _tpm_record_usage', '_tpm_record_usage' in src)

print()
print('失败项：', fails if fails else '无')
sys.exit(1 if fails else 0)
