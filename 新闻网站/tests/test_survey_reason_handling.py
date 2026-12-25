import json
import sys
import unittest
from pathlib import Path
from typing import Optional


PROJECT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_DIR))

from news_crawler import add_translation_fields  # noqa: E402
from xlsx_source_test import (  # noqa: E402
    SurveyIndicator,
    apply_survey_indicator_filter,
    apply_industry_trend_fields,
    build_survey_ai_batch_messages,
    enrich_row_with_survey_match,
    infer_industry_trend_from_article,
    keyword_filter_single_article,
    group_survey_indicators_by_dimension,
    build_survey_indicator_question_lookup,
    build_dimension_keyword_lookup,
    enrich_article_value_fields,
)
import dedupe  # noqa: E402


class FakeTranslator:
    target_language = "zh-CN"

    def __init__(self, mapping: dict[str, str]) -> None:
        self.mapping = mapping

    def translate(self, text: Optional[str]) -> Optional[str]:
        return self.mapping.get(text or "", text)

    def needs_retry(self, original: str, translated: Optional[str]) -> bool:
        return False


class SurveyReasonHandlingTest(unittest.TestCase):
    def test_prompt_requires_simplified_chinese_reason(self) -> None:
        indicator = SurveyIndicator(
            dimension="Price",
            question_id="B3_8",
            prompt_en="Promotions and discounts are attractive",
            prompt_zh="\u5e73\u53f0\u7684\u4fc3\u9500\u548c\u6298\u6263\u5bf9\u6211\u5f88\u6709\u5438\u5f15\u529b",
        )

        messages = build_survey_ai_batch_messages(
            [(0, {"title": "Amazon Spring Deals are coming"})],
            [indicator],
            None,
        )
        payload = json.loads(messages[1]["content"])

        self.assertTrue(
            any("Simplified Chinese" in rule for rule in payload["strict_rules"]),
            payload["strict_rules"],
        )

    def test_ai_reason_is_split_and_translated_without_touching_chinese_question(self) -> None:
        indicator = SurveyIndicator(
            dimension="Price",
            question_id="B3_8",
            prompt_en="Promotions and discounts are attractive",
            prompt_zh="[平台]的促销和折扣对我很有吸引力",
        )
        reason = "News announces Amazon Spring Offers, which can affect consumer perception of discounts."
        reason_zh = "新闻宣布亚马逊春季优惠，这会影响消费者对折扣的看法。"

        enriched = enrich_row_with_survey_match(
            {},
            matched_dimensions=["Price"],
            matched_question_ids=["B3_8"],
            grouped_indicators={"Price": [indicator]},
            question_lookup={"b3_8": indicator},
            explanation=reason,
            method="ai_batch",
        )

        self.assertEqual(enriched["survey_ai_reason_raw"], reason)
        self.assertEqual(enriched["survey_ai_reason_translated"], reason)
        self.assertIn("[平台]的促销和折扣对我很有吸引力", enriched["survey_indicator_examples"])

        translated = add_translation_fields(
            [enriched],
            FakeTranslator({reason: reason_zh}),
            extra_text_fields=["survey_indicator_examples", "survey_ai_reason_translated"],
        )[0]

        self.assertEqual(translated["survey_ai_reason_raw"], reason)
        self.assertEqual(translated["survey_ai_reason_translated"], reason_zh)
        self.assertIn("[平台]的促销和折扣对我很有吸引力", translated["survey_indicator_examples"])
        self.assertIn(reason_zh, translated["survey_indicator_examples"])
        self.assertNotIn("News announces", translated["survey_indicator_examples"])

    def test_industry_trend_prompt_and_local_inference(self) -> None:
        indicator = SurveyIndicator(
            dimension="Content",
            question_id="B4_1",
            prompt_en="The platform content is attractive",
            prompt_zh="平台内容有吸引力",
        )
        messages = build_survey_ai_batch_messages(
            [
                (
                    0,
                    {
                        "platform_label": "TTS",
                        "title": "E-commerce, in Italia quasi 1 consumatore su 5 usa TikTok Shop",
                        "summary": "A report says social commerce adoption is growing in Italy.",
                    },
                )
            ],
            [indicator],
            None,
        )
        payload = json.loads(messages[1]["content"])

        self.assertTrue(any("industry_trend_flag" in rule for rule in payload["strict_rules"]))
        self.assertTrue(any("relevance_level" in rule for rule in payload["strict_rules"]))
        self.assertTrue(any("KEEP, MAYBE, or REJECT" in rule for rule in payload["strict_rules"]))
        self.assertTrue(any("TikTok Shop/TTS" in rule for rule in payload["strict_rules"]))
        self.assertTrue(any("Instagram/IG" in rule for rule in payload["strict_rules"]))
        self.assertTrue(any("eBay Live" in rule for rule in payload["strict_rules"]))
        self.assertTrue(any("takeover" in rule for rule in payload["strict_rules"]))
        inferred = infer_industry_trend_from_article(
            {
                "platform_label": "TTS",
                "title": "E-commerce, in Italia quasi 1 consumatore su 5 usa TikTok Shop",
                "summary": "A report says social commerce adoption is growing in Italy.",
            }
        )
        self.assertTrue(inferred["industry_trend_flag"])
        self.assertEqual(inferred["industry_trend_category"], "market_adoption")

    def test_enriched_row_keeps_ai_industry_trend_fields(self) -> None:
        indicator = SurveyIndicator(
            dimension="Quality",
            question_id="B1_3",
            prompt_en="Sellers are legitimate and trustworthy",
            prompt_zh="卖家合法可信",
        )

        enriched = enrich_row_with_survey_match(
            {
                "platform_label": "SHEIN",
                "title": "EU investigates Shein illegal products and platform compliance trend",
            },
            matched_dimensions=["Quality"],
            matched_question_ids=["B1_3"],
            grouped_indicators={"Quality": [indicator]},
            question_lookup={"b1_3": indicator},
            explanation="监管调查可能影响消费者对平台可信度的整体认知。",
            method="ai_batch",
            industry_trend_flag=True,
            industry_trend_category="regulatory_risk",
            industry_trend_impact="Negative",
            industry_trend_reason="新闻涉及监管和合规趋势，会影响平台整体信任。",
        )

        self.assertEqual(enriched["industry_trend_flag"], "true")
        self.assertEqual(enriched["industry_trend_category"], "regulatory_risk")
        self.assertEqual(enriched["industry_trend_impact"], "Negative")
        self.assertIn("监管和合规趋势", enriched["industry_trend_reason"])

        applied = apply_industry_trend_fields({"title": "Generic unrelated article"})
        self.assertEqual(applied["industry_trend_flag"], "")

    def test_ai_filter_keeps_dimension_level_match_without_question_id(self) -> None:
        indicator = SurveyIndicator(
            dimension="Content",
            question_id="B4_1",
            prompt_en="The platform content is attractive",
            prompt_zh="平台内容有吸引力",
        )
        row = {
            "platform_label": "TikTok Shop",
            "title": "Japan Gen Z shopping increasingly starts from SNS and live commerce",
            "summary": "A consumer survey shows social commerce behavior is changing.",
            "country_code": "japan",
        }

        def fake_call(messages, api_url, api_key, api_model):
            return {
                "decisions": [
                    {
                        "article_id": "0",
                        "relevant": True,
                        "decision": "MAYBE",
                        "relevance_level": "dimension",
                        "matched_dimensions": ["Content"],
                        "matched_question_ids": [],
                        "reason": "新闻与内容和社交电商研究主题存在业务相关性。",
                        "confidence": "medium",
                        "industry_trend_flag": True,
                        "industry_trend_category": "consumer_behavior",
                    }
                ]
            }

        original_call = sys.modules["xlsx_source_test"].call_survey_filter_api
        sys.modules["xlsx_source_test"].call_survey_filter_api = fake_call
        try:
            rows, _, original_count, stats = apply_survey_indicator_filter(
                [row],
                [indicator],
                mode="ai_keyword",
                api_url="https://example.test",
                api_key="key",
                api_model="model",
                country_code="japan",
            )
        finally:
            sys.modules["xlsx_source_test"].call_survey_filter_api = original_call

        self.assertEqual(original_count, 1)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["mapping_match_type"], "dimension")
        self.assertEqual(rows[0]["relevance_decision"], "MAYBE")
        self.assertEqual(rows[0]["survey_question_ids"], "")
        self.assertEqual(stats["ai_decision_counts"]["MAYBE"], 1)
        self.assertEqual(stats["mapping_match_type_counts"]["dimension"], 1)

    def test_keyword_filter_keeps_dimension_match_without_question_id(self) -> None:
        indicator = SurveyIndicator(
            dimension="Shopping Behaviour",
            question_id="A5",
            prompt_en="Shopping behaviour",
            prompt_zh="购物行为",
        )
        grouped = group_survey_indicators_by_dimension([indicator])
        enriched, matched = keyword_filter_single_article(
            {
                "title": "Social commerce survey shows Japan Gen Z shopping behavior is changing",
                "summary": "The report covers SNS shopping and consumer trends.",
            },
            grouped,
            set(grouped),
            build_dimension_keyword_lookup([indicator]),
            build_survey_indicator_question_lookup([indicator]),
        )

        self.assertIsNotNone(enriched)
        self.assertIn("Shopping Behaviour", matched)
        self.assertEqual(enriched["mapping_match_type"], "dimension")

    def test_initial_dedupe_prefers_original_source_over_aggregator(self) -> None:
        rows = [
            {
                "platform": "TikTok Shop",
                "platform_label": "TikTok Shop",
                "matched_brands": ["TikTok Shop"],
                "published_at": "2026-08-17T00:00:00+09:00",
                "title": "TikTok Shop Japan GMV exceeds 10 billion yen",
                "summary": "Long syndicated summary " * 20,
                "article_url": "https://news.yahoo.co.jp/articles/example",
                "source_site": "news.yahoo.co.jp",
            },
            {
                "platform": "TikTok Shop",
                "platform_label": "TikTok Shop",
                "matched_brands": ["TikTok Shop"],
                "published_at": "2026-08-17T00:00:00+09:00",
                "title": "TikTok Shop Japan GMV exceeds 10 billion yen",
                "summary": "Original source summary",
                "article_url": "https://netkeizai.com/articles/detail/19544",
                "source_site": "netkeizai.com",
            },
        ]

        deduped = dedupe.dedupe_articles(rows)

        self.assertEqual(len(deduped), 1)
        self.assertEqual(deduped[0]["article_url"], "https://netkeizai.com/articles/detail/19544")

    def test_value_ranking_prioritizes_strategic_news_over_low_value_noise(self) -> None:
        rows = [
            {
                "title": "Qoo10 store launches limited skincare set with 60% off coupon",
                "summary": "A single brand promotion is available for a short period.",
                "published_at": "2026-08-16T00:00:00+09:00",
                "mapping_match_type": "question",
                "survey_filter_confidence": "high",
            },
            {
                "title": "Rakuten Q2 financial results show domestic EC GMS growth and AI search gains",
                "summary": "Quarterly earnings and market performance data show platform-level growth.",
                "published_at": "2026-08-10T00:00:00+09:00",
                "mapping_match_type": "dimension",
                "survey_filter_confidence": "medium",
                "source_site": "corp.rakuten.co.jp",
            },
            {
                "title": "Japan Gen Z SNS shopping behavior survey says Instagram is top purchase trigger",
                "summary": "A consumer survey covers social commerce and shopping behavior trends.",
                "published_at": "2026-08-12T00:00:00+09:00",
                "mapping_match_type": "industry_business",
                "survey_filter_confidence": "medium",
            },
        ]

        ranked = enrich_article_value_fields(rows)

        self.assertEqual(ranked[0]["event_type"], "financial_results")
        self.assertEqual(ranked[0]["news_tier"], "Tier 1")
        self.assertEqual(ranked[1]["event_type"], "consumer_research")
        self.assertLess(int(ranked[-1]["strategic_value_score"]), 50)


if __name__ == "__main__":
    unittest.main()
