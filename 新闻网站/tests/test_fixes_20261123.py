"""2026-11-23 测试挑错后修复项的回归测试：下载权限、删除记录清文件、日志脱敏、导出清洗、Word 时间提示、读表警告等。"""
import json
import logging
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

PROJECT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_DIR))

import anomaly_report  # noqa: E402
import kpi_anomaly  # noqa: E402
import kpi_table_reader  # noqa: E402
import news_summary  # noqa: E402
import platform_attribution  # noqa: E402


class ExportCleaningTest(unittest.TestCase):
    def test_control_characters_are_removed_from_exports(self):
        self.assertEqual(anomaly_report.clean_export_text('第一行\x0b第二行\x0c第三\x01行'), '第一行 第二行 第三行')
        cleaned = anomaly_report.clean_export_data({'a': ['x\x0by', ('z\x02',)], 'n': 3})
        self.assertEqual(cleaned, {'a': ['x y', ['z']], 'n': 3})

    def test_excel_text_starting_with_equals_is_not_a_formula(self):
        from openpyxl import Workbook
        workbook = Workbook()
        workbook.active['A1'] = '=HYPERLINK("http://evil")'
        workbook.active['A2'] = 'plain'
        anomaly_report._neutralize_excel_formulas(workbook)
        self.assertEqual(workbook.active['A1'].data_type, 's')
        self.assertEqual(workbook.active['A2'].value, 'plain')


class BrandMatchingTest(unittest.TestCase):
    def test_brand_names_match_whole_words_only(self):
        # 调用方传入的是小写后的文字
        self.assertTrue(anomaly_report._brand_term_in_text('shein', 'shein abre loja em são paulo'))
        self.assertFalse(anomaly_report._brand_term_in_text('shein', 'sheinbaum anuncia aranceles'))
        self.assertFalse(anomaly_report._brand_term_in_text('temu', 'lluvias en temuco'))
        self.assertFalse(anomaly_report._brand_term_in_text('amazon', 'incendios en el amazonas'))


class FlatChangeSignTest(unittest.TestCase):
    def test_rounded_zero_has_no_sign(self):
        for value in (0, 0.0, -0.0, 0.004, -0.004):
            with self.subTest(value=value):
                self.assertNotIn('+', str(platform_attribution._signed_number(value)))
                self.assertNotIn('-', str(platform_attribution._signed_number(value)))
        self.assertTrue(str(platform_attribution._signed_number(1.2)).startswith('+'))
        self.assertTrue(str(platform_attribution._signed_number(-1.2)).startswith('-'))


class QcNoteLabelTest(unittest.TestCase):
    def test_internal_qc_notes_are_stripped_from_labels(self):
        self.assertEqual(kpi_anomaly.clean_label_qc_notes('商品质量好(B2_1删后回溯)'), '商品质量好')
        self.assertEqual(kpi_anomaly.clean_label_qc_notes('配送快（B2_3并行）'), '配送快')
        self.assertEqual(kpi_anomaly.clean_label_qc_notes('价格（含运费）'), '价格（含运费）')


class PeriodComparabilityTest(unittest.TestCase):
    def test_mixed_granularity_and_unknown_periods_are_dropped(self):
        kept, dropped, note = kpi_table_reader.comparable_periods(['Pre-launch', '26Q3', '26Q4'])
        self.assertEqual(kept, ['26Q3', '26Q4'])
        self.assertEqual(dropped, ['Pre-launch'])
        self.assertIn('Pre-launch', note)
        kept, dropped, _ = kpi_table_reader.comparable_periods(['25Q4', '26Q3', '26Q4', '2026'])
        self.assertEqual(kept, ['25Q4', '26Q3', '26Q4'])
        self.assertEqual(dropped, ['2026'])

    def test_all_zero_period_is_placeholder(self):
        self.assertEqual(kpi_table_reader.zero_placeholder_periods({'26Q3': [10, 20], '26Q4': [0, 0, 0], '26Q2': [0]}), ['26Q4'])


