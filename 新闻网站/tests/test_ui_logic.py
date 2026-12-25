import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

import web_app
import web_settings


class SettingsFileTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self._tmp.cleanup)
        patcher = patch.object(web_settings, 'APP_SETTINGS_PATH', Path(self._tmp.name) / 'settings.json')
        patcher.start()
        self.addCleanup(patcher.stop)
        web_settings._settings_cache = None
        self.addCleanup(lambda: setattr(web_settings, '_settings_cache', None))
        delays = patch.object(web_settings, '_SETTINGS_FILE_RETRY_DELAYS', (0, 0, 0))
        delays.start()
        self.addCleanup(delays.stop)

    def test_callers_cannot_change_each_others_copy(self):
        web_settings.write_app_settings({'a': {'b': [1]}})
        first = web_settings.read_app_settings()
        first['a']['b'].append(2)
        second = web_settings.read_app_settings()
        second['a']['b'].append(3)
        self.assertEqual(web_settings.read_app_settings(), {'a': {'b': [1]}})

    def test_repeat_reads_do_not_decrypt_again(self):
        web_settings.write_app_settings({'a': 1})
        web_settings.read_app_settings()
        with patch.object(web_settings, 'decrypt_settings_payload', side_effect=AssertionError('should use cache')):
            self.assertEqual(web_settings.read_app_settings(), {'a': 1})

    def test_write_is_visible_to_the_next_read(self):
        web_settings.write_app_settings({'a': 1})
        web_settings.read_app_settings()
        web_settings.write_app_settings({'a': 2})
        self.assertEqual(web_settings.read_app_settings(), {'a': 2})

    def test_change_from_another_process_is_picked_up(self):
        web_settings.write_app_settings({'a': 1})
        web_settings.read_app_settings()
        path = web_settings.APP_SETTINGS_PATH
        path.write_text(json.dumps({'a': 'changed elsewhere'}), encoding='utf-8')
        self.assertEqual(web_settings.read_app_settings(), {'a': 'changed elsewhere'})

    def test_write_retries_when_the_file_is_briefly_locked(self):
        web_settings.write_app_settings({'a': 1})
        real_replace = web_settings.os.replace
        calls = []

        def flaky(src, dst):
            calls.append(src)
            if len(calls) < 3:
                raise PermissionError(5, 'denied')
            return real_replace(src, dst)

        with patch.object(web_settings.os, 'replace', side_effect=flaky):
            web_settings.write_app_settings({'a': 2})
        self.assertEqual(len(calls), 3)
        self.assertEqual(web_settings.read_app_settings(), {'a': 2})

    def test_locked_file_is_not_reported_as_empty_settings(self):
        web_settings.write_app_settings({'keep': 'me'})
        web_settings.read_app_settings()
        web_settings.APP_SETTINGS_PATH.write_text(json.dumps({'keep': 'newer'}), encoding='utf-8')
        with patch.object(Path, 'read_text', side_effect=PermissionError(5, 'denied')):
            self.assertEqual(web_settings.read_app_settings(), {'keep': 'me'})

    def test_locked_file_without_a_cached_copy_raises_instead_of_returning_empty(self):
        web_settings.write_app_settings({'keep': 'me'})
        with patch.object(Path, 'read_text', side_effect=PermissionError(5, 'denied')):
            with self.assertRaises(PermissionError):
                web_settings.read_app_settings()

    def test_concurrent_writers_all_succeed(self):
        errors = []

        def writer(value):
            try:
                web_settings.write_app_settings({'value': value})
            except Exception as exc:
                errors.append(exc)

        threads = [threading.Thread(target=writer, args=(i,)) for i in range(16)]
        [t.start() for t in threads]
        [t.join() for t in threads]
        self.assertEqual(errors, [])
        self.assertIn(web_settings.read_app_settings()['value'], range(16))


class TaskRoutesTest(unittest.TestCase):
    def test_missing_task_redirects_with_an_error_the_page_can_show(self):
        client = web_app.app.test_client()
        with patch.object(web_app, 'load_persisted_job', return_value=None), \
                patch.object(web_app, 'user_auth_required', return_value=False, create=True):
            with web_app.app.test_request_context('/tasks/nope/result'):
                response = web_app.task_result_page('nope')
        self.assertIn('task_error=not_found', response.headers['Location'])

    def test_output_scan_runs_once_per_task_in_a_request(self):
        job = {'task_kind': 'news', 'job_id': 'abc'}
        with patch.object(web_app, '_find_completed_output_for_job', return_value={'x': 1}) as finder:
            with web_app.app.test_request_context('/'):
                self.assertEqual(web_app.completed_output_for_job(job), {'x': 1})
                self.assertEqual(web_app.completed_output_for_job(job), {'x': 1})
            with web_app.app.test_request_context('/'):
                web_app.completed_output_for_job(job)
        self.assertEqual(finder.call_count, 2)

    def test_reversed_custom_dates_reach_the_crawler_in_order(self):
        form = web_app._DictFormWrapper({
            'country_code': 'japan', 'date_mode': 'range',
            'start_date': '2026-11-06', 'end_date': '2026-11-01',
        })
        argv, _, _ = web_app.build_news_crawler_argv(form)
        self.assertEqual(argv[argv.index('--start-date') + 1], '2026-11-01')
        self.assertEqual(argv[argv.index('--end-date') + 1], '2026-11-06')


class TemplateRulesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        project = Path(__file__).resolve().parent.parent
        cls.script = (project / 'static' / 'workspace.js').read_text(encoding='utf-8')
        cls.styles = (project / 'static' / 'workspace.css').read_text(encoding='utf-8')

    def test_real_tasks_are_identified_by_id_before_config(self):
        body = self.script.split('function taskRowDedupeKey(row) {', 1)[1].split('\n}', 1)[0]
        self.assertLess(body.index('taskRowRealId(row)'), body.index('taskRowConfigKey(row)'))

    def test_task_table_cannot_push_the_page_past_its_edge(self):
        self.assertIn('grid-template-columns:minmax(0,1fr)', self.styles.split('.task-board{', 1)[1].split('}', 1)[0])

    def test_hidden_modules_do_not_fetch_their_data(self):
        dashboard = self.script.split('async function refreshSystemTokenDashboard() {', 1)[1].split('\n}', 1)[0]
        self.assertIn("closest('[data-user-module]')?.hidden", dashboard)
        logs = self.script.split('async function refreshEmailLogs() {', 1)[1].split('\n}', 1)[0]
        self.assertLess(logs.index("closest('[data-user-module]')?.hidden"), logs.index('fetch('))

    def test_language_refresh_keeps_finished_steps_and_estimate(self):
        body = self.script.split('function refreshRunningLanguageText() {', 1)[1].split('\n}', 1)[0]
        self.assertIn('updateRunningSteps(isComplete ? 100 : percent', body)
        estimate = self.script.split('function updateRunningEstimatedTime(percent, status) {', 1)[1].split('\n}', 1)[0]
        self.assertIn('delete runningTaskIdNode.dataset.i18n', estimate)


if __name__ == '__main__':
    unittest.main()
