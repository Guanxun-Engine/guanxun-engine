import json
import sys
import time
import unittest
from pathlib import Path
from datetime import datetime
from unittest.mock import Mock,patch
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from bs4 import BeautifulSoup
import requests
import article_content as content
import crawler_runtime as runtime
import news_crawler as news
import xlsx_source_test as crawler


def prose(count=7):
    return '\n'.join(f'Paragraph {i} reports a distinct public announcement about delivery, membership terms and marketplace services, with original context and specific details.' for i in range(count))


def response(html,url='https://example.test/news/item',status=200):
    item=requests.Response();item.status_code=status;item.url=url
    item._content=html.encode('utf-8');item._content_consumed=True
    item.encoding='utf-8';item.headers['Content-Type']='text/html'
    return item


class ArticleExtractionTests(unittest.TestCase):
    def parse(self,html):return content.extract_content(BeautifulSoup(html,'lxml'))

    def test_tiny_article_card_does_not_hide_main_body(self):
        html='<article><p>Short recommended story.</p></article><main>'+''.join('<p>'+p+'</p>' for p in prose().splitlines())+'</main>'
        item=self.parse(html)
        self.assertEqual(item.access,'body');self.assertIn('Paragraph 6',item.text)

    def test_nested_json_ld_body_without_visible_paragraphs(self):
        ld={'@graph':[{'@type':'NewsArticle','articleBody':prose(),'datePublished':'2026-10-24'}]}
        item=self.parse('<script type="application/ld+json">'+json.dumps(ld)+'</script>')
        self.assertEqual(item.method,'json_ld');self.assertIn('2026-10-24',item.published_candidates)

    def test_next_data_article_body_and_epoch_date(self):
        data={'props':{'pageProps':{'article':{'body':prose(),'publishedAt':1792800000000}}}}
        item=self.parse('<script id="__NEXT_DATA__">'+json.dumps(data)+'</script>')
        self.assertEqual(item.access,'body');self.assertEqual(item.method,'next_data')
        self.assertTrue(item.published_candidates[0].startswith('2026-'))

    def test_div_and_br_press_release(self):
        item=self.parse('<main><div>'+prose().replace('\n','<br><br>')+'</div></main>')
        self.assertEqual(item.access,'body')

    def test_invisible_script_words_do_not_create_paywall(self):
        item=self.parse('<script>var x="subscribe to continue paywall";</script><article><p>'+prose()+'</p></article>')
        self.assertEqual(item.access,'body')

    def test_explicit_paywall_is_not_body(self):
        item=self.parse('<article><p>'+prose()+'</p><div>この記事は会員限定です。登録すると続きをお読みいただけます。</div></article>')
        self.assertEqual(item.access,'snippet');self.assertEqual(item.method,'partial_paywall')
        self.assertIn('Paragraph',item.text)

    def test_cookie_consent_text_is_not_news(self):
        item=self.parse('<title>引き続きご利用いただく前に</title><main>'+prose()+'</main>')
        self.assertEqual(item.access,'consent_wall');self.assertEqual(item.text,'')

    def test_regional_block_is_not_news(self):
        item=self.parse('<title>Yahoo JAPAN EEA</title><p>No longer available in the EEA '+prose()+'</p>')
        self.assertEqual(item.access,'regional_restriction')

    def test_redirected_listing_is_not_news(self):
        item=self.parse('<title>ナレッジ | Example</title><main>'+prose()+'</main>')
        self.assertEqual(item.access,'reference')

    def test_short_description_remains_a_snippet(self):
        item=self.parse('<meta name="description" content="Only a brief abstract."><article><p>Only a brief abstract.</p></article>')
        self.assertEqual(item.access,'snippet')

    def test_publication_precedes_modification(self):
        html='<meta property="og:updated_time" content="2026-10-25"><script type="application/ld+json">'+json.dumps({'@type':'Article','datePublished':'2020-01-01','articleBody':prose()})+'</script>'
        soup=BeautifulSoup(html,'lxml');item=content.extract_content(soup)
        self.assertEqual(content.publication_candidates(soup,item.published_candidates),['2020-01-01'])

    def test_bing_public_target_and_private_target(self):
        self.assertEqual(content.unwrap_public_url('https://www.bing.com/news/apiclick.aspx?url=https%3A%2F%2Fexample.test%2Fnews'),'https://example.test/news')
        private='https://www.bing.com/news/apiclick.aspx?url=http%3A%2F%2F127.0.0.1%2F'
        self.assertEqual(content.unwrap_public_url(private),private)

    def test_old_public_url_encoding_and_opaque_google_tokens(self):
        import base64
        token=base64.urlsafe_b64encode(b'\x08\x13https://example.test/story\x00').decode().rstrip('=')
        self.assertEqual(content.unwrap_public_url('https://news.google.com/rss/articles/'+token),'https://example.test/story')
        opaque='https://news.google.com/rss/articles/CBMiunknown'
        self.assertEqual(content.unwrap_public_url(opaque),opaque)


