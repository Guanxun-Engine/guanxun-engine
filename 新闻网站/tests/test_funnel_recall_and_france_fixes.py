import json
import sys
import unittest
from datetime import date, datetime, timezone
from pathlib import Path
from unittest.mock import patch

PROJECT_DIR = Path(__file__).resolve().parents[1]
if str(PROJECT_DIR) not in sys.path:
    sys.path.insert(0, str(PROJECT_DIR))

import anomaly_report
import dedupe
import evidence_rag
import logistics_context
import platform_attribution
import research_context
import web_app
import xlsx_source_test as crawler


class FunnelRecallAndFranceFixesTest(unittest.TestCase):
    """Regression coverage for France precheck fix, alias isolation, global Step 2 crawl,
    on-market AI dedupe canonical promotion, and post-LLM on_topic improvements."""

    def test_precheck_retains_france_display_aliases_external_topics_and_broad_entry(self):
        start = datetime(2026, 9, 17, tzinfo=timezone.utc)
        end = datetime(2026, 11, 18, tzinfo=timezone.utc)
        fake_tasks = [
            {
                "task_type": "related_news",
                "engine": "google",
                "platform_label": "TikTok Shop France",
                "source_platform": "TikTok/TikTok Shop",
                "query_label": "tts_france",
                "query": '("TikTok Shop") France',
                "focus_dimension": "",
                "match_platform_labels": ["TikTok Shop France"],
                "match_source_platforms": ["TikTok/TikTok Shop"],
                "query_strategy": "country_focused_platform",
                "market_scope": "target_market",
                "broad_entry_allowed": False,
            },
            {
                "task_type": "related_news",
                "engine": "google",
                "platform_label": "Amazon France",
                "source_platform": "Amazon",
                "query_label": "amz_france",
                "query": '(Amazon OR Amazon.fr) France',
                "focus_dimension": "",
                "match_platform_labels": ["Amazon France"],
                "match_source_platforms": ["Amazon"],
                "query_strategy": "country_focused_platform",
                "market_scope": "target_market",
                "broad_entry_allowed": False,
            },
            {
                "task_type": "topic_recall",
                "engine": "google",
                "platform_label": "Topic recall",
                "source_platform": "",
                "query_label": "external_logistics_fr",
                "query": '(grève OR tempête) (colis OR "retards de livraison") France',
                "focus_dimension": "物流外部事件",
                "match_platform_labels": ["TikTok Shop France", "Amazon France"],
                "match_source_platforms": ["TikTok/TikTok Shop", "Amazon"],
                "query_strategy": "external_logistics",
                "market_scope": "target_market",
                "topic_entry_allowed": True,
            },
            {
                "task_type": "related_news",
                "engine": "google",
                "platform_label": "Instagram",
                "source_platform": "Instagram",
                "query_label": "ig_broad_meta_commerce",
                "query": '(Meta OR Instagram) ("shopping tools" OR commerce) France',
                "focus_dimension": "",
                "match_platform_labels": ["Instagram"],
                "match_source_platforms": ["Instagram"],
                "query_strategy": "platform_broad_eu_global",
                "market_scope": crawler.BROAD_ENTRY_MARKET_SCOPE,
                "broad_entry_allowed": True,
            },
            {
                "task_type": "related_news",
                "engine": "google",
                "platform_label": "TEMU",
                "source_platform": "TEMU",
                "query_label": "temu_broad_eu_regulation",
                "query": '(EU OR "European Commission") (Temu OR "consumer protection")',
                "focus_dimension": "",
                "match_platform_labels": ["TEMU"],
                "match_source_platforms": ["TEMU"],
                "query_strategy": "platform_broad_eu_global",
                "market_scope": crawler.BROAD_ENTRY_MARKET_SCOPE,
                "broad_entry_allowed": True,
            },
        ]
        feed_by_query = {
            '("TikTok Shop") France': [
                {
                    "title": "TikTok Shop lance de nouvelles garanties acheteurs et livraison en France",
                    "summary": "Nouveaux services pour les consommateurs en France.",
                    "article_url": "https://example.fr/tiktok-shop-france",
                    "published_at": "2026-10-15T10:00:00+00:00",
                }
            ],
            '(Amazon OR Amazon.fr) France': [
                {
                    "title": "Amazon ouvre un centre de distribution en France",
                    "summary": "Livraison plus rapide en France.",
                    "article_url": "https://example.fr/amazon-beauvais",
                    "published_at": "2026-10-09T10:00:00+00:00",
                }
            ],
            '(grève OR tempête) (colis OR "retards de livraison") France': [
                {
                    "title": "Grève chez Colissimo et La Poste : retards de livraison de colis en France",
                    "summary": "Perturbations sur les colis et la livraison.",
                    "article_url": "https://example.fr/greve-colissimo",
                    "published_at": "2026-10-20T10:00:00+00:00",
                }
            ],
            '(Meta OR Instagram) ("shopping tools" OR commerce) France': [
                {
                    "title": "Meta deploys new social commerce and shopping tools for creators in Europe",
                    "summary": "New creator commerce features roll out across Meta platforms.",
                    "article_url": "https://example.fr/meta-commerce-tools",
                    "published_at": "2026-10-22T10:00:00+00:00",
                }
            ],
            '(EU OR "European Commission") (Temu OR "consumer protection")': [
                {
                    "title": "European Commission investigates Temu and Shein over unsafe products in EU",
                    "summary": "Digital Services Act consumer protection probe.",
                    "article_url": "https://example.fr/eu-temu-probe",
                    "published_at": "2026-10-25T10:00:00+00:00",
                }
            ],
        }

        def fake_parse_feed(feed_url, _session, _start, _end):
            for key, rows in feed_by_query.items():
                if crawler.urllib.parse.quote_plus(key) in feed_url or key.split()[0].strip('("') in crawler.urllib.parse.unquote_plus(feed_url):
                    return rows
            return []

        def fake_hydrate(url, title, published_at, _session, _start, _end, summary=None, category=None, tags=None, source_discovery="", allow_search_only=True):
            return {
                "title": title,
                "summary": summary or "",
                "article_url": url,
                "published_at": published_at.isoformat() if published_at else "2026-10-15T10:00:00+00:00",
                "source_discovery": source_discovery,
                "content_access": "body",
                "body_excerpt": f"{title} {summary or ''}",
            }

        with (
            patch.object(crawler, "build_promo_search_tasks", return_value=fake_tasks),
            patch.object(crawler, "parse_feed_articles", side_effect=fake_parse_feed),
            patch.object(crawler, "hydrate_search_result_article", side_effect=fake_hydrate),
        ):
            articles, stats = crawler.collect_search_engine_promo_articles(
                ["TikTok Shop", "Amazon", "TEMU", "Instagram"],
                engine_mode="google",
                country_code="france",
                recall_mode="global",
                start=start,
                end=end,
            )

        urls = {row["article_url"] for row in articles}
        self.assertIn("https://example.fr/tiktok-shop-france", urls)
        self.assertIn("https://example.fr/amazon-beauvais", urls)
        self.assertIn("https://example.fr/greve-colissimo", urls)
        self.assertIn("https://example.fr/meta-commerce-tools", urls)
        self.assertIn("https://example.fr/eu-temu-probe", urls)
        self.assertEqual(stats["article_count"], 5)

    def test_france_and_non_japan_search_terms_never_leak_japan_aliases(self):
        amz_fr = crawler.platform_search_terms("Amazon", "france")
        self.assertIn("Amazon", amz_fr)
        self.assertIn("Amazon France", amz_fr)
        for forbidden in ("Amazon Japan", "アマゾン", "amazon.co.jp"):
            self.assertNotIn(forbidden, amz_fr)

        media_terms = crawler.build_media_search_terms(
            ["TikTok Shop", "Amazon", "TEMU", "Instagram", "Vinted"],
            "france",
        )
        combined = " | ".join(media_terms)
        self.assertNotIn("Amazon Japan", combined)
        self.assertNotIn("アマゾン", combined)
        self.assertIn("TikTok Shop", media_terms)
        self.assertIn("Amazon", media_terms)

    def test_global_mode_includes_broad_eu_and_step2_defaults_to_global(self):
        fr_global = crawler.build_promo_search_tasks(
            ["TEMU", "TikTok Shop", "Instagram"],
            "both",
            related_news_enabled=True,
            report_ranking_enabled=False,
            country_code="france",
            recall_mode="global",
        )
        strategies = {t.get("query_strategy") for t in fr_global}
        self.assertIn("focused_brand_query", strategies)
        self.assertIn("platform_broad_eu_global", strategies)

        # Default Germany run stays within expected [80, 130] bounds
        de_default = crawler.build_promo_search_tasks(
            None,
            "both",
            related_news_enabled=True,
            report_ranking_enabled=True,
            country_code="germany",
        )
        self.assertGreaterEqual(len(de_default), 80)
        self.assertLessEqual(len(de_default), 130)

        # Verify web_app NPS attribution crawl route submits recall_mode='global'
        src_text = Path(web_app.__file__).read_text(encoding="utf-8")
        self.assertIn("'recall_mode': 'global'", src_text)
        self.assertNotIn("'recall_mode': 'balanced'", src_text)

    def test_ai_dedupe_promotes_on_market_duplicate_over_foreign_syndication(self):
        rows = [
            {
                "platform": "TEMU",
                "platform_label": "TEMU",
                "country_code": "france",
                "title": "Temu s'engage à mieux filtrer les produits dangereux après l'amende",
                "summary": "L'e-commerçant promet plus de contrôles en Europe et en Belgique.",
                "article_url": "https://fr.businessam.be/temu-amende-europe/",
                "source_site": "fr.businessam.be",
                "source_country_guess": "BE",
                "published_at": "2026-10-26",
                "content_access": "body",
                "article_body_excerpt": "Belge edition article text.",
            },
            {
                "platform": "TEMU",
                "platform_label": "TEMU",
                "country_code": "france",
                "title": "Temu s'engage à mieux filtrer les produits dangereux après une amende de l'UE",
                "summary": "En France et dans l'UE, Temu promet de mieux contrôler les produits.",
                "article_url": "https://www.bfmtv.com/economie/temu-produits-dangereux-france_AN-202610260001.html",
                "source_site": "bfmtv.com",
                "source_country_guess": "FR",
                "published_at": "2026-10-26",
                "content_access": "body",
                "article_body_excerpt": "En France, les autorités françaises et l'UE suivent les engagements de Temu.",
            },
        ]

        def fake_call_api(_messages, _url, _key, _model):
            return {
                "keep_article_ids": ["0"],
                "duplicate_groups": [
                    {
                        "canonical_article_id": "0",
                        "duplicate_article_ids": ["1"],
                        "reason": "Same event",
                    }
                ],
            }

        deduped, stats = dedupe.apply_final_ai_dedupe(
            rows,
            api_url="https://example.test",
            api_key="test-key",
            api_model="gpt-test",
            call_filter_api=fake_call_api,
        )
        self.assertEqual(len(deduped), 1)
        self.assertEqual(stats["removed_count"], 1)
        self.assertIn("bfmtv.com", deduped[0]["article_url"])

    def test_on_topic_allows_ecommerce_ai_assistant_buyer_protection_and_keeps_guards(self):
        on_topic = platform_attribution.on_topic
        alexa_card = {
            "key_fact": "Amazon在法国上线Alexa购物助手，支持比价、AI摘要和价格历史查询。",
            "title": "Amazon 推出 Alexa 购物助手",
            "news_detail": "提供AI摘要帮助用户探索新品牌和商品。",
            "scores": {"time": 2, "geo": 2, "metric": 2, "evidence": 2, "multi": 1},
        }
        self.assertTrue(on_topic(alexa_card, "内容", ["内容丰富", "帮助探索新产品/品牌"], "Amazon"))

        buyer_prot_card = {
            "key_fact": "TikTok Shop 在法国上线更严格的买家保障和消费者权益措施",
            "title": "TikTok Shop Buyer Protection",
            "scores": {"metric": 2},
        }
        self.assertTrue(on_topic(buyer_prot_card, "售后服务", ["平台提供充分有效的消费者权益/保障"], "TikTok Shop"))

        seller_contact_card = {
            "key_fact": "Vinted卖家因纠纷流失导致买家更难联系客服或卖家",
            "title": "Vinted卖家流失",
            "scores": {"metric": 2},
        }
        self.assertTrue(on_topic(seller_contact_card, "商家质量", ["容易联系卖家/平台客服"], "Vinted"))

        # Existing strict guards must stay False
        self.assertFalse(on_topic({"key_fact": "Amazon打击假冒和盗版", "title": "Amazon"}, "商品丰富度", brand="Amazon"))
        self.assertFalse(
            on_topic(
                {"key_fact": "Cellest为TikTok Shop创作者招募提供支持，并推出直播电商专业事务所合作"},
                "内容",
                ["直播商品介绍可信"],
                "TikTok Shop",
            )
        )

    def test_anomaly_crawl_sets_skip_export_prebuild_and_ui_resumes_reload(self):
        src_web = Path(web_app.__file__).read_text(encoding="utf-8")
        self.assertIn("'skip_export_prebuild': True", src_web)
        self.assertIn("not bool((news_form_state or {}).get('skip_export_prebuild'))", src_web)

        ui_path = PROJECT_DIR / "static" / "nps.js"
        src_ui = ui_path.read_text(encoding="utf-8")
        self.assertIn("anomalyPendingCrawl:", src_ui)
        self.assertIn("restoreRunningWork", src_ui)
        # 重新打开时以服务器上的归因稿为准；只有同一次生成、本机修改更新时才用本机缓存（2026-11-19 改为历史版本后）
        self.assertIn("renderReport(serverReport, { restored: true, savedAt })", src_ui)
        self.assertIn("const localNewer = sameReport", src_ui)
        self.assertIn("restoreRunningWork(run);", src_ui)

    def test_evidence_rag_allows_1000_passages_semantic_pool(self):
        rows = [
            {
                "article_id": f"art-{i}",
                "title": f"TikTok Shop Colissimo livraison France {i}",
                "body_excerpt": "\n\n".join(
                    f"Paragraphe {j} sur livraison colis et suivi commande en France pour article {i}."
                    for j in range(10)
                ),
            }
            for i in range(100)
        ]
        anomalies = [
            {
                "anomaly_id": "a-1",
                "brand": "TikTok Shop",
                "dimension": "物流配送",
                "direction": "up",
                "items": [
                    {"question_id": "C6_1", "label": "送货速度快", "gap": 2.0},
                    {"question_id": "C6_2", "label": "查询订单方便", "gap": 2.19},
                ],
            }
        ]
        prepare_calls = []

        def fake_prepare(passages):
            prepare_calls.append(len(passages))
            return None, "disabled"

        with patch.object(evidence_rag.semantic_retrieval, "prepare", side_effect=fake_prepare):
            evidence_rag.retrieve_and_rerank_paragraphs(rows, anomalies, country_code="france")

        self.assertEqual(len(prepare_calls), 1)
        self.assertGreater(prepare_calls[0], 800)
        self.assertLessEqual(prepare_calls[0], 2500)
        self.assertNotEqual(rows[0].get("_semantic_retrieval_status"), "skipped_large_pool")

    def test_research_context_rejects_earnings_and_transit_refund_noise(self):
        earnings_row = {
            "title_original": "CoreWeave Q3 results: $133B backlog and strong shareholder return in pre-market",
            "title": "CoreWeave Q3财报：积压订单达1330亿美元，股东回报强劲",
            "summary": "EPS beat estimates with growing project backlog and shareholder return.",
        }
        self.assertEqual(research_context.evidence(earnings_row, ["refund"]), [])

        velib_row = {
            "title_original": "Remboursement des transports et du Vélib' : délai de crédit prolongé",
            "title": "巴黎公交和Vélib单车月卡退款延迟",
            "summary": "Remboursement Vélib et Navigo avec délai de traitement.",
        }
        self.assertEqual(research_context.evidence(velib_row, ["refund"]), [])

        real_zh = {
            "title": "节后退货申请积压，公告未披露退款到账时间。",
            "summary": "节后退货申请积压，公告未披露退款到账时间。",
        }
        self.assertEqual([x[0] for x in research_context.evidence(real_zh, ["refund"])], ["refund"])

        real_fr = {
            "title_original": "E-commerce : les retours colis accusent un retard pour chaque client.",
            "summary": "Les retours colis subissent un délai inhabituel pour le client.",
        }
        self.assertEqual([x[0] for x in research_context.evidence(real_fr, ["refund"])], ["refund"])

    def test_external_logistics_strike_is_macro_clue_and_ignores_instagram_embed_tag(self):
        la_poste_row = {
            "_anomaly_article_id": "N025",
            "title": "Les salariés de La Poste en grève illimitée dès ce jeudi : la distribution de colis et de courriers impactée ?",
            "title_original": "Les salariés de La Poste en grève illimitée dès ce jeudi : la distribution de colis et de courriers impactée ?",
            "summary": "La CGT appelle à une grève illimitée à La Poste. Visualiser le contenu sur Instagram.",
            "body_excerpt": "La CGT a déposé un préavis de grève illimitée à La Poste pour les colis. Visualiser le contenu sur Instagram.",
            "platform_label": "Instagram",
            "source_platform": "Topic recall",
            "search_query_label": "external_logistics_fr",
            "search_query_strategy": "external_logistics",
            "published_at": "2026-11-04T18:03:17+01:00",
        }
        self.assertTrue(anomaly_report._row_is_macro_clue(la_poste_row))
        self.assertFalse(anomaly_report.row_mentions_brand(la_poste_row, ["instagram"]))

        msgs = anomaly_report.build_evidence_messages(
            [la_poste_row],
            [{"anomaly_id": "P0043", "brands": ["Vinted"], "title": "Vinted包裹完整送达下降", "direction": "down", "items": []}],
            country_label="法国",
            field_start="2026-10-01",
            field_end="2026-11-18",
        )
        user_payload = json.loads(msgs[1]["content"])
        self.assertEqual(user_payload["articles"][0]["platform"], "行业/外部承运商动态")

        card = {
            "title": "La Poste员工自本周四起无限期罢工：包裹和信件投递受到影响？",
            "title_original": la_poste_row["title"],
            "key_fact": "La Poste多个工会呼吁自11月5日起举行无限期罢工，或影响法国邮政包裹投递。",
            "published_at": "2026-11-04",
            "event_date": "2026-11-05",
            "geo_scope": "national",
            "_is_macro_clue": True,
        }
        match = {
            "anomaly_id": "P0043",
            "explains_direction": True,
            "mechanism": "法国主要邮政承运商La Poste无限期罢工可能拖累法国包裹配送时效与完整性。",
            "scores": {"time": 2, "geo": 2, "metric": 1, "evidence": 2, "multi": 1},
            "total_score": 8,
        }
        target = {
            "anomaly_id": "P0043",
            "brands": ["Vinted"],
            "items": [{"question_id": "B6_3", "label": "包裹完整送达，无丢包/严重损坏", "gap": -2.13}],
        }
        role, _reason = anomaly_report.assign_role(match, card, date(2026, 11, 18), date(2026, 10, 1), "法国", target)
        self.assertEqual(role, "review")
        self.assertTrue(platform_attribution.on_topic(card, "物流配送", ["包裹完整送达，无丢包/严重损坏"], "Vinted"))

        cannabis_row = {
            "title": "À retenir ce soir : grève, budget, 30 colis de cannabis et tirs à Sainte-Marie",
            "summary": "Grève générale et 30 colis de cannabis interceptés.",
            "content_access": "body",
        }
        self.assertIsNone(logistics_context.classify(cannabis_row))
        self.assertIsNotNone(logistics_context.classify(la_poste_row))

    def test_proxy_fix_and_latest_run_route_configured(self):
        from werkzeug.middleware.proxy_fix import ProxyFix

        self.assertIsInstance(web_app.app.wsgi_app, ProxyFix)
        rules = {r.rule for r in web_app.app.url_map.iter_rules()}
        self.assertIn("/api/anomaly/latest-run", rules)
        ui_src = (PROJECT_DIR / "static" / "nps.js").read_text(encoding="utf-8")
        self.assertIn("loadLatestServerRun", ui_src)


if __name__ == "__main__":
    unittest.main()
