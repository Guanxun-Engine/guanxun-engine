import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from openpyxl import load_workbook
import kpi_anomaly as kpi
import anomaly_report as report
import platform_attribution
import logistics_context
import xlsx_source_test as crawler


class ExternalLogisticsTest(unittest.TestCase):
    def test_market_query_reaches_dedicated_and_normal_search(self):
        target = dict(anomaly_id='P1', directions=['logistics'], brands=['Amazon'])
        for market, mode in [('japan','global'), ('japan','balanced'), ('mx','balanced')]:
            with self.subTest(market=market, mode=mode):
                plan = kpi.build_search_keyword_plan([target], country_code=market)
                tasks = crawler.build_promo_search_tasks(['Amazon'], 'google', related_news_keywords_text=plan['keyword_text'],
                                                       country_code=market, recall_mode=mode)
                external = [t for t in tasks if t.get('query_strategy') == 'external_logistics']
                self.assertEqual(len(external), 2)
                self.assertTrue(all('amazon' not in t['query'].lower() for t in external))
        self.assertNotIn(logistics_context.PREFIX, kpi.build_search_keyword_plan([dict(target,directions=['policy'])])['keyword_text'])

    def test_alert_delay_recovery(self):
        for body, status in [('台风可能导致部分地区快递延误。','待核实'), ('受台风影响，部分地区已暂停派送。','报道提及延误或停运'),
                             ('台風の通過により荷物の集配を再開しました。','已恢复'), ('因暴雨铁路客运暂停。',None)]:
            r = logistics_context.classify(dict(body_excerpt=body))
            self.assertEqual(r[0] if r else None, status)
        update = logistics_context.classify(dict(body_excerpt='受台风影响，部分地区已暂停派送。今日已经恢复派送。'))
        self.assertIn('恢复派送', update[1])
        self.assertIn('多阶段', update[0])
        self.assertIsNone(logistics_context.classify(dict(title='台风蓝色预警')))
        r = logistics_context.classify(dict(title='台风导致快递延误', body_excerpt='台风导致快递延误', content_access='snippet'))
        self.assertEqual(r[0], '线索待核实')

    def test_unbranded_notice_in_report_without_api(self):
        with TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            path=Path(tmp)/'survey.csv'
            path.write_text('品牌,题号,指标名,上期,本期,CS反馈\nAmazon,C6_1,配送速度快,45,44.8,请解释',encoding='utf-8-sig')
            run=kpi.analyze_kpi_file(path).to_dict()
            run.update(country_code='japan',field_start='2026-09-01',field_end='2026-09-30')
            run['cs_focus']=platform_attribution.initial_focus(run)
            row=dict(platform_label='日本承运商', title='台風で配送に遅れ', source_country_guess='JP',
                     body_excerpt='台風の影響で一部地域の荷物のお届けに遅れが生じています。',
                     published_at='2026-09-15',article_url='https://example.jp/notice')
            with patch.object(report,'ANOMALY_REPORT_OUTPUT_DIR',Path(tmp)):
                out=report.generate_anomaly_report([row],run,country_code='japan',api_settings={},hydrate_article_body=False)
            leads=out.stats['logistics_context']
            self.assertEqual(len(leads),1)
            self.assertEqual(leads[0]['status'],'报道提及延误或停运')
            self.assertEqual(out.stats['batch_count'],0)
            self.assertNotIn('台風',out.platform_briefs[0]['attribution'])
            book=load_workbook(out.excel_output_path,read_only=True)
            try:
                self.assertEqual(book['物流外部事件']['G2'].value,row['article_url'])
            finally:
                book.close()
