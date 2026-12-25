"""查 205 条搜索文章去向：survey_filter/keyword 关卡统计。"""
import json, sys
from collections import Counter
sys.stdout.reconfigure(encoding='utf-8')

d = r'E:\交付版\交付版\运行数据\outputs\germany_xlsx_sources_media_buyer_seller_run_20261224_223054_range_20260917_20261224_7ffb6c9d47ed'
meta = json.load(open(d + r'\metadata.json', encoding='utf-8'))

# acquisition 审计
acq = meta.get('acquisition_audit') or {}
print('acquisition:', json.dumps({k: acq.get(k) for k in ('collected','before_filter','deduplicated','outside_scope','outside_period','selected','model_errors','filter_dropped')}, ensure_ascii=False))

# survey 过滤统计
for k in meta.keys():
    if any(t in k.lower() for t in ('survey','filter','indicator','keyword')):
        v = meta[k]
        s = json.dumps(v, ensure_ascii=False)
        print(f'{k}: {s[:400]}')
