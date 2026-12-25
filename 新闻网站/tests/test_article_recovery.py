import json
import unittest
from unittest.mock import Mock, patch
import requests
from bs4 import BeautifulSoup
import article_content
import article_recovery
import xlsx_source_test as crawler


def response(html, url='https://example.com/story', status=200):
    r=requests.Response();r._content=html.encode();r.status_code=status;r.url=url;r.encoding='utf-8';return r


class ArticleRecoveryTest(unittest.TestCase):
    def test_google_resolver_reads_old_workbench_metadata(self):
        session=Mock();session._crawler_deadline=None
        session.post.return_value=response(r'[["garturlres","https://example.com/story"]]')
        # Google returns escaped JSON embedded inside another JSON string.
        session.post.return_value._content=b'\\"garturlres\\",\\"https://example.com/story\\"'
        page=response('<div data-n-a-ts="1730000000" data-n-a-sg="abc_DEF"></div>','https://news.google.com/rss/articles/token')
        self.assertEqual(article_recovery.resolve_google(session,page.url,lambda s,u:page),'https://example.com/story')

    def test_robots_or_http_denial_is_not_sent_to_browser(self):
        denied=response('denied',status=403)
        with patch.object(crawler,'fetch',return_value=denied), patch.object(article_recovery,'render_response') as render:
            self.assertIs(crawler.fetch_article_response(Mock(),denied.url),denied)
        render.assert_not_called()

    def test_dynamic_page_can_use_rendered_body(self):
        original=response('<script>load()</script><p>tiny</p>')
        rendered=response('<article><p>'+('real reporting text '*40)+'</p></article>')
        with patch.object(crawler,'fetch',return_value=original), patch.object(article_recovery,'render_response',return_value=rendered):
            result=crawler.fetch_article_response(Mock(),original.url)
        self.assertTrue(getattr(result,'_content',None));self.assertIn('real reporting',result.text)

    def test_existing_article_pages_are_joined(self):
        base='https://news.yahoo.co.jp/articles/abc123'
        first=response('<article><p>First page material.</p><a href="?page=2">Next</a></article>',base)
        second=response('<article><p>Second page material.</p></article>',base+'?page=2')
        out=article_recovery.follow_pagination(first,Mock(),lambda s,u:second)
        self.assertIn('First page material.',out.text);self.assertIn('Second page material.',out.text)

    def test_no_private_network_for_browser(self):
        with patch.object(article_recovery.subprocess,'Popen') as spawn:
            self.assertIsNone(article_recovery.render_response('http://127.0.0.1/x',Mock()))
        spawn.assert_not_called()

    def test_msn_preserves_syndication_attribution(self):
        url='https://www.msn.com/en-us/news/business/story/ar-ABC123'
        content={'title':'News title','body':'<p>'+('reported facts '*30)+'</p>',
                 'publishedDateTime':'2026-10-26','provider':{'name':'Example publisher'},
                 'sourceHref':'https://example.com/story'}
        payload=response(json.dumps(content),'https://assets.msn.com/content/view/v2/Detail/en-us/ABC123')
        got=article_recovery.msn_article(Mock(),url,lambda session,target:payload)
        self.assertEqual(got.url,url);self.assertIn('Example publisher',got.text);self.assertIn('https://example.com/story',got.text)
        self.assertEqual(article_content.extract_content(BeautifulSoup(got.text,'lxml')).access,'body')

    def test_google_consent_is_not_saved_as_a_news_article(self):
        item=response('<title>Before you continue</title><p>privacy choices</p>','https://consent.google.com/m')
        with patch.object(crawler,'fetch_article_response',return_value=item):
            result=crawler.extract_article_metadata('https://news.google.com/rss/articles/token',Mock(),
                crawler.parse_dt('2026-10-20'),crawler.parse_dt('2026-10-27'),
                published_at_hint=crawler.parse_dt('2026-10-26'),title_hint='Actual headline')
        self.assertIsNone(result)


if __name__=='__main__': unittest.main()
