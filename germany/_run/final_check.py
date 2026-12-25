import json, sys
from collections import Counter
from urllib.parse import urlsplit
sys.stdout.reconfigure(encoding='utf-8')

for d in [r'E:\交付版\交付版\运行数据\outputs\germany_xlsx_sources_media_buyer_seller_run_20261224_214037_range_20260917_20261224_a16af2ecff63',
          r'E:\交付版\交付版\运行数据\outputs\germany_xlsx_sources_media_buyer_seller_run_20261224_214009_range_20260917_20261224_e332194682aa']:
    rows = json.load(open(d + r'\after.json', encoding='utf-8-sig'))
    strat = Counter(str(r.get('search_query_strategy') or '')[:24] for r in rows)
    plat = Counter()
    hosts = Counter()
    for r in rows:
        p = str(r.get('platform') or '?')
        for b in ('Amazon','Zalando','TEMU','TikTok Shop','Instagram','INS-DTC'):
            if b in p: plat[b] += 1; break
        else: plat[p[:16]] += 1
        hosts[urlsplit(str(r.get('article_url') or '')).hostname or '?'] += 1
    print('=' * 60)
    print(d.split('_20261224_')[0].split('run_')[-1][:24])
    print(f'  after: {len(rows)} 条')
    print('  策略:', dict(strat.most_common(6)))
    print('  平台:', dict(plat.most_common(8)))
    print('  域名 top10:', dict(hosts.most_common(10)))
