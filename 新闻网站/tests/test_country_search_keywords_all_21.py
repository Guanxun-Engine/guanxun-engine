import re
import sys
import unittest
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parents[1]
if str(PROJECT_DIR) not in sys.path:
    sys.path.insert(0, str(PROJECT_DIR))

import anomaly_country_data
import anomaly_report
import country_config
import kpi_anomaly
import survey_filter
import xlsx_source_test as crawler


ALL_21_COUNTRIES = (
    "japan", "france", "germany", "es", "italy", "gb", "us", "br", "mx",
    "nl", "pl", "my", "sg", "vn", "kr", "au", "tr", "cn", "id", "th", "ph",
)
EU6_COUNTRIES = frozenset({"germany", "france", "es", "italy", "nl", "pl"})
CN_FOREIGN_BRAND_TRANSLATIONS = (
    "亚马逊", "抖音国际", "希音", "速卖通", "沃尔玛", "乐天", "雅虎", "煤炉", "虾皮", "来赞达", "酷澎",
)
SHARED_LANGUAGE_ANCHORS = {
    "gb": "(UK OR Britain)",
    "au": "Australia",
    "sg": "Singapore",
    "my": "Malaysia",
    "ph": "Philippines",
    "es": "España",
    "mx": "México",
}
ISOLATED_STOPWORDS = frozenset({"de", "di", "para", "la", "el", "en", "na", "do", "da"})


def _split_top_level_or(expr: str) -> list[str]:
    parts: list[str] = []
    buf: list[str] = []
    depth = 0
    in_quote = False
    i = 0
    n = len(expr)
    while i < n:
        ch = expr[i]
        if ch == '"':
            in_quote = not in_quote
            buf.append(ch)
        elif not in_quote:
            if ch == "(":
                depth += 1
                buf.append(ch)
            elif ch == ")":
                depth -= 1
                buf.append(ch)
            elif depth == 0 and expr[i : i + 4] == " OR ":
                parts.append("".join(buf).strip())
                buf = []
                i += 4
                continue
            else:
                buf.append(ch)
        else:
            buf.append(ch)
        i += 1
    if buf:
        parts.append("".join(buf).strip())
    return parts


def _extract_paren_groups(query: str) -> list[str]:
    groups: list[str] = []
    stack: list[int] = []
    in_quote = False
    for i, ch in enumerate(query or ""):
        if ch == '"':
            in_quote = not in_quote
        elif not in_quote:
            if ch == "(":
                stack.append(i)
            elif ch == ")" and stack:
                start = stack.pop()
                groups.append(query[start + 1 : i])
    return groups


def _find_unquoted_multiword_or_branches(query: str) -> list[str]:
    bad: list[str] = []
    for grp in _extract_paren_groups(query):
        branches = _split_top_level_or(grp)
        if len(branches) <= 1:
            continue
        for branch in branches:
            if (branch.startswith('"') and branch.endswith('"')) or (
                branch.startswith("(") and branch.endswith(")")
            ):
                continue
            if " " in branch:
                bad.append(f"({grp}) -> [{branch}]")
    return bad


def _count_search_units(query: str) -> int:
    collapsed = re.sub(r'"[^"]+"', " QPHRASE ", query or "")
    collapsed = collapsed.replace("(", " ").replace(")", " ")
    return len([tok for tok in collapsed.split() if tok and tok != "OR"])


def _sample_brands_for_country(code: str) -> list[str]:
    cfg = country_config.get_country_config(code)
    brands = [
        item["value"]
        for item in (cfg.get("preset_defaults", {}).get("ecommerce_bht", {}).get("default_brands") or [])
        if isinstance(item, dict) and item.get("value")
    ]
    if not brands:
        brands = list((cfg.get("available_platform_labels") or [])[:4]) or ["Amazon", "TikTok Shop"]
    return brands[:4]


