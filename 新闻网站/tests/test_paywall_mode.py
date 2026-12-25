import unittest
from pathlib import Path
from unittest.mock import patch

import web_app
import xlsx_source_test as crawler


class PaywallModeBoundaryTest(unittest.TestCase):
    """付费墙专读与标准全网必须是两套结果，不能互相串。"""

    def test_effective_mode_is_japan_only(self):
        self.assertEqual(crawler.effective_paywall_mode('paywall_exclusive', 'japan'), 'paywall_exclusive')
        # 2026-12-25 德国接入付费墙专读：paywall_exclusive 在德国原样生效。
        self.assertEqual(crawler.effective_paywall_mode('paywall_exclusive', 'germany'), 'paywall_exclusive')
        self.assertEqual(crawler.effective_paywall_mode('standard', 'japan'), 'standard')
        self.assertEqual(crawler.effective_paywall_mode('', 'japan'), 'standard')
        self.assertEqual(crawler.effective_paywall_mode('anything', 'japan'), 'standard')

    def test_filter_keeps_only_listed_paywall_media(self):
        articles = [
            {'title': 'Temu利用者18%減', 'article_url': 'https://www.nikkei.com/article/DGX1'},
            {'title': 'クロストレンド記事', 'article_url': 'https://xtrend.nikkei.com/atcl/1'},
            {'title': 'Temuの真実 - 東洋経済オンライン', 'article_url': 'https://news.google.com/rss/articles/abc'},
            {'title': 'TikTok Shopで儲からない店（プレジデントオンライン） - Yahoo!ニュース',
             'article_url': 'https://news.yahoo.co.jp/articles/1'},
            {'title': 'Meta が敗訴 - TradingView', 'article_url': 'https://news.google.com/rss/articles/def'},
            {'title': 'note記事', 'article_url': 'https://note.com/x/n/1'},
            {'title': '日本経済新聞によると…', 'article_url': 'https://www.msn.com/ja-jp/news/1'},
            {'title': '新商品発表', 'article_url': 'https://www.sankei.com/pressrelease/prtimes/1/'},
            {'title': 'プレスリリース：セミナー開催（PR TIMES） | 毎日新聞',
             'article_url': 'https://mainichi.jp/articles/20261104/pr2/00m/1'},
        ]
        kept, stats = crawler.filter_paywall_exclusive_articles(articles)
        self.assertEqual(
            [a['paywall_media_domain'] for a in kept],
            ['nikkei.com', 'xtrend.nikkei.com', 'toyokeizai.net', 'president.jp'],
        )
        self.assertEqual(stats['removed_count'], 5)

    def test_site_clause_is_added_to_every_search_query(self):
        captured = []

        def fake_tasks(*_args, **_kwargs):
            return [{'engine': 'google', 'query': 'Amazon EC', 'task_type': 'related_news'}]

        def fake_feed(feed_url, *_args, **_kwargs):
            captured.append(feed_url)
            return []

        with patch.object(crawler, 'build_promo_search_tasks', side_effect=fake_tasks), \
                patch.object(crawler, 'parse_feed_articles', side_effect=fake_feed):
            crawler.collect_search_engine_promo_articles(
                ['Amazon'], engine_mode='google', country_code='japan',
                start=crawler.parse_dt('2026-11-01'), end=crawler.parse_dt('2026-11-04'),
                site_domains=['nikkei.com', 'diamond.jp'],
            )
        self.assertEqual(len(captured), 1)
        self.assertIn('site%3Anikkei.com%20OR%20site%3Adiamond.jp', captured[0])

    def test_standard_search_has_no_site_clause(self):
        self.assertEqual(crawler.build_site_restriction_clause(None), '')
        self.assertEqual(crawler.build_site_restriction_clause([]), '')

    def test_server_forces_standard_outside_japan(self):
        # 2026-12-25 德国接入付费墙专读双任务：paywall_exclusive 不再被强制降级为 standard。
        for country, expected in (('germany', 'paywall_exclusive'), ('japan', 'paywall_exclusive'),
                                  ('mx', 'standard'), ('br', 'standard')):
            with self.subTest(country=country):
                form = web_app._DictFormWrapper({
                    'country_code': country, 'paywall_mode': 'paywall_exclusive',
                    'date_mode': 'days', 'days': '3',
                })
                argv, state, _ = web_app.build_news_crawler_argv(form)
                self.assertEqual(argv[argv.index('--paywall-mode') + 1], expected)
                self.assertEqual(state['paywall_mode'], expected)

    def test_form_submits_a_single_paywall_mode_field(self):
        template = (Path(__file__).resolve().parent.parent / 'templates' / 'user_app.html').read_text(encoding='utf-8')
        self.assertEqual(template.count('name="paywall_mode"'), 1)

    def test_consumer_deals_and_lifestyle_buzz_are_filtered(self):
        articles = [
            {'title': 'Amazon Kindleがセールで40％オフ', 'article_url': 'https://www.itmedia.co.jp/pcuser/1'},
            {'title': 'クラスで1番重かった小6男子がイケメンに', 'article_url': 'https://nlab.itmedia.co.jp/1'},
            {'title': '短い断片', 'article_url': 'https://asahi.com/1', 'body_excerpt': '短', 'content_access': 'snippet'},
            {'title': 'AWSが年商約155兆円を射程に入れる', 'article_url': 'https://www.businessinsider.jp/1'},
        ]
        kept, stats = crawler.filter_paywall_exclusive_articles(articles)
        self.assertEqual(len(kept), 1)
        self.assertEqual(kept[0]['paywall_media_domain'], 'businessinsider.jp')
        self.assertEqual(stats['removed_count'], 3)

    def test_premier_ecommerce_media_included(self):
        articles = [
            {'title': 'Impress記事', 'article_url': 'https://netshop.impress.co.jp/1'},
            {'title': 'Forbes記事', 'article_url': 'https://forbesjapan.com/1'},
            {'title': 'WWD記事', 'article_url': 'https://www.wwdjapan.com/1'},
        ]
        kept, stats = crawler.filter_paywall_exclusive_articles(articles)
        self.assertEqual(len(kept), 3)

    def test_evaluate_paywall_qc_metrics_upgrades_high_density_b_tier(self):
        articles = [
            {
                'title': 'Temu関税逆風',
                'article_url': 'https://www.nikkei.com/1',
                'body_excerpt': '中国発の格安通販サイトに関税の逆風。米調査会社によるとTemuのアプリ利用者数は5カ月連続で18%減少した。欧米などで小口輸入品が関税の対象とされ割高になったためだ。付加価値の高いブランド商品の育成に乗り出すなど、ビジネスモデルの転換を急ぐ。ドイツ中部フランクフルトに住むキムさん38歳はテムで買い物するのをやめたと話す。これまで車の清掃用品やキッチン用品、犬小物を購入していた。米通商代表部も輸入免税枠の厳格化を表明しており、プラットフォーム各社はサプライチェーン再編を迫られている。',
                'summary': '',
            }
        ]
        qc = crawler.evaluate_paywall_qc_metrics(articles)
        self.assertEqual(qc['class_b_count'], 1)
        self.assertEqual(qc['class_c_count'], 0)

    def test_path_c_think_tank_media_and_strict_truncation(self):
        articles = [
            {'title': '流通ニュースEC記事', 'article_url': 'https://www.ryutsuu.biz/ec/1', 'body_excerpt': 'A'*1000, 'content_access': 'body'},
            {'title': 'AdverTimes戦略記事', 'article_url': 'https://www.advertimes.com/1', 'body_excerpt': 'B'*900, 'content_access': 'body'},
            {'title': 'DCSチェーンストア', 'article_url': 'https://diamond-rm.net/1', 'body_excerpt': 'C'*800, 'content_access': 'body'},
            {'title': 'JETRO出海政策', 'article_url': 'https://www.jetro.go.jp/biznews/1', 'body_excerpt': 'D'*1200, 'content_access': 'body'},
            {'title': '〈PR〉楽天証券子どもNISA', 'article_url': 'https://dot.asahi.com/ad/1'},
            {'title': '「きっかけ」開設6周年 抽選でAmazonギフトカード進呈', 'article_url': 'https://www.sankei.com/1'},
            {'title': '日経截断预览', 'article_url': 'https://www.nikkei.com/1', 'body_excerpt': '短导语'*20, 'content_access': 'snippet'},
        ]
        kept, stats = crawler.filter_paywall_exclusive_articles(articles)
        self.assertEqual(len(kept), 4)
        domains = [k['paywall_media_domain'] for k in kept]
        self.assertIn('ryutsuu.biz', domains)
        self.assertIn('advertimes.com', domains)
        self.assertIn('diamond-rm.net', domains)
        self.assertIn('jetro.go.jp', domains)
        self.assertEqual(stats['removed_count'], 3)
        self.assertIn('consumer_deal_or_buzz', stats['removed_reasons'])
        self.assertIn('dead_snippet_too_short', stats['removed_reasons'])

    def test_bracketed_sponsored_titles_are_filtered(self):
        for title in ('【PR】楽天証券で子どもNISA', '【広告】新NISA', '〈PR〉楽天証券', '[PR] 楽天', '<PR> 楽天'):
            with self.subTest(title=title):
                self.assertTrue(crawler.is_consumer_deal_or_buzz({'title': title}))

    def test_buzz_phrase_does_not_drop_business_headlines(self):
        self.assertTrue(crawler.is_consumer_deal_or_buzz({'title': '目を疑う姿に「何があった」'}))
        self.assertFalse(crawler.is_consumer_deal_or_buzz({'title': 'Temu失速、何があったのか'}))

    def test_platforms_match_next_to_japanese_text(self):
        cases = {
            'アマゾンは新サービスを発表': ['Amazon'],
            'Amazonは新サービス': ['Amazon'],
            '楽天が決算を発表': ['Rakuten'],
            'AmazonとTEMUの競争': ['Amazon', 'TEMU'],
            'テムの利用者': ['TEMU'],
            '新しいシステムの導入': [],
            'AmazonBasics以外の話': [],
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertEqual(crawler.extract_matched_entities(text)['platforms'], expected)

    def test_publisher_aliases_do_not_match_other_media(self):
        cases = {
            'x - ADCS Weekly': '',
            'x - DCSオンライン': 'diamond-rm.net',
            'x - Forbes': '',
            'x - Forbes JAPAN': 'forbesjapan.com',
            'x - Business Insider': '',
            'x - Business Insider Japan': 'businessinsider.jp',
            'x - インプレス Watch': '',
            'x - WWDJAPAN': 'wwdjapan.com',
        }
        for title, expected in cases.items():
            with self.subTest(title=title):
                self.assertEqual(crawler.paywall_media_domain_for_publisher(title), expected)

    def test_full_media_list_is_split_into_query_sized_batches(self):
        domains = [m['domain'] for m in crawler.JAPAN_PAYWALL_EXCLUSIVE_MEDIA]
        clauses = crawler.build_site_restriction_clauses(domains)
        self.assertGreater(len(clauses), 1)
        found = []
        for clause in clauses:
            batch = clause.count('site:')
            self.assertLessEqual(batch, 12)
            found.extend(d for d in domains if f'site:{d} ' in clause or f'site:{d})' in clause)
        self.assertEqual(sorted(found), sorted(domains))
        self.assertEqual(crawler.build_site_restriction_clauses(None), [])

    def test_every_search_task_runs_once_per_batch(self):
        captured = []

        def fake_tasks(*_args, **_kwargs):
            return [{'engine': 'bing', 'query': 'Amazon EC', 'task_type': 'related_news'}]

        def fake_feed(feed_url, *_args, **_kwargs):
            captured.append(feed_url)
            return []

        domains = [m['domain'] for m in crawler.JAPAN_PAYWALL_EXCLUSIVE_MEDIA]
        with patch.object(crawler, 'build_promo_search_tasks', side_effect=fake_tasks), \
                patch.object(crawler, 'parse_feed_articles', side_effect=fake_feed):
            crawler.collect_search_engine_promo_articles(
                ['Amazon'], engine_mode='bing', country_code='japan',
                start=crawler.parse_dt('2026-11-01'), end=crawler.parse_dt('2026-11-04'),
                site_domains=domains,
            )
        self.assertEqual(len(captured), len(crawler.build_site_restriction_clauses(domains)))
        joined = ' '.join(captured)
        for domain in domains:
            self.assertIn(f'site%3A{domain}', joined)

    def test_rakuten_baseball_noise_is_filtered_while_rakuten_business_is_kept(self):
        articles = [
            {'title': 'プロ野球 巨人・甲斐、楽天へ 金銭トレード - 毎日新聞', 'article_url': 'https://mainichi.jp/articles/20261101/ddm/035/050/113000c'},
            {'title': '楽天ドラ4捕手・大栄利哉「プロのスピード感に慣れた」 - 産経ニュース', 'article_url': 'https://www.sankei.com/article/20261105-X/'},
            {'title': '【楽天】「ミスター・イーグルスになります」ドラ4大栄利哉が契約合意', 'article_url': 'https://www.nikkei.com/spo/1'},
            {'title': '楽天モバイルが契約数800万回線を突破、楽天市場の流通総額も前年比12%増 - 日本経済新聞', 'article_url': 'https://www.nikkei.com/article/DGX1', 'body_excerpt': '楽天グループは決算を発表し、楽天市場と楽天モバイルのシナジーで売上高が前年同期比12%増の5000億円に達した。' * 5, 'content_access': 'body'},
        ]
        kept, stats = crawler.filter_paywall_exclusive_articles(articles)
        self.assertEqual(len(kept), 1)
        self.assertIn('楽天モバイル', kept[0]['title'])
        self.assertEqual(stats['removed_reasons']['consumer_deal_or_buzz'], 3)

    def test_executive_kpi_matrix_is_generated_in_qc_metrics(self):
        articles = [
            {
                'title': 'アマゾン日本事業の売上高が前年比15%増の3兆5000億円',
                'article_url': 'https://www.nikkei.com/article/1',
                'paywall_media_domain': 'nikkei.com',
                'body_excerpt': ('アマゾン（Amazon）は2026年12月期の日本事業決算を発表し、売上高が前年同期比15%増の3兆5000億円、営業利益が2000億円に達した。物流倉庫の自動化投資に500億円を投じる。' * 10),
                'summary': '',
            }
        ]
        qc = crawler.evaluate_paywall_qc_metrics(articles)
        self.assertIn('executive_kpi_matrix', qc)
        self.assertIn('Amazon', qc['executive_kpi_matrix'])
        self.assertGreaterEqual(len(qc['executive_kpi_matrix']['Amazon'][0]['quantifiers']), 2)
        self.assertIn('高管决策指标速览卡', qc['audit_summary'])

    def test_known_feeds_and_pagination_for_think_tanks(self):
        import article_recovery
        self.assertIn('www.ryutsuu.biz', article_recovery.KNOWN_FEEDS)
        self.assertIn('www.advertimes.com', article_recovery.KNOWN_FEEDS)
        self.assertIn('diamond-rm.net', article_recovery.KNOWN_FEEDS)
        for host in ('ryutsuu.biz', 'advertimes.com', 'diamond-rm.net', 'jetro.go.jp'):
            self.assertIn(host, article_recovery.PAGINATION_SUPPORTED_HOSTS)


    def test_scrapling_similar_card_discovery(self):
        import article_discovery
        html = """
        <html><body>
          <ul class="news-list">
            <li class="news-card"><a class="card-link" href="/news/20261105-01">2026年11月5日 アマゾンが物流投資を拡大</a></li>
            <li class="news-card"><a class="card-link" href="/news/20261105-02">2026年11月5日 楽天市場が出店規約を改定</a></li>
            <li class="news-card"><a class="card-link" href="/news/20261106-03">2026年11月6日 TikTok Shopが日本市場で新機能</a></li>
          </ul>
        </body></html>
        """
        found = article_discovery.similar_card_candidates(
            html,
            "https://example.co.jp/",
            ["https://example.co.jp/news/20261105-01"],
        )
        urls = [item[0] for item in found]
        self.assertIn("https://example.co.jp/news/20261105-02", urls)
        self.assertIn("https://example.co.jp/news/20261106-03", urls)

    def test_non_document_api_payload_is_not_a_public_article(self):
        from bs4 import BeautifulSoup
        import article_discovery
        import article_content
        html = """
        <html><head><title>Article Page</title></head><body>
          <p>Short intro.</p>
          <script type="application/json" class="__scrapling_captured_api__">
            {"items": [{"url": "/articles/999", "title": "Captured API Headline", "publishedAt": "2026-11-06T09:00:00+09:00", "articleBody": "これはバックグラウンドJSON APIから抽出された300文字以上の詳細な会員コラム本文テキストです。アマゾンと楽天のEC流通総額の比較や物流投資のROIについて詳しく解説しています。さらに日本のリテールメディア市場の成長率や出店者の広告費負担についても具体的な数値データを交えて分析しています。"}]}
          </script>
        </body></html>
        """
        soup = BeautifulSoup(html, "lxml")
        cands = article_discovery.embedded_candidates(soup, "https://example.co.jp/")
        self.assertEqual(cands, [])
        extracted = article_content.extract_content(soup)
        self.assertNotIn("バックグラウンドJSON API", extracted.text)
        self.assertNotIn("2026-11-06T09:00:00+09:00", extracted.published_candidates)
        self.assertNotEqual(extracted.access, "body")

    def test_http_denial_and_challenge_are_not_news(self):
        from bs4 import BeautifulSoup
        import article_content
        import public_pipeline
        self.assertEqual(public_pipeline.http_status(403), "blocked")
        block=BeautifulSoup("<html><head><title>Just a moment...</title></head></html>","lxml")
        self.assertEqual(article_content.extract_content(block).access,"blocked")

    def test_research_agent_and_amazon_river_filter(self):
        with crawler.build_session() as sess:
            self.assertNotIn("Referer",sess.headers)
            self.assertTrue(sess.headers.get("User-Agent","").startswith("InsightResearch/"))
        self.assertFalse(crawler.alias_matches("映画「アマゾン、精霊が棲む川」が14日から公開、マラニョン川流域の先住民", "Amazon"))
        self.assertFalse(crawler.alias_matches("映画「アマゾン、精霊が棲む川」が14日から公開、マラニョン川流域の先住民", "アマゾン"))
        self.assertTrue(crawler.alias_matches("アマゾン（Amazon）が日本国内の物流拠点に500億円投資", "Amazon"))
        self.assertTrue(crawler.is_consumer_deal_or_buzz({"title": "映画「Amazon、精霊が棲む川」14日から公開", "summary": "ペルーのアマゾン川上流マラニョン川"}))

    def test_snapshot_has_no_external_connections(self):
        import public_render
        self.assertIn("default-src 'none'",public_render.POLICY)
        self.assertIn("connect-src 'none'",public_render.POLICY)
        self.assertIn("form-action 'none'",public_render.POLICY)


if __name__ == '__main__':
    unittest.main()
