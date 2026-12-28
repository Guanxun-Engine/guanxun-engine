import io
import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from openpyxl import load_workbook

PROJECT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_DIR))

import anomaly_report  # noqa: E402
import evidence_rag  # noqa: E402
import kpi_anomaly  # noqa: E402
import platform_attribution  # noqa: E402
from tests.test_anomaly import _lookup_rows, _save_sheets  # noqa: E402


class EvidenceRagTest(unittest.TestCase):
    def test_focus_note_expands_weather_terms(self):
        parsed = evidence_rag.parse_custom_focus_note('看看台风有没有影响九州配送')
        self.assertIn('logistics', parsed['directions'])
        self.assertIn('台風', parsed['expanded_terms'])
        self.assertIn('typhoon', parsed['expanded_terms'])

    def test_logistics_down_hypotheses_cover_weather_and_strike(self):
        target = {'anomaly_id': 'P1', 'brands': ['Amazon'], 'directions': ['logistics'],
                  'items': [{'question_id': 'C6_1', 'label': '配送速度快', 'gap': -3.0}]}
        expanded = evidence_rag.expand_anomaly_hypotheses(target, 'japan')
        text = ' '.join(expanded['hypotheses'])
        self.assertIn('台风', text)
        self.assertIn('罢工', text)
        self.assertEqual(expanded['sign'], 'down')

    def test_paragraph_retrieval_picks_the_relevant_paragraph(self):
        rows = [
            {'_anomaly_article_id': 'N001', 'title': 'Amazon 決算発表', 'summary': '売上が伸びた。',
             'article_body_excerpt': 'Amazonは四半期決算を発表した。広告事業が好調だった。\n株価は上昇した。'},
            {'_anomaly_article_id': 'N002', 'title': '九州で台風10号 物流に影響', 'summary': '',
             'article_body_excerpt': '政府は会見を開いた。\n台風10号の影響で九州全域でヤマト運輸と佐川急便が荷受け停止、Amazonの配送にも遅延が発生した。'},
        ]
        target = {'anomaly_id': 'P1', 'brands': ['Amazon'], 'directions': ['logistics'],
                  'items': [{'question_id': 'C6_1', 'label': '配送速度快', 'gap': -3.0}]}
        ranked = evidence_rag.retrieve_and_rerank_paragraphs(rows, [target], country_code='japan', custom_focus_note='台风影响九州配送')
        self.assertEqual(ranked['P1'][0]['article_id'], 'N002')
        self.assertIn('荷受け停止', ranked['P1'][0]['best_paragraph'])

    def test_grading(self):
        self.assertEqual(evidence_rag.grade_group_evidence([], [])['status'], 'missing')
        self.assertEqual(evidence_rag.grade_group_evidence([{'role': 'main'}], [])['status'], 'indirect')
        self.assertEqual(evidence_rag.grade_group_evidence([{'role': 'contradict'}], [])['status'], 'contradict')
        self.assertEqual(evidence_rag.grade_group_evidence([{'role': 'review', 'role_reason': 'x'}], [])['status'], 'indirect')


def _run(folder):
    values = {'TTS': {'N': [500] * 3, 'NPS': [30, 32.4, 34.6], 'C6_1': [40, 45, 43], 'C4_5': [30, 30.2, 30.4]},
              'Amazon': {'N': [500] * 3, 'NPS': [40, 40, 40], 'C6_1': [30, 34, 36], 'C4_5': [30, 30, 30]}}
    path = _save_sheets(Path(folder) / 'metrics.xlsx', [('看数', _lookup_rows(['25Q4', '26Q2', '26Q3'], list(values), values=values))])
    return kpi_anomaly.analyze_kpi_file(path).to_dict()


class FocusAndExclusionTest(unittest.TestCase):
    def test_auto_items_are_recommended_and_can_be_excluded(self):
        with tempfile.TemporaryDirectory() as folder:
            run = _run(folder)
            options = platform_attribution.focus_options(run)
            auto = [o for o in options if o['auto']]
            self.assertTrue(auto)
            self.assertTrue(all(o['recommended'] for o in auto))
            self.assertTrue(all(o['sentence'] for o in options))
            small = next(o for o in options if o['question'] == 'C4_5' and o['brand'] == 'TikTok Shop' and o['horizon'] == 'current')
            self.assertFalse(small['auto'])
            tts_delivery = [o['id'] for o in auto if o['brand'] == 'TikTok Shop' and o['question'] == 'C6_1']
            before = platform_attribution.make_sections(run, run['anomalies'])
            after = platform_attribution.make_sections({**run, 'excluded_focus': tts_delivery}, run['anomalies'])
            count = lambda secs: sum(1 for s in secs if s['brand'] == 'TikTok Shop' for ch in s['groups'].values() for r, _ in ch if r['question_id'] == 'C6_1')
            self.assertGreater(count(before), 0)
            self.assertEqual(count(after), 0)

    def test_group_lines_carry_drawer_metadata(self):
        with tempfile.TemporaryDirectory() as folder:
            run = _run(folder)
            run.update(survey_only=True)
            with mock.patch.object(anomaly_report, 'ANOMALY_REPORT_OUTPUT_DIR', Path(folder)):
                result = anomaly_report.generate_anomaly_report([], run, country_code='br', api_settings={}, hydrate_article_body=False)
            groups = [l for b in result.platform_briefs for l in b['rich'] if l['kind'] == 'group']
            self.assertTrue(groups)
            for line in groups:
                for key in ('group_id', 'claim', 'items', 'refs', 'evidence_status', 'missing_hint', 'hypotheses'):
                    self.assertIn(key, line)
            self.assertEqual(groups[0]['evidence_status'], 'missing')


class LocalFallbackTest(unittest.TestCase):
    def test_news_without_model_uses_local_rag(self):
        with tempfile.TemporaryDirectory() as folder:
            run = _run(folder)
            run.update(country_label='巴西', field_start='2026-07-01', field_end='2026-08-25')
            news = [{'article_id': '1', 'platform_label': 'TikTok Shop', 'title': 'TikTok Shop abre centro de distribuição e entrega rápida no Brasil',
                     'published_at': '2026-06-20', 'source_name': 'Exame', 'article_url': 'https://exame.com/tts',
                     'summary': 'TikTok Shop inaugura galpão logístico em São Paulo para entrega rápida e frete mais ágil.'}]
            with mock.patch.object(anomaly_report, 'ANOMALY_REPORT_OUTPUT_DIR', Path(folder)), \
                    mock.patch.object(anomaly_report.news_summary, 'filter_summary_country_relevant_rows', side_effect=lambda rows, code, stats=None: rows):
                result = anomaly_report.generate_anomaly_report(news, run, country_code='br', api_settings={}, hydrate_article_body=False)
            self.assertTrue(result.stats.get('used_local_rag_fallback'))