class ReadWarningsTest(unittest.TestCase):
    def _row(self, brand, question, prev, curr, segment=''):
        return kpi_table_reader.LongRow(brand=brand, question=question, label=question, segment=segment, prev=prev, curr=curr, n_prev=500, n_curr=500)

    def test_conflicting_duplicate_rows_are_reported(self):
        table = kpi_table_reader.LongTable(rows=[
            self._row('Amazon', 'C1_1', 30, 32),
            self._row('Amazon', 'C1_1', 30, 32),   # 完全重复：不提示
            self._row('Amazon', 'C4_5', 20, 25),
            self._row('Amazon', 'C4_5', 21, 24),   # 数值不同但方向相同：提示
        ], periods=('26Q3', '26Q4'))
        records, warnings = kpi_anomaly._long_records(table, {})
        self.assertEqual(len(records), 2)
        joined = '\n'.join(warnings)
        self.assertIn('C4_5', joined)
        self.assertNotIn('C1_1', joined)
        self.assertIn('只用了第一行', joined)

    def test_conflicting_rows_that_change_the_conclusion_stop_the_upload(self):
        for rows, needle in (
            ([self._row('Amazon', 'NPS', 20, 23), self._row('Amazon', 'NPS', 35, 34)], 'Amazon NPS'),   # NPS 不一致
            ([self._row('Amazon', 'C4_5', 20, 25), self._row('Amazon', 'C4_5', 21, 19)], 'Amazon C4_5'),   # 方向相反
        ):
            with self.subTest(needle=needle):
                table = kpi_table_reader.LongTable(rows=rows, periods=('26Q3', '26Q4'))
                with self.assertRaises(ValueError) as ctx:
                    kpi_anomaly._long_records(table, {})
                self.assertIn(needle, str(ctx.exception))
                self.assertIn('删掉错的一行', str(ctx.exception))

    def test_values_above_100_are_reported(self):
        table = kpi_table_reader.LongTable(rows=[self._row('Amazon', 'C1_1', 30, 32), self._row('Amazon', 'C4_5', 480, 520)], periods=('26Q3', '26Q4'))
        with mock.patch.object(kpi_anomaly, 'read_kpi_file', return_value=(kpi_anomaly._long_records(table, {})[0], [], [])):
            result = kpi_anomaly.analyze_kpi_file(Path('fake.xlsx'))
        joined = '\n'.join(result.warnings)
        self.assertIn('不在 0–100', joined)
        self.assertIn('Amazon C4_5', joined)
        self.assertNotIn('Amazon C1_1', joined.split('不在 0–100')[1].split('\n')[0])
        # 超出 100 的行不进推荐和显著性，提示里写出数值
        self.assertNotIn('C4_5', [r.question_id for r in result.records])
        self.assertIn('480 → 520', joined)

    def test_negative_percentages_are_excluded_before_recommendation(self):
        # 第 7 轮 F1：百分比题 −20 → 20 曾被算成 +40 pt、显著、默认推荐
        table = kpi_table_reader.LongTable(rows=[
            self._row('Amazon', 'NPS', 18, 20), self._row('Amazon', 'C1_1', 30, 32), self._row('Amazon', 'C4_5', -20, 20),
        ], periods=('26Q3', '26Q4'))
        with mock.patch.object(kpi_anomaly, 'read_kpi_file', return_value=(kpi_anomaly._long_records(table, {})[0], [], [])):
            result = kpi_anomaly.analyze_kpi_file(Path('fake.xlsx'))
        joined = '\n'.join(result.warnings)
        self.assertIn('不在 0–100', joined)
        self.assertIn('Amazon C4_5（-20 → 20）', joined)
        self.assertNotIn('C4_5', [r.question_id for r in result.records])
        self.assertFalse(any('C4_5' in str(item) for a in result.anomalies for item in a.items))
        # NPS 可以是负数，照收
        self.assertIn('NPS', [r.question_id for r in result.records])

    def test_out_of_range_long_term_baseline_only_drops_the_long_view(self):
        records = kpi_anomaly._long_records(kpi_table_reader.LongTable(rows=[
            self._row('Amazon', 'NPS', 18, 20), self._row('Amazon', 'C1_1', 30, 34),
        ], periods=('26Q3', '26Q4')), {})[0]
        for r in records:
            r.baseline, r.baseline_period = (-15.0 if r.question_id == 'C1_1' else 10.0), '25Q4'
        with mock.patch.object(kpi_anomaly, 'read_kpi_file', return_value=(records, [], [])):
            result = kpi_anomaly.analyze_kpi_file(Path('fake.xlsx'))
        c1 = next(r for r in result.records if r.question_id == 'C1_1')
        self.assertIsNone(c1.baseline)          # 长线看去掉
        self.assertEqual(c1.gap, 4)             # 本期比较照常
        self.assertIn('长线对比期的数值越界', '\n'.join(result.warnings))
        self.assertEqual(next(r for r in result.records if r.question_id == 'NPS').baseline, 10.0)


