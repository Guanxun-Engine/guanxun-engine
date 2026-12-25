import re
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

PROJECT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_DIR))

import news_summary  # noqa: E402


def amazon_row(**fields):
    row = {
        'platform_label': 'Amazon',
        'title': '普通の記事タイトル',
        'article_url': 'https://www.itmedia.co.jp/news/articles/2611/05/news001.html',
        'published_at': '2026-11-05T09:00:00+09:00',
        'content_access': 'body',
        'body_excerpt': '本文' * 100,
    }
    row.update(fields)
    return row


class SummaryReportFilterTest(unittest.TestCase):
    def test_pr_and_advertorial_are_excluded(self):
        self.assertTrue(news_summary.summary_row_promotional_reason(amazon_row(title='〈PR〉楽天証券で子どもNISA')))
        self.assertTrue(news_summary.summary_row_promotional_reason(amazon_row(article_url='https://dot.asahi.com/ad/26110501/')))
        self.assertTrue(news_summary.summary_row_promotional_reason(amazon_row(body_excerpt='※「シェア1位」の根拠は本タイアップ企画の最初に記載')))

    def test_affiliate_disclosure_is_excluded_but_news_about_affiliates_is_kept(self):
        for body in (
            '※本ページはアフィリエイトプログラムによる収益を得ています',
            '※本記事はアフィリエイト広告（PR）を含みます。',
            '※ 当メディアのリンクにはアフィリエイト広告が含まれています',
        ):
            self.assertEqual(news_summary.summary_row_promotional_reason(amazon_row(body_excerpt=body)), '联盟广告内容', body)
        for body in (
            '関連記事「SHEIN」、アフィリエイトプログラムの提供開始 SNS紹介で報酬',
            'アフィリエイト料率も2026年Q4から商品別最大70%まで設定可能に拡大されました。',
            '純GMVとは、総売上額からアフィリエイト手数料を差し引いた金額のことです。',
        ):
            self.assertEqual(news_summary.summary_row_promotional_reason(amazon_row(body_excerpt=body)), '', body)

    def test_ordinary_titles_and_urls_are_not_promotional(self):
        for title in ('PR TIMESが新機能を発表', 'Amazon広告の新機能', '（LIMO）Temuの動向'):
            self.assertEqual(news_summary.summary_row_promotional_reason(amazon_row(title=title)), '', title)
        self.assertEqual(news_summary.summary_row_promotional_reason(amazon_row(article_url='https://example.com/adobe/firefly/')), '')

    def test_title_only_needs_explicit_no_body_evidence(self):
        title = '6月以降の再生回数10億回：CodaとTikTok Gamingがコンテンツを収益化へ - 朝日新聞'
        self.assertTrue(news_summary.summary_row_is_title_only(
            amazon_row(title=title, content_access='snippet', body_excerpt='6月以降の再生回数10億回：CodaとTikTok Gamingがコンテンツを収益化へ 朝日新聞')
        ))
        self.assertFalse(news_summary.summary_row_is_title_only(
            amazon_row(content_access='snippet', body_excerpt='Amazon.co.jpで商品がセール中だ。空気力学に基づく密閉式エアバッグや、360度回転可能なスタンド、強力なMagSafe吸着機能を備えている。これは十分な長さの摘要です。')
        ))
        # A short body that was really read, or a row with no crawl status, is not "title only".
        self.assertFalse(news_summary.summary_row_is_title_only(amazon_row(content_access='body', body_excerpt='短い')))
        self.assertFalse(news_summary.summary_row_is_title_only({'title': 'x', 'summary': '短い'}))

    def test_forced_article_survives_every_filter(self):
        url = 'https://dot.asahi.com/ad/26110501/'
        row = amazon_row(title='〈PR〉記事', article_url=url)
        stats = {}
        self.assertEqual(news_summary.filter_summary_report_rows([row], set(), stats=stats), [])
        self.assertEqual(stats['summary_excluded_count'], 1)
        self.assertEqual(stats['summary_excluded_items'][0]['reason'], 'PR/广告内容')
        forced = {news_summary.normalize_summary_url(url)}
        self.assertEqual(news_summary.filter_summary_report_rows([row], forced), [row])