class CountrySearchKeywordsAll21Test(unittest.TestCase):
    """Per-country regression checks across all 21 markets and all 3 search pipelines."""

    def test_all_21_countries_registered(self):
        codes = set(country_config.available_country_codes())
        for code in ALL_21_COUNTRIES:
            with self.subTest(country=code):
                self.assertIn(code, codes)

    def test_zero_unquoted_multiword_or_branches_across_all_21_countries(self):
        for code in ALL_21_COUNTRIES:
            with self.subTest(country=code):
                cfg = country_config.get_country_config(code)
                brands = _sample_brands_for_country(code)
                target = {
                    "anomaly_id": "a1",
                    "type": "平台归因",
                    "brands": [brands[0]],
                    "directions": ["logistics", "trust", "price"],
                    "items": [{"label": "delivery speed", "gap": -2.5, "brand": brands[0]}],
                }
                plan = kpi_anomaly.build_search_keyword_plan([target], country_code=code, tracked_brands=brands)
                step2_tasks = crawler.build_anomaly_search_tasks(plan["blocks"], "google", brands, [], {}, country_code=code)
                single_blocks = anomaly_report._pick_single_group_search_blocks(target, country_code=code, include_macro=True)
                single_qs = anomaly_report._build_single_group_rss_queries(single_blocks, [brands[0]], country_code=code)
                macro_qs = anomaly_report._macro_fallback_queries(target, code)
                crawl_bal = crawler.build_promo_search_tasks(
                    brands, "google", related_news_enabled=True, report_ranking_enabled=True, country_code=code, recall_mode="balanced"
                )
                crawl_glb = crawler.build_promo_search_tasks(
                    brands, "google", related_news_enabled=True, report_ranking_enabled=True, country_code=code, recall_mode="global"
                )

                queries = (
                    [("market_search_block", cfg.get("market_search_block", ""))]
                    + [(f"promo_blk:{lbl}", blk) for lbl, blk in survey_filter.promo_search_query_blocks(code)]
                    + [(f"rel_cfg:{lbl}", blk) for lbl, blk in survey_filter.related_news_query_blocks(code)]
                    + [(f"rel_enh:{lbl}", blk) for lbl, blk in survey_filter.recall_enhanced_related_news_query_blocks(code)]
                    + [(f"report_blk:{lbl}", blk) for lbl, blk in (cfg.get("report_query_blocks") or [])]
                    + [(f"balanced:{t.get('query_strategy')}", t.get("query", "")) for t in crawl_bal]
                    + [(f"global:{t.get('query_strategy')}", t.get("query", "")) for t in crawl_glb]
                    + [(f"step2:{t.get('query_label')}", t.get("query", "")) for t in step2_tasks]
                    + [(f"single:{lbl}", q) for lbl, q in single_qs]
                    + [(f"macro:{idx}", q) for idx, q in enumerate(macro_qs)]
                )
                for label, q in queries:
                    self.assertEqual(
                        _find_unquoted_multiword_or_branches(q),
                        [],
                        f"{code} [{label}] has unquoted multi-word OR branch: {q}",
                    )

    def test_zero_cross_country_or_cross_script_leaks_across_all_21_countries(self):
        for code in ALL_21_COUNTRIES:
            with self.subTest(country=code):
                brands = _sample_brands_for_country(code)
                target = {
                    "anomaly_id": "a1",
                    "type": "平台归因",
                    "brands": [brands[0]],
                    "directions": ["logistics"],
                    "items": [{"label": "delivery speed", "gap": -2.5, "brand": brands[0]}],
                }
                plan = kpi_anomaly.build_search_keyword_plan([target], country_code=code, tracked_brands=brands)
                step2_tasks = crawler.build_anomaly_search_tasks(plan["blocks"], "google", brands, [], {}, country_code=code)
                single_qs = anomaly_report._build_single_group_rss_queries(
                    anomaly_report._pick_single_group_search_blocks(target, country_code=code, include_macro=True),
                    [brands[0]],
                    country_code=code,
                )
                crawl_tasks = crawler.build_promo_search_tasks(
                    brands, "google", related_news_enabled=True, report_ranking_enabled=True, country_code=code, recall_mode="global"
                ) + crawler.build_promo_search_tasks(
                    brands, "google", related_news_enabled=True, report_ranking_enabled=True, country_code=code, recall_mode="balanced"
                )
                all_qs = (
                    [t.get("query", "") for t in crawl_tasks]
                    + [t.get("query", "") for t in step2_tasks]
                    + [q for _, q in single_qs]
                )

                for q in all_qs:
                    ql = q.lower()
                    if code != "italy":
                        for bad in ("italia", "mercato italiano", "tutela consumatori"):
                            self.assertNotIn(bad, ql, f"{code} leaked Italian term {bad}: {q}")
                    if code != "germany":
                        for bad in ("deutschland", "onlinehandel", "händlerbund", "amazon.de", "otto.de", "zalando.de"):
                            self.assertNotIn(bad, ql, f"{code} leaked German term {bad}: {q}")
                    if code != "japan":
                        for bad in ("amazon japan", "amazon.co.jp", "merciasdad", " japanese"):
                            self.assertNotIn(bad, ql, f"{code} leaked Japanese/bad term {bad}: {q}")
                        self.assertIsNone(re.search(r"[\u3040-\u30ff]", q), f"{code} leaked Japanese kana: {q}")
                    if code not in EU6_COUNTRIES:
                        for bad in ("european commission", "european union", "unione europea"):
                            self.assertNotIn(bad, ql, f"{code} leaked EU institution {bad}: {q}")
                    if code != "cn":
                        for cn_word in CN_FOREIGN_BRAND_TRANSLATIONS:
                            self.assertNotIn(cn_word, q, f"{code} leaked Chinese translation {cn_word}: {q}")

                # Brand search blocks should never contain bare standalone ambiguous 'tiktok'
                concise_tts = anomaly_report._concise_brand_search_block(["TikTok Shop"], country_code=code)
                tts_branches = [
                    p.strip().strip('"').lower()
                    for p in concise_tts.strip("()").split(" OR ")
                    if p.strip()
                ]
                self.assertNotIn("tiktok", tts_branches, f"{code} concise TTS block contains bare 'tiktok': {concise_tts}")
                promo_tts_terms = [t.lower() for t in crawler.build_promo_brand_terms("TikTok Shop", "TikTok/TikTok Shop", code)]
                self.assertNotIn("tiktok", promo_tts_terms, f"{code} promo TTS terms contain bare 'tiktok': {promo_tts_terms}")

                if code == "kr":
                    coupang_terms = crawler.expanded_platform_search_terms("Coupang", "kr")
                    self.assertNotIn("쿠팡이츠", coupang_terms)
                if code == "france":
                    fr_gen = crawler.generated_platform_search_terms("TikTok Shop France", "france")
                    self.assertFalse(any("France FR" in term for term in fr_gen), f"Duplicate country token in {fr_gen}")

    def test_local_coverage_glossary_geo_anchors_and_compactness_for_all_21_countries(self):
        for code in ALL_21_COUNTRIES:
            with self.subTest(country=code):
                local_terms = anomaly_country_data.COUNTRY_LOCAL_TERMS.get(code, {})
                self.assertTrue(local_terms.get("logistics"), f"{code} missing COUNTRY_LOCAL_TERMS['logistics']")
                self.assertTrue(local_terms.get("trust_safety"), f"{code} missing COUNTRY_LOCAL_TERMS['trust_safety']")

                rss_cand, _ = anomaly_report._expand_custom_query_for_market(
                    "退货仓 免运费 延误", code, allow_translate=False
                )
                self.assertGreaterEqual(len(rss_cand), 3, f"{code} custom query expansion too short: {rss_cand}")
                self.assertFalse(
                    any(tok.lower() in ISOLATED_STOPWORDS for tok in rss_cand),
                    f"{code} custom query expansion leaked isolated stopword: {rss_cand}",
                )

                brands = _sample_brands_for_country(code)
                target = {
                    "anomaly_id": "a1",
                    "type": "平台归因",
                    "brands": [brands[0]],
                    "directions": ["logistics"],
                    "items": [{"label": "delivery speed", "gap": -2.5, "brand": brands[0]}],
                }
                plan = kpi_anomaly.build_search_keyword_plan([target], country_code=code, tracked_brands=brands)
                step2_tasks = crawler.build_anomaly_search_tasks(plan["blocks"], "google", brands, [], {}, country_code=code)
                single_qs = anomaly_report._build_single_group_rss_queries(
                    anomaly_report._pick_single_group_search_blocks(target, country_code=code, include_macro=True),
                    [brands[0]],
                    country_code=code,
                )
                crawl_tasks = crawler.build_promo_search_tasks(
                    brands, "google", related_news_enabled=True, report_ranking_enabled=True, country_code=code, recall_mode="balanced"
                ) + crawler.build_promo_search_tasks(
                    brands, "google", related_news_enabled=True, report_ranking_enabled=True, country_code=code, recall_mode="global"
                )

                for _, q in single_qs:
                    self.assertLessEqual(_count_search_units(q), 22, f"{code} single query too broad: {q}")
                    self.assertLessEqual(len(q), 480, f"{code} single query too long: {q}")
                for t in step2_tasks:
                    q = t.get("query", "")
                    self.assertLessEqual(_count_search_units(q), 26, f"{code} step2 query too broad: {q}")
                    self.assertLessEqual(len(q), 480, f"{code} step2 query too long: {q}")
                for t in crawl_tasks:
                    q = t.get("query", "")
                    self.assertLessEqual(len(q), 480, f"{code} crawl query too long ({len(q)} chars): {q}")

                if code in SHARED_LANGUAGE_ANCHORS:
                    anchor = SHARED_LANGUAGE_ANCHORS[code]
                    for brand in ("Amazon", "TikTok Shop"):
                        g_target = {
                            "anomaly_id": "g1",
                            "type": "平台归因",
                            "brands": [brand],
                            "directions": ["logistics"],
                            "items": [{"label": "delivery speed", "gap": -2.5, "brand": brand}],
                        }
                        g_blocks = anomaly_report._pick_single_group_search_blocks(
                            g_target, country_code=code, include_macro=True
                        )
                        g_queries = anomaly_report._build_single_group_rss_queries(
                            g_blocks, [brand], country_code=code
                        )
                        brand_queries = [q for lbl, q in g_queries if lbl != "anomaly_macro_general"]
                        self.assertTrue(brand_queries)
                        for q in brand_queries:
                            self.assertIn(anchor, q, f"{code} missing geo anchor {anchor} on global brand {brand}: {q}")

        # China special engine setup: Google CN:zh-Hans + Bing zh-HK + concise Bing strings
        cn_cfg = country_config.get_country_config("cn")
        self.assertEqual(cn_cfg.get("google_news_gl"), "CN")
        self.assertEqual(cn_cfg.get("bing_news_market"), "zh-HK")
        cn_bing = crawler.build_promo_search_tasks(
            ["Taobao", "JD"], "bing", related_news_enabled=True, report_ranking_enabled=False, country_code="cn", recall_mode="global"
        )
        self.assertTrue(cn_bing)
        for t in cn_bing:
            if t.get("query_strategy") == "country_focused_platform":
                self.assertLessEqual(len((t.get("query") or "").split()), 5, f"CN Bing query too many AND tokens: {t}")

        # Malaysia primary news language is English while retaining Malay support
        my_blocks = anomaly_report._pick_single_group_search_blocks(
            {
                "anomaly_id": "my1",
                "type": "平台归因",
                "brands": ["TikTok Shop"],
                "directions": ["logistics"],
                "items": [{"label": "delivery speed", "gap": -2.5, "brand": "TikTok Shop"}],
            },
            country_code="my",
            include_macro=True,
        )
        self.assertEqual(my_blocks[0]["label"], "anomaly_logistics_down_en")
        self.assertEqual(my_blocks[1]["label"], "anomaly_logistics_en")


if __name__ == "__main__":
    unittest.main()
