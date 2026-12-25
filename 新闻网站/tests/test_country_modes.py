import unittest
from pathlib import Path
from zoneinfo import ZoneInfo

import country_config
import news_summary
import paywall_mode


class CountryTimezoneTest(unittest.TestCase):
    def test_every_country_has_a_real_market_timezone(self):
        for code in country_config.available_country_codes():
            with self.subTest(code=code):
                zone = country_config.country_timezone(code)
                ZoneInfo(zone)
                self.assertNotEqual(zone, 'UTC')

    def test_previously_utc_markets(self):
        expected = {'gb': 'Europe/London', 'us': 'America/New_York', 'br': 'America/Sao_Paulo', 'mx': 'America/Mexico_City'}
        for code, zone in expected.items():
            self.assertEqual(country_config.country_timezone(code), zone)

    def test_fallback_configs_use_the_same_timezones(self):
        fallback = country_config.fallback_custom_country_configs()
        for code in ('gb', 'us', 'br', 'mx'):
            self.assertEqual(fallback[code]['timezone'], country_config.country_timezone(code))

    def test_report_dates_use_the_country_config_for_every_market(self):
        value = '2026-11-05T12:00:00+00:00'
        for code in country_config.available_country_codes():
            with self.subTest(code=code):
                localized = news_summary.localize_summary_publish_time(value, code)
                expected = news_summary.parse_publish_dt(value).astimezone(ZoneInfo(country_config.country_timezone(code)))
                self.assertEqual(localized, expected.isoformat())

    def test_unknown_country_has_no_timezone(self):
        self.assertEqual(country_config.country_timezone('nowhere'), '')


class CountryFetchModesTest(unittest.TestCase):
    def test_paywall_mode_supported_markets(self):
        # 2026-12-25 德国接入付费墙专读双任务：paywall_exclusive 不再是日本独有。
        self.assertEqual(
            country_config.countries_supporting_fetch_mode('paywall_exclusive'),
            ['japan', 'germany'],
        )

    def test_every_country_supports_standard_mode(self):
        self.assertEqual(
            country_config.countries_supporting_fetch_mode('standard'),
            country_config.available_country_codes(),
        )

    def test_unknown_country_does_not_inherit_default_country_modes(self):
        self.assertEqual(country_config.country_fetch_modes('nowhere'), ['standard'])
        self.assertFalse(paywall_mode.paywall_mode_supported('nowhere'))
        self.assertFalse(paywall_mode.paywall_mode_supported(''))

    def test_paywall_rule_reads_the_country_config(self):
        self.assertTrue(paywall_mode.paywall_mode_supported('Japan'))
        self.assertTrue(paywall_mode.paywall_mode_supported('germany'))

    def test_page_gets_country_list_from_the_server(self):
        template = (Path(__file__).resolve().parent.parent / 'templates' / 'user_app.html').read_text(encoding='utf-8')
        self.assertIn('new Set({{ paywall_mode_countries|tojson }})', template)
        self.assertNotIn("new Set(['japan', 'jp'])", template)


if __name__ == '__main__':
    unittest.main()
