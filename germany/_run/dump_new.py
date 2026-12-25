"""对比新旧运行：unused 理由、AI 判卷批次数、看判卷输入构造。"""
import json, sys
from collections import Counter
sys.stdout.reconfigure(encoding='utf-8')

rep_dir = r'E:\交付版\交付版\运行数据\outputs\generated_anomaly_reports'
import glob, os
files = sorted(glob.glob(rep_dir + r'\anomaly_report_germany_20261224_21*.json'))
print('最新报告:', [os.path.basename(f) for f in files])
rep = json.load(open(files[-1], encoding='utf-8'))

stats = rep.get('stats') or {}
print('\n== 新运行核心统计 ==')
for k in ('article_count','batch_count','failed_batch_count','card_count','main_count',
          'support_count','review_count','unused_count','attribution_card_count','missing_response_ids'):
    print(f'  {k}: {stats.get(k)}')

unused = rep.get('unused') or []
print(f'\n== {len(unused)} 条 unused 理由分布 ==')
for r, n in Counter(str(u.get('reason'))[:50] for u in unused).most_common():
    print(f'  {n:3} × {r}')

print('\n== 平台分布 ==')
plat = Counter()
for u in unused:
    p = str(u.get('platform') or '?')
    for b in ('Amazon','Zalando','TEMU','TikTok Shop','Instagram'):
        if b in p: plat[b] += 1; break
    else: plat[p[:18]] += 1
for p, n in plat.most_common():
    print(f'  {p}: {n}')

print('\n== 全部 unused 标题（这次抓到了什么）==')
for u in sorted(unused, key=lambda x: str(x.get('platform') or '')):
    print(f"  [{u.get('platform')}] {str(u.get('title'))[:76]}")
