import subprocess
import sys
import time
import unittest
from unittest.mock import patch

import requests
from bs4 import BeautifulSoup
import article_content
import article_recovery
import crawler_runtime
import xlsx_source_test as crawler


class DebugRegressions(unittest.TestCase):
    def test_long_search_summary_is_never_counted_as_body(self):
        row = crawler.build_search_only_article('https://example.com/a', 'News',
            crawler.parse_dt('2026-11-04'), summary='Public summary. ' * 100)
        self.assertEqual(row['content_access'], 'snippet')
        self.assertEqual(row['body_chars'], 0)
        self.assertGreater(row['snippet_chars'], 200)
        self.assertEqual(crawler.content_acquisition_summary([row])['snippet'], 1)

    def test_public_paywall_preview_is_retained_without_body_status(self):
        html = '<article><p>' + ('Public preview. ' * 100) + '</p><p>subscribe to continue</p></article>'
        result = article_content.extract_content(BeautifulSoup(html, 'lxml'))
        self.assertEqual(result.access, 'snippet')
        self.assertEqual(result.method, 'partial_paywall')
        self.assertIn('Public preview', result.text)

    def test_denial_returns_once_without_changing_headers(self):
        session = requests.Session()
        response = requests.Response()
        response.status_code = 403
        response._content = b'Forbidden'
        response.url = 'https://example.com/a'
        headers = dict(session.headers)
        with patch.object(crawler, 'fetch', return_value=response) as fetch:
            self.assertIs(crawler.fetch_article_response(session, response.url), response)
        self.assertEqual(dict(session.headers), headers)
        fetch.assert_called_once()

    def sleeping_process(self):
        return subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(10)'],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))

    def test_unresponsive_browser_is_terminated_and_slot_released(self):
        pool = article_recovery.PersistentBrowserPool(size=1)
        process = self.sleeping_process()
        pool.pool.get_nowait()
        pool.pool.put(process)
        try:
            start = time.monotonic()
            self.assertIsNone(pool.render('https://example.com', timeout_seconds=0.15))
            self.assertLess(time.monotonic() - start, 2)
            self.assertIsNotNone(process.poll())
            self.assertEqual(pool.pool.qsize(), 1)
            self.assertIsNone(pool.pool.queue[0])
        finally:
            pool._kill_proc(process)
            pool.shutdown()

    def test_browser_startup_has_deadline(self):
        pool = article_recovery.PersistentBrowserPool(size=1)
        process = self.sleeping_process()
        try:
            with patch.object(article_recovery.subprocess, 'Popen', return_value=process):
                start = time.monotonic()
                self.assertIsNone(pool.render('https://example.com', timeout_seconds=0.15))
                self.assertLess(time.monotonic() - start, 2)
            self.assertIsNotNone(process.poll())
        finally:
            pool._kill_proc(process)
            pool.shutdown()

    def test_browser_cancel_is_not_swallowed(self):
        session = requests.Session()
        with patch.object(article_recovery._PERSISTENT_BROWSER_POOL, 'render',
                          side_effect=crawler_runtime.CrawlCancelled('stopped')):
            with self.assertRaises(crawler_runtime.CrawlCancelled):
                original = requests.Response()
                original.url = "https://example.com"
                original.status_code = 200
                original._content = b"<script>load()</script>"
                article_recovery.render_response(original.url, session, original=original)


if __name__ == '__main__':
    unittest.main()