class NewsTypeTest(unittest.TestCase):
    def test_coupon_is_payment_and_delivery_is_not_live_content(self):
        with mock.patch.object(news_summary, 'summary_full_context_text', side_effect=lambda row, item, include_generated_detail=False: row['text']), \
                mock.patch.object(news_summary, 'is_financial_result_notice', return_value=False):
            self.assertEqual(news_summary.summary_news_type({'text': 'Mercado Libre lanza cupones de descuento'}), 'payment')
            self.assertEqual(news_summary.summary_news_type({'text': 'Nuevo cupom para frete'}), 'payment')
            self.assertNotEqual(news_summary.summary_news_type({'text': 'Faster delivery in Monterrey'}), 'content')
            self.assertEqual(news_summary.summary_news_type({'text': 'TikTok Shop live shopping event'}), 'content')


class WordTimeHintTest(unittest.TestCase):
    def test_news_before_fieldwork_is_flagged(self):
        def card(url, published, role='main'):
            return {'anomaly_id': 'P0001', 'role': role, 'role_label': '主因', 'total_score': 8, 'key_fact': f'事实 {url}', 'url': url,
                    'title': url, 'source_tier': 'C', 'published_at': published, 'mechanism': '机制'}
        run = {'country_label': '墨西哥', 'country_code': 'mx', 'source_filename': 'qc.xlsx', 'field_start': '2026-10-01',
               'platform_briefs': [{'platform': 'Amazon', 'attribution': '归因句'}],
               'attribution_targets': {'P0001': {'brand': 'Amazon', 'metrics': 'C4_5 价格'}},
               'attribution_evidence': [card('https://example.com/old', '2026-08-15'), card('https://example.com/new', '2026-10-05')]}
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'report.docx'
            anomaly_report.write_word_report(path, run, [], [], [])
            with zipfile.ZipFile(path) as archive:
                document = archive.read('word/document.xml').decode('utf-8')
        self.assertEqual(document.count('时间提示：'), 1)
        self.assertIn('发布于本期访问期（2026-10-01 起）之前', document)
        self.assertIn('有 1 条发布于本期访问期', document)
        # 没有访问期时不提示
        run.pop('field_start')
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'report.docx'
            anomaly_report.write_word_report(path, run, [], [], [])
            with zipfile.ZipFile(path) as archive:
                self.assertNotIn('时间提示：', archive.read('word/document.xml').decode('utf-8'))


class RunFilesTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        patches = [mock.patch.object(anomaly_report, 'ANOMALY_RUN_DIR', base / 'runs'),
                   mock.patch.object(anomaly_report, 'ANOMALY_REPORT_OUTPUT_DIR', base / 'reports')]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        (base / 'runs' / 'uploads').mkdir(parents=True)
        (base / 'reports').mkdir()

    def _write(self, folder, name):
        path = Path(self.tmp.name) / folder / name
        path.write_text('x', encoding='utf-8')
        return path

    def test_delete_run_removes_only_its_own_files(self):
        upload = self._write('runs/uploads', 'a.xlsx')
        own_doc = self._write('reports', 'own.docx')
        shared_doc = self._write('reports', 'shared.docx')
        outside = Path(self.tmp.name) / 'outside.xlsx'
        outside.write_text('x', encoding='utf-8')
        run_a = anomaly_report.save_run({'upload_path': str(upload), 'prev_upload_path': str(outside),
                                         'downloads': {'word': '/api/anomaly/download/own.docx', 'other': '/api/anomaly/download/shared.docx'}})
        anomaly_report.save_run({'downloads': {'word': '/api/anomaly/download/shared.docx'}})
        names = {p.name for p in anomaly_report.run_file_paths(anomaly_report.load_run(run_a))}
        self.assertTrue({'a.xlsx', 'own.docx', 'shared.docx'} <= names)
        self.assertTrue(anomaly_report.delete_run(run_a))
        self.assertFalse(upload.exists())
        self.assertFalse(own_doc.exists())
        self.assertTrue(shared_doc.exists())   # 另一条记录还在用
        self.assertTrue(outside.exists())      # 不在上传 / 报告目录里的文件不碰

    def test_save_run_retries_permission_error_and_handles_concurrency(self):
        import threading
        real_replace = Path.replace
        calls = []

        def flaky_replace(self_path, target):
            calls.append(self_path)
            if len(calls) < 3:
                raise PermissionError(5, 'denied')
            return real_replace(self_path, target)

        with mock.patch.object(anomaly_report, '_RUN_FILE_RETRY_DELAYS', (0, 0, 0, 0)), \
                mock.patch.object(Path, 'replace', autospec=True, side_effect=flaky_replace):
            rid = anomaly_report.save_run({'step': 'retry-ok'})
        self.assertEqual(len(calls), 3)
        self.assertEqual(anomaly_report.load_run(rid)['step'], 'retry-ok')

        errors = []

        def worker(idx):
            try:
                for step in range(8):
                    anomaly_report.save_run({'worker': idx, 'step': step}, rid)
                    loaded = anomaly_report.load_run(rid)
                    assert loaded['run_id'] == rid
            except Exception as exc:
                errors.append(exc)

        threads = [threading.Thread(target=worker, args=(i,)) for i in range(6)]
        [t.start() for t in threads]
        [t.join() for t in threads]
        self.assertEqual(errors, [])

    def test_locale_files_contain_required_keys(self):
        for name in ('zh-CN.json', 'en-US.json'):
            data = json.loads((PROJECT_DIR / 'locales' / name).read_text(encoding='utf-8'))
            for key in ('websiteUrl', 'openAnomalyRun', 'resultLibraryTotal', 'taskTotal'):
                with self.subTest(locale=name, key=key):
                    self.assertTrue(str(data.get(key) or '').strip())


class LogRedactionTest(unittest.TestCase):
    def test_auth_session_is_masked(self):
        import web_app
        record = logging.LogRecord('werkzeug', logging.INFO, __file__, 1, '"GET /?auth_session=%s&x=1 HTTP/1.1" 200', ('v1.SECRET.TOKEN',), None)
        self.assertTrue(web_app._RedactAuthSessionFilter().filter(record))
        message = record.getMessage()
        self.assertNotIn('SECRET', message)
        self.assertIn('auth_session=***&x=1', message)


