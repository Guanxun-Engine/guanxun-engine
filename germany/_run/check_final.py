"""终检：取最新德国报告 JSON，核对 TPM 闸 + 正文预热 + 证据卡验收指标。"""
import json, sys, glob
from collections import Counter
sys.stdout.reconfigure(encoding='utf-8')

files = sorted(glob.glob(r'E:\交付版\交付版\运行数据\outputs\generated_anomaly_reports\anomaly_report_germany_*.json'))
if not files:
    print('没有报告 JSON'); sys.exit(1)
path = files[-1]
print(f'== 检查 {path} ==')
rep = json.load(open(path, encoding='utf-8'))
stats = rep.get('stats') or {}

print('\n-- 验收指标 --')
for k in ('article_count', 'card_count', 'main_count', 'support_count', 'review_count',
          'unused_count', 'attribution_card_count', 'attribution_review_count',
          'claim_group_count', 'claim_written_count', 'headline_written_count',
          'imported_quote_count', 'batch_count', 'survey_filter_api_error_count',
          'prefetched_body_count', 'prefetch_body_error'):
    if k in stats:
        print(f'  {k}: {stats.get(k)}')
for k in ('article_fetch_attempt_count', 'article_fetch_success_count', 'article_body_success_count',
          'article_fetch_failed_count', 'article_snippet_count'):
    print(f'  {k}: {stats.get(k)}')
print('  article_fetch_failed_by_reason:', json.dumps(stats.get('article_fetch_failed_by_reason') or {}, ensure_ascii=False))
print('  reuse:', json.dumps(stats.get('reuse') or {}, ensure_ascii=False)[:200])

cards = rep.get('cards') or []
print(f'\n-- {len(cards)} 张证据卡 --')
for c in cards:
    print(f"  [{c.get('role')}] {c.get('anomaly_id')} | {c.get('platform')} | {str(c.get('title'))[:44]}")
    print(f"     机制: {str(c.get('mechanism'))[:80]}")
    print(f"     事件日: {c.get('event_date')} | geo: {c.get('geo_scope')} | 分: {c.get('total_score')}")
    print(f"     正文长: {len(str(c.get('excerpt') or ''))} | access: {c.get('content_access')}")

unused = rep.get('unused') or []
reasons = Counter(str(u.get('reason'))[:44] for u in unused)
print(f'\n-- {len(unused)} unused 理由 --')
for r, n in reasons.most_common():
    print(f'  {n:3} × {r}')
with_body = sum(1 for u in unused if len(str(u.get('excerpt') or '')) >= 150)
print(f'  unused 中正文≥150字符的: {with_body} 条')
plat = Counter()
for u in unused:
    p = str(u.get('platform') or '?')
    for b in ('Amazon', 'Zalando', 'TEMU', 'TikTok Shop', 'Instagram', 'INS-DTC'):
        if b in p:
            plat[b] += 1
            break
    else:
        plat[p[:14]] += 1
print('  平台分布:', dict(plat.most_common()))

print('\n-- 归因句（带来源）--')
for b in rep.get('platform_briefs') or []:
    attr = b.get('attribution')
    text = str((attr or {}).get('text') or (attr or {}).get('summary') or attr or '') if isinstance(attr, dict) else str(attr or '')
    print(f"--- {b.get('platform')} ---")
    print('   ', text[:300].replace('\n', ' | '))

print('\nword:', rep.get('word_download_url'))
print('excel:', rep.get('excel_download_url'))
print('news_sources:', json.dumps(rep.get('news_sources'), ensure_ascii=False)[:300])