class RuntimeTests(unittest.TestCase):
    def test_response_cache_is_per_session(self):
        session=Mock();session._crawler_deadline=None
        del session._crawler_response_cache
        session.get.return_value=response('<p>public</p>')
        first=runtime.fetch_response(session,'https://example.test/story')
        second=runtime.fetch_response(session,'https://example.test/story')
        self.assertIs(first,second);self.assertEqual(session.get.call_count,1)

    def test_expired_source_budget_makes_no_request(self):
        session=Mock();session._crawler_deadline=time.monotonic()-1
        with self.assertRaises(runtime.CrawlDeadline):runtime.fetch_response(session,'https://example.test')
        session.get.assert_not_called()

    def test_oversized_body_is_closed_and_rejected(self):
        session=Mock();session._crawler_deadline=None;del session._crawler_response_cache
        item=response('x'*200);item.close=Mock();session.get.return_value=item
        with self.assertRaises(requests.RequestException):runtime.fetch_response(session,'https://example.test',max_bytes=100)
        item.close.assert_called_once()

    def test_context_propagates_cancellation_into_pool(self):
        context=runtime.Context(cancel_check=lambda:True);token=runtime._CURRENT.set(context)
        try:
            with ThreadPoolExecutor(max_workers=1) as pool:
                future=runtime.submit(pool,lambda:runtime.current().check())
                with self.assertRaises(runtime.CrawlCancelled):future.result()
        finally:runtime._CURRENT.reset(token)

    def test_source_scope_closes_sessions_on_early_return(self):
        session=Mock()
        @runtime.source_scope(timeout=lambda:10)
        def task():runtime.register(session);return []
        task();session.close.assert_called_once()


class PipelineCompatibilityTests(unittest.TestCase):
    def setUp(self):
        self.start=news.parse_dt('2026-10-20');self.end=news.parse_dt('2026-10-27')

    def test_yahoo_summary_follows_visible_full_article_link(self):
        teaser=response('<a href="/articles/abc">記事全文</a>','https://news.yahoo.co.jp/pickup/1')
        full=response('<article><p>'+prose()+'</p></article>','https://news.yahoo.co.jp/articles/abc')
        with patch.object(crawler,'fetch',side_effect=[teaser,full]) as fetch:
            result=crawler.fetch_article_response(Mock(),teaser.url)
        self.assertEqual(result.url,full.url);self.assertEqual(fetch.call_count,2)

    def test_access_denial_never_triggers_fallback(self):
        denied=response('denied','https://news.yahoo.co.jp/pickup/1',403)
        with patch.object(crawler,'fetch',return_value=denied) as fetch:
            self.assertIs(crawler.fetch_article_response(Mock(),denied.url),denied)
        fetch.assert_called_once()

    def test_old_publication_is_not_replaced_by_update_date(self):
        html='<title>Amazon news</title><meta property="og:updated_time" content="2026-10-24"><script type="application/ld+json">'+json.dumps({'@type':'NewsArticle','datePublished':'2020-01-01','articleBody':prose()})+'</script>'
        with patch.object(crawler,'fetch_article_response',return_value=response(html)):
            self.assertIsNone(crawler.extract_article_metadata('https://example.test/a',Mock(),self.start,self.end))

    def test_unknown_media_uses_existing_public_listing(self):
        listing=response('<a href="/news/amazon-policy">Amazon announces new delivery policy</a>','https://example.test/news')
        full=response('<title>Amazon announces new delivery policy</title><meta property="article:published_time" content="2026-10-24"><article><p>'+prose()+'</p></article>')
        def fetch(session,url):return listing if url=='https://example.test/news' else full
        entry=crawler.SourceEntry(platform='Amazon',side='media',source_url='https://example.test/news')
        with patch.object(crawler,'fetch',side_effect=fetch),patch.object(crawler,'priority_recall_config_for_url',return_value=None):
            result=crawler.run_explicit_media_adapter(entry,Mock(),self.start,self.end,{},['Amazon'],'japan')
        self.assertEqual(result.status,'ok');self.assertEqual(len(result.articles),1)
        self.assertEqual(result.articles[0]['content_access'],'body')

    def test_search_only_rows_are_explicitly_labeled(self):
        row=crawler.build_search_only_article('https://example.test/a','Amazon news',self.start,summary='abstract')
        self.assertEqual(row['content_access'],'snippet');self.assertEqual(row['body_chars'],0)

    def test_navigation_and_video_links_lose_priority(self):
        self.assertLess(crawler.score_candidate_link('https://example.test','https://example.test/login','Login'),0)
        self.assertLess(crawler.score_candidate_link('https://example.test','https://www.tiktok.com/@a/video/12','Amazon'),0)

    def test_one_failed_search_does_not_discard_other_results(self):
        tasks=[{'engine':'google','query':q,'platform_label':'Amazon','source_platform':'Amazon',
                'task_type':'related_news','query_strategy':'unit'} for q in ['good','bad']]
        row={'article_url':'https://www.bing.com/news/apiclick.aspx?url=https%3A%2F%2Fexample.test%2Fstory','title':'Amazon delivery update',
             'published_at':'2026-10-24','summary':'public news'}
        def feeds(url,*args):
            if url=='bad':raise RuntimeError('one search failed')
            return [dict(row)]
        with patch.object(crawler,'build_promo_search_tasks',return_value=tasks), \
             patch.object(crawler,'build_session',return_value=Mock()), \
             patch.object(crawler,'build_promo_search_feed_url',side_effect=lambda engine,query,country:query), \
             patch.object(crawler,'parse_feed_articles',side_effect=feeds), \
             patch.object(crawler,'hydrate_search_result_article',return_value=dict(row)) as hydrate, \
             patch.object(crawler,'matched_platform_labels_for_task',return_value=['Amazon']), \
             patch.object(crawler,'attach_search_engine_context',side_effect=lambda **kw:kw['articles']):
            articles,stats=crawler.collect_search_engine_promo_articles(['Amazon'],engine_mode='google',start=self.start,end=self.end)
        self.assertEqual(len(articles),1)
        self.assertEqual(hydrate.call_args.args[0],'https://example.test/story')
        self.assertEqual(len(stats['task_diagnostics']),2)
        self.assertTrue(any('task_failed:RuntimeError' in d['skipped_reason_count'] for d in stats['task_diagnostics']))


