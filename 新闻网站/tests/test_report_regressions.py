import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from openpyxl import load_workbook
import briefing_table
import news_summary
import web_app
import xlsx_source_test as crawler


class ReportRegressions(unittest.TestCase):
    def test_report_hydration_does_not_promote_paywall_preview_to_full_body(self):
        row = {'article_url': 'https://example.test/news', 'body_excerpt': 'public preview ' * 50,
               'content_access': 'snippet', 'content_method': 'partial_paywall'}
        context = news_summary.fetch_article_body_context(row)
        self.assertEqual(context['article_body_fetch_status'], 'snippet')
        self.assertTrue(news_summary.summary_item_needs_review({'detail': '内容' * 100, 'evidence_points': ['a', 'b']}, context))

    def test_draft_storage_preserves_model_mode_and_preset_but_not_key(self):
        form = {'survey_api_model': 'gemini-3.5-flash', 'survey_api_url': 'https://example.test',
                'survey_api_key': 'must-not-be-in-draft', 'paywall_mode': 'paywall_exclusive',
                'brand_preset': 'ecommerce_bht', 'recall_mode': 'strict', 'draft_saved': True}
        with tempfile.TemporaryDirectory() as directory, patch.object(web_app, 'APP_SETTINGS_PATH', Path(directory)/'settings.json'), web_app.app.test_request_context('/'), patch.object(web_app, 'current_user_storage_key', return_value='draft-user'):
            web_app.persist_draft_task(country_code='japan', draft_id='draft-test-1', news_form_state=form, news_filter_state={}, include_survey_api_settings=False)
            stored = web_app.read_current_user_country_settings('japan')['draft_tasks'][0]['news_form_state']
            for field in ('survey_api_model', 'survey_api_url', 'paywall_mode', 'brand_preset', 'recall_mode'):
                self.assertEqual(stored[field], form[field])
            self.assertNotIn('survey_api_key', stored)

    def test_explicit_model_pairs(self):
        for selected in ('gpt-5.4-mini', 'gpt-5.5'):
            self.assertEqual(crawler.resolve_model_pair(selected), ('gpt-5.4-mini', 'gpt-5.5'))
        for selected in ('gemini-3.5-flash', 'gemini-3.1-pro-preview', 'gemini-3.1-pro'):
            self.assertEqual(crawler.resolve_model_pair(selected), ('gemini-3.5-flash', 'gemini-3.1-pro-preview'))
        self.assertEqual(crawler.resolve_model_pair('private-model'), ('private-model', 'private-model'))
        self.assertEqual(crawler.resolve_word_summary_model('', 'gpt-5.4-mini'), 'gpt-5.5')
        self.assertEqual(crawler.resolve_flagship_excel_model('', 'gemini-3.5-flash'), 'gemini-3.1-pro-preview')

    def test_connection_checks_both_models_and_surfaces_second_failure(self):
        with patch.object(crawler, 'call_survey_filter_api', return_value={'ok': True}) as call:
            result = web_app.test_survey_api_connection(api_url='https://example.test/chat/completions', api_key='test', api_model='gpt-5.4-mini')
        self.assertEqual([c.args[3] for c in call.call_args_list], ['gpt-5.4-mini', 'gpt-5.5'])
        self.assertEqual(result['checked_models'], ['gpt-5.4-mini', 'gpt-5.5'])
        with patch.object(crawler, 'call_survey_filter_api', side_effect=[{'ok': True}, RuntimeError('HTTP 403')]):
            with self.assertRaisesRegex(RuntimeError, 'gpt-5.5.*403'):
                web_app.test_survey_api_connection(api_url='https://example.test/chat/completions', api_key='test', api_model='gpt-5.4-mini')

    def test_missing_briefing_rows_require_review_and_duplicate_ids_do_not_inflate_counts(self):
        rows = [{'article_id': 'a', 'title': 'A'}, {'article_id': 'b', 'title': 'B'}]
        stats = {}
        with patch.object(crawler, 'call_survey_filter_api', return_value={'items': [{'article_id': 'a'}, {'article_id': 'a'}, {'article_id': 'foreign'}]}):
            output = briefing_table.generate_briefing_ai_fields(rows, country_code='japan', api_settings={'survey_api_key': 'test'}, stats=stats)
        self.assertEqual(stats['ai_completed_row_count'], 1)
        self.assertEqual(stats['failed_row_count'], 1)
        self.assertEqual(output['b']['Include in Client Readout (Y/N)'], 'N')
        self.assertIn('人工复核', output['b']['Analyst Note'])

    def test_summary_retry_keeps_identity_and_writes_each_real_format(self):
        rows = [{'article_id': '2', 'title': '新闻甲', 'article_body_fetch_status': 'ok'},
                {'article_id': '1', 'title': '新闻乙', 'article_body_fetch_status': 'ok'}]
        counts = {}
        def call(messages, *_args, **_kwargs):
            articles = json.loads(messages[1]['content'])['articles']
            items = []
            for row in articles:
                key = row['article_id']; counts[key] = counts.get(key, 0) + 1
                items.append({'article_id': key, 'core_claim': key + ('修复' if counts[key] > 1 else '初稿'), 'needs_review': counts[key] == 1})
            return {'items': items}
        with tempfile.TemporaryDirectory() as directory, \
                patch.object(news_summary, 'NEWS_SUMMARY_OUTPUT_DIR', Path(directory)), \
                patch.object(news_summary, 'filter_summary_country_relevant_rows', side_effect=lambda rows, *_a, **_k: rows), \
                patch.object(news_summary, 'normalize_summary_item', side_effect=lambda item, *_a: dict(item)), \
                patch.object(news_summary, 'strengthen_summary_item', side_effect=lambda item, *_a: item), \
                patch.object(news_summary, 'format_summary_line', side_effect=lambda item, *_a: item['core_claim']), \
                patch.object(crawler, 'call_survey_filter_api', side_effect=call):
            result = news_summary.generate_news_summary(rows, country_code='japan', api_settings={'survey_api_url':'https://example.test','survey_api_key':'test','survey_api_model':'test'}, hydrate_article_body=False)
            self.assertIn('1修复', result.text)
            self.assertIn('2修复', result.text)
            self.assertNotIn('初稿', result.text)
            self.assertEqual(result.excel_output_path.suffix, '.xlsx')
            book = load_workbook(result.excel_output_path); self.assertEqual(book.active.max_row, 3); book.close()
            self.assertEqual(result.word_output_path.suffix, '.docx')
            self.assertTrue(result.word_output_path.exists())
            self.assertEqual(result.html_output_path.read_text(encoding='utf-8'), result.html)
        self.assertNotIn('_summary_article_id', rows[0])

    def test_summary_links_are_escaped_and_not_javascript(self):
        with patch.object(news_summary, 'format_summary_copy_text', return_value='<unsafe>'), patch.object(news_summary, 'summary_link_url', return_value='javascript:alert(1)'):
            self.assertEqual(news_summary.format_summary_html_line({}, {}, 'japan'), '&lt;unsafe&gt;')

    def test_model_selector_has_pairs_and_paywall_details_are_removed(self):
        from bs4 import BeautifulSoup
        source = (Path(web_app.__file__).parent / 'templates/user_app.html').read_text(encoding='utf-8')
        soup = BeautifulSoup(source, 'html.parser')
        select = soup.find(id='create-ai-model-select')
        labels = [item.get_text() for item in select.find_all('option')]
        self.assertIn('GPT-5.4 mini + GPT-5.5', labels)
        self.assertIn('Gemini 3.5 Flash + 3.1 Pro', labels)
        self.assertNotIn('Gemini 3.1 Pro', labels)
        self.assertIsNone(soup.find(id='create-paywall-mode-detail'))
        self.assertIsNone(soup.find(id='user-paywall-mode-hint'))
        self.assertIsNotNone(soup.find(attrs={'data-paywall-mode-btn': 'paywall_exclusive'}))

    def test_previous_configuration_is_saved_per_account(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(web_app, 'APP_SETTINGS_PATH', Path(directory)/'settings.json'):
            for user, value in [('alice', 'A'), ('bob', 'B')]:
                with web_app.app.test_request_context('/'), patch.object(web_app, 'current_user_storage_key', return_value=user):
                    web_app.set_country_previous_config_value('japan', 'survey_system_prompt_previous', value)
            for user, value in [('alice', 'A'), ('bob', 'B')]:
                with web_app.app.test_request_context('/'), patch.object(web_app, 'current_user_storage_key', return_value=user):
                    self.assertEqual(web_app.read_country_previous_config_value('japan', 'survey_system_prompt_previous'), value)
            self.assertEqual(web_app.read_country_previous_config_value('japan', 'survey_system_prompt_previous'), '')