class SummaryDateLocalizationTest(unittest.TestCase):
    def test_utc_feed_time_becomes_the_market_date(self):
        localized = news_summary.localize_summary_publish_time('2026-11-04T15:59:00+00:00', 'japan')
        self.assertEqual(news_summary.format_publish_date_zh(localized), '2026年11月5日')

    def test_other_markets_use_their_own_calendar(self):
        localized = news_summary.localize_summary_publish_time('2026-11-05T01:00:00+00:00', 'us')
        self.assertEqual(news_summary.format_publish_date_zh(localized), '2026年11月4日')

    def test_values_without_a_timezone_are_left_alone(self):
        self.assertEqual(news_summary.localize_summary_publish_time('2026-11-04', 'japan'), '2026-11-04')
        self.assertEqual(news_summary.localize_summary_publish_time('', 'japan'), '')
        self.assertEqual(news_summary.localize_summary_publish_time('2026-11-04T15:59:00+00:00', 'unknown'), '2026-11-04T15:59:00+00:00')


class SummaryEventMergeTest(unittest.TestCase):
    def test_same_title_keeps_the_copy_with_body_text(self):
        snippet = amazon_row(title='Amazon、新しい配送サービスを開始 - ITmedia', content_access='snippet', body_excerpt='短い')
        full = amazon_row(title='Amazon、新しい配送サービスを開始', article_url='https://example.com/full')
        stats = {}
        kept = news_summary.merge_same_title_summary_rows([snippet, full], set(), stats=stats)
        self.assertEqual(kept, [full])
        self.assertEqual(stats['summary_event_merged_count'], 1)

    def test_different_products_in_one_sale_stay_separate(self):
        rows = [
            amazon_row(title='「エレコム モバイルバッテリー EC-C47LMN」がセールで26％オフの6690円に'),
            amazon_row(title='屋外や暗所でも快適に読書できる「Amazon Kindle」がセールで40％オフ'),
        ]
        self.assertEqual(news_summary.merge_same_title_summary_rows(rows, set()), rows)

    def same_event_rows(self):
        rows = [
            amazon_row(platform_label='TikTok Shop', title='ヒット商品ベスト30', body_excerpt='短い本文', _summary_article_id='a'),
            amazon_row(platform_label='TikTok Shop', title='TikTok Shop', body_excerpt='長い本文' * 50, _summary_article_id='b'),
            amazon_row(platform_label='Amazon', title='別の記事', _summary_article_id='c'),
        ]
        return rows, {key: {'core_claim': key, 'detail': key} for key in 'abc'}

    def test_model_groups_merge_and_keep_the_richer_item(self):
        rows, items = self.same_event_rows()
        stats = {}
        kept = news_summary.merge_same_event_summary_rows(rows, items, set(), lambda _: {'groups': [['a', 'b']]}, stats=stats)
        self.assertEqual([row['_summary_article_id'] for row in kept], ['b', 'c'])
        self.assertEqual(stats['summary_event_merged_count'], 1)

    def test_model_cannot_merge_across_platforms_or_invent_ids(self):
        rows, items = self.same_event_rows()
        for groups in ([['a', 'c']], [['a', 'zzz']], [['a']], 'bad', ['a']):
            self.assertEqual(news_summary.merge_same_event_summary_rows(rows, items, set(), lambda _: {'groups': groups}), rows, groups)

    def test_model_failure_leaves_the_report_unmerged(self):
        rows, items = self.same_event_rows()
        stats = {}

        def fail(_):
            raise RuntimeError('boom')

        self.assertEqual(news_summary.merge_same_event_summary_rows(rows, items, set(), fail, stats=stats), rows)
        self.assertTrue(stats['summary_event_merge_failed'])

    def test_no_model_call_when_no_platform_has_two_items(self):
        rows = [amazon_row(_summary_article_id='a'), amazon_row(platform_label='TEMU', _summary_article_id='b')]

        def unexpected(_):
            raise AssertionError('should not be called')

        self.assertEqual(news_summary.merge_same_event_summary_rows(rows, {}, set(), unexpected), rows)


