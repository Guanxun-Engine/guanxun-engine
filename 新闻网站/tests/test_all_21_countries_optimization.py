"""All-21-country market coverage, localization, isolation, and E2E attribution regressions."""
from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from openpyxl import Workbook

import anomaly_country_data
import anomaly_report
import country_config
import evidence_rag
import kpi_anomaly
import logistics_context
import news_crawler
import news_summary
import platform_attribution
import web_app
import xlsx_source_test


_ALL_21 = [
    ('japan', 'JP', 'ja', 'https://www.nikkei.com/article/101', '楽天市場 日本市場 配送遅延', '日本', 'Rakuten', 'Amazon', '美国德州', 'ヤマト'),
    ('france', 'FR', 'fr', 'https://www.lemonde.fr/economie/101', 'Cdiscount livraison colis France', '法国', 'Cdiscount', 'Amazon', '美国加州', 'La Poste'),
    ('germany', 'DE', 'de', 'https://www.spiegel.de/wirtschaft/101', 'Otto Lieferverzögerung Deutschland', '德国', 'Otto', 'Zalando', '英国伦敦', 'DHL'),
    ('es', 'ES', 'es', 'https://elpais.com/economia/101', 'Amazon entrega España Madrid', '西班牙', 'Amazon', 'SHEIN', '墨西哥CDMX', 'Correos'),
    ('italy', 'IT', 'it', 'https://www.ilsole24ore.com/art/101', 'Amazon ritardi consegne Italia', '意大利', 'Amazon', 'TEMU', '美国德州', 'Poste Italiane'),
    ('gb', 'GB', 'en', 'https://www.bbc.co.uk/news/101', 'Argos UK parcel delivery London', '英国', 'Argos', 'Amazon', '美国纽约', 'Royal Mail'),
    ('us', 'US', 'en', 'https://www.cnbc.com/2026/101', 'Target US shipping California', '美国', 'Target', 'Walmart', '英国伦敦', 'USPS'),
    ('br', 'BR', 'pt', 'https://g1.globo.com/economia/101', 'Magazine Luiza atraso entrega Brasil', '巴西', 'Magazine Luiza', 'Mercado Libre', '墨西哥城', 'Correios'),
    ('mx', 'MX', 'es', 'https://www.elfinanciero.com.mx/empresas/101', 'Mercado Libre entrega CDMX México', '墨西哥', 'Mercado Libre', 'Walmart', '西班牙马德里', 'Estafeta'),
    ('nl', 'NL', 'nl', 'https://www.emerce.nl/nieuws/101', 'bol.com bezorgvertraging Nederland', '荷兰', 'bol', 'Coolblue', '美国纽约', 'PostNL'),
    ('pl', 'PL', 'pl', 'https://www.wiadomoscihandlowe.pl/artykul/101', 'Allegro opóźnienia dostaw Polska', '波兰', 'Allegro', 'TEMU', '巴西圣保罗', 'InPost'),
    ('my', 'MY', 'en', 'https://www.thestar.com.my/business/101', 'PG Mall Malaysia parcel Kuala Lumpur', '马来西亚', 'PG Mall', 'Shopee', '印尼雅加达', 'Pos Laju'),
    ('sg', 'SG', 'en', 'https://www.straitstimes.com/business/101', 'Shopee Singapore delivery SingPost', '新加坡', 'Shopee', 'Lazada', '泰国曼谷', 'SingPost'),
    ('vn', 'VN', 'vi', 'https://vnexpress.net/kinh-doanh/101', 'TIKI.VN giao hàng chậm Việt Nam', '越南', 'TIKI.VN', 'Shopee', '菲律宾马尼拉', 'Giao Hàng Nhanh'),
    ('kr', 'KR', 'ko', 'https://www.mk.co.kr/news/101', '네이버쇼핑 배송 지연 한국', '韩国', 'Naver Shopping', 'Coupang', '日本东京', 'CJ대한통운'),
    ('au', 'AU', 'en', 'https://www.abc.net.au/news/101', 'Kmart Australia delivery Sydney', '澳大利亚', 'Kmart', 'JB Hi-Fi', '英国伦敦', 'Australia Post'),
    ('tr', 'TR', 'tr', 'https://www.ekonomim.com/sirketler/101', 'Hepsiburada kargo gecikmesi Türkiye', '土耳其', 'Hepsiburada', 'Trendyol', '德国柏林', 'Yurtiçi Kargo'),
    ('cn', 'CN', 'zh', 'https://www.36kr.com/p/101', '淘宝 中国市场 北京 快递延误', '中国', 'Taobao', 'JD', '美国加州', '顺丰'),
    ('id', 'ID', 'id', 'https://bisnis.tempo.co/read/101', 'Tokopedia pengiriman terlambat Indonesia', '印度尼西亚', 'Tokopedia', 'Shopee', '马来西亚吉隆坡', 'JNE'),
    ('th', 'TH', 'th', 'https://www.bangkokpost.com/business/101', 'Line Shopping ส่งพัสดุล่าช้า ประเทศไทย', '泰国', 'Line Shopping', 'Shopee', '越南河内', 'Kerry'),
    ('ph', 'PH', 'en', 'https://business.inquirer.net/101', 'Beauty MNL Manila delivery Philippines', '菲律宾', 'Beauty MNL', 'Shopee', '新加坡', 'LBC'),
]


