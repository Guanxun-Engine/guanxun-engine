"""新运行的输出目录：搜索任务产量 + after.json 里搜索来源文章的占比。"""
import json, sys, glob, os
from collections import Counter
sys.stdout.reconfigure(encoding='utf-8')

for d in sorted(glob.glob(r'E:\交付版\交付版\运行数据\outputs\germany*20261224_21*')):
    print('=' * 68)
    print(os.path.basename(d))
    meta = json.load(open(os.path.join(d, 'metadata.json'), encoding='utf-8'))
    ps = meta.get('promo_search_stats') or {}
    print('  promo_search_stats:', json.dumps(ps, ensure_ascii=False)[:700])
    acq = meta.get('acquisition_audit') or {}
    print('  acquisition 关键:', json.dumps({k: acq.get(k) for k in ('collected','before_filter','deduplicated','outside_scope','outside_period','selected')}, ensure_ascii=False))
    for k in ('outside_period_count','search_result_count','promo_article_count'):
        if k in meta: print(f'  {k}:', meta[k])
    rows = json.load(open(os.path.join(d, 'after.json'), encoding='utf-8-sig'))
    strat = Counter(str(r.get('search_query_strategy') or '')[:24] for r in rows)
    print('  after.json 采集策略分布:', dict(strat.most_common()))
    # 搜索来源的文章标题样例
    search_rows = [r for r in rows if str(r.get('search_query_strategy') or '').startswith(('related','topic','promo','report','anomaly'))]
    print(f'  搜索来源文章: {len(search_rows)} 条')
    for r in search_rows[:10]:
        print('    ', str(r.get('title'))[:70])
    # before.json 里被过滤掉多少
    before = json.load(open(os.path.join(d, 'before.json'), encoding='utf-8-sig'))
    print(f'  before: {len(before)} -> after: {len(rows)}（AI/关键词过滤剔除 {len(before)-len(rows)}）')
    before_strat = Counter(str(r.get('search_query_strategy') or '')[:24] for r in before)
    print('  before 采集策略分布:', dict(before_strat.most_common(8)))
