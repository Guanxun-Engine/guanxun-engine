import unittest
from datetime import datetime
from unittest import mock

import web_app


def ts(text):
    return datetime.fromisoformat(text).timestamp()


def news_job(job_id, status, owner='admin'):
    return {
        'job_id': job_id,
        'task_kind': 'news',
        'status': status,
        'owner_key': owner,
        'created_by': owner,
        'started_at': ts('2026-11-10T10:00:00'),
        'finished_at': ts('2026-11-10T10:05:00'),
    }


class CompletedTaskCountTests(unittest.TestCase):
    def setUp(self):
        web_app.DASHBOARD_COMPLETED_TASK_RECORDS_CACHE['records'] = None
        web_app.DASHBOARD_COMPLETED_TASK_RECORDS_CACHE['expires_at'] = 0
        web_app.SYSTEM_ACCOUNT_SUMMARY_CACHE['summary'] = None

    tearDown = setUp

    def records_for(self, jobs, output_for_job):
        with mock.patch.object(web_app, 'list_persisted_jobs', return_value=jobs), \
                mock.patch.object(web_app, 'completed_output_for_job', side_effect=output_for_job), \
                mock.patch.object(web_app, 'list_recent_output_dirs', return_value=[]):
            return web_app.iter_completed_task_stat_records()

    def test_failed_task_with_an_output_folder_is_not_a_completed_task(self):
        # A task that crawled articles and then failed leaves an output folder behind;
        # it used to be counted as completed on the account page.
        jobs = [news_job('done-1', 'completed'), news_job('failed-1', 'failed')]
        output_folder = {'path': 'outputs/failed-task-output', 'metadata': {}}
        records = self.records_for(jobs, lambda job: output_folder if job['status'] == 'failed' else {})
        self.assertEqual([record.get('task_id') for record in records], ['done-1'])

    def test_account_cards_count_the_same_tasks_as_the_top_10(self):
        records = [
            {'task_id': 'a', 'owner_key': 'admin', 'finished_at': ts('2026-11-10T10:05:00'), 'started_at': ts('2026-11-10T10:00:00')},
            {'task_id': 'b', 'owner_key': 'admin', 'finished_at': ts('2026-11-11T10:10:00'), 'started_at': ts('2026-11-11T10:00:00')},
            # No owner: shown nowhere in the Top 10, so not in the card either.
            {'task_id': 'c', 'finished_at': ts('2026-11-11T10:10:00'), 'started_at': ts('2026-11-11T10:00:00')},
            # Outside the chosen dates.
            {'task_id': 'd', 'owner_key': 'admin', 'finished_at': ts('2026-09-01T10:10:00'), 'started_at': ts('2026-09-01T10:00:00')},
        ]
        rows = [{'username': 'admin', 'department': 'NPS'}]
        with mock.patch.object(web_app, 'iter_completed_task_stat_records', return_value=records), \
                mock.patch.object(web_app, 'backfill_token_usage_records', return_value=None):
            cards = web_app.build_admin_dashboard_summary('2026-11-01', '2026-11-15', '', rows)
            summary = web_app.build_system_account_summary(rows, '2026-11-01', '2026-11-15', '')
        self.assertEqual(cards['completed_tasks'], 2)
        self.assertEqual(cards['completed_tasks'], sum(summary['user_completed_task_counts'].values()))
        self.assertEqual(cards['average_task_duration_seconds'], 450)


if __name__ == '__main__':
    unittest.main()