class SummaryWordLayoutTest(unittest.TestCase):
    SUMMARY = (
        '【AMZ】Amazon在11月4日扩大配送服务。2026年11月5日ITmedia报道称，服务覆盖更多地区。'
        '【正向】【物流仓储】（来源：ITmedia；2026年11月5日；https://example.com/a?x=1&y=2）\n\n'
        '【AMZ】Amazon下调Kindle价格。Kindle价格下降。【正向】【商品价格】（来源：https://example.com/b）\n\n'
        '【TTS】TikTok Shop进入榜单。榜单公布。【中性】【消费趋势】（来源：Business Insider Japan；2026年11月4日；https://example.com/c）'
    )

    def build(self, summary=None, rows=None):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            path = Path(tmp) / 'summary.docx'
            news_summary.save_news_summary_word(summary or self.SUMMARY, path, rows)
            with zipfile.ZipFile(path) as archive:
                return {name: archive.read(name).decode('utf-8') for name in archive.namelist()}

    def texts(self, paragraph):
        return ''.join(re.findall(r'<w:t[^>]*>(.*?)</w:t>', paragraph, re.S))

    def test_package_declares_explicit_fonts_and_styles(self):
        parts = self.build()
        self.assertIn('word/styles.xml', parts)
        self.assertIn('/word/styles.xml', parts['[Content_Types].xml'])
        self.assertIn('styles.xml', parts['word/_rels/document.xml.rels'])
        self.assertIn('w:eastAsia="Microsoft YaHei"', parts['word/styles.xml'])

    def test_items_are_grouped_by_platform_without_repeating_the_tag(self):
        document = self.build()['word/document.xml']
        headings = [self.texts(p) for p in re.findall(r'<w:p>(?:(?!</w:p>).)*Heading1.*?</w:p>', document, re.S)]
        self.assertEqual(headings, ['AMZ', 'TTS'])
        self.assertNotIn('【AMZ】', document)

    def test_full_url_is_only_a_link_target_and_tags_are_not_bold(self):
        parts = self.build()
        visible = ''.join(re.findall(r'<w:t[^>]*>(.*?)</w:t>', parts['word/document.xml'], re.S))
        self.assertNotIn('https://', visible)
        self.assertIn('https://example.com/a?x=1&amp;y=2', parts['word/_rels/document.xml.rels'])
        self.assertEqual(parts['word/document.xml'].count('<w:hyperlink'), 3)
        metas = re.findall(r'<w:p><w:pPr><w:pStyle w:val="SummaryMeta"/></w:pPr>(.*?)</w:p>', parts['word/document.xml'], re.S)
        self.assertEqual(len(metas), 3)
        self.assertIn('来源：ITmedia，2026年11月5日', self.texts(metas[0]))
        self.assertTrue(all('<w:b/>' not in meta for meta in metas))

    def test_date_inside_headline_does_not_split_it(self):
        document = self.build()['word/document.xml']
        self.assertIn('<w:b/></w:rPr><w:t xml:space="preserve">Amazon在11月4日扩大配送服务。</w:t>', document)

    def test_generated_docx_opens_as_valid_xml(self):
        from xml.dom import minidom

        for name, content in self.build().items():
            minidom.parseString(content.encode('utf-8'))


class SummarySourceNameTest(unittest.TestCase):
    def test_domain_gives_media_name_and_search_engines_give_none(self):
        self.assertEqual(news_summary.summary_source_display_name({'article_url': 'https://www.itmedia.co.jp/mobile/articles/1.html'}), 'ITmedia')
        self.assertEqual(news_summary.summary_source_display_name({'article_url': 'https://www.businessinsider.jp/article/x/'}), 'Business Insider Japan')
        self.assertEqual(news_summary.summary_source_display_name({'article_url': 'https://www.example.co.jp/x'}), 'example.co.jp')
        self.assertEqual(news_summary.summary_source_display_name({'article_url': 'https://news.google.com/rss/articles/abc'}), '')


class GenerateSummaryIntegrationTest(unittest.TestCase):
    def test_report_excludes_merges_and_uses_market_dates(self):
        rows = [
            amazon_row(title='通常の記事 Amazonの配送サービス拡大', article_url='https://www.itmedia.co.jp/a', published_at='2026-11-04T15:59:00+00:00'),
            amazon_row(title='〈PR〉Amazonの広告記事', article_url='https://www.itmedia.co.jp/b'),
        ]
        stats = {}
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp, \
                patch.object(news_summary, 'NEWS_SUMMARY_OUTPUT_DIR', Path(tmp)), \
                patch.object(news_summary, 'filter_summary_country_relevant_rows', lambda rows, *a, **k: rows):
            result = news_summary.generate_news_summary(
                rows, country_code='japan', api_settings={}, stats=stats, hydrate_article_body=False, use_ai=False,
            )
            self.assertNotIn('Amazonの広告記事', result.text)
            self.assertIn('2026年11月5日', result.text)
            self.assertEqual(stats['summary_excluded_count'], 1)
            self.assertEqual(stats['summary_count'], 1)


if __name__ == '__main__':
    unittest.main()