class LosslessConcurrencyTests(unittest.TestCase):
    def test_call_survey_filter_api_retries_http_429_without_switching_headers(self):
        crawler.reset_token_usage_totals()
        seen_headers = []

        def fake_post(url, *, headers, json_payload, timeout):
            seen_headers.append(dict(headers))
            resp = requests.Response()
            resp.url = url
            if len(seen_headers) == 1:
                resp.status_code = 429
                resp.headers['x-ms-retry-after-ms'] = '10'
                resp._content = b'{"error":"rate_limited"}'
                return resp
            resp.status_code = 200
            resp._content = json.dumps({
                'choices': [{'message': {'content': '{"decisions":[{"article_id":"0","relevant":true}]}'}}],
                'usage': {'prompt_tokens': 120, 'completion_tokens': 30, 'total_tokens': 150},
            }).encode('utf-8')
            return resp

        with patch.object(crawler, 'post_json_request_with_proxy_fallback', side_effect=fake_post), \
             patch.object(crawler, 'SURVEY_API_BASE_BACKOFF_SECONDS', 0.01):
            payload = crawler.call_survey_filter_api(
                [{'role': 'user', 'content': 'hi'}],
                'https://example.openai.azure.com/openai/v1/chat/completions',
                'secret-key',
                'gpt-5.5',
            )
        self.assertEqual(len(seen_headers), 2)
        self.assertIn('api-key', seen_headers[0])
        self.assertIn('api-key', seen_headers[1])
        self.assertEqual(payload['decisions'][0]['article_id'], '0')
        self.assertEqual(crawler.token_usage_snapshot()['total_tokens'], 150)

    def test_call_survey_filter_api_falls_back_on_401_immediately(self):
        seen_headers = []

        def fake_post(url, *, headers, json_payload, timeout):
            seen_headers.append(dict(headers))
            resp = requests.Response()
            resp.url = url
            if 'api-key' in headers:
                resp.status_code = 401
                resp._content = b'{"error":"unauthorized"}'
                return resp
            resp.status_code = 200
            resp._content = b'{"choices":[{"message":{"content":"{\\"ok\\":true}"}}]}'
            return resp

        with patch.object(crawler, 'post_json_request_with_proxy_fallback', side_effect=fake_post):
            payload = crawler.call_survey_filter_api(
                [{'role': 'user', 'content': 'hi'}],
                'https://example.openai.azure.com/openai/v1/chat/completions',
                'secret-key',
                'gpt-5.5',
            )
        self.assertEqual(len(seen_headers), 2)
        self.assertIn('api-key', seen_headers[0])
        self.assertIn('Authorization', seen_headers[1])
        self.assertTrue(payload['ok'])

    def test_concurrent_briefing_sentiment_preserves_order_and_fallback(self):
        rows = [{'title': f'Article {i}', 'platform': 'Amazon'} for i in range(12)]

        def fake_api(messages, api_url, api_key, api_model):
            req = json.loads(messages[1]['content'])
            ids = [int(item['article_id']) for item in req['articles']]
            time.sleep(0.08)
            if 4 in ids:
                raise RuntimeError('transient batch failure')
            return {
                'items': [
                    {
                        'article_id': str(idx),
                        'sentiment': 'Positive' if idx % 2 == 0 else 'Negative',
                        'reason': f'Reason-{idx}',
                    }
                    for idx in ids
                ]
            }

        t0 = time.monotonic()
        updated, stats = crawler.add_briefing_sentiment_fields(
            rows,
            api_url='https://example.test/v1/chat/completions',
            api_key='k',
            api_model='gpt-5.5',
            country_code='japan',
            batch_size=2,
            ai_workers=6,
            call_filter_api=fake_api,
        )
        elapsed = time.monotonic() - t0
        self.assertLess(elapsed, 0.35)
        self.assertEqual(stats['request_count'], 6)
        self.assertEqual(stats['evaluated_count'], 10)
        self.assertEqual(stats['api_error_count'], 1)
        self.assertEqual(stats['defaulted_count'], 2)
        self.assertEqual(updated[0]['briefing_sentiment'], 'Positive')
        self.assertEqual(updated[1]['briefing_sentiment'], 'Negative')
        self.assertEqual(updated[4]['briefing_sentiment'], 'Neutral')
        self.assertEqual(updated[5]['briefing_sentiment'], 'Neutral')
        self.assertEqual(updated[10]['briefing_sentiment_reason'], 'Reason-10')

    def test_token_usage_accumulates_across_worker_threads(self):
        crawler.reset_token_usage_totals()
        with crawler.TOKEN_USAGE_LOCK:
            crawler.current_token_usage_totals()

        def worker_task(idx: int):
            crawler.add_token_usage_from_response(
                {'usage': {'prompt_tokens': 10, 'completion_tokens': 5, 'total_tokens': 15}},
                'gpt-5.5',
            )
            return idx

        with ThreadPoolExecutor(max_workers=4) as pool:
            futures = [runtime.submit(pool, worker_task, i) for i in range(8)]
            for f in futures:
                f.result()

        snap = crawler.token_usage_snapshot()
        self.assertEqual(snap['input_tokens'], 80)
        self.assertEqual(snap['output_tokens'], 40)
        self.assertEqual(snap['total_tokens'], 120)

    def test_unresolved_google_search_url_skips_redundant_refetches_in_summary(self):
        import news_summary
        row = {'article_url': 'https://news.google.com/rss/articles/CBMiOpaque', 'title': 'Test'}
        with patch.object(news_summary, 'resolve_article_url', return_value=('https://news.google.com/rss/articles/CBMiOpaque', 'unresolved_search_url')), \
             patch.object(crawler, 'extract_article_metadata') as meta_mock:
            ctx = news_summary.fetch_article_body_context(row)
        meta_mock.assert_not_called()
        self.assertEqual(ctx['article_body_fetch_status'], 'failed')


    def test_promo_search_reuses_hydrated_article_across_tasks(self):
        start = news.parse_dt('2026-10-20')
        end = news.parse_dt('2026-10-27')
        tasks = [
            {'engine': 'google', 'query': f'q{i}', 'platform_label': 'Amazon', 'source_platform': 'Amazon',
             'task_type': 'related_news', 'query_strategy': 'unit'}
            for i in range(4)
        ]
        row = {
            'article_url': 'https://example.test/shared-story',
            'title': 'Amazon launches new delivery benefit',
            'published_at': '2026-10-24',
            'summary': 'Amazon delivery news',
        }
        with patch.object(crawler, 'build_promo_search_tasks', return_value=tasks), \
             patch.object(crawler, 'build_session', return_value=Mock()), \
             patch.object(crawler, 'build_promo_search_feed_url', side_effect=lambda engine, q, c: q), \
             patch.object(crawler, 'parse_feed_articles', side_effect=lambda *a: [dict(row)]), \
             patch.object(crawler, 'hydrate_search_result_article', side_effect=lambda *a, **kw: dict(row)) as hydrate, \
             patch.object(crawler, 'matched_platform_labels_for_task', return_value=['Amazon']), \
             patch.object(crawler, 'attach_search_engine_context', side_effect=lambda **kw: kw['articles']):
            articles, _ = crawler.collect_search_engine_promo_articles(['Amazon'], engine_mode='google', start=start, end=end)
        self.assertEqual(len(articles), 4)
        self.assertEqual(hydrate.call_count, 1)


if __name__=='__main__':unittest.main()
