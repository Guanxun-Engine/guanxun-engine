"""检查最后报告：5 张卡的构成 + 批次大小 + 正文空缺统计。"""
import json, sys, glob, os
from collections import Counter
sys.stdout.reconfigure(encoding='utf-8')

# 最新报告 json
files = sorted(glob.glob(r'E:\交付版\交付版\运行数据\outputs\generated_anomaly_reports\anomaly_report_germany_20261224_2253*.json'))
rep = json.load(open(files[-1], encoding='utf-8'))
cards = rep.get('cards') or []
print(f'== {len(cards)} 张证据卡 ==')
for c in cards:
    print(f"  [{c.get('role')}] {c.get('anomaly_id')} | {c.get('platform')} | {str(c.get('title'))[:44]}")
    print(f"     机制: {str(c.get('mechanism'))[:80]}")
    print(f"     事件日: {c.get('event_date')} | geo: {c.get('geo_scope')} | 分: {c.get('total_score')}")
    print(f"     正文长: {len(str(c.get('excerpt') or ''))} | access: {c.get('content_access')}")

stats = rep.get('stats') or {}
print('\nbatch_count:', stats.get('batch_count'), '| article_count:', stats.get('article_count'))
print('reuse:', json.dumps(stats.get('reuse') or {}, ensure_ascii=False)[:200])

unused = rep.get('unused') or []
reasons = Counter(str(u.get('reason'))[:44] for u in unused)
print(f'\n== {len(unused)} unused 理由 ==')
for r, n in reasons.most_common():
    print(f'  {n:3} × {r}')
# 正文可得的 unused（有 excerpt 的）
with_body = sum(1 for u in unused if len(str(u.get('excerpt') or '')) >= 150)
print(f'  unused 中正文≥150字符的: {with_body} 条')
plat = Counter()
for u in unused:
    p = str(u.get('platform') or '?')
    for b in ('Amazon','Zalando','TEMU','TikTok Shop','Instagram','INS-DTC'):
        if b in p: plat[b] += 1; break
    else: plat[p[:14]] += 1
print('  平台分布:', dict(plat.most_common()))
