import json
import unittest
from unittest.mock import Mock, patch
import requests
from bs4 import BeautifulSoup
import article_discovery as discovery
import article_recovery as recovery
import crawler_runtime as runtime
import xlsx_source_test as crawler


def response(body, url, status=200):
    r=requests.Response();r._content=body.encode();r.url=url;r.status_code=status;r.encoding='utf-8';return r


class DiscoveryTests(unittest.TestCase):
    def test_next_data_discovers_only_same_site_article_paths(self):
        data={'items':[{'url':'/news/brand-launch','title':'Brand launch','publishedAt':'2026-10-25'},
                       {'url':'https://other.example/secret','title':'Other'}]}
        soup=BeautifulSoup('<script id="__NEXT_DATA__" type="application/json">'+json.dumps(data)+'</script>','lxml')
        self.assertEqual(discovery.embedded_candidates(soup,'https://example.com/news'),
                         [('https://example.com/news/brand-launch','Brand launch','2026-10-25')])

    def test_card_date_does_not_use_neighbor_card_date(self):
        soup=BeautifulSoup('<div><a href="/a">first</a><a href="/b">second</a><a href="/c">third</a><time datetime="2026-10-25"></time></div>','lxml')
        self.assertIsNone(discovery.card_date(soup.find('a')))
        soup=BeautifulSoup('<article><a href="/a">first</a><time datetime="2026-10-25"></time></article>','lxml')
        self.assertEqual(discovery.card_date(soup.find('a')),'2026-10-25')
        soup=BeautifulSoup('<article><a href="/a">first</a><span>25 octobre 2026</span></article>','lxml')
        self.assertEqual(discovery.card_date(soup.find('a')),'2026-10-25')

    def test_sitemap_reads_news_date_not_last_modified(self):
        root='https://example.com'
        robots=response('User-agent: *\nAllow: /\nSitemap: https://example.com/sitemap.xml',root+'/robots.txt')
        xml='''<urlset xmlns:news="http://www.google.com/schemas/sitemap-news/0.9"><url><loc>https://example.com/news/a</loc><lastmod>2026-10-27</lastmod><news:news><news:publication_date>2026-10-24</news:publication_date><news:title>Brand news</news:title></news:news></url></urlset>'''
        sitemap=response(xml,root+'/sitemap.xml')
        session=requests.Session()
        entries,status=discovery.sitemap_candidates(session,root+'/news',lambda s,u: robots if u.endswith('robots.txt') else sitemap)
        self.assertEqual(status,'ok');self.assertEqual(entries,[(root+'/news/a','Brand news','2026-10-24')])

    def test_sitemap_obeys_disallow_and_never_calls_sitemap(self):
        robots=response('User-agent: *\nDisallow: /sitemap.xml','https://example.com/robots.txt')
        fetch=Mock(return_value=robots)
        entries,status=discovery.sitemap_candidates(requests.Session(),'https://example.com/news',fetch)
        self.assertEqual(entries,[]);self.assertEqual(status,'robots_disallowed');fetch.assert_called_once()

    def test_nested_sitemaps_do_not_follow_external_host(self):
        robots=response('', 'https://example.com/robots.txt',404)
        xml='<sitemapindex><sitemap><loc>https://other.example/sitemap.xml</loc></sitemap></sitemapindex>'
        calls=[]
        def fetch(s,u):
            calls.append(u)
            return robots if u.endswith('robots.txt') else response(xml,u)
        discovery.sitemap_candidates(requests.Session(),'https://example.com/news',fetch)
        self.assertEqual(len(calls),2);self.assertNotIn('other.example',str(calls))

    def test_empty_public_listing_can_use_sitemap(self):
        url='https://example.com/news'; listing=response('<title>News</title>',url)
        entry=crawler.SourceEntry(platform='Amazon',side='media',source_url=url)
        start=crawler.parse_dt('2026-10-20');end=crawler.parse_dt('2026-10-27')
        article={'article_url':'https://example.com/news/amazon','title':'Amazon launch','published_at':'2026-10-25'}
        with patch.object(crawler,'fetch',return_value=listing),patch.object(crawler,'parse_feed_articles',return_value=[]), \
             patch.object(crawler,'collect_generic_listing_articles',return_value=[]), \
             patch.object(discovery,'sitemap_candidates',return_value=([(article['article_url'],article['title'],'2026-10-25')],'ok')), \
             patch.object(crawler,'extract_article_metadata',return_value=article):
            result=crawler.run_public_listing_adapter(entry,requests.Session(),start,end,['Amazon'])
        self.assertEqual(result.articles,[article]);self.assertIn('sitemap',result.note)

    def test_dynamic_listing_uses_rendered_content(self):
        url='https://example.com/news';listing=response('<script>load()</script>',url);rendered=response('<a href="/news/amazon">Amazon news</a>',url)
        entry=crawler.SourceEntry(platform='Amazon',side='media',source_url=url)
        start=crawler.parse_dt('2026-10-20');end=crawler.parse_dt('2026-10-27')
        article={'article_url':'https://example.com/news/amazon','title':'Amazon news'}
        with patch.object(crawler,'fetch',return_value=listing),patch.object(crawler,'parse_feed_articles',return_value=[]), \
             patch.object(crawler,'collect_generic_listing_articles',side_effect=[[],[article]]) as generic, \
             patch.object(recovery,'render_response',return_value=rendered):
            result=crawler.run_public_listing_adapter(entry,requests.Session(),start,end,['Amazon'])
        self.assertEqual(result.articles,[article]);self.assertIn(url,generic.call_args.kwargs['response_overrides'])

    def test_rdf_feed_keeps_original_publication_date(self):
        xml='''<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#" xmlns="http://purl.org/rss/1.0/" xmlns:dc="http://purl.org/dc/elements/1.1/"><item><title>Amazon news</title><link>https://example.com/news/a</link><dc:date>2026-10-25T00:00:00+00:00</dc:date></item></rdf:RDF>'''
        with patch.object(crawler,'fetch',return_value=response(xml,'https://example.com/index.rdf')):
            rows=crawler.parse_feed_articles('https://example.com/index.rdf',requests.Session(),crawler.parse_dt('2026-10-20'),crawler.parse_dt('2026-10-27'))
        self.assertEqual(len(rows),1);self.assertEqual(rows[0]['title'],'Amazon news')

    def test_visible_aggregator_link_requires_matching_headline(self):
        page=response('<a href="https://publisher.example/news/a">Amazon announces a major delivery change</a>'
                      '<a href="https://irrelevant.example/">Completely unrelated headline</a>',
                      'https://news.google.com/articles/token')
        self.assertEqual(recovery.aggregator_public_link(page,'Amazon announces a major delivery change'),
                         'https://publisher.example/news/a')
        self.assertIsNone(recovery.aggregator_public_link(page,'A headline that does not match'))

    def test_duplicate_feed_items_prefer_body_and_ignore_fragments(self):
        url='https://example.com/news';listing=response('<title>News</title>',url)
        rows=[{'article_url':'https://example.com/news/amazon','title':'Amazon news','published_at':'2026-10-25'},
              {'article_url':'https://example.com/news/amazon#share','title':'Amazon news','published_at':'2026-10-25'}]
        first={**rows[0],'content_access':'snippet'};second={**rows[1],'content_access':'body'}
        entry=crawler.SourceEntry(platform='Amazon',side='media',source_url=url)
        with patch.object(crawler,'fetch',return_value=listing),patch.object(crawler,'discover_feeds',return_value=['https://example.com/rss']), \
             patch.object(crawler,'parse_feed_articles',return_value=rows),patch.object(crawler,'hydrate_search_result_article',side_effect=[first,second]):
            result=crawler.run_public_listing_adapter(entry,requests.Session(),crawler.parse_dt('2026-10-20'),crawler.parse_dt('2026-10-27'),['Amazon'])
        self.assertEqual(len(result.articles),1);self.assertEqual(result.articles[0]['content_access'],'body')

    def test_source_timeout_keeps_already_collected_articles(self):
        url='https://example.com/news';listing=response('<title>News</title>',url)
        rows=[{'article_url':'https://example.com/news/a','title':'Amazon A','published_at':'2026-10-25'},
              {'article_url':'https://example.com/news/b','title':'Amazon B','published_at':'2026-10-25'}]
        entry=crawler.SourceEntry(platform='Amazon',side='media',source_url=url)
        with patch.object(crawler,'fetch',return_value=listing),patch.object(crawler,'discover_feeds',return_value=['https://example.com/rss']), \
             patch.object(crawler,'parse_feed_articles',return_value=rows), \
             patch.object(crawler,'hydrate_search_result_article',side_effect=[rows[0],runtime.CrawlDeadline('deadline')]):
            result=crawler.run_public_listing_adapter(entry,requests.Session(),crawler.parse_dt('2026-10-20'),crawler.parse_dt('2026-10-27'),['Amazon'])
        self.assertEqual(result.articles,[rows[0]]);self.assertEqual(result.status,'ok');self.assertIn('time budget',result.note)


if __name__=='__main__':unittest.main()
