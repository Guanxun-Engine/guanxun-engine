import unittest
import unittest.mock

import web_app


class CountryPresetDefaultsTest(unittest.TestCase):
    """Choosing any country + default preset must load brands and a mapping."""

    @classmethod
    def setUpClass(cls):
        cls.payload = web_app.create_task_country_preset_defaults_payload()

    def test_every_country_has_default_nps_brands_and_mapping(self):
        for country, presets in self.payload.items():
            with self.subTest(country=country):
                nps = presets['ecommerce_nps']
                self.assertTrue(nps['platforms'], f'{country}: no default brands')
                self.assertTrue(nps['mapping_config']['records'], f'{country}: no default mapping')

    def test_every_country_has_default_bht_brands(self):
        for country, presets in self.payload.items():
            with self.subTest(country=country):
                self.assertTrue(presets['ecommerce_bht']['platforms'], f'{country}: no BHT brands')

    def test_empty_preset_mapping_falls_back_to_survey_sheet(self):
        with unittest.mock.patch.object(
            web_app, 'configured_preset_payload', return_value={'default_mapping': []}
        ):
            self.assertIsNone(web_app.configured_preset_mapping_config('germany', 'ecommerce_nps'))


if __name__ == '__main__':
    unittest.main()