class EditedExportWebTest(unittest.TestCase):
    def setUp(self):
        import web_app
        self.web_app = web_app
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        originals = (web_app.APP_SETTINGS_PATH, web_app.db_store.DEFAULT_DB_PATH, anomaly_report.ANOMALY_RUN_DIR, web_app.ANOMALY_UPLOAD_DIR, anomaly_report.ANOMALY_REPORT_OUTPUT_DIR)
        web_app.APP_SETTINGS_PATH = Path(self.tmp.name) / 'settings.json'
        web_app.db_store.DEFAULT_DB_PATH = Path(self.tmp.name) / 'news.db'
        anomaly_report.ANOMALY_RUN_DIR = Path(self.tmp.name) / 'runs'
        web_app.ANOMALY_UPLOAD_DIR = Path(self.tmp.name) / 'runs' / 'uploads'
        anomaly_report.ANOMALY_REPORT_OUTPUT_DIR = Path(self.tmp.name) / 'out'

        def restore():
            (web_app.APP_SETTINGS_PATH, web_app.db_store.DEFAULT_DB_PATH, anomaly_report.ANOMALY_RUN_DIR,
             web_app.ANOMALY_UPLOAD_DIR, anomaly_report.ANOMALY_REPORT_OUTPUT_DIR) = originals
        self.addCleanup(restore)
        web_app.app.config['TESTING'] = True
        self.addCleanup(lambda: web_app.app.config.update(TESTING=False))
        self.client = web_app.app.test_client()
        web_app.save_admin_password('password123')
        user = web_app.find_auth_user(web_app.configured_username()) or {}
        with self.client.session_transaction() as session:
            session[web_app.AUTH_SESSION_KEY] = True
            session[web_app.AUTH_SESSION_USER_KEY] = web_app.configured_username()
            session[web_app.AUTH_SESSION_PASSWORD_UPDATED_KEY] = str(user.get('password_updated_at') or '')

    def test_auto_country_one_click_report_and_edited_export(self):
        csv = ('brand,question_id,label,prev,curr,n_prev,n_curr\n'
               'Amazon,C6_1,配送速度,40,44,500,500\nAmazon,C4_5,价格稳定,40,40.2,500,500\nTEMU,C6_1,配送速度,40,40.3,500,500\n')
        analyzed = self.client.post('/api/anomaly/analyze', data={'country_code': 'mx', 'auto_country': '1',
                                                                   'kpi_file': (io.BytesIO(csv.encode()), 'BR_NPS_26Q3.csv')}).get_json()
        self.assertTrue(analyzed['ok'], analyzed)
        run = analyzed['run']
        self.assertEqual(run['country_code'], 'br')
        self.assertEqual((run['inferred_field_start'], run['inferred_field_end']), ('2026-07-01', '2026-09-30'))
        self.assertEqual(analyzed['coverage']['status'], 'empty')
        self.assertTrue(analyzed['coverage']['need_crawl'])
        small = next(o['id'] for o in run['focus_options'] if o['question'] == 'C4_5')
        report = self.client.post('/api/anomaly/report', data={
            'run_id': run['run_id'], 'article_source': '__auto__', 'focus_ids': json.dumps([small]),
            'custom_focus_note': '看看有没有快递罢工'}).get_json()
        self.assertTrue(report['ok'], report)
        brief = next(b for b in report['platform_briefs'] if b['platform'] == 'Amazon')
        self.assertIn('价格稳定', brief['attribution'])
        rich = [dict(l) for l in brief['rich']]
        group = next(l for l in rich if l['kind'] == 'group')
        group['segments'] = [*group['segments'][:-1], {'text': '：用户改写后的归因句'}]
        exported = self.client.post('/api/anomaly/export-edited', json={'run_id': run['run_id'], 'platform_briefs': [
            {'platform': 'Amazon', 'attribution': '- 用户改写后的归因句', 'rich': rich}]}).get_json()
        self.assertTrue(exported['ok'], exported)
        word = anomaly_report.ANOMALY_REPORT_OUTPUT_DIR / exported['word_download_url'].split('/')[-1]
        with zipfile.ZipFile(word) as archive:
            self.assertIn('用户改写后的归因句', archive.read('word/document.xml').decode('utf-8'))
        excel = load_workbook(anomaly_report.ANOMALY_REPORT_OUTPUT_DIR / exported['excel_download_url'].split('/')[-1])
        self.assertIn('用户改写后的归因句', ' '.join(str(c.value) for c in excel.active['B']))
        excel.close()

    def test_custom_focus_keyword_block_coverage_and_one_click_crawl(self):
        with tempfile.TemporaryDirectory() as folder:
            run_no_note = _run(folder)
            run_no_note['country_code'] = 'japan'
            plan_plain = platform_attribution.keyword_plan(run_no_note)
            self.assertFalse(any(b['label'] == 'anomaly_custom_focus' for b in plan_plain['blocks']))
            plan_note = platform_attribution.keyword_plan({**run_no_note, 'custom_focus_note': '看看台风有没有影响配送'})
            custom_blocks = [b for b in plan_note['blocks'] if b['label'] == 'anomaly_custom_focus']
            self.assertEqual(len(custom_blocks), 1)
            self.assertIn('台風', custom_blocks[0]['block'])
            self.assertIn('anomaly_custom_focus:', plan_note['keyword_text'])

        csv = ('brand,question_id,label,prev,curr,n_prev,n_curr\n'
               'Amazon,C6_1,配送速度,40,36,500,500\n')
        analyzed = self.client.post('/api/anomaly/analyze', data={
            'country_code': 'japan', 'kpi_file': (io.BytesIO(csv.encode()), 'JP_NPS_26Q3.csv'),
        }).get_json()
        self.assertTrue(analyzed['ok'], analyzed)
        run_id = analyzed['run_id']

        partial_tasks = [{
            'task_id': 't1', 'task_name': '部分抓取', 'article_source': 'db://r1/after',
            'article_count': 20, 'start_date': '2026-07-01', 'end_date': '2026-07-15',
            'has_anomaly_blocks': False, 'created_at': '2026-07-16 10:00', 'sort_ts': 100,
        }]
        covered_tasks = [{
            'task_id': 't2', 'task_name': '全季度抓取', 'article_source': 'db://r2/after',
            'article_count': 60, 'start_date': '2026-07-01', 'end_date': '2026-09-25',
            'has_anomaly_blocks': True, 'created_at': '2026-09-26 10:00', 'sort_ts': 200,
        }]
        with mock.patch.object(self.web_app, 'anomaly_completed_tasks', return_value=partial_tasks):
            cov_partial = self.client.get(f'/api/anomaly/tasks?country_code=japan&run_id={run_id}').get_json()['coverage']
            self.assertEqual(cov_partial['status'], 'partial')
            self.assertTrue(cov_partial['need_crawl'])
        with mock.patch.object(self.web_app, 'anomaly_completed_tasks', return_value=covered_tasks):
            cov_done = self.client.get(f'/api/anomaly/tasks?country_code=japan&run_id={run_id}').get_json()['coverage']
            self.assertEqual(cov_done['status'], 'covered')
            self.assertFalse(cov_done['need_crawl'])

        captured = {}
        def fake_run_job_async(**kwargs):
            captured.update(kwargs)

        with mock.patch.object(self.web_app, 'run_job_async', side_effect=fake_run_job_async):
            crawl_res = self.client.post('/api/anomaly/crawl', json={
                'run_id': run_id,
                'custom_focus_note': '看看台风有没有影响九州配送',
                'start_date': '2026-09-01',
                'end_date': '2026-09-30',
            }).get_json()
        self.assertTrue(crawl_res['ok'], crawl_res)
        self.assertTrue(crawl_res.get('job_id'))
        argv = captured.get('argv') or []
        self.assertIn('--start-date', argv)
        self.assertIn('2026-08-18', argv)
        self.assertIn('--end-date', argv)
        self.assertIn('2026-09-30', argv)
        self.assertIn('--anomaly-search-blocks', argv)
        blocks = json.loads(argv[argv.index('--anomaly-search-blocks') + 1])
        self.assertTrue(any(b.get('label') == 'anomaly_custom_focus' for b in blocks))

    def test_brand_aliases_segment_periods_and_inferred_date_defaults(self):
        self.assertEqual(kpi_anomaly.canonical_brand('SHP'), 'Shopee')
        self.assertEqual(kpi_anomaly.canonical_brand('Ins'), 'Instagram')

        seg_rows = [
            ('SHP', 'Group', 'Segment', 'Score', '', 'User base', ''),
            ('', '', '', '26Q2', '26Q3', '26Q2', '26Q3'),
            ('', 'Gender', 'Male', 22.0, 25.0, 300, 310),
        ]
        records, _ = kpi_anomaly.parse_segment_nps_sheet(seg_rows)
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0].brand, 'Shopee')
        self.assertEqual((records[0].prev_period, records[0].curr_period), ('26Q2', '26Q3'))

        csv = ('brand,question_id,label,prev,curr,n_prev,n_curr\n'
               'Amazon,C6_1,配送速度,40,36,500,500\n')
        analyzed = self.client.post('/api/anomaly/analyze', data={
            'country_code': 'japan', 'kpi_file': (io.BytesIO(csv.encode()), 'JP_NPS_26Q3.csv'),
        }).get_json()
        self.assertTrue(analyzed['ok'], analyzed)
        run = analyzed['run']
        self.assertEqual((run['inferred_field_start'], run['inferred_field_end']), ('2026-07-01', '2026-09-30'))
        self.assertFalse(any('没有填写访问期' in w for w in run.get('warnings', [])))

        mid_cov_dense_tasks = [{
            'task_id': 't_dense', 'task_name': '高频抓取', 'article_source': 'db://rd/after',
            'article_count': 120, 'start_date': '2026-07-01', 'end_date': '2026-08-20',
            'has_anomaly_blocks': True, 'created_at': '2026-08-21 10:00', 'sort_ts': 300,
        }]
        with mock.patch.object(self.web_app, 'anomaly_completed_tasks', return_value=mid_cov_dense_tasks):
            cov = self.client.get(f'/api/anomaly/tasks?country_code=japan&run_id={run["run_id"]}').get_json()['coverage']
            self.assertEqual(cov['status'], 'covered')
            self.assertFalse(cov['need_crawl'])

        captured_run = {}
        orig_gen = self.web_app.anomaly_report_utils.generate_anomaly_report

        def spy_gen(rows, run_payload, **kwargs):
            captured_run['field_start'] = run_payload.get('field_start')
            captured_run['field_end'] = run_payload.get('field_end')
            return orig_gen(rows, run_payload, **kwargs)

        with mock.patch.object(self.web_app.anomaly_report_utils, 'generate_anomaly_report', side_effect=spy_gen):
            rep = self.client.post('/api/anomaly/report', data={
                'run_id': run['run_id'], 'article_source': '__survey_only__',
            }).get_json()
        self.assertTrue(rep['ok'], rep)
        self.assertEqual((captured_run.get('field_start'), captured_run.get('field_end')), ('2026-07-01', '2026-09-30'))

    def test_quick_find_single_group_updates_only_target_in_place(self):
        csv = ('brand,question_id,label,prev,curr,n_prev,n_curr\n'
               'TikTok Shop,C6_1,配送速度快,30,36,500,500\n'
               'Amazon,C6_1,配送速度快,40,35,500,500\n')
        analyzed = self.client.post('/api/anomaly/analyze', data={
            'country_code': 'japan', 'kpi_file': (io.BytesIO(csv.encode()), 'JP_NPS_26Q3.csv'),
        }).get_json()
        self.assertTrue(analyzed['ok'], analyzed)
        run_id = analyzed['run_id']

        initial = self.client.post('/api/anomaly/report', data={
            'run_id': run_id, 'article_source': '__survey_only__',
        }).get_json()
        self.assertTrue(initial['ok'], initial)
        tts_brief = next(b for b in initial['platform_briefs'] if b['platform'] == 'TikTok Shop')
        amz_brief = next(b for b in initial['platform_briefs'] if b['platform'] == 'Amazon')
        tts_group = next(l for l in tts_brief['rich'] if l['kind'] == 'group')
        amz_group = next(l for l in amz_brief['rich'] if l['kind'] == 'group')
        self.assertEqual(tts_group['evidence_status'], 'missing')
        self.assertEqual(amz_group['evidence_status'], 'missing')

        blocks = anomaly_report._pick_single_group_search_blocks(
            {'anomaly_id': tts_group['group_id'], 'type': '平台归因', 'brands': ['TikTok Shop'], 'directions': ['logistics'],
             'items': [{'brand': 'TikTok Shop', 'question_id': 'C6_1', 'label': '配送速度快', 'gap': 6.0}]},
            country_code='japan', custom_query='次日达 物流仓',
        )
        self.assertLessEqual(len(blocks), 3)
        self.assertEqual(blocks[0]['label'], 'anomaly_custom_focus')
        self.assertTrue(all(b['brands'] == ['TikTok Shop'] for b in blocks if b.get('brands')))

        seen_targets = []

        def fake_quick_search(target, **kwargs):
            seen_targets.append((target['anomaly_id'], list(target['brands']), kwargs.get('custom_query')))
            return [
                {
                    'platform_label': 'TikTok Shop',
                    'title': 'TikTok Shop在日本扩建本地仓配并将平均配送时长缩短至次日达',
                    'title_display_zh': 'TikTok Shop在日本扩建本地仓配并将平均配送时长缩短至次日达',
                    'summary': 'TikTok Shop扩大日本翌日配送覆盖，加快订单送达速度。',
                    'body_excerpt': 'TikTok Shop宣布在日本多地启用新履约中心并扩大翌日配送范围，消费者明显更快收到商品。',
                    'article_body_excerpt': 'TikTok Shop宣布在日本多地启用新履约中心并扩大翌日配送范围，消费者明显更快收到商品。',
                    'article_url': 'https://news.example.jp/tts-fast-delivery',
                    'source_name': '日经新闻',
                    'published_at': '2026-08-18',
                },
                {
                    'platform_label': 'Amazon',
                    'title': 'Amazon全球云计算收入增长',
                    'article_url': 'https://news.example.jp/amz-noise',
                    'published_at': '2026-08-18',
                },
            ]

        with mock.patch.object(anomaly_report, '_quick_search_single_group', side_effect=fake_quick_search):
            qf_res = self.client.post('/api/anomaly/quick-find-group', json={
                'run_id': run_id,
                'group_id': tts_group['group_id'],
                'custom_query': '次日达 物流仓',
            }).get_json()
        self.assertTrue(qf_res['ok'], qf_res)
        self.assertEqual(seen_targets, [(tts_group['group_id'], ['TikTok Shop'], '次日达 物流仓')])
        updated_line = qf_res['group_line']
        self.assertIsNotNone(updated_line)
        self.assertEqual(len(updated_line['cards']), 1)
        self.assertIn(updated_line['evidence_status'], {'indirect', 'direct'})
        self.assertTrue(qf_res.get('word_download_url'))
        self.assertTrue(qf_res.get('excel_download_url'))

        # Verify persistent run patched ONLY TikTok Shop's group; Amazon stays missing!
        saved_run = anomaly_report.load_run(run_id)
        new_briefs = saved_run['last_report']['platform_briefs']
        new_tts_g = next(l for b in new_briefs if b['platform'] == 'TikTok Shop' for l in b['rich'] if l['kind'] == 'group')
        new_amz_g = next(l for b in new_briefs if b['platform'] == 'Amazon' for l in b['rich'] if l['kind'] == 'group')
        self.assertEqual(len(new_tts_g['cards']), 1)
        self.assertEqual(new_amz_g['evidence_status'], 'missing')
        self.assertEqual(len(saved_run.get('quick_find_rows') or []), 2)

        # Review-only news remains traceable in the editor, outside the client copy.
        self.assertIn('次日达', new_tts_g['review_refs'][0]['text'])
        self.assertEqual(new_tts_g['review_refs'][0]['sources'][0]['url'], 'https://news.example.jp/tts-fast-delivery')
        word_path = anomaly_report.ANOMALY_REPORT_OUTPUT_DIR / qf_res['word_download_url'].split('/')[-1]
        with zipfile.ZipFile(word_path) as archive:
            body = archive.read('word/document.xml').decode('utf-8')
            self.assertNotIn('次日达', body)
            self.assertNotIn('待复核材料', body)
            self.assertIn('TikTok Shop', body)

        bad_res = self.client.post('/api/anomaly/quick-find-group', json={'run_id': run_id, 'group_id': 'P9999'})
        self.assertEqual(bad_res.status_code, 400)

    def test_custom_query_multilingual_expansion_and_prompt_forwarding(self):
        rss_terms, match_toks = anomaly_report._expand_custom_query_for_market(
            '退货仓 免运费', 'japan', allow_translate=False,
        )
        self.assertTrue(any('返品' in t or '送料' in t for t in rss_terms), rss_terms)
        self.assertFalse(any('\u0e00' <= ch <= '\u0e7f' for t in rss_terms for ch in t), rss_terms)
        self.assertIn('return', match_toks)
        self.assertTrue(any('คลัง' in t for t in match_toks), match_toks)

        with mock.patch.object(anomaly_report, '_translate_query_phrase', return_value='返品センター開設'):
            rss_online, toks_online = anomaly_report._expand_custom_query_for_market(
                '增设退货点', 'japan', allow_translate=True,
            )
        self.assertIn('返品センター開設', rss_online)
        self.assertIn('返品センター開設', toks_online)

        msgs = anomaly_report.build_evidence_messages(
            [{'_anomaly_article_id': 'A001', 'title': 't', 'published_at': '2026-08-01'}],
            [{'anomaly_id': 'P1', 'brands': ['Rakuten'], 'title': '配送', 'items': []}],
            country_label='日本',
            field_start='2026-07-01',
            field_end='2026-09-30',
            custom_focus_note='重点核对大阪退货仓上线',
        )
        user_json = msgs[1]['content']
        self.assertIn('重点核对大阪退货仓上线', user_json)

    def test_configured_sites_and_wide_window_auto_fallback(self):
        site_items = [
            {'url': 'https://about.rakuten.co.jp/news/', 'brand': 'Rakuten Ichiba'},
            {'url': 'https://aboutamazon.jp/news', 'brand': 'Amazon'},
            {'url': 'https://www.nikkei.com/', 'brand': 'Nikkei'},
        ]
        domains = anomaly_report._matching_site_domains(site_items, ['Rakuten'])
        self.assertEqual(domains, ['about.rakuten.co.jp'])

        blocks = anomaly_report._pick_single_group_search_blocks(
            {'anomaly_id': 'P1', 'type': '平台归因', 'brands': ['Rakuten'], 'directions': ['logistics'],
             'items': [{'brand': 'Rakuten', 'question_id': 'C6_1', 'label': '配送速度快', 'gap': 4.0}]},
            country_code='japan',
            custom_query='退货仓',
            expanded_custom_terms=['返品倉庫'],
            site_domains=domains,
        )
        site_blocks = [b for b in blocks if b['label'] == 'anomaly_configured_sites']
        self.assertEqual(len(site_blocks), 1)
        self.assertIn('site:about.rakuten.co.jp', site_blocks[0]['block'])

        seen_windows = []

        def fake_parse_feed(feed_url, session, win_start, win_end):
            seen_windows.append((win_start.date(), win_end.date()))
            # Narrow window returns empty; auto-widened 1-year round returns 1 historical article
            if (win_end.date() - win_start.date()).days >= 300:
                return [{
                    'title': 'Rakuten expands automated return warehouse in Japan',
                    'summary': 'Rakuten launched return warehouse across Kansai.',
                    'article_url': 'https://about.rakuten.co.jp/news/return-wh-2025',
                    'published_at': '2025-11-20',
                }]
            return []

        meta = {}
        with mock.patch.object(anomaly_report.xlsx_source_test, 'parse_feed_articles', side_effect=fake_parse_feed), \
                mock.patch.object(anomaly_report.xlsx_source_test, 'hydrate_search_result_article', return_value=None):
            rows = anomaly_report._quick_search_single_group(
                {'anomaly_id': 'P1', 'brands': ['Rakuten'], 'directions': ['logistics'],
                 'items': [{'brand': 'Rakuten', 'question_id': 'C6_1', 'label': '配送速度快', 'gap': 4.0}]},
                country_code='japan',
                field_start=anomaly_report.parse_date('2026-07-01'),
                field_end=anomaly_report.parse_date('2026-09-30'),
                custom_query='退货仓',
                site_domains=domains,
                allow_translate=False,
                meta_out=meta,
            )
        self.assertTrue(meta.get('auto_widened'), meta)
        self.assertTrue(meta.get('effective_wide_window'), meta)
        self.assertGreaterEqual(len(seen_windows), 2)
        self.assertTrue(any('return-wh-2025' in (r.get('article_url') or '') for r in rows))

    def test_quick_find_cancel_endpoint_and_backflow_to_full_report(self):
        csv = ('brand,question_id,label,prev,curr,n_prev,n_curr\n'
               'TikTok Shop,C6_1,配送速度快,30,36,500,500\n')
        analyzed = self.client.post('/api/anomaly/analyze', data={
            'country_code': 'japan', 'kpi_file': (io.BytesIO(csv.encode()), 'JP_QF.csv'),
        }).get_json()
        run_id = analyzed['run_id']
        initial = self.client.post('/api/anomaly/report', data={
            'run_id': run_id, 'article_source': '__survey_only__',
        }).get_json()
        tts_group = next(l for b in initial['platform_briefs'] for l in b['rich'] if l['kind'] == 'group')

        # 1) Verify cooperative cancel via /api/anomaly/quick-find-cancel returns 499 cancelled
        def cancelling_search(*args, cancel_check=None, **kwargs):
            # Trigger real cancel endpoint while request is in flight!
            self.client.post('/api/anomaly/quick-find-cancel', json={'run_id': run_id, 'request_id': 'qf_live_cancel_btn'})
            if callable(cancel_check) and cancel_check():
                raise anomaly_report.crawler_runtime.CrawlCancelled('cancelled')
            return []

        with mock.patch.object(anomaly_report, '_quick_search_single_group', side_effect=cancelling_search):
            cancel_resp = self.client.post('/api/anomaly/quick-find-group', json={
                'run_id': run_id,
                'group_id': tts_group['group_id'],
                'request_id': 'qf_live_cancel_btn',
            })
        self.assertEqual(cancel_resp.status_code, 499)
        self.assertTrue(cancel_resp.get_json().get('cancelled'))

        # 2) Verify quick-find rows persist and flow back into /api/anomaly/report (__auto__) + headline sync
        def fake_found(*args, **kwargs):
            return [{
                'platform_label': 'TikTok Shop',
                'title': 'TikTok Shop日本仓配提速并推行翌日达保障',
                'title_display_zh': 'TikTok Shop日本仓配提速并推行翌日达保障',
                'summary': 'TikTok Shop推出翌日达物流中心提升配送速度。',
                'body_excerpt': 'TikTok Shop在日本启用新履约中心并扩大翌日配送。',
                'article_body_excerpt': 'TikTok Shop在日本启用新履约中心并扩大翌日配送。',
                'article_url': 'https://news.example.jp/tts-cached-qf',
                'source_name': '日经新闻',
                'published_at': '2026-08-20',
            }]

        with mock.patch.object(anomaly_report, '_quick_search_single_group', side_effect=fake_found):
            qf_res = self.client.post('/api/anomaly/quick-find-group', json={
                'run_id': run_id,
                'group_id': tts_group['group_id'],
                'custom_query': '次日达',
                'wide_window': True,
            }).get_json()
        self.assertTrue(qf_res['ok'], qf_res)
        self.assertTrue(qf_res['wide_window_used'])

        captured = {}
        orig_gen = self.web_app.anomaly_report_utils.generate_anomaly_report

        def spy_regen(rows, run_payload, **kwargs):
            captured['rows'] = list(rows)
            captured['survey_only'] = run_payload.get('survey_only')
            return orig_gen(rows, run_payload, **kwargs)

        with mock.patch.object(self.web_app.anomaly_report_utils, 'generate_anomaly_report', side_effect=spy_regen):
            regen = self.client.post('/api/anomaly/report', data={
                'run_id': run_id,
                'article_source': '__auto__',
            }).get_json()
        self.assertTrue(regen['ok'], regen)
        self.assertFalse(captured['survey_only'])
        self.assertTrue(any('tts-cached-qf' in (r.get('article_url') or '') for r in captured['rows']))

        not_found = self.client.post('/api/does-not-exist-check')
        self.assertEqual(not_found.status_code, 404)
        self.assertIn('404', not_found.get_json().get('error', ''))


