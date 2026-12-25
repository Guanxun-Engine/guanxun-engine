import unittest
from unittest.mock import patch

import web_app


class TokenDailyLimitTests(unittest.TestCase):
    def test_default_is_ten_million_per_provider(self):
        with patch.object(web_app, 'read_user_token_daily_limits', return_value={}):
            for provider in ('gemini', 'azure', 'deepseek'):
                self.assertEqual(web_app.token_daily_limit_for_user_provider('test-user', provider), 10_000_000)

    def test_explicit_account_override_still_takes_precedence(self):
        with patch.object(web_app, 'read_user_token_daily_limits', return_value={'gemini': 20_000_000}):
            self.assertEqual(web_app.token_daily_limit_for_user_provider('test-user', 'gemini'), 20_000_000)
            self.assertEqual(web_app.token_daily_limit_for_user_provider('test-user', 'azure'), 10_000_000)

    def test_admission_boundary_and_separate_provider_usage(self):
        with patch.object(web_app, 'read_user_token_daily_limits', return_value={}), patch.object(web_app.db_store, 'aggregate_token_usage_by_provider_for_day') as usage:
            usage.return_value = {'gemini': {'total_tokens': 9_999_999}, 'azure': {'total_tokens': 12_000_000}}
            web_app.assert_token_daily_limit_available('test-user', api_model='gemini-3.5-flash')
            usage.return_value['gemini']['total_tokens'] = 10_000_000
            with self.assertRaisesRegex(RuntimeError, '上限'):
                web_app.assert_token_daily_limit_available('test-user', api_model='gemini-3.1-pro-preview')
            self.assertEqual(usage.call_args.args[0], 'test-user')


if __name__ == '__main__':
    unittest.main()
