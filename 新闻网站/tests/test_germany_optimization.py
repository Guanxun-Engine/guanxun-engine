import unittest

import country_config
import news_crawler
import news_summary
import xlsx_source_test as crawler


class GermanyOptimizationTests(unittest.TestCase):
    def setUp(self):
        country_config.clear_country_config_cache()

    def test_germany_default_platforms_and_presets_include_local_giants(self):
        labels = crawler.list_available_platform_labels("germany")
        expected = [
            "Amazon",
            "Otto",
            "Zalando",
            "eBay",
            "MediaMarkt / Saturn",
            "TEMU",
            "SHEIN",
            "TikTok Shop",
            "INS-DTC",
        ]
        self.assertEqual(labels, expected)

        cfg = country_config.get_country_config("germany")
        for preset_key in ("ecommerce_nps", "ecommerce_bht"):
            preset_labels = [item["label"] for item in cfg["preset_defaults"][preset_key]["default_brands"]]
            self.assertEqual(preset_labels, expected)

        display, source, custom = crawler.resolve_requested_platforms(None, "germany")
        combined = display + custom
        for brand in ("Otto", "Zalando", "eBay", "MediaMarkt / Saturn", "Amazon", "TEMU", "SHEIN", "TikTok Shop", "INS-DTC"):
            self.assertIn(brand, combined)

    def test_germany_official_sources_and_public_fixed_sources(self):
        cfg = country_config.get_country_config("germany")
        official = cfg.get("official_sources") or {}
        for brand in ("Amazon", "Otto", "Zalando", "TikTok/TikTok Shop", "eBay"):
            self.assertIn(brand, official)
            self.assertTrue(official[brand].get("url"))

        args = crawler.parse_args(["--country", "germany", "--days", "7"])
        entries = crawler.merge_source_entries(
            crawler.load_extra_sources(args.extra_sources),
            crawler.load_priority_recall_sources("germany"),
        )
        selected = crawler.select_sources_for_run(entries, None, ["media", "buyer", "seller"], "germany")
        urls = [e.source_url for e in selected]
        for expected_domain in (
            "ohn.haendlerbund.de",
            "www.presseportal.de",
            "wortfilter.de",
            "t3n.de",
            "www.neuhandeln.de",
            "www.aboutamazon.de",
            "www.otto.de",
            "corporate.zalando.com",
            "www.ebayinc.com",
        ):
            self.assertTrue(any(expected_domain in u for u in urls), f"Missing {expected_domain}")
        for paywall_domain in ("handelsblatt.com", "faz.net", "wiwo.de", "lebensmittelzeitung.net"):
            self.assertFalse(any(paywall_domain in u for u in urls), f"Paywall {paywall_domain} still present")

    def test_germany_focused_search_tasks_converged_and_localized(self):
        tasks = crawler.build_promo_search_tasks(
            None,
            "both",
            related_news_enabled=True,
            report_ranking_enabled=True,
            country_code="germany",
        )
        self.assertLessEqual(len(tasks), 130)
        self.assertGreaterEqual(len(tasks), 80)
        platforms_covered = {t["platform_label"] for t in tasks if t["task_type"] == "related_news"}
        for brand in ("Amazon", "Otto", "Zalando", "eBay", "MediaMarkt / Saturn", "TEMU", "SHEIN", "TikTok Shop", "INS-DTC"):
            self.assertIn(brand, platforms_covered)

    def test_otto_and_saturn_anti_collision_guards(self):
        self.assertFalse(crawler.alias_matches("Komiker Otto Waalkes feiert Geburtstag in Hamburg", "Otto"))
        self.assertFalse(crawler.alias_matches("Neuer Ottomotor spart Kraftstoff im Stadtverkehr", "Otto"))
        self.assertTrue(crawler.alias_matches("Otto Group testet KI-Roboter für die Retourenabwicklung", "Otto"))
        self.assertTrue(crawler.alias_matches("Online-Marktplatz otto.de senkt Gebühren für Händler", "Otto"))

        self.assertFalse(crawler.alias_matches("Planet Saturn zeigt spektakuläre Ringe am Nachthimmel", "Saturn"))
        self.assertFalse(crawler.alias_matches("NASA-Rakete Saturn V im Museum ausgestellt", "Saturn"))
        self.assertTrue(crawler.alias_matches("MediaMarkt und Saturn starten Black-Friday-Rabattaktion", "Saturn"))
        self.assertTrue(crawler.alias_matches("Saturn Elektronik-Markt bietet Sofortlieferung in Berlin", "Saturn"))

    def test_german_date_and_country_parsing(self):
        dt = news_crawler.parse_dt("02.11.2026 – 14:35 Uhr")
        self.assertIsNotNone(dt)
        self.assertEqual((dt.year, dt.month, dt.day), (2026, 11, 2))

        dt_month = news_crawler.parse_dt("28. Oktober 2026")
        self.assertIsNotNone(dt_month)
        self.assertEqual((dt_month.year, dt_month.month, dt_month.day), (2026, 10, 28))

        self.assertEqual(news_crawler.guess_country("https://ohn.haendlerbund.de/amazon/test"), "DE")
        self.assertEqual(news_crawler.guess_country("https://corporate.zalando.com/de/newsroom"), "DE")

    def test_news_summary_germany_labels_and_eu_geo_scope(self):
        self.assertEqual(news_summary.normalize_platform_summary_label("Otto"), "Otto")
        self.assertEqual(news_summary.normalize_platform_summary_label("Zalando"), "Zalando")
        self.assertEqual(news_summary.normalize_platform_summary_label("MediaMarkt / Saturn"), "MediaMarkt / Saturn")
        self.assertEqual(news_summary.normalize_platform_summary_label("eBay.de"), "eBay")
        self.assertEqual(news_summary.normalize_platform_summary_label("INS-DTC"), "IG")

        eu_row = {
            "title": "EU-Zollreform: Neue Bearbeitungsgebühr für Pakete von Temu und Shein",
            "summary": "Brüssel verschärft die Regeln für den europäischen Onlinehandel.",
            "article_url": "https://ohn.haendlerbund.de/recht/eu-zoll",
        }
        self.assertFalse(news_summary.has_competing_geo_scope(eu_row, "germany"))


if __name__ == "__main__":
    unittest.main()