class QuickFindGeneralizationAndProofTest(unittest.TestCase):
    def test_individual_shop_notice_and_delivery_delay_not_contradict(self):
        from datetime import date

        self.assertTrue(anomaly_report._is_individual_shop_notice('楽天市場内の「みはしショップ」が佐川急便の配送遅延を案内'))
        self.assertTrue(anomaly_report._is_individual_shop_notice('楽天市場の「靴下の三笠」が、荷物増量に伴う配送遅延を告知した'))
        self.assertTrue(anomaly_report._is_individual_shop_notice('楽天市場店铺称受旧正月影响调整发货日程'))
        self.assertFalse(anomaly_report._is_individual_shop_notice('楽天グループ、全国配送網と置き配ポイント制度を刷新'))
        self.assertFalse(anomaly_report._is_individual_shop_notice('楽天市場の「最強配送」対象ショップを拡大'))

        target = {
            'anomaly_id': 'P0001',
            'brands': ['Rakuten'],
            'items': [{'question_id': 'C6_2', 'label': '配送可靠', 'gap': -2.0}],
        }
        match = {
            'scores': {'metric': 2, 'relevance': 2, 'specificity': 1, 'authority': 1, 'recency': 1},
            'total_score': 7,
            'explains_direction': False,
            'mechanism': '佐川急便的局部延迟消息对整体影响范围有限',
        }
        shop_card = {
            'title': '楽天市場内の「みはしショップ」が、佐川急便の配送遅延を案内した',
            'key_fact': '楽天市場内的「みはしショップ」发布了佐川急便配送延迟通知',
            'geo_scope': 'national',
            'published_at': '2026-04-30',
            'url': 'https://example.com/shop-delay',
        }
        role, reason = anomaly_report.assign_role(dict(match), dict(shop_card), date(2026, 11, 15), date(2026, 10, 1), '日本', target)
        self.assertEqual(role, 'review', reason)
        self.assertIn('个别第三方店铺', reason)

        narrow_platform_card = {
            'title': '楽天市場で、大雨の影響による配送遅延のお知らせが出た',
            'key_fact': '楽天市場在2026-04-07发布了大雨导致的配送延迟通知，仅限局部地区',
            'geo_scope': 'national',
            'published_at': '2026-04-07',
            'url': 'https://example.com/rain-delay',
        }
        role2, _reason2 = anomaly_report.assign_role(dict(match), dict(narrow_platform_card), date(2026, 11, 15), date(2026, 10, 1), '日本', target)
        self.assertIn(role2, {'support', 'review'})

        neutral_mech_match = dict(match, mechanism='公告未说明影响城市与具体恢复时间')
        role3, _reason3 = anomaly_report.assign_role(neutral_mech_match, dict(narrow_platform_card), date(2026, 11, 15), date(2026, 10, 1), '日本', target)
        self.assertEqual(role3, 'review')

    def test_macro_clue_retained_without_brand_and_ai_brainstorm_blocks(self):
        from datetime import date

        target = {
            'anomaly_id': 'P0001',
            'brands': ['Rakuten'],
            'directions': ['logistics'],
            'items': [{'question_id': 'C6_2', 'label': '配送可靠', 'gap': -2.0}],
        }

        def fake_call(messages):
            return {
                'brand_queries': ['楽天市場 配送料 改定', '楽天 物流センター 障害'],
                'macro_queries': ['ヤマト運輸 配送遅延 置き配', '佐川急便 人手不足 誤配'],
            }

        b_qs, m_qs = anomaly_report._ai_brainstorm_single_group_queries(
            target, country_code='japan', custom_query='物流可靠性', call_api=fake_call,
        )
        self.assertEqual(len(b_qs), 2)
        self.assertEqual(len(m_qs), 2)

        blocks = anomaly_report._pick_single_group_search_blocks(
            target,
            country_code='japan',
            ai_brand_queries=b_qs,
            ai_macro_queries=m_qs,
            include_macro=True,
        )
        self.assertTrue(any(not blk.get('brands') for blk in blocks))
        self.assertTrue(any('ヤマト運輸' in blk['block'] for blk in blocks))

        match = {
            'scores': {'metric': 2, 'relevance': 2, 'specificity': 1, 'authority': 1, 'recency': 1},
            'total_score': 7,
            'explains_direction': True,
            'mechanism': '日本主要快递公司运力紧张导致全国电商包裹延误与放置争议上升',
        }
        macro_card = {
            'title': 'ヤマト運輸・佐川急便が台風と人手不足で一部地域に配送遅延',
            'key_fact': '大和运输与佐川急便受台风及人手不足影响，部分区域出现配送延迟与放错位置投诉',
            'geo_scope': 'national',
            'published_at': '2026-10-20',
            'url': 'https://example.com/yamato-sagawa',
            '_is_macro_clue': True,
        }
        role_macro, reason_macro = anomaly_report.assign_role(match, dict(macro_card), date(2026, 11, 15), date(2026, 10, 1), '日本', target)
        self.assertEqual(role_macro, 'review', reason_macro)
        self.assertIn('宏观动态', reason_macro)

        non_macro_card = dict(macro_card, _is_macro_clue=False)
        role_plain, _ = anomaly_report.assign_role(match, non_macro_card, date(2026, 11, 15), date(2026, 10, 1), '日本', target)
        self.assertEqual(role_plain, 'excluded')

    def test_ensure_cards_simplified_chinese_translates_japanese(self):
        cards = [{
            'title': '楽天市場で、大雨の影響による配送遅延のお知らせが出た。',
            'key_fact': '楽天市場において、大雨の影響による配送遅延のお知らせが出た。',
            'news_detail': '楽天市場において、大雨の影響による配送遅延のお知らせとお詫びが掲載された。公開日は2026-04-07で、詳細は不明である。',
            'excerpt': '楽天市場において、大雨の影響による配送遅延のお知らせとお詫びが掲載された。',
        }]

        def fake_translate(messages):
            return {
                'items': [{
                    'id': 'T0',
                    'title_zh': '乐天市场发布大雨导致配送延迟的通知',
                    'key_fact_zh': '乐天市场在官网首页发布因大雨导致配送延迟的致歉公告',
                    'detail_zh': '乐天市场于2026-04-07发布简短公告，提示强降雨可能造成订单配送延迟，但未披露具体波及区域或承运商。',
                }]
            }

        anomaly_report._ensure_cards_simplified_chinese(cards, call_api=fake_translate)
        self.assertIn('乐天市场', cards[0]['key_fact'])
        self.assertIn('2026-04-07', cards[0]['news_detail'])
        self.assertFalse(anomaly_report._needs_zh_translation(cards[0]['news_detail']))

    def test_platform_attribution_proof_note_and_shop_bracket_capping(self):
        rows = [
            {'brand': 'Rakuten', 'question_id': 'C6_2', 'label': '配送可靠', 'dimension': '物流与配送',
             'prev': 46.0, 'curr': 44.0, 'gap': -2.0, 'baseline': 46.0, 'segment': 'total', 'significant': True},
        ]
        groups = {('物流与配送', 'down', ''): [(rows[0], -2.0)]}
        sections = [{
            'brand': 'Rakuten', 'title': '本季度变化', 'period': '26Q3 → 26Q4', 'horizon': 'current',
            'segment': 'total', 'nps': -1.0, 'groups': groups,
        }]
        platform_attribution.attribution_targets(sections)
        base_card = {
            'anomaly_id': 'P0001', 'article_id': 'N1', 'source_tier': 'official', 'source_name': 'Rakuten官方',
            'published_at': '2026-10-12', 'event_date': '2026-10-12', 'geo_scope': 'national', 'geo_label': '日本全国',
            'open_questions': ['仅说明东海北陆地区延误'], 'total_score': 9,
        }
        cards_case_a = [
            dict(base_card, role='main', role_label='主要证据', role_reason='官方直指配送延迟',
                 title='乐天官方物流中心系统故障', key_fact='乐天物流中心分拣系统故障导致多地包裹延误',
                 mechanism='乐天自身仓储分拣故障直接拖累配送可靠性', url='https://ex.com/main'),
            dict(base_card, article_id='N2', role='review', role_label='待复核',
                 role_reason='仅系平台内个别第三方店铺公告，不足以单独证明平台整体',
                 open_questions='日期与适用地区待核实；需平台整体通知佐证',
                 title='みはしショップ 配送遅延案内', key_fact='みはしショップ公告佐川急便配送延迟',
                 mechanism='', url='https://ex.com/shop1', total_score=8),
            dict(base_card, article_id='N3', role='review', role_label='待复核', _is_macro_clue=True,
                 role_reason='行业或主要承运商宏观动态（未直接点名该平台，待核对承运商占比及调研区域覆盖）',
                 title='日本主要承运商运力吃紧', key_fact='佐川急便与大和运输因台风延迟揽派',
                 mechanism='', url='https://ex.com/macro1', total_score=7),
        ]
        briefs = platform_attribution.compose(sections, cards_case_a, {})
        grp = next(x for x in briefs[0]['rich'] if x['kind'] == 'group')
        ref_urls = {s['url'] for r in grp['refs'] for s in r['sources']}
        self.assertIn('https://ex.com/main', ref_urls)
        self.assertNotIn('https://ex.com/shop1', ref_urls)
        self.assertEqual(grp['cards'][0]['role'], 'main')
        self.assertTrue(grp['cards'][0]['proof_note'].startswith('可作主证据'))
        self.assertEqual(grp['cards'][0]['open_questions'], ['仅说明东海北陆地区延误'])
        self.assertIn('不能单独证明平台整体', next(c for c in grp['cards'] if c['article_id'] == 'N2')['proof_note'])
        self.assertEqual(next(c for c in grp['cards'] if c['article_id'] == 'N2')['open_questions'], ['日期与适用地区待核实', '需平台整体通知佐证'])
        self.assertIn('行业/承运商线索', next(c for c in grp['cards'] if c['article_id'] == 'N3')['proof_note'])

        shop_only_cards = [
            dict(base_card, article_id='S1', role='review', role_label='待复核',
                 role_reason='仅系平台内个别第三方店铺公告', title='ShopA 发货延迟',
                 key_fact='店铺A公告因旧正月调整发货', mechanism='', url='https://ex.com/s1', total_score=7),
            dict(base_card, article_id='S2', role='review', role_label='待复核',
                 role_reason='仅系平台内个别第三方店铺公告', title='ShopB 发货延迟',
                 key_fact='店铺B公告因年末年初延迟', mechanism='', url='https://ex.com/s2', total_score=6),
        ]
        briefs_shop = platform_attribution.compose(sections, shop_only_cards, {})
        grp_shop = next(x for x in briefs_shop[0]['rich'] if x['kind'] == 'group')
        self.assertEqual(len(grp_shop['refs']), 1)
        self.assertIn('个别第三方店铺公告', grp_shop['claim'])

        macro_only_cards = [cards_case_a[2]]
        briefs_macro = platform_attribution.compose(sections, macro_only_cards, {})
        grp_macro = next(x for x in briefs_macro[0]['rich'] if x['kind'] == 'group')
        self.assertIn('行业或主要承运商存在相关动态', grp_macro['claim'])

    def test_rss_shop_formats_site_domains_and_homonym_noise(self):
        self.assertTrue(anomaly_report._is_individual_shop_notice('靴下の三笠 - 荷物増量に伴う配送遅延のお知らせ - 楽天市場'))
        self.assertTrue(anomaly_report._is_individual_shop_notice('電材ドットコム楽天市場店 - 【ご注意ください】楽天市場の不正検知システムによる決済確認と発送遅延について - 楽天市場'))
        self.assertTrue(anomaly_report._is_individual_shop_notice('乐天市场某入驻店铺发布配送延迟通知'))
        self.assertFalse(anomaly_report._is_individual_shop_notice('楽天、自動配送ロボット「楽天無人配送」の提供開始2周年 - 楽天グループ株式会社'))

        domains = anomaly_report._matching_site_domains(
            [{'brand': 'Rakuten', 'url': 'https://www.rakuten.co.jp/'}, {'brand': 'Rakuten', 'url': 'https://ichiba.faq.rakuten.net/'}],
            ['Rakuten'],
        )
        self.assertIn('corp.rakuten.co.jp', domains)
        self.assertNotIn('rakuten.co.jp', domains)

        self.assertTrue(evidence_rag.is_non_ecommerce_noise('Switch 2対応！超低遅延【0.00262秒】ワイヤレスコントローラー', ['Rakuten']))
        self.assertTrue(evidence_rag.is_non_ecommerce_noise('「遅延損害金」とは何ですか？ - au PAY カード', ['Rakuten']))
        self.assertTrue(evidence_rag.is_non_ecommerce_noise('楽天カードの支払い延滞と遅延損害金について', ['Rakuten']))
        self.assertFalse(evidence_rag.is_non_ecommerce_noise('楽天市場の大雨に伴う配送遅延のお知らせ', ['Rakuten']))

    def test_wide_lookback_transient_event_and_local_pilot_downgrade(self):
        from datetime import date

        self.assertTrue(anomaly_report._is_individual_shop_notice('三豊ストア - ■楽天市場-不正検知システムにおける配送遅延について - 楽天市場'))
        self.assertFalse(anomaly_report._is_individual_shop_notice('大雨の影響による配送遅延のお知らせとお詫び - 楽天市場\n大雨の影響による配送遅延のお知らせとお詫び - 楽天市場'))

        target = {
            'anomaly_id': 'P0006',
            'title': 'Rakuten 本季度变化 26Q3 → 26Q4 物流配送下降',
            'brands': ['Rakuten'],
            'items': [{'question_id': 'C6_2', 'label': '配送可靠', 'segment': kpi_anomaly.SEGMENT_TOTAL, 'gap': -2.0}],
        }
        rain_match = {
            'scores': {'metric': 2, 'relevance': 2, 'specificity': 2, 'authority': 1, 'recency': 2},
            'total_score': 9,
            'explains_direction': True,
            'mechanism': '大雨导致的配送延迟削弱配送可靠性感知',
        }
        rain_card = {
            'title': '楽天市場で、大雨の影響による配送遅延のお知らせが出た',
            'key_fact': '乐天市场发布大雨导致配送延迟的致歉公告',
            'geo_scope': 'national',
            'published_at': '2026-04-07',
            'url': 'https://example.com/rain-apr',
        }
        for f_start, f_end in ((date(2026, 7, 1), date(2026, 9, 30)), (date(2026, 10, 1), date(2026, 11, 15))):
            role_rain, reason_rain = anomaly_report.assign_role(
                {**rain_match, 'scores': dict(rain_match['scores'])},
                dict(rain_card),
                f_end,
                f_start,
                '日本',
                target,
                allow_wide_lookback=True,
            )
            self.assertEqual(role_rain, 'review', f'{f_start}: {reason_rain}')

        pilot_match = {
            'scores': {'metric': 2, 'relevance': 2, 'specificity': 2, 'authority': 1, 'recency': 1},
            'total_score': 8,
            'explains_direction': False,
            'mechanism': '乐天无人配送扩大至东京丰洲地域有助于提升配送体验',
        }
        pilot_card = {
            'title': '楽天無人配送、東京都江東区豊洲へ配送エリア拡大',
            'key_fact': '乐天集团扩大东京丰洲区域的自动配送机器人服务覆盖',
            'geo_scope': 'city',
            'published_at': '2026-09-10',
            'url': 'https://example.com/toyosu-robot',
        }
        role_pilot, reason_pilot = anomaly_report.assign_role(
            {**pilot_match, 'scores': dict(pilot_match['scores'])},
            dict(pilot_card),
            date(2026, 9, 30),
            date(2026, 7, 1),
            '日本',
            target,
        )
        self.assertEqual(role_pilot, 'review', reason_pilot)
        self.assertIn('局部区域或特定试点', reason_pilot)

    def test_macro_clue_persisted_in_quick_find_and_price_trust_macro_queries(self):
        price_q = anomaly_report._macro_fallback_queries(
            {'brands': ['TEMU'], 'directions': ['price'], 'items': [{'label': '价格有竞争力', 'gap': -3.6}]},
            'japan',
        )
        self.assertTrue(any('関税' in q or '少額輸入' in q for q in price_q), price_q)
        trust_q = anomaly_report._macro_fallback_queries(
            {'brands': ['SHEIN'], 'directions': ['trust'], 'items': [{'label': '货描相符', 'gap': -2.4}]},
            'mx',
        )
        self.assertTrue(any('Profeco' in q for q in trust_q), trust_q)

        run_payload = {
            'run_id': 'qf_macro_persist',
            'country_code': 'japan',
            'country_label': '日本',
            'field_start': '2026-07-01',
            'field_end': '2026-09-30',
            'brands': ['Rakuten'],
            'kpi_rows': [
                {'brand': 'Rakuten', 'question_id': 'C6_2', 'label': '配送可靠', 'dimension': 'Logistics',
                 'segment': kpi_anomaly.SEGMENT_TOTAL, 'horizon': 'current', 'prev': 46.0, 'curr': 44.0, 'gap': -2.0,
                 'baseline': 46.0, 'significant': True, 'rank_group': 'main'},
            ],
            'anomalies': [
                {'anomaly_id': 'A01', 'type': 'platform', 'rank_group': 'main', 'brands': ['Rakuten'],
                 'directions': ['logistics'], 'items': [
                     {'brand': 'Rakuten', 'question_id': 'C6_2', 'label': '配送可靠', 'dimension': 'Logistics',
                      'segment': kpi_anomaly.SEGMENT_TOTAL, 'horizon': 'current', 'prev': 46.0, 'curr': 44.0, 'gap': -2.0,
                      'baseline': 46.0, 'significant': True},
                 ]},
            ],
            'respondent_quotes': '',
        }

        def fake_macro_search(*args, **kwargs):
            return [{
                'platform_label': '行业',
                'is_macro_clue': True,
                '_macro_topic': True,
                'search_query_label': 'anomaly_macro_general',
                'title': 'ヤマト運輸と佐川急便が台風で全国配送遅延',
                'title_display_zh': '大和运输与佐川急便因台风在全国范围出现配送延迟',
                'summary': '大和运输与佐川急便因台风导致日本全国电商包裹延迟投递。',
                'article_body_excerpt': '大和运输与佐川急便受台风影响在日本全国出现配送延迟。',
                'article_url': 'https://news.example.jp/macro-carrier',
                'source_name': 'NHK',
                'published_at': '2026-08-20',
            }]

        res = anomaly_report.quick_find_group_evidence(
            [],
            run_payload,
            'P0001',
            country_code='japan',
            api_settings={},
            search_fn=fake_macro_search,
        )
        self.assertTrue(res['fresh_rows'] and res['fresh_rows'][0].get('is_macro_clue') is True)
        self.assertTrue(any(c.get('is_macro_clue') for c in (res['group_line'].get('cards') or [])))

    def test_drop_off_topic_filters_competitor_only_and_keeps_chinese_delivery_reviews(self):
        from datetime import date

        comp_card = {
            'anomaly_id': 'P0001',
            'article_id': 'C1',
            'role': 'review',
            'role_label': '待复核',
            'role_reason': '本地方向核查：方向相反',
            'key_fact': 'YouTube与Mercado Libre在墨西哥上线Shopping联盟计划，创作者可挂商品导购',
            'title': 'YouTube与Mercado Libre在墨西哥上线Shopping联盟',
            'url': 'https://ex.com/comp-ml',
        }
        shop_card = {
            'anomaly_id': 'P0002',
            'article_id': 'C2',
            'role': 'review',
            'role_label': '待复核',
            'role_reason': '仅系平台内个别第三方店铺公告',
            'key_fact': '店铺A公告因旧正月调整发货',
            'title': 'ShopA 发货延迟',
            'url': 'https://ex.com/shop-a',
        }
        self.assertFalse(platform_attribution.on_topic(comp_card, '内容', ['短视频有吸引力'], 'TikTok Shop'))
        self.assertTrue(platform_attribution.on_topic(shop_card, '物流配送', ['配送可靠'], 'Rakuten'))

        targets = {
            'P0001': {'anomaly_id': 'P0001', 'brands': ['TikTok Shop'], 'items': [{'question_id': 'C7_1', 'label': '短视频有吸引力', 'gap': -2.0}]},
            'P0002': {'anomaly_id': 'P0002', 'brands': ['Rakuten'], 'items': [{'question_id': 'C6_2', 'label': '配送可靠', 'gap': -2.0}]},
        }
        rows_by_id = {
            'C1': {'_anomaly_article_id': 'C1', 'platform_label': 'TikTok Shop', 'title': comp_card['title'], 'article_url': comp_card['url']},
            'C2': {'_anomaly_article_id': 'C2', 'platform_label': 'Rakuten', 'title': shop_card['title'], 'article_url': shop_card['url']},
        }
        with mock.patch.object(anomaly_report.local_nli, 'review_cards', return_value={'counts': {}}):
            _, attr_cards = anomaly_report._finalize_card_roles(
                [comp_card, shop_card], rows_by_id, targets, targets, {},
                field_start=date(2026, 7, 1), field_end=date(2026, 9, 30), country_code='mx',
            )
        comp_after = next(c for c in attr_cards if c['article_id'] == 'C1')
        shop_after = next(c for c in attr_cards if c['article_id'] == 'C2')
        self.assertEqual(comp_after['role'], 'background')
        self.assertEqual(shop_after['role'], 'review')


if __name__ == '__main__':
    unittest.main()