class All21CountriesOptimizationTests(unittest.TestCase):
    def test_01_country_config_matches_all_21_markets(self):
        configured = set(country_config.all_country_configs())
        expected = {c[0] for c in _ALL_21}
        self.assertEqual(configured, expected)

    def test_02_url_country_guess_and_relevance_all_21(self):
        for code, iso, _lang, url, rel_title, _lbl, own, _rival, _foreign, _carrier in _ALL_21:
            with self.subTest(country=code):
                self.assertEqual(news_crawler.guess_country(url), iso)
                self.assertEqual(news_summary.target_source_country_iso(code), iso)
                row = {
                    'platform_label': own,
                    'title': rel_title,
                    'summary': rel_title,
                    'article_url': url,
                    'source_country_guess': iso,
                }
                self.assertTrue(news_summary.row_is_summary_country_relevant(row, code))
        # Ensure EU cross-border policies don't false-trigger competing_geo_scope on EU6
        for eu_code in ('france', 'germany', 'es', 'italy', 'nl', 'pl'):
            eu_row = {
                'title': 'EU DSA & customs reform affects online marketplaces across Europe',
                'summary': 'Brussels introduces new compliance rules for e-commerce in Europe.',
                'article_url': 'https://example.org/eu-policy',
            }
            self.assertFalse(news_summary.has_competing_geo_scope(eu_row, eu_code), eu_code)
        # Ensure Chinese-platform mention doesn't pollute JP local articles
        jp_cn_origin_row = {
            'title': '中国系ECサイトTemu、配送網を見直し',
            'summary': '日本国内の消費者向けに送料無料ルールを調整。',
            'source_country_guess': 'JP',
        }
        self.assertTrue(news_summary.row_is_summary_country_relevant(jp_cn_origin_row, 'japan'))

    def test_03_filename_and_brand_country_detection_and_short_word_guards(self):
        for code, iso, _lang, _url, _rel, _lbl, own, rival, _f, _c in _ALL_21:
            with self.subTest(country=code):
                self.assertEqual(web_app._detect_country_from_hints(f'26Q4_{iso}_NPS.xlsx'), code)
                if own in web_app._EXCLUSIVE_BRAND_COUNTRIES:
                    self.assertEqual(web_app._detect_country_from_brands([own, rival]), code)
        for ambig in ('my_kpi_table.xlsx', 'respondent_id_26q4.xlsx', 'fix_it_later.xlsx', 'deliver_to_us.xlsx'):
            self.assertEqual(web_app._detect_country_from_hints(ambig), '', ambig)

    def test_04_macro_queries_and_custom_expansion_all_21(self):
        for code, _iso, lang, _url, _rel, _lbl, _own, _rival, _f, carrier in _ALL_21:
            with self.subTest(country=code):
                mqs = anomaly_report._macro_fallback_queries(
                    {'directions': ['logistics'], 'items': [{'label': '配送速度', 'gap': -3.0}]},
                    code,
                )
                self.assertTrue(mqs and carrier.lower() in mqs[0].lower(), f'{code}: {mqs}')
                for d_key in ('price_promo', 'merchandise', 'after_sales'):
                    d_qs = anomaly_report._macro_fallback_queries(
                        {'directions': [d_key], 'items': [{'label': d_key, 'gap': -2.5}]},
                        code,
                    )
                    self.assertTrue(d_qs, f'{code}: empty macro query for {d_key}')
                rss, toks = anomaly_report._expand_custom_query_for_market(
                    '退货仓 免运费 罢工 关税', code, allow_translate=False,
                )
                self.assertTrue(rss and toks, f'{code}: custom expand empty')
                if lang in logistics_context.QUERIES:
                    self.assertTrue(logistics_context.QUERIES[lang])

    def test_05_multilingual_unicode_tokenization_and_noise_guards(self):
        # Thai, Korean, Polish, Turkish, Vietnamese tokens & ngrams must not be dropped
        th_p = evidence_rag.parse_custom_focus_note('ส่งพัสดุล่าช้า น้ำท่วม')
        self.assertIn('ส่งพัสดุล่าช้า', th_p['tokens'])
        pl_p = evidence_rag.parse_custom_focus_note('opóźnienia paczkomat zwroty')
        self.assertIn('opóźnienia', pl_p['tokens'])
        vi_p = evidence_rag.parse_custom_focus_note('giao hàng chậm trả hàng')
        self.assertIn('giao', vi_p['tokens'])
        self.assertIn('chậm', vi_p['tokens'])
        self.assertTrue(evidence_rag._extract_ngrams('ส่งพัสดุล่าช้า').keys())

        # Homonym & non-ecommerce guards
        self.assertFalse(xlsx_source_test.alias_matches('Federal Reserve keeps 2% inflation target unchanged', 'Target'))
        self.assertTrue(xlsx_source_test.alias_matches('Target Corp expands same-day US delivery at Target stores', 'Target'))
        self.assertFalse(xlsx_source_test.alias_matches('Preservação da Floresta Amazônica e do rio Amazonas', 'Amazon'))
        self.assertTrue(platform_attribution.on_topic(
            {'key_fact': 'bol.com kampt met vertraging', 'title': 'bol'}, '物流配送', brand='bol',
        ))
        self.assertTrue(platform_attribution.on_topic(
            {'key_fact': 'In ottobre prodotto consegnato da Amazon', 'title': 'Amazon ritardo'},
            '物流配送', brand='Amazon',
        ))
        self.assertTrue(platform_attribution.on_topic(
            {'key_fact': 'El trébol en Madrid: retrasos en Amazon España', 'title': 'Amazon'},
            '物流配送', brand='Amazon',
        ))

    def test_06_foreign_scope_demotion_and_competitor_isolation_all_21(self):
        for code, _iso, _lang, _url, _rel, lbl, own, rival, foreign_city, _c in _ALL_21:
            with self.subTest(country=code):
                card = {
                    'title': f'{own} update',
                    'key_fact': f'{own}在{foreign_city}推出配送中心调整配送费',
                    'published_at': '2026-10-12',
                    'event_date': '2026-10-12',
                    'geo_scope': 'national',
                }
                match = {'anomaly_id': 'P0002', 'explains_direction': True, 'mechanism': '海外快递动态',
                         'scores': {'time': 2, 'geo': 2, 'metric': 2, 'evidence': 2, 'multi': 1}, 'total_score': 9}
                role, _ = anomaly_report.assign_role(
                    match, card, None, None, country_label=lbl,
                    target={'anomaly_id': 'P0002', 'brands': [own], 'items': [{'label': '配送速度快', 'gap': -3.0}]},
                )
                self.assertEqual(card['geo_scope'], 'other_country', f'{code}: {card}')
                self.assertEqual(role, 'background')
                if platform_attribution._platform_keys(own) and platform_attribution._platform_keys(rival):
                    self.assertFalse(platform_attribution.on_topic(
                        {'key_fact': f'{rival}在本地扩建仓库提速次日达配送', 'title': rival},
                        '物流配送', brand=own,
                    ))

    def test_07_question_labels_and_directions_preserve_tests(self):
        self.assertEqual(anomaly_country_data.QUESTION_LABELS_ZH.get('B5_17'), '支付安全')
        self.assertEqual(kpi_anomaly.question_dimension('D4_9', {}), 'Content')
        self.assertIn('logistics', kpi_anomaly.question_directions('D3_3', 'Price'))
        self.assertEqual(kpi_anomaly.question_directions('D7_11', 'Post-purchase service'), ['trust_safety'])
        self.assertEqual(kpi_anomaly.question_directions('B5_3', 'Product feature'), ['content', 'merchandise'])
        self.assertEqual(kpi_anomaly.question_directions('D5_4', 'Product feature'), ['logistics'])

    def test_08_end_to_end_cbd_series_zero_residue(self):
        cases = [
            ('japan', 'C6_1', 'Rakuten', 'Amazon', 'https://www.nikkei.com/article/20261015', 'JP', '楽天市場が日本国内で配送遅延を公表', 'ヤマト運輸が台風で配達遅延'),
            ('italy', 'B6_2', 'Amazon', 'TEMU', 'https://www.ilsole24ore.com/art/20261015', 'IT', 'Amazon Italia ritardi nelle consegne', 'Sciopero Poste Italiane pacchi'),
            ('cn', 'D6_2', 'Taobao', 'JD', 'https://www.36kr.com/p/20261015', 'CN', '淘宝多地快递延误投诉', '顺丰受暴雨影响暂停部分网点派送'),
        ]
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            tp = Path(tmp)
            for code, qid, b_down, b_up, url, iso, title_loc, title_mac in cases:
                with self.subTest(country=code):
                    wb = Workbook()
                    ws = wb.active
                    ws.append(['', '', b_down, b_down, b_up, b_up])
                    ws.append(['题号', '指标名称', '26Q3', '26Q4', '26Q3', '26Q4'])
                    ws.append(['', 'Sample size', 1000, 1000, 1000, 1000])
                    ws.append(['NPS', 'NPS', 40.0, 35.0, 42.0, 46.0])
                    ws.append([qid, '配送速度快', 55.0, 49.0, 52.0, 57.5])
                    kp = tp / f'{iso}_26Q4.xlsx'
                    wb.save(kp)
                    survey_p = Path(__file__).resolve().parent.parent / 'country_data' / code / 'source_survey.xlsx'
                    res = kpi_anomaly.analyze_kpi_file(kp, survey_path=survey_p)
                    run = {**res.to_dict(), 'country_code': code, 'country_label': country_config.get_country_config(code)['label'],
                           'field_start': '2026-10-01', 'field_end': '2026-10-31'}
                    run['cs_focus'] = platform_attribution.initial_focus(run)
                    rows = [
                        {'platform_label': b_down, 'title': title_loc, 'title_original': title_loc,
                         'summary': title_loc, 'body_excerpt': title_loc, 'article_body_excerpt': title_loc,
                         'published_at': '2026-10-14', 'source_name': 'Media', 'article_url': url, 'source_country_guess': iso},
                        {'platform_label': '行业', 'title': title_mac, 'title_original': title_mac,
                         'summary': title_mac, 'body_excerpt': title_mac, 'article_body_excerpt': title_mac,
                         'published_at': '2026-10-12', 'source_name': 'Carrier', 'article_url': url + '/macro',
                         'source_country_guess': iso, 'search_query_label': 'anomaly_macro_general', 'is_macro_clue': True},
                    ]
                    with patch.object(anomaly_report, 'ANOMALY_REPORT_OUTPUT_DIR', tp), \
                         patch.object(anomaly_report, 'ANOMALY_RUN_DIR', tp):
                        off = anomaly_report.generate_anomaly_report(
                            rows, run, country_code=code, api_settings={}, hydrate_article_body=False,
                        )
                    rj = json.loads(off.json_output_path.read_text('utf-8'))
                    reviews = [c for c in rj['attribution_evidence'] if c['role'] == 'review']
                    self.assertGreaterEqual(len(reviews), 2, f'{code}: expected both local and macro review cards')


if __name__ == '__main__':
    unittest.main()