class WebFixesTest(unittest.TestCase):
    def setUp(self):
        import web_app
        self.web_app = web_app
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        originals = (web_app.APP_SETTINGS_PATH, web_app.db_store.DEFAULT_DB_PATH, anomaly_report.ANOMALY_RUN_DIR,
                     web_app.ANOMALY_UPLOAD_DIR, anomaly_report.ANOMALY_REPORT_OUTPUT_DIR)
        web_app.APP_SETTINGS_PATH = base / 'settings.json'
        web_app.db_store.DEFAULT_DB_PATH = base / 'news.db'
        anomaly_report.ANOMALY_RUN_DIR = base / 'runs'
        web_app.ANOMALY_UPLOAD_DIR = base / 'runs' / 'uploads'
        anomaly_report.ANOMALY_REPORT_OUTPUT_DIR = base / 'reports'
        anomaly_report.ANOMALY_REPORT_OUTPUT_DIR.mkdir(parents=True)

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

    def test_favicon_is_served_without_login(self):
        response = self.web_app.app.test_client().get('/favicon.ico')
        self.assertEqual(response.status_code, 200)
        self.assertIn('svg', response.mimetype)
        response.close()

    def test_report_download_checks_record_owner(self):
        for name in ('mine.docx', 'theirs.docx', 'orphan.docx'):
            (anomaly_report.ANOMALY_REPORT_OUTPUT_DIR / name).write_bytes(b'PK')
        anomaly_report.save_run({'downloads': {'word': '/api/anomaly/download/mine.docx'}})
        anomaly_report.save_run({'owner_key': 'someone-else', 'downloads': {'word': '/api/anomaly/download/theirs.docx'}})
        for name, status in (('mine.docx', 200), ('theirs.docx', 403), ('orphan.docx', 200)):
            with self.subTest(name=name):
                response = self.client.get(f'/api/anomaly/download/{name}')
                self.assertEqual(response.status_code, status)
                response.close()
        # 普通账号：不是自己的记录、没有归属的旧文件都不能下
        with mock.patch.object(self.web_app, 'current_user_role', return_value='user'), \
                mock.patch.object(self.web_app, 'current_task_owner_key', return_value='someone-else'):
            for name, status in (('theirs.docx', 200), ('mine.docx', 403), ('orphan.docx', 403)):
                with self.subTest(user_name=name):
                    response = self.client.get(f'/api/anomaly/download/{name}')
                    self.assertEqual(response.status_code, status)
                    response.close()

    def test_result_library_scope(self):
        with self.web_app.app.test_request_context('/'):
            with mock.patch.object(self.web_app, 'current_user_role', return_value='admin'):
                self.assertEqual(self.web_app.result_library_owner_scope(), '')
            with mock.patch.object(self.web_app, 'current_user_role', return_value='user'), \
                    mock.patch.object(self.web_app, 'current_task_owner_key', return_value='u1'):
                self.assertEqual(self.web_app.result_library_owner_scope(), 'u1')
            with mock.patch.object(self.web_app, 'current_user_role', return_value='user'), \
                    mock.patch.object(self.web_app, 'current_task_owner_key', return_value=''):
                self.assertIsNone(self.web_app.result_library_owner_scope())
                self.assertEqual(self.web_app.build_result_library_rows(owner_key=None), [])
        response = self.client.get('/api/result-library')
        self.assertEqual(response.status_code, 200)   # 不再只给管理员

    def test_anomaly_run_link(self):
        with self.web_app.app.test_request_context('/'):
            link = self.web_app.anomaly_run_link({'anomaly_run_id': '20261123_002808_8e39b1'}, 'mx')
            self.assertIn('anomaly_run=20261123_002808_8e39b1', link)
            self.assertTrue(link.endswith('#user-anomaly-section'))
            self.assertEqual(self.web_app.anomaly_run_link({'anomaly_run_id': '"><script>'}, 'mx').count('<'), 0)
            self.assertEqual(self.web_app.anomaly_run_link({}, 'mx'), '')

    def test_threshold_rejects_nan_and_inf(self):
        self.assertEqual(self.web_app._anomaly_threshold('', 3.0), 3.0)
        self.assertEqual(self.web_app._anomaly_threshold('2.5', 3.0), 2.5)
        for bad in ('nan', 'inf', '-inf', 'abc'):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.web_app._anomaly_threshold(bad, 3.0)

    def test_field_dates_are_validated_and_compared_as_dates(self):
        self.assertEqual(self.web_app._anomaly_field_date_pair('2026-10-5', '2026-9-30'), ('2026-09-30', '2026-10-05'))
        self.assertEqual(self.web_app._anomaly_field_date_pair('2026/10/01', ''), ('2026-10-01', ''))
        with self.assertRaises(ValueError):
            self.web_app._anomaly_field_date_pair('garbage', '2026-10-01')

    def test_country_hints_in_file_names(self):
        detect = self.web_app._detect_country_from_hints
        for name in ('Relatório de NPS 26Q4.xlsx', 'Informe de resultados.xlsx', '看数模板_cn_en.xlsx',
                     'TTS_NPS_26Q4_含ID_V1.xlsx', 'NPS_26Q4_保留ID.xlsx', '26Q4_report_with_ID_list.xlsx'):
            with self.subTest(name=name):
                self.assertEqual(detect(name), '')
        self.assertEqual(detect('MX_TTS_NPS_QC_1112.xlsx'), self.web_app.normalize_country_request('mx'))
        self.assertEqual(detect('DE_NPS_26Q4.xlsx'), self.web_app.normalize_country_request('germany'))
        self.assertEqual(detect('ID_NPS_26Q4.xlsx'), self.web_app.normalize_country_request('id'))

    def test_search_plan_does_not_bump_config_version(self):
        with self.web_app.app.test_request_context('/'), \
                mock.patch.object(self.web_app, 'bump_user_config_version') as bump:
            self.web_app.write_anomaly_search_plan('mx', {'queries': ['x']})
            bump.assert_not_called()


