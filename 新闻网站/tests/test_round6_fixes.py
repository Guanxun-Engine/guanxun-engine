import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

import anomaly_report as report
import test_deep_dive


class ManualLinesInStatusSheetTest(unittest.TestCase):
    def test_every_manual_line_is_listed_with_its_own_id(self):
        added = {'kind': 'group', 'added': True,
                 'segments': [{'text': '[+] ', 'style': 'up'}, {'text': 'NPS +2', 'style': 'bold'}, {'text': '：人工写的原因'}]}
        briefs = report.review_briefs([{'platform': 'Amazon', 'rich': [added, dict(added, manual_id='人工7')]}], '2026-10-31')
        self.assertEqual(report.review_status_rows(briefs),
                         [['Amazon', '人工1', 'NPS +2', '人工写的原因', '人工补充'],
                          ['Amazon', '人工7', 'NPS +2', '人工写的原因', '人工补充']])


class TrendWordsTest(unittest.TestCase):
    def test_coverage_trend_needs_a_count(self):
        line = {'kind': 'group', 'group_id': 'P0009', 'evidence_status': 'direct', 'refs': [],
                'claim': '日本媒体围绕SHEIN品质指摘的报道增多，可能削弱信任',
                'cards': [{'role': 'main', 'key_fact': '报道称SHEIN商品被检出有害物质'}],
                'segments': [{'text': '商品质量好(-5.4 pt)', 'style': 'bold'}, {'text': '：日本媒体围绕SHEIN品质指摘的报道增多，可能削弱信任'}]}
        out = report.review_briefs([{'platform': 'SHEIN', 'rich': [line]}], '')[0]['rich'][0]
        self.assertEqual(out['claim'], '日本媒体围绕SHEIN品质指摘的报道，可能削弱信任')
        self.assertNotIn('增多', ''.join(s['text'] for s in out['segments']))
        counted = dict(line, cards=[{'role': 'main', 'key_fact': '相关报道较上季的12篇增至30篇'}])
        self.assertIn('增多', report.review_briefs([{'platform': 'SHEIN', 'rich': [counted]}], '')[0]['rich'][0]['claim'])


class EstimatedDatesWordTest(unittest.TestCase):
    def test_word_front_page_says_the_dates_are_estimated(self):
        run = {'country_code': 'jp', 'country_label': '日本', 'field_start': '2026-10-01', 'field_end': '2026-12-31', 'field_dates_estimated': True}
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            path = Path(tmp) / 'r.docx'
            report.write_word_report(path, run, [], [], [])
            with zipfile.ZipFile(path) as z:
                self.assertIn('按季度推定，不是实际访问期', z.read('word/document.xml').decode('utf-8'))


class Round6WebTest(unittest.TestCase):
    def setUp(self):
        test_deep_dive.DeepDiveWebTest.setUp(self)   # 同一套临时设置、登录和一份墨西哥分析记录

    def test_estimate_flag_is_saved_and_cleared_by_manual_dates(self):
        post = lambda **body: self.client.post('/api/anomaly/update-settings', json={'run_id': self.run_id, **body}).get_json()
        self.assertTrue(post(field_start='2026-10-01', field_end='2026-12-31', field_dates_estimated=True)['ok'])
        self.assertTrue(report.load_run(self.run_id)['field_dates_estimated'])
        self.assertTrue(post(field_start='2026-10-05', field_end='2026-11-20')['ok'])
        self.assertFalse(report.load_run(self.run_id)['field_dates_estimated'])

    def test_merged_files_download_for_the_account_that_made_them(self):
        import web_app
        with web_app.app.test_request_context(), \
                mock.patch.object(web_app, 'current_user_role', return_value='user'), \
                mock.patch.object(web_app, 'current_task_owner_key', return_value='user:a'):
            web_app._record_merged_export_owner((Path('合并_日本_法国.docx'), Path('合并_日本_法国.xlsx')), ['r1', 'r2'])
            self.assertTrue(web_app._anomaly_download_allowed('合并_日本_法国.docx'))
            self.assertTrue(web_app._anomaly_download_allowed('合并_日本_法国.xlsx'))
            with mock.patch.object(web_app, 'current_task_owner_key', return_value='user:b'):
                self.assertFalse(web_app._anomaly_download_allowed('合并_日本_法国.docx'))

    def test_failed_auto_rebuild_drops_the_old_table(self):
        import web_app
        saved = Path(self.tmp.name) / 'report.json'
        saved.write_text(json.dumps({'platform_briefs': [], 'deep_dive': {'rows': [1]}}), encoding='utf-8')
        run = {'run_id': self.run_id, 'country_code': 'mx', 'last_report_json': str(saved), 'last_report': {'platform_briefs': [{'platform': 'x'}]}}
        with mock.patch.object(web_app, 'load_owned_anomaly_run', return_value=run), \
                mock.patch.object(web_app.anomaly_report_utils, 'build_synthesis_fn', return_value=None):
            with mock.patch.object(web_app.anomaly_report_utils, 'rebuild_deep_dive', return_value={'rows': []}):
                self.assertEqual(web_app._refresh_deep_dive_after_input_change(self.run_id), 'rebuilt')
            with mock.patch.object(web_app.anomaly_report_utils, 'rebuild_deep_dive', side_effect=ValueError('x')):
                self.assertEqual(web_app._refresh_deep_dive_after_input_change(self.run_id), 'dropped')
        self.assertNotIn('deep_dive', json.loads(saved.read_text(encoding='utf-8')))
        no_draft = {'run_id': self.run_id, 'country_code': 'mx'}
        with mock.patch.object(web_app, 'load_owned_anomaly_run', return_value=no_draft):
            self.assertEqual(web_app._refresh_deep_dive_after_input_change(self.run_id), '')


if __name__ == '__main__':
    unittest.main()
