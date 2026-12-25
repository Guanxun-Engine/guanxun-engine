import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from openpyxl import load_workbook


PROJECT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_DIR))

import news_summary  # noqa: E402


class NewsSummaryTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmpdir.cleanup)
        self._original_output_dir = news_summary.NEWS_SUMMARY_OUTPUT_DIR
        news_summary.NEWS_SUMMARY_OUTPUT_DIR = Path(self._tmpdir.name)
        self.addCleanup(lambda: setattr(news_summary, 'NEWS_SUMMARY_OUTPUT_DIR', self._original_output_dir))

    def test_long_summary_intro_is_split_before_body(self) -> None:
        text = (
            '\u3010Rakuten Ichiba\u3011Rakuten Pay\u53c2\u52a0\u5343\u53f6\u53bf'
            '\u73b0\u91d1\u652f\u4ed8\u6d3b\u52a8\u5e76\u63d0\u4f9b10%\u8fd4\u73b0\uff0c'
            '\u63d0\u5347\u652f\u4ed8\u4f7f\u7528\u610f\u613f\u4e0e\u4f18\u60e0\u611f\u77e5\u3002'
            '2026\u5e748\u67086\u65e5Rakuten\u652f\u4ed8\u6709\u9650\u516c\u53f8\u6d88\u606f\u79f0\uff0c'
            '\u6d3b\u52a8\u5c06\u5f71\u54cd\u7528\u6237\u53cd\u9988\u4e0e\u5a92\u4f53\u8bc4\u4ef7'
            '\u3010\u6b63\u5411\u3011\u3010\u5546\u54c1\u4ef7\u683c\u3011\u3010\u652f\u4ed8\u624b\u6bb5\u3011'
        )

        core, rest = news_summary.split_summary_core_text(text)
        before_tags, tag_tail = news_summary.split_summary_link_position(rest)

        self.assertEqual(
            core,
            '\u3010Rakuten Ichiba\u3011Rakuten Pay\u53c2\u52a0\u5343\u53f6\u53bf'
            '\u73b0\u91d1\u652f\u4ed8\u6d3b\u52a8\u5e76\u63d0\u4f9b10%\u8fd4\u73b0\uff0c'
            '\u63d0\u5347\u652f\u4ed8\u4f7f\u7528\u610f\u613f\u4e0e\u4f18\u60e0\u611f\u77e5\u3002',
        )
        self.assertTrue(before_tags.startswith('2026\u5e748\u67086\u65e5Rakuten'))
        self.assertEqual(
            tag_tail,
            '\u3010\u6b63\u5411\u3011\u3010\u5546\u54c1\u4ef7\u683c\u3011\u3010\u652f\u4ed8\u624b\u6bb5\u3011',
        )

    def test_title_like_opening_summary_is_rewritten_from_detail(self) -> None:
        row = {
            'article_id': 'row-rakuten-title-like',
            'platform_label': 'Rakuten Ichiba',
            'title_display_zh': '\u201cRakuten Pay\u201d\u53c2\u52a0\u5343\u53f6\u53bf\u7684\u201c\u5343\u53f6\u53bf\u65e0\u73b0\u91d1\u652f\u4ed8\u6d3b\u52a8\uff01\u201d\u6700\u9ad8\u63d0\u4f9b10%\u8fd4\u73b0\uff0c\u201c\u6bcf\u6b21\u4f7f\u7528\uff0c\u90fd\u6765\u901b\u901b\uff0c\u5343\u53f6\u7684\u4e50\u8da3\u5c31\u8513\u5ef6\u5f00\u6765\uff01\u201d\u3002',
            'published_at': '2026-08-06',
            'source_name': 'Rakuten\u652f\u4ed8\u6709\u9650\u516c\u53f8',
            'survey_dimensions': '\u652f\u4ed8\u624b\u6bb5',
            'briefing_sentiment': 'Positive',
        }
        item = {
            'platform_label': 'Rakuten Ichiba',
            'core_claim': row['title_display_zh'],
            'detail': '2026\u5e748\u67086\u65e5Rakuten\u652f\u4ed8\u6709\u9650\u516c\u53f8\u6d88\u606f\u79f0\uff0cRakuten Pay\u5728\u5343\u53f6\u53bf\u65e0\u73b0\u91d1\u652f\u4ed8\u6d3b\u52a8\u4e2d\u63d0\u4f9b\u6700\u9ad810%\u8fd4\u73b0\uff0c\u76f4\u63a5\u589e\u5f3a\u652f\u4ed8\u4f18\u60e0\u529b\u5ea6\u548c\u4f7f\u7528\u610f\u613f\u3002',
            'sentiment': '\u6b63\u5411',
            'primary_metric': '\u652f\u4ed8\u624b\u6bb5',
            'tags': ['\u5546\u54c1\u4ef7\u683c', '\u5e73\u53f0\u5408\u89c4', '\u652f\u4ed8\u624b\u6bb5'],
        }

        line = news_summary.format_summary_copy_text(item, row, 'japan')
        opening = line.split('\u3002', 1)[0]

        self.assertIn('Rakuten Pay', opening)
        self.assertIn('10%\u8fd4\u73b0', opening)
        self.assertRegex(opening, r'(\u63d0\u5347|\u589e\u5f3a|\u5f3a\u5316|\u5f71\u54cd)')
        self.assertNotIn('\u6bcf\u6b21\u4f7f\u7528', opening)
        self.assertNotIn('\u5343\u53f6\u7684\u4e50\u8da3', opening)

    def test_summary_body_connects_directly_to_tags_without_media_placeholder(self) -> None:
        row = {
            'article_id': 'row-no-media-placeholder',
            'platform_label': 'Amazon',
            'article_url': 'https://example.com/amazon-pay',
            'title_display_zh': 'Amazon Pay\u6269\u5c55\u652f\u4ed8\u65b9\u5f0f',
            'published_at': '2026-08-07',
            'source_name': 'Test Media',
            'survey_dimensions': '\u652f\u4ed8\u624b\u6bb5',
            'briefing_sentiment': 'Positive',
        }
        item = {
            'platform_label': 'Amazon',
            'core_claim': 'Amazon Pay\u6269\u5c55\u652f\u4ed8\u9009\u9879\uff0c\u964d\u4f4e\u7ad9\u5916EC\u7ed3\u8d26\u6469\u64e6\u5e76\u63d0\u5347\u8f6c\u5316\u9884\u671f',
            'detail': '2026\u5e748\u67087\u65e5Test Media\u6d88\u606f\u79f0\uff0cAmazon Pay\u652f\u6301\u540e\u4ed8\u548c\u793c\u54c1\u5361\u7ed3\u7b97\uff0c\u5e2e\u52a9\u7ad9\u5916EC\u5546\u5bb6\u6269\u5c55\u652f\u4ed8\u573a\u666f\u3002',
            'sentiment': '\u6b63\u5411',
            'primary_metric': '\u652f\u4ed8\u624b\u6bb5',
            'tags': ['\u529f\u80fd', '\u652f\u4ed8\u624b\u6bb5'],
        }

        line = news_summary.format_summary_copy_text(item, row, 'japan')

        self.assertIn('\u3010\u6b63\u5411\u3011', line)
        self.assertIn('\u652f\u4ed8\u573a\u666f', line)
        self.assertNotIn('\u5a92\u4f53\u3010', line)

    def test_named_source_intro_replaces_related_media_placeholder(self) -> None:
        row = {
            'article_id': 'row-named-source-intro',
            'platform_label': 'Amazon',
            'title_display_zh': 'Ranucci疑似使用化名在Amazon上为自己的书发布自我好评',
            'published_at': '2026-08-14',
            'source_name': 'il Giornale',
            'survey_dimensions': 'Features',
            'briefing_sentiment': 'Negative',
        }
        item = {
            'platform_label': 'Amazon',
            'core_claim': 'Amazon评论主体真实性争议削弱消费者对评分体系的信任',
            'detail': (
                '2026年8月14日相关媒体报道称，2026年8月14日il Giornale报道，'
                '围绕《Un Capolavoro》一书的舆论中，主持人Ranucci被指疑似以假名在Amazon发布对本人作品的正面评论。'
            ),
            'sentiment': '负向',
            'tags': ['功能', '消费者权益'],
        }

        line = news_summary.format_summary_copy_text(item, row, 'italy')

        self.assertIn('2026年8月14日il Giornale报道，', line)
        self.assertNotIn('2026年8月14日相关媒体报道称，2026年8月14日il Giornale报道', line)

    def test_leading_platform_tag_is_generated_from_brand_only(self) -> None:
        row = {
            'article_id': 'row-amazon-france',
            'platform_label': 'Amazon France',
            'published_at': '2026-08-17',
            'source_name': 'Test Media',
            'briefing_sentiment': 'Negative',
        }
        item = {
            'platform_label': 'Amazon France',
            'core_claim': 'Amazon France\u8c03\u6574\u670d\u52a1\u6761\u6b3e\uff0c\u589e\u52a0\u6d88\u8d39\u8005\u7ef4\u6743\u963b\u529b',
            'detail': '2026\u5e748\u670817\u65e5Test Media\u62a5\u9053\u79f0\uff0cAmazon France\u5728\u670d\u52a1\u6761\u6b3e\u4e2d\u589e\u52a0\u9650\u5236\u6761\u6b3e\u3002',
            'sentiment': '\u8d1f\u5411',
            'tags': ['\u5e73\u53f0\u653f\u7b56'],
        }

        line = news_summary.format_summary_copy_text(item, row, 'france')

        self.assertTrue(line.startswith('\u3010Amazon\u3011'))
        self.assertIn('Amazon France\u5728\u670d\u52a1\u6761\u6b3e', line)
        self.assertNotIn('\u3010Amazon France\u3011', line)
        self.assertEqual(news_summary.summary_leading_platform_tag('Temu Germany'), 'Temu')
        self.assertEqual(news_summary.summary_leading_platform_tag('SHEIN Spain'), 'Shein')
        self.assertEqual(news_summary.summary_leading_platform_tag('TikTok Shop UK'), 'TikTok Shop')
        self.assertEqual(news_summary.summary_leading_platform_tag('eBay US'), 'eBay')

    def test_summary_country_filter_requires_target_country_signal(self) -> None:
        us_row = {
            'article_id': 'row-us-tts-spend',
            'platform_label': 'TikTok Shop France',
            'title_display_zh': '7月份美国消费者在TikTok Shop的支出超过Target和Costco',
            'summary_translated': '美国消费者在TikTok Shop上的购物支出显著提升，反映社交电商增长。',
            'source_country_guess': 'US',
        }
        france_row = {
            'article_id': 'row-fr-tts-spend',
            'platform_label': 'TikTok Shop France',
            'title_display_zh': '法国消费者在TikTok Shop的支出继续增长',
            'summary_translated': '法国消费者在TikTok Shop上的购物支出提升，反映本地社交电商增长。',
            'source_country_guess': 'FR',
        }

        self.assertFalse(news_summary.row_is_summary_country_relevant(us_row, 'france'))
        self.assertTrue(news_summary.row_is_summary_country_relevant(france_row, 'france'))

    def test_financial_result_notice_gets_readable_summary_sentence(self) -> None:
        row = {
            'article_id': 'row-rakuten-financial-result',
            'platform_label': 'Rakuten Ichiba',
            'title_display_zh': 'Rakuten \u5728\u4e1c\u4eac\u96c6\u56e2\uff08\u603b\u90e8\uff1a\u4e1c\u4eac\u90fd\u4e16\u7530\u8c37\u533a\uff0c\u8463\u4e8b\u957f\u517c\u603b\u88c1\uff1a\u4e09\u6728\u8c37\u6d69\u53f2\uff09\u8c28\u6b64\u901a\u77e5\u60a8\uff0c\u5728\u622a\u81f3 2026 \u5e74 12 \u6708\u7684\u8d22\u653f\u5e74\u5ea6\u7b2c\u4e8c\u5b63\u5ea6\u5408\u5e76\u8d22\u52a1\u4e1a\u7ee9\uff08\u56fd\u9645\u8d22\u52a1\u62a5\u544a\u51c6\u5219\uff09\u4e2d\uff0c\u5df2\u3002',
            'summary_translated': 'Rakuten \u5728\u622a\u81f3 2026 \u5e74 12 \u6708\u7684\u8d22\u653f\u5e74\u5ea6\u7b2c\u4e8c\u5b63\u5ea6\u5408\u5e76\u8d22\u52a1\u4e1a\u7ee9\u4e2d\u8bb0\u5f55\u4e86\u51cf\u503c\u635f\u5931\u7b49\uff0cViber Share Viber Download Rakuten Group, Inc.',
            'published_at': '2026-08-10',
            'source_name': '\u5a92\u4f53',
            'survey_dimensions': '\u7269\u6d41\u4ed3\u50a8',
            'briefing_sentiment': 'Negative',
        }
        item = {
            'platform_label': 'Rakuten Ichiba',
            'core_claim': row['title_display_zh'],
            'detail': '2026\u5e748\u670810\u65e5\u5a92\u4f53\u6d88\u606f\u79f0\uff0cRakuten \u5728\u622a\u81f3 2026 \u5e74 12 \u6708\u7684\u8d22\u653f\u5e74\u5ea6\u7b2c\u4e8c\u5b63\u5ea6\u5408\u5e76\u8d22\u52a1\u4e1a\u7ee9\u4e2d\u8bb0\u5f55\u4e86\u51cf\u503c\u635f\u5931\u7b49\u3002Viber Share Viber Download Rakuten Group, Inc.',
            'sentiment': '\u8d1f\u5411',
            'primary_metric': '\u7269\u6d41\u4ed3\u50a8',
            'tags': ['\u7269\u6d41\u4ed3\u50a8', '\u884c\u4e1a\u53d1\u5c55'],
        }

        line = news_summary.format_summary_copy_text(item, row, 'japan')
        opening = line.split('\u3002', 1)[0]

        self.assertIn('Rakuten', opening)
        self.assertIn('\u62ab\u9732\u8d22\u52a1\u4e1a\u7ee9', opening)
        self.assertIn('\u51cf\u503c\u635f\u5931', opening)
        self.assertRegex(opening, r'(\u7ecf\u8425|\u4e1a\u52a1|\u5e02\u573a)')
        self.assertNotIn('\u8c28\u6b64\u901a\u77e5', line)
        self.assertNotIn('\u4e2d\uff0c\u5df2', line)
        self.assertNotIn('Viber Share', line)

    def test_date_led_strategy_event_gets_summary_sentence(self) -> None:
        row = {
            'article_id': 'row-rakuten-strategy-date-led',
            'platform_label': 'Rakuten Ichiba',
            'title_display_zh': '8 \u6708 5 \u65e5\uff0cRakuten \u96c6\u56e2\u53ec\u5f00 Rakuten \u5e02\u573a 2026 \u5e74\u4e0b\u534a\u5e74\u6218\u7565\u5206\u4eab\u4f1a\uff0c\u526f\u793e\u957f\u517c\u6267\u884c\u5f79\u5458\u3001\u901a\u5546\u8425\u9500\u516c\u53f8\u793e\u957f\u677e\u6751\u4eae\u5ba3\u5e03\u4e86\u4ee5\u4eba\u5de5\u667a\u80fd\u4e3a\u4e2d\u5fc3\u7684\u5356\u573a\u6539\u9769\u3001\u5f3a\u5316\u7269\u6d41\u548c\u8de8\u5883\u7535\u5546\u7b49\u672a\u6765\u91cd\u70b9\u4e3e\u63aa\u3002',
            'published_at': '2026-08-06',
            'source_name': '\u65e5\u672c\u7f51\u7edc\u7ecf\u6d4e\u65b0\u95fb',
            'survey_dimensions': '\u7269\u6d41\u4ed3\u50a8',
            'briefing_sentiment': 'Neutral',
        }
        item = {
            'platform_label': 'Rakuten Ichiba',
            'core_claim': row['title_display_zh'],
            'detail': '2026\u5e748\u67086\u65e5\u65e5\u672c\u7f51\u7edc\u7ecf\u6d4e\u65b0\u95fb\u6d88\u606f\u79f0\uff0cRakuten \u5728\u65e5\u672c 8 \u6708 5 \u65e5\u53ec\u5f00 Rakuten \u5e02\u573a 2026 \u5e74\u4e0b\u534a\u5e74\u6218\u7565\u5206\u4eab\u4f1a\uff0c\u5ba3\u5e03\u4ee5\u4eba\u5de5\u667a\u80fd\u4e3a\u4e2d\u5fc3\u7684\u5356\u573a\u6539\u9769\u3001\u5f3a\u5316\u7269\u6d41\u548c\u8de8\u5883\u7535\u5546\u7b49\u672a\u6765\u91cd\u70b9\u4e3e\u63aa\u3002',
            'sentiment': '\u4e2d\u6027',
            'primary_metric': '\u7269\u6d41\u4ed3\u50a8',
            'tags': ['\u5546\u54c1\u4ef7\u683c', '\u884c\u4e1a\u53d1\u5c55', '\u7269\u6d41\u4ed3\u50a8'],
        }

        line = news_summary.format_summary_copy_text(item, row, 'japan')
        opening = line.split('\u3002', 1)[0]

        self.assertIn('Rakuten', opening)
        self.assertIn('AI', opening)
        self.assertIn('\u7269\u6d41', opening)
        self.assertIn('\u8de8\u5883\u7535\u5546', opening)
        self.assertRegex(opening, r'(\u63d0\u5347|\u5f3a\u5316|\u6539\u5584|\u5f71\u54cd)')
        self.assertNotRegex(opening, r'^\u3010Rakuten Ichiba\u3011\s*(?:\d{4}\s*\u5e74\s*)?\d{1,2}\s*\u6708')

    def test_abstract_opening_prefix_is_rewritten_not_filtered(self) -> None:
        row = {
            'article_id': 'row-abstract-prefix',
            'platform_label': 'Amazon',
            'title_display_zh': 'Amazon Pay\u652f\u6301\u540e\u4ed8\u548c\u793c\u54c1\u5361',
            'published_at': '2026-08-07',
            'source_name': '\u65e5\u672c\u7f51\u7edc\u7ecf\u6d4e\u65b0\u95fb',
            'survey_dimensions': '\u652f\u4ed8\u624b\u6bb5',
            'briefing_sentiment': 'Positive',
        }
        item = {
            'platform_label': 'Amazon',
            'core_claim': '\u5f3a\u8c03 Amazon Pay \u652f\u6301\u540e\u4ed8\u548c\u793c\u54c1\u5361\uff0c\u63d0\u5347\u652f\u4ed8\u4fbf\u5229\u6027\u4e0e\u8d2d\u7269\u6d41\u7a0b\u4f53\u9a8c',
            'detail': '2026\u5e748\u67087\u65e5\u65e5\u672c\u7f51\u7edc\u7ecf\u6d4e\u65b0\u95fb\u6d88\u606f\u79f0\uff0c\u5f3a\u8c03 Amazon Pay \u652f\u6301\u540e\u4ed8\u548c\u793c\u54c1\u5361\uff0c\u63d0\u5347\u652f\u4ed8\u4fbf\u5229\u6027\u4e0e\u8d2d\u7269\u6d41\u7a0b\u4f53\u9a8c\u3002',
            'sentiment': '\u6b63\u5411',
            'primary_metric': '\u652f\u4ed8\u624b\u6bb5',
            'tags': ['\u529f\u80fd', '\u5e73\u53f0\u5408\u89c4', '\u5546\u54c1\u4ef7\u683c'],
        }

        line = news_summary.format_summary_copy_text(item, row, 'japan')
        opening = line.split('\u3002', 1)[0]

        self.assertNotIn('\u3011\u5f3a\u8c03', opening)
        self.assertIn('Amazon Pay', opening)
        self.assertIn('\u540e\u4ed8\u548c\u793c\u54c1\u5361', opening)
        self.assertIn('\u63d0\u5347\u652f\u4ed8\u4fbf\u5229\u6027', opening)

    def test_impersonation_opening_gets_clear_risk_object(self) -> None:
        row = {
            'article_id': 'row-impersonation',
            'platform_label': 'Amazon',
            'title_display_zh': 'Amazon \u548c Apple \u516c\u53f8\u5728\u201c149.99 \u7f8e\u5143\u8f6f\u4ef6\u8d39\u7528\u201d\u9a97\u5c40\u4e2d\u88ab\u5192\u5145',
            'published_at': '2026-08-06',
            'source_name': '\u6076\u610f\u8f6f\u4ef6\u5b57\u8282',
            'survey_dimensions': '\u5e73\u53f0\u5408\u89c4',
            'briefing_sentiment': 'Negative',
        }
        item = {
            'platform_label': 'Amazon',
            'core_claim': 'Amazon \u548c Apple \u516c\u53f8\u5728\u201c149.99 \u7f8e\u5143\u8f6f\u4ef6\u8d39\u7528\u201d\u9a97\u5c40\u4e2d\u88ab\u5192\u5145',
            'detail': '2026\u5e748\u67086\u65e5\u6076\u610f\u8f6f\u4ef6\u5b57\u8282\u6d88\u606f\u79f0\uff0cAmazon \u548c Apple \u516c\u53f8\u5728\u201c149.99 \u7f8e\u5143\u8f6f\u4ef6\u8d39\u7528\u201d\u9a97\u5c40\u4e2d\u88ab\u5192\u5145\uff0c\u5bb9\u6613\u5f15\u53d1\u7528\u6237\u5bf9\u652f\u4ed8\u5b89\u5168\u548c\u6536\u8d39\u53ef\u4fe1\u5ea6\u7684\u4fe1\u4efb\u3002',
            'sentiment': '\u8d1f\u5411',
            'primary_metric': '\u5e73\u53f0\u5408\u89c4',
            'tags': ['\u529f\u80fd', '\u884c\u4e1a\u53d1\u5c55', '\u5e73\u53f0\u5408\u89c4'],
        }

        line = news_summary.format_summary_copy_text(item, row, 'japan')
        opening = line.split('\u3002', 1)[0]

        self.assertIn('Amazon \u548c Apple', opening)
        self.assertIn('\u9a97\u5c40', opening)
        self.assertRegex(opening, r'(\u652f\u4ed8\u5b89\u5168|\u6536\u8d39\u53ef\u4fe1|\u54c1\u724c\u4fe1\u4efb|\u7528\u6237\u4fe1\u4efb)')

    def test_source_names_are_removed_from_opening_summary_sentence(self) -> None:
        row = {
            'article_id': 'row-source-lead',
            'platform_label': 'TTS',
            'title_display_zh': 'TikTok Shop \u65e5\u672c\u5e02\u573a GMV \u8fbe 26.76 \u4ebf\u65e5\u5143 \u98df\u54c1\u7c7b\u522b\u5feb\u901f\u589e\u957f\uff0c\u4e09\u5468\u5185\u7ffb\u500d\u591a - Commerce Pick',
            'published_at': '2026-08-07',
            'source_name': 'Commerce Pick',
            'survey_dimensions': '\u76f4\u64ad\u5185\u5bb9',
            'briefing_sentiment': 'Positive',
        }
        item = {
            'platform_label': 'TTS',
            'core_claim': 'TikTok Shop \u65e5\u672c\u5e02\u573a GMV \u8fbe 26.76 \u4ebf\u65e5\u5143 \u98df\u54c1\u7c7b\u522b\u5feb\u901f\u589e\u957f\uff0c\u4e09\u5468\u5185\u7ffb\u500d\u591a Commerce Pick\uff0c\u589e\u5f3a\u5185\u5bb9\u53d1\u73b0\u548c\u5e73\u53f0\u4e92\u52a8',
            'detail': '2026\u5e748\u67087\u65e5Commerce Pick\u6d88\u606f\u79f0\uff0cTikTok Shop \u65e5\u672c\u5e02\u573a GMV \u8fbe 26.76 \u4ebf\u65e5\u5143\uff0c\u98df\u54c1\u54c1\u7c7b\u5feb\u901f\u589e\u957f\uff0c\u4e09\u5468\u5185\u7ffb\u500d\u591a\u3002',
            'sentiment': '\u6b63\u5411',
            'primary_metric': '\u76f4\u64ad\u5185\u5bb9',
            'tags': ['\u76f4\u64ad\u5185\u5bb9', '\u884c\u4e1a\u53d1\u5c55', '\u76f4\u64ad'],
        }

        line = news_summary.format_summary_copy_text(item, row, 'japan')
        opening = line.split('\u3002', 1)[0]

        self.assertIn('TikTok Shop', opening)
        self.assertIn('26.76 \u4ebf\u65e5\u5143', opening)
        self.assertNotIn('Commerce Pick', opening)

    def test_survey_labels_and_source_company_are_removed_from_opening_summary_sentence(self) -> None:
        row = {
            'article_id': 'row-survey-source-lead',
            'platform_label': 'TTS',
            'title_display_zh': '\u3010\u6eda\u6eda\u8c03\u67e5\u3011Values Co., Ltd. TikTok Shop \u4e70\u5bb6\u76f4\u64ad\u8d2d\u4e70\u610f\u5411\u8c03\u67e5',
            'published_at': '2026-08-10',
            'source_name': 'Values Co., Ltd.',
            'survey_dimensions': '\u76f4\u64ad\u5185\u5bb9',
            'briefing_sentiment': 'Positive',
        }
        item = {
            'platform_label': 'TTS',
            'core_claim': '81.7%\u7684 TikTok Shop \u4e70\u5bb6\u66fe\u5728\u76f4\u64ad\u671f\u95f4\u8fdb\u884c\u8fc7\u8d2d\u4e70\uff0c72.2%\u6709\u672a\u6765\u8d2d\u4e70\u610f\u5411\u3010\u6eda\u6eda\u8c03\u67e5\u3011Values Co., Ltd.\uff0c\u5f3a\u5316\u4ef7\u683c\u5438\u5f15\u529b\u548c\u4fc3\u9500\u611f\u77e5',
            'detail': '2026\u5e748\u670810\u65e5Values Co., Ltd.\u6d88\u606f\u79f0\uff0c81.7%\u7684 TikTok Shop \u4e70\u5bb6\u66fe\u5728\u76f4\u64ad\u671f\u95f4\u8fdb\u884c\u8fc7\u8d2d\u4e70\uff0c72.2%\u6709\u672a\u6765\u8d2d\u4e70\u610f\u5411\u3002',
            'sentiment': '\u6b63\u5411',
            'primary_metric': '\u76f4\u64ad\u5185\u5bb9',
            'tags': ['\u76f4\u64ad\u5185\u5bb9', '\u884c\u4e1a\u53d1\u5c55', '\u5e73\u53f0\u5408\u89c4'],
        }

        line = news_summary.format_summary_copy_text(item, row, 'japan')
        opening = line.split('\u3002', 1)[0]

        self.assertIn('81.7%', opening)
        self.assertIn('TikTok Shop', opening)
        self.assertNotIn('\u6eda\u6eda\u8c03\u67e5', opening)
        self.assertNotIn('Values Co., Ltd.', opening)

    def test_detail_paragraph_uses_event_impact_skeleton_not_raw_article_text(self) -> None:
        row = {
            'article_id': 'row-long-scam-detail',
            'platform_label': 'TTS',
            'title_display_zh': '\u5f18\u524d\u8b66\u5bdf\u7f72\u53d1\u5e03\u7279\u6b8a\u8bc8\u9a97\u53d7\u5bb3\u6d88\u606f',
            'published_at': '2026-08-11',
            'source_name': '\u5a92\u4f53',
            'survey_dimensions': '\u5e73\u53f0\u5408\u89c4',
            'briefing_sentiment': 'Negative',
        }
        item = {
            'platform_label': 'TTS',
            'core_claim': '\u5f18\u524d\u8b66\u5bdf\u7f72\u62ab\u9732 TikTok \u5e7f\u544a\u5f15\u6d41\u7684\u52a0\u5bc6\u8d44\u4ea7\u8bc8\u9a97\uff0c\u524a\u5f31\u7528\u6237\u5bf9\u5e73\u53f0\u652f\u4ed8\u5b89\u5168\u548c\u6536\u8d39\u53ef\u4fe1\u5ea6\u7684\u4fe1\u4efb',
            'detail': (
                '\u5f18\u524d\u8b66\u5bdf\u7f72 10 \u65e5\u53d1\u5e03\u6d88\u606f\u79f0\uff0c\u5c45\u4f4f\u5728\u9752\u68ee\u53bf\u7684\u4e00\u540d 50 \u591a\u5c81\u7537\u5b50'
                '\u6210\u4e3a\u4e00\u8d77\u7279\u6b8a\u9a97\u5c40\u7684\u53d7\u5bb3\u8005\uff0c\u88ab\u9a97\u8d70\u4ef7\u503c\u7ea6 1113 \u4e07\u65e5\u5143\u7684\u52a0\u5bc6\u8d44\u4ea7\u3002'
                '3 \u6708\u5e95\u5de6\u53f3\uff0c\u8be5\u7537\u5b50\u5f00\u59cb\u901a\u8fc7 TikTok \u4e0a\u7684\u4e00\u5219\u5e7f\u544a\u5728 LINE \u4e0a\u4e0e\u4e00\u540d\u76ee\u6807\u6765\u81ea\u65b0\u52a0\u5761\u7684\u4eba\u4ea4\u5f80\u3002'
                '\u6211\u5b89\u88c5\u4e86\u4e00\u4e2a\u52a0\u5bc6\u8d44\u4ea7\u7ba1\u7406\u5e94\u7528\u7a0b\u5e8f\uff0c\u8fd9\u662f\u4e00\u4f4d\u5973\u58eb\u5411\u6211\u4ecb\u7ecd\u7684\u3002'
            ),
            'sentiment': '\u8d1f\u5411',
            'primary_metric': '\u5e73\u53f0\u5408\u89c4',
            'tags': ['\u5e73\u53f0\u5408\u89c4'],
        }

        line = news_summary.format_summary_copy_text(item, row, 'japan')

        self.assertIn('\u5f18\u524d\u8b66\u5bdf\u7f72', line)
        self.assertIn('1113 \u4e07\u65e5\u5143', line)
        self.assertNotIn('\u80cc\u666f\u4e0a', line)
        self.assertNotIn('\u4e1a\u52a1\u5f71\u54cd\u65b9\u9762', line)
        self.assertIn('\u652f\u4ed8\u5b89\u5168', line)
        self.assertNotIn('\u6211\u5b89\u88c5', line)
        self.assertNotIn('\u76f8\u5173\u4e1a\u52a1\u52a8\u4f5c\u6539\u53d8\u7528\u6237\u89e6\u70b9\u6216\u8fd0\u8425\u94fe\u8def', line)
        self.assertLess(len(line), 420)

    def test_logistics_investment_summary_keeps_numbers_and_specific_impact(self) -> None:
        row = {
            'article_id': 'row-amazon-logistics-investment',
            'platform_label': 'Amazon',
            'title_display_zh': 'Amazon\u8ffd\u52a0\u8d85\u8fc73\u4ebf\u6b27\u5143\u6269\u5efa\u5fb7\u56fd\u666e\u798f\u5c14\u8328\u6d77\u59c6\u7269\u6d41\u4e2d\u5fc3\uff0c\u5e76\u8ba1\u5212\u52302029\u5e74\u5e95\u5c06\u5458\u5de5\u89c4\u6a21\u6269\u5927\u4e00\u500d\u4ee5\u4e0a',
            'summary_translated': 'Amazon\u5c06\u5411\u5fb7\u56fd\u666e\u798f\u5c14\u8328\u6d77\u59c6\u7269\u6d41\u4e2d\u5fc3\u8ffd\u52a0\u6295\u8d44\u8d85\u8fc73\u4ebf\u6b27\u5143\uff0c\u5e76\u8ba1\u5212\u52302029\u5e74\u5e95\u5c06\u5f53\u5730\u5458\u5de5\u89c4\u6a21\u6269\u5927\u4e00\u500d\u4ee5\u4e0a\uff0c\u7528\u4e8e\u5f3a\u5316\u5fb7\u56fd\u672c\u5730\u5c65\u7ea6\u7f51\u7edc\u3002',
            'published_at': '2026-08-11',
            'source_name': 'Logistics News',
            'survey_dimensions': '\u7269\u6d41\u4ed3\u50a8',
            'briefing_sentiment': 'Positive',
        }
        item = {
            'platform_label': 'Amazon',
            'core_claim': row['title_display_zh'],
            'detail': row['summary_translated'],
            'sentiment': '\u6b63\u5411',
            'primary_metric': '\u7269\u6d41\u4ed3\u50a8',
            'tags': ['\u7269\u6d41\u4ed3\u50a8', '\u884c\u4e1a\u53d1\u5c55'],
        }

        line = news_summary.format_summary_copy_text(item, row, 'germany')
        opening = line.split('\u3002', 1)[0]

        self.assertIn('Amazon', opening)
        self.assertIn('3\u4ebf\u6b27\u5143', opening)
        self.assertIn('2029\u5e74\u5e95', opening)
        self.assertRegex(opening, r'(\u7269\u6d41|\u5c65\u7ea6|\u914d\u9001)')
        self.assertIn('\u4ed3\u50a8', line)
        self.assertIn('\u5c65\u7ea6', line)
        self.assertNotIn('\u76f8\u5173\u4e1a\u52a1\u52a8\u4f5c\u6539\u53d8\u7528\u6237\u89e6\u70b9\u6216\u8fd0\u8425\u94fe\u8def', line)
        self.assertNotIn('\u8fd9\u4ef6\u4e8b\u4e3b\u8981\u901a\u8fc7', line)

    def test_ai_summary_is_sorted_and_saved_with_rich_media_reference(self) -> None:
        rows = [
            {
                'article_id': 'platform-1',
                'platform_label': 'Amazon',
                'title_display_zh': 'Amazon 推出新的现金支付点',
                'published_at': '2026-05-18T16:44:40+00:00',
                'source_name': 'Test Media',
                'article_url': 'https://example.com/amazon-cash',
                'survey_dimensions': 'Features',
                'briefing_sentiment': 'Positive',
            },
            {
                'article_id': 'industry-1',
                'platform_label': 'TEMU',
                'title_display_zh': '欧盟推进电商平台监管',
                'published_at': '2026-05-20',
                'source_name': 'Policy Daily',
                'article_url': 'https://example.com/eu-regulation',
                'survey_dimensions': 'Quality | Customer / post-purchase service',
                'briefing_sentiment': 'Neutral',
                'industry_trend_flag': 'true',
            },
        ]

        def fake_call_api(messages, api_url, api_key, api_model):
            user_payload = messages[1]['content']
            self.assertIn('"resolved_article_url": "https://example.com/amazon-cash"', user_payload)
            return {
                'items': [
                    {
                        'article_id': 'platform-1',
                        'platform_label': 'Amazon',
                        'core_claim': '意大利现金支付便利性提升',
                        'detail': '2026年5月18日，意大利/Test Media消息，Amazon 扩展现金支付点，可能提升支付便利性与下单转化。',
                        'sentiment': '正向',
                        'primary_metric': 'Features',
                        'tags': ['支付手段', '功能'],
                        'evidence_points': ['扩展现金支付点', '提升支付便利性'],
                    },
                    {
                        'article_id': 'industry-1',
                        'platform_label': '行业',
                        'core_claim': '欧盟监管强化平台合规压力',
                        'detail': '2026年5月20日，意大利/Policy Daily消息，欧盟推进电商平台监管，可能影响 Temu 等平台合规成本与消费者信任。',
                        'sentiment': '中性',
                        'primary_metric': 'Quality',
                        'tags': ['政策监管', '平台合规'],
                        'evidence_points': ['欧盟推进监管', '影响平台合规成本'],
                    },
                ]
            }

        original_call_api = news_summary.xlsx_source_test.call_survey_filter_api
        news_summary.xlsx_source_test.call_survey_filter_api = fake_call_api
        self.addCleanup(lambda: setattr(news_summary.xlsx_source_test, 'call_survey_filter_api', original_call_api))

        stats: dict[str, int] = {}
        result = news_summary.generate_news_summary(
            rows,
            country_code='italy',
            api_settings={
                'survey_api_url': 'https://example.test/v1/chat/completions',
                'survey_api_key': 'key',
                'survey_api_model': 'model',
            },
            stats=stats,
            hydrate_article_body=False,
        )

        lines = [line for line in result.text.splitlines() if line.strip()]
        self.assertTrue(lines[0].startswith('【行业】'))
        self.assertIn('2026年5月20日', lines[0])
        self.assertIn('【中性】【商品品质】【政策监管】【平台合规】', lines[0])
        self.assertIn('https://example.com/eu-regulation', lines[0])
        self.assertTrue(lines[1].startswith('【AMZ】'))
        self.assertIn('【正向】【功能】【支付手段】', lines[1])
        self.assertIn('https://example.com/amazon-cash', lines[1])
        self.assertEqual(result.output_path.read_text(encoding='utf-8-sig'), result.text)
        self.assertIsNotNone(result.excel_output_path)
        workbook = load_workbook(result.excel_output_path)
        worksheet = workbook.active
        self.assertEqual(worksheet['A1'].value, '完整汇报文案')
        self.assertIn('【行业】欧盟监管强化平台合规压力', worksheet['A2'].value)
        self.assertIn('【中性】【商品品质】【政策监管】【平台合规】', worksheet['A2'].value)
        self.assertNotIn('https://example.com/eu-regulation', worksheet['A2'].value)
        self.assertEqual(worksheet['A2'].hyperlink.target, 'https://example.com/eu-regulation')
        self.assertEqual(worksheet['E2'].value, '媒体')
        self.assertEqual(worksheet['E2'].hyperlink.target, 'https://example.com/eu-regulation')
        self.assertEqual(worksheet['E3'].value, '媒体')
        self.assertEqual(worksheet['E3'].hyperlink.target, 'https://example.com/amazon-cash')
        self.assertEqual(worksheet['K1'].value, '真实新闻URL')
        self.assertEqual(worksheet['L1'].value, '原始抓取URL')
        self.assertEqual(worksheet['K2'].value, 'https://example.com/eu-regulation')
        self.assertEqual(worksheet['L2'].value, 'https://example.com/eu-regulation')
        self.assertIn('<a href="https://example.com/eu-regulation">', result.html)
        self.assertEqual(result.html_output_path.read_text(encoding='utf-8'), result.html)
        self.assertEqual(stats['failed_row_count'], 0)
        self.assertEqual(stats['ai_completed_row_count'], 2)

    def test_failed_ai_batch_uses_fallback_summary_with_source_reference(self) -> None:
        rows = [
            {
                'article_id': 'row-1',
                'platform_label': 'IG',
                'title_display_zh': 'Instagram 增加购物广告工具',
                'published_at': '2026-05-18',
                'source_name': 'Media',
                'survey_dimensions': 'Content',
                'briefing_sentiment': 'Neutral',
            }
        ]

        def failing_call_api(messages, api_url, api_key, api_model):
            raise RuntimeError('mock ai failed')

        original_call_api = news_summary.xlsx_source_test.call_survey_filter_api
        news_summary.xlsx_source_test.call_survey_filter_api = failing_call_api
        self.addCleanup(lambda: setattr(news_summary.xlsx_source_test, 'call_survey_filter_api', original_call_api))

        stats: dict[str, int] = {}
        result = news_summary.generate_news_summary(
            rows,
            country_code='italy',
            api_settings={
                'survey_api_url': 'https://example.test/v1/chat/completions',
                'survey_api_key': 'key',
                'survey_api_model': 'model',
            },
            stats=stats,
            hydrate_article_body=False,
        )

        self.assertIn('【IG】', result.text)
        self.assertIn('2026年5月18日', result.text)
        self.assertIn('来源：Media', result.text)
        self.assertIn('【中性】【直播内容】', result.text)
        self.assertNotIn('媒体【', result.text)
        self.assertEqual(stats['failed_batch_count'], 1)
        self.assertEqual(stats['failed_row_count'], 1)
        self.assertEqual(stats['fallback_row_count'], 1)
        workbook = load_workbook(result.excel_output_path)
        self.assertIn('【中性】【直播内容】', workbook.active['A2'].value)
        self.assertEqual(workbook.active['J2'].value, 'Media')
        self.assertIsNone(workbook.active['A2'].hyperlink)
        self.assertEqual(workbook.active['E2'].value, '来源：Media')
        self.assertIsNone(workbook.active['E2'].hyperlink)
        self.assertNotIn('<a ', result.html)

    def test_summary_without_url_or_source_omits_media_placeholder(self) -> None:
        row = {
            'article_id': 'row-2',
            'platform_label': 'SHEIN',
            'title_display_zh': 'SHEIN 产品合规受到关注',
            'published_at': '2026-05-19',
            'survey_dimensions': 'Quality',
            'briefing_sentiment': 'Negative',
        }
        item = news_summary.default_summary_item(row, 'italy')
        line = news_summary.format_summary_line(item, row, 'italy')

        self.assertIn('【Shein】', line)
        self.assertIn('【负向】【商品品质】', line)
        self.assertNotIn('媒体【', line)
        self.assertNotIn('来源：', line)

    def test_platform_specific_industry_trend_keeps_platform_prefix(self) -> None:
        row = {
            'article_id': 'row-tesco',
            'platform_label': 'Tesco',
            'title_display_zh': 'Tesco 延长配送预订窗口',
            'published_at': '2026-07-08',
            'summary': 'Tesco extends delivery booking window for subscribers.',
            'survey_dimensions': 'Logistics',
            'briefing_sentiment': 'Positive',
            'industry_trend_flag': 'true',
            'industry_trend_category': 'platform_ecosystem',
        }
        item = {
            'article_id': 'row-tesco',
            'platform_label': '行业',
            'core_claim': '配送预订窗口延长',
            'detail': '2026年7月8日媒体消息，Tesco 延长配送预订窗口，强化订阅服务体验。',
            'sentiment': '正向',
            'primary_metric': 'Logistics',
            'tags': ['物流仓储'],
        }

        normalized = news_summary.normalize_summary_item(item, row, 'gb')
        line = news_summary.format_summary_copy_text(normalized, row, 'gb')
        self.assertEqual(normalized['platform_label'], 'Tesco')
        self.assertTrue(line.startswith('【Tesco】'))
        self.assertNotIn('【行业】', line)

        prompt = news_summary.build_news_summary_ai_messages([row], 'gb')[1]['content']
        self.assertIn('"allowed_platform_labels"', prompt)
        self.assertIn('"Tesco"', prompt)

    def test_core_claim_is_limited_to_50_chars(self) -> None:
        long_text = '这是一个非常长的新闻核心判断句用于测试摘要标题不会超过五十个汉字并且会自动截断保留可读性'
        self.assertLessEqual(len(news_summary.limit_core_claim(long_text)), 51)

    def test_resolve_article_url_uses_query_param_candidate(self) -> None:
        resolved, status = news_summary.resolve_article_url('https://www.bing.com/news/apiclick.aspx?url=https%3A%2F%2Fexample.com%2Foriginal')

        self.assertEqual(resolved, 'https://example.com/original')
        self.assertEqual(status, 'query_param')

    def test_resolved_url_is_used_in_outputs_instead_of_original_google_url(self) -> None:
        row = {
            'article_id': 'row-resolved',
            'platform_label': 'Amazon',
            'title_display_zh': 'Amazon Prime Day 定档',
            'article_url': 'https://news.google.com/rss/articles/fake',
            'resolved_article_url': 'https://example.com/original-amazon',
            'published_at': '2026-06-02',
            'source_name': 'Media',
            'survey_dimensions': 'Price',
            'briefing_sentiment': 'Positive',
        }
        item = {
            'platform_label': 'Amazon',
            'core_claim': 'Prime Day定档提振促销吸引力',
            'detail': '2026年6月2日，Amazon 宣布 Prime Day 时间安排，平台促销声量提升。',
            'sentiment': '正向',
            'primary_metric': '促销吸引力',
            'tags': ['促销活动'],
        }

        self.assertIn('https://example.com/original-amazon', news_summary.format_summary_line(item, row, 'italy'))
        self.assertIn('【正向】', news_summary.format_summary_line(item, row, 'italy'))
        self.assertNotIn('news.google.com', news_summary.format_summary_copy_text(item, row, 'italy'))
        excel_row = news_summary.summary_excel_rows([item], [row], 'italy')[0]
        self.assertEqual(excel_row['真实新闻URL'], 'https://example.com/original-amazon')
        self.assertEqual(excel_row['原始抓取URL'], 'https://news.google.com/rss/articles/fake')

    def test_card_artifacts_are_removed_from_summary_outputs(self) -> None:
        row = {
            'article_id': 'row-artifact',
            'platform_label': 'eBay',
            'title_display_zh': 'eBay 六月优惠券',
            'article_url': 'https://example.com/ebay-coupon',
            'published_at': '2026-06-01',
            'source_name': 'Media',
            'survey_dimensions': 'Price',
            'briefing_sentiment': 'Positive',
        }
        item = {
            'platform_label': 'eBay',
            'core_claim': 'eBay优惠券增强价格竞争力 https://bad.example',
            'detail': '2026年6月1日Media消息，关联说明：B3_8: [平台]的促销和折扣对我很有吸引力 | eBay推出优惠券，https://bad.example 影响消费者评价。',
            'sentiment': 'Positive',
            'primary_metric': 'Price',
            'tags': ['Price', '商品价格', '商品价格', '平台竞争'],
            'evidence_points': ['6月优惠券', '最高可省30欧元'],
        }

        normalized = news_summary.normalize_summary_item(item, row, 'italy')
        line = news_summary.format_summary_copy_text(normalized, row, 'italy')

        self.assertNotIn('https://bad.example', line)
        self.assertNotIn('B3_8', line)
        self.assertNotIn('关联说明', line)
        self.assertNotIn('【Price】', line)
        self.assertIn('【正向】【商品价格】【平台竞争】', line)

    def test_title_source_suffix_moves_to_detail_source_phrase(self) -> None:
        row = {
            'article_id': 'row-source-suffix',
            'platform_label': 'TTS',
            'title_display_zh': 'Feriest Co., Ltd.参与 TikTok Shop“TSP”、“CAP”和“TAP”3个合作伙伴计划 - 集集网',
            'article_url': 'https://example.com/tiktok-partner',
            'published_at': '2026-08-06',
            'source_name': '集集网',
            'survey_dimensions': 'Content',
            'briefing_sentiment': 'Positive',
        }
        item = {
            'platform_label': 'TTS',
            'core_claim': 'Feriest Co., Ltd.参与 TikTok Shop“TSP”、“CAP”和“TAP”3个合作伙伴计划 - 集集网',
            'detail': '2026年8月6日媒体消息称，TikTok Shop 合作伙伴生态扩张，可能提升商家运营质量、内容供给与平台规范化程度。',
            'sentiment': '正向',
            'primary_metric': '直播内容',
            'tags': ['行业发展', '直播'],
        }

        line = news_summary.format_summary_line(item, row, 'japan')

        headline = line.split('。', 1)[0]
        self.assertNotIn('集集网', headline)
        self.assertIn('集集网', line)
        self.assertIn('2026年8月6日', line)
        self.assertNotIn('2026年8月6日媒体消息称', line)

    def test_english_and_parenthesized_source_suffixes_are_removed_from_headline(self) -> None:
        commerce_row = {
            'article_id': 'row-commerce-pick',
            'platform_label': 'TTS',
            'title_display_zh': 'TikTok Shop 日本市场 GMV 达 26.76 亿日元 食品类别快速增长，三周内翻倍多 - Commerce Pick',
            'article_url': 'https://example.com/gmv',
            'published_at': '2026-08-07',
            'survey_dimensions': 'Content',
            'briefing_sentiment': 'Positive',
        }
        commerce_item = {
            'platform_label': 'TTS',
            'core_claim': 'TikTok Shop 日本市场 GMV 达 26.76 亿日元 食品类别快速增长，三周内翻倍多 - Commerce Pick',
            'detail': '2026年8月7日媒体消息称，报道显示 TikTok Shop 日本 GMV 和食品类别快速增长。',
            'sentiment': '正向',
            'primary_metric': '直播内容',
            'tags': ['行业发展', '直播'],
        }

        commerce_line = news_summary.format_summary_line(commerce_item, commerce_row, 'japan')
        self.assertNotIn('Commerce Pick', commerce_line.split('。', 1)[0])
        self.assertIn('Commerce Pick', commerce_line)
        self.assertIn('2026年8月7日', commerce_line)

        media_row = {
            'article_id': 'row-parenthesized-media',
            'platform_label': 'TTS',
            'title_display_zh': 'Unlimited Am 推出实时商业培训课程，非常适合苦苦挣扎的广告成本飙升的电子商务企业（日本网络经济新闻）',
            'article_url': 'https://example.com/training',
            'published_at': '2026-08-07',
            'survey_dimensions': 'Content',
            'briefing_sentiment': 'Positive',
        }
        media_item = {
            'platform_label': 'TTS',
            'core_claim': media_row['title_display_zh'],
            'detail': '2026年8月7日媒体消息称，课程围绕 TikTok Shop 直播人才培养和运营支持。',
            'sentiment': '正向',
            'primary_metric': '直播内容',
            'tags': ['行业发展', '广告'],
        }

        media_line = news_summary.format_summary_line(media_item, media_row, 'japan')
        self.assertNotIn('日本网络经济新闻', media_line.split('。', 1)[0])
        self.assertNotIn('（日本网络经济新闻）', media_line)
        self.assertIn('2026年8月7日', media_line)
        self.assertIn('日本网络经济新闻', media_line)

    def test_all_source_name_suffixes_are_removed_from_summary_headline(self) -> None:
        rakuten_row = {
            'article_id': 'row-rakuten-source',
            'platform_label': 'Rakuten Ichiba',
            'title_display_zh': '“Rakuten Pay”应用程序现在允许通过 Android™ 版本向“Rakuten Edy Card”充值 - Rakuten 支付有限公司。',
            'article_url': 'https://example.com/rakuten-pay',
            'published_at': '2026-08-04',
            'source_name': 'Rakuten 支付有限公司',
            'survey_dimensions': 'Features',
            'briefing_sentiment': 'Positive',
        }
        rakuten_item = {
            'platform_label': 'Rakuten Ichiba',
            'core_claim': rakuten_row['title_display_zh'],
            'detail': '2026年8月4日媒体消息称，新增 Android 端 Edy 卡充值功能，提升支付方式丰富度与操作便利性。',
            'sentiment': '正向',
            'primary_metric': '功能',
            'tags': ['行业发展', '平台合规'],
        }
        rakuten_line = news_summary.format_summary_line(rakuten_item, rakuten_row, 'japan')
        self.assertNotIn('Rakuten 支付有限公司', rakuten_line.split('。', 1)[0])
        self.assertIn('Rakuten 支付有限公司', rakuten_line)
        self.assertIn('2026年8月4日', rakuten_line)

        retail_row = {
            'article_id': 'row-retailnews-source',
            'platform_label': 'Shein',
            'title_display_zh': 'Shein 为 IPO 铺平道路，并提供投资者福利：在估值下降的情况下派发现金和增加股票 - RetailNews Asia。',
            'article_url': 'https://example.com/shein-ipo',
            'published_at': '2026-08-05',
            'source_name': 'RetailNews Asia',
            'survey_dimensions': 'Quality',
            'briefing_sentiment': 'Neutral',
        }
        retail_item = {
            'platform_label': 'Shein',
            'core_claim': retail_row['title_display_zh'],
            'detail': '2026年8月5日媒体消息称，主要是 IPO 与估值资讯，和消费者直接体验关联较弱。',
            'sentiment': '中性',
            'primary_metric': '商品品质',
            'tags': ['行业发展', '支付手段'],
        }
        retail_line = news_summary.format_summary_line(retail_item, retail_row, 'japan')
        self.assertNotIn('RetailNews Asia', retail_line.split('。', 1)[0])
        self.assertIn('2026年8月5日', retail_line)
        self.assertIn('RetailNews Asia', retail_line)

    def test_ai_payload_includes_fetched_article_body_excerpt(self) -> None:
        rows = [
            {
                'article_id': 'row-body',
                'platform_label': 'eBay',
                'title_display_zh': 'eBay 推出直播购物活动',
                'article_url': 'https://example.com/ebay-live',
                'published_at': '2026-05-22',
                'survey_dimensions': 'Content',
                'briefing_sentiment': 'Neutral',
            }
        ]

        def fake_fetch(row, timeout=12, country_code=None):
            # 2026-12-25 起补水调用带 country_code（付费墙镜像恢复按国家分派）。
            return {
                'original_article_url': 'https://news.google.com/rss/articles/ebay-live',
                'resolved_article_url': 'https://example.com/ebay-live',
                'resolved_url_status': 'http_redirect',
                'article_body_fetch_status': 'ok',
                'article_page_title': 'eBay Live shopping expands',
                'article_meta_description': 'eBay expands live shopping for collectors.',
                'article_body_excerpt': 'eBay Live is expanding its shopping events with sellers and creators. The move may improve product discovery and marketplace engagement.',
            }

        def fake_call_api(messages, api_url, api_key, api_model):
            user_payload = messages[1]['content']
            self.assertIn('"article_body_excerpt": "eBay Live is expanding', user_payload)
            self.assertIn('"resolved_article_url": "https://example.com/ebay-live"', user_payload)
            return {
                'items': [
                    {
                        'article_id': 'row-body',
                        'platform_label': 'eBay',
                        'core_claim': 'eBay直播购物强化内容发现',
                        'detail': '2026年5月22日，意大利消息，eBay 扩大直播购物活动，可提升商品发现效率与平台互动。',
                        'sentiment': '中性',
                        'primary_metric': 'Content',
                        'tags': ['直播', '平台生态'],
                        'evidence_points': ['sellers and creators', 'product discovery'],
                    }
                ]
            }

        original_fetch = news_summary.fetch_article_body_context
        original_call_api = news_summary.xlsx_source_test.call_survey_filter_api
        news_summary.fetch_article_body_context = fake_fetch
        news_summary.xlsx_source_test.call_survey_filter_api = fake_call_api
        self.addCleanup(lambda: setattr(news_summary, 'fetch_article_body_context', original_fetch))
        self.addCleanup(lambda: setattr(news_summary.xlsx_source_test, 'call_survey_filter_api', original_call_api))

        stats: dict[str, int] = {}
        result = news_summary.generate_news_summary(
            rows,
            country_code='italy',
            api_settings={
                'survey_api_url': 'https://example.test/v1/chat/completions',
                'survey_api_key': 'key',
                'survey_api_model': 'model',
            },
            stats=stats,
        )

        self.assertIn('eBay直播购物强化内容发现', result.text)
        self.assertEqual(stats['article_fetch_success_count'], 1)

    def test_ai_prompt_requires_client_ready_summary_template(self) -> None:
        row = {
            'article_id': 'row-template',
            'platform_label': 'Amazon',
            'title_display_zh': 'Amazon Pay支持后付和礼品卡',
            'published_at': '2026-08-07',
            'source_name': '日本网络经济新闻',
            'article_body_excerpt': 'Amazon Pay supports Buy Now Pay Later and Amazon gift cards on EC sites. The article explains checkout convenience and reduced cart abandonment.',
            'survey_dimensions': 'Features',
            'briefing_sentiment': 'Positive',
        }

        prompt = news_summary.build_news_summary_ai_messages([row], 'japan')[1]['content']

        self.assertIn('core_claim must be self-contained', prompt)
        self.assertIn('事件/变化 + 影响/责任/意义', prompt)
        self.assertIn('德国维修权新规自7月31日起适用于新签订的购买合同', prompt)
        self.assertIn('Amazon Pay supports Buy Now Pay Later and Amazon gift cards', prompt)
        self.assertIn('Do not write confusing article-title leftovers', prompt)

    def test_extract_article_metadata_success_is_used_before_fallback_fetch(self) -> None:
        rows = [
            {
                'article_id': 'row-meta',
                'platform_label': 'TTS',
                'title_display_zh': 'TikTok Shop 直播活动',
                'article_url': 'https://example.com/tiktok-live',
                'published_at': '2026-05-26',
                'survey_dimensions': 'Content',
                'briefing_sentiment': 'Positive',
            }
        ]

        def fake_metadata(article_url, session, start, end, **kwargs):
            return {
                'article_url': 'https://media.example.com/tiktok-live',
                'title': 'QVC Italia boosts TikTok Shop live commerce',
                'published_at': datetime(2026, 5, 26).isoformat(),
                'summary': 'QVC Italia opened a dedicated studio and prepared a 10-hour TikTok Mega Live.',
                'body_excerpt': 'QVC Italia opened a dedicated TikTok Shop studio. The channel has 80% new customers, live sales account for 25%, affiliate creators account for 47%, and average order value is 28 euros.',
                'content_access': 'body',
            }

        def fake_call_api(messages, api_url, api_key, api_model):
            user_payload = messages[1]['content']
            self.assertIn('"resolved_article_url": "https://media.example.com/tiktok-live"', user_payload)
            self.assertIn('affiliate creators account for 47%', user_payload)
            return {
                'items': [
                    {
                        'article_id': 'row-meta',
                        'platform_label': 'TTS',
                        'core_claim': 'QVC Italia强化TikTok Shop布局',
                        'detail': '5月26日，QVC Italia宣布加大TikTok Shop投入，开设专属演播室并计划10小时直播，TikTok渠道80%为新客户、直播销售占25%。',
                        'sentiment': '正向',
                        'primary_metric': '直播内容',
                        'tags': ['直播'],
                        'evidence_points': ['80% new customers', 'live sales account for 25%'],
                    }
                ]
            }

        original_metadata = news_summary.xlsx_source_test.extract_article_metadata
        original_call_api = news_summary.xlsx_source_test.call_survey_filter_api
        news_summary.xlsx_source_test.extract_article_metadata = fake_metadata
        news_summary.xlsx_source_test.call_survey_filter_api = fake_call_api
        self.addCleanup(lambda: setattr(news_summary.xlsx_source_test, 'extract_article_metadata', original_metadata))
        self.addCleanup(lambda: setattr(news_summary.xlsx_source_test, 'call_survey_filter_api', original_call_api))

        stats: dict[str, int] = {}
        result = news_summary.generate_news_summary(
            rows,
            country_code='italy',
            api_settings={
                'survey_api_url': 'https://example.test/v1/chat/completions',
                'survey_api_key': 'key',
                'survey_api_model': 'model',
            },
            stats=stats,
        )

        self.assertIn('https://media.example.com/tiktok-live', result.text)
        self.assertIn('<a href="https://media.example.com/tiktok-live">', result.html)
        self.assertEqual(stats['article_metadata_success_count'], 1)
        self.assertEqual(stats['article_body_success_count'], 1)


if __name__ == '__main__':
    unittest.main()