class LocalNliSpeedTests(unittest.TestCase):
    """“核对证据”这一步：背景新闻不跑模型、有进度、相同输入只算一次。"""

    def test_background_cards_skipped_and_progress_reported(self):
        import local_nli
        target = {'A1': {'items': [{'brand': 'Amazon', 'label': '物流速度快', 'question_id': 'Q1', 'gap': 3.0}]}}
        rows = {'n1': {'article_body_excerpt': 'x' * 80}, 'n2': {'article_body_excerpt': 'y' * 80}}
        bg = {'article_id': 'n1', 'anomaly_id': 'A1', 'role': 'background', 'role_label': '背景'}
        main = {'article_id': 'n2', 'anomaly_id': 'A1', 'role': 'main', 'role_label': '主要证据'}
        seen = []
        with mock.patch.object(local_nli, 'judge', side_effect=AssertionError('不该跑模型')):
            local_nli.review_cards([bg, main], rows, target, lambda row, brand: False, 'japan',
                                   progress=lambda done, total: seen.append((done, total)))
        self.assertEqual(bg['local_nli'], [])
        self.assertEqual(main['local_nli'][0]['status'], 'brand_unknown')
        self.assertEqual(seen[0], (0, 1))
        self.assertEqual(seen[-1], (1, 1))

    def test_same_input_inferred_once(self):
        import numpy as np
        import local_nli
        local_nli._infer_cached.cache_clear()
        fake = (np.array([0.1, 0.2]), np.array([0.7, 0.1]), 'p')
        with mock.patch.object(local_nli, '_infer_cached', wraps=None) as cached:
            cached.return_value = fake
            a = local_nli.infer('p', 'up', 'down')
            a[0][0] = 9  # 调用方改返回值不能污染缓存
            b = local_nli.infer('p', 'up', 'down')
        self.assertEqual(float(b[0][0]), 0.1)
        self.assertTrue(hasattr(local_nli._infer_cached, 'cache_info'))


if __name__ == '__main__':
    unittest.main()
