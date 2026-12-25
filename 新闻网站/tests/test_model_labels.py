import re
import unittest
from pathlib import Path

import web_app


MINI = 'Chat GPT（Azure）5.4 Mini'
GPT55 = 'Chat GPT（Azure）5.5'
PAIR = 'Chat GPT（Azure）5.4 Mini + 5.5'


def usage(*models, tokens=15):
    return {'models': {name: {'input_tokens': 10, 'output_tokens': 5, 'total_tokens': tokens} for name in models}}


class ModelLabelTests(unittest.TestCase):
    def test_selected_mini_with_report_step_on_55_shows_both_models(self):
        # France NPS run: picked 5.4 Mini, token usage shows the report step used gpt-5.5
        info = {'model': 'gpt-5.4-mini', 'model_label': MINI, 'token_usage': usage('gpt-5.4-mini', 'gpt-5.5')}
        self.assertEqual(web_app.task_ai_model_label_for_values({}, info), PAIR)

    def test_same_pair_reads_the_same_whichever_model_was_picked(self):
        # Picking 5.5 runs the same screening + report pair as picking 5.4 Mini
        info = {'model': 'gpt-5.5', 'model_label': GPT55, 'token_usage': usage('gpt-5.5', 'gpt-5.4-mini')}
        self.assertEqual(web_app.task_ai_model_label_for_values({}, info), PAIR)

    def test_gemini_pair_is_ordered_and_shortened(self):
        info = {'model': 'gemini-3.1-pro-preview', 'model_label': 'Gemini 3.1 Pro', 'token_usage': usage('gemini-3.1-pro-preview', 'gemini-3.5-flash')}
        self.assertEqual(web_app.task_ai_model_label_for_values({}, info), 'Gemini 3.5 Flash + 3.1 Pro')

    def test_models_from_different_providers_keep_full_names(self):
        self.assertEqual(
            web_app.model_label_with_usage('', usage('gpt-5.5', 'gemini-3.5-flash')),
            'Chat GPT（Azure）5.5 + Gemini 3.5 Flash',
        )

    def test_model_with_no_tokens_is_not_listed(self):
        info = {'model': 'gpt-5.4-mini', 'model_label': MINI, 'token_usage': {'models': {
            'gpt-5.4-mini': {'total_tokens': 20},
            'gpt-5.5': {'total_tokens': 0},
        }}}
        self.assertEqual(web_app.task_ai_model_label_for_values({}, info), MINI)

    def test_single_model_run_keeps_plain_label(self):
        info = {'model': 'gpt-5.4-mini', 'model_label': MINI, 'token_usage': usage('gpt-5.4-mini')}
        self.assertEqual(web_app.task_ai_model_label_for_values({}, info), MINI)

    def test_selected_55_only_keeps_plain_label(self):
        info = {'model': 'gpt-5.5', 'model_label': GPT55, 'token_usage': usage('gpt-5.5')}
        self.assertEqual(web_app.task_ai_model_label_for_values({}, info), GPT55)

    def test_placeholder_label_with_recorded_usage_reads_models(self):
        # Mexico test run: model fields are empty and the stored label is 未指定模型,
        # but token usage shows both models were called
        info = {'model': '', 'model_label': '未指定模型', 'token_usage': usage('gpt-5.4-mini', 'gpt-5.5')}
        self.assertEqual(web_app.task_ai_model_label_for_values({'ai_model_label': '未指定模型'}, info), PAIR)

    def test_no_model_and_no_usage_still_says_unspecified(self):
        self.assertEqual(web_app.task_ai_model_label_for_values({}, {}), '未指定模型')

    def test_settings_model_used_when_run_has_no_label(self):
        settings = {'survey_api_model': 'gpt-5.4-mini'}
        self.assertEqual(web_app.task_ai_model_label_for_values(settings, {}), MINI)

    def test_model_label_with_usage_does_not_duplicate_base(self):
        self.assertEqual(web_app.model_label_with_usage(MINI, usage('gpt-5.4-mini')), MINI)


class PlannedModelLabelTests(unittest.TestCase):
    """Drafts and runs in progress show the whole pair from the start."""

    def test_draft_shows_pair_before_any_tokens(self):
        settings = {'survey_api_model': 'gpt-5.4-mini'}
        self.assertEqual(web_app.task_ai_model_label_for_values(settings, {}, planned=True), PAIR)

    def test_running_screening_step_already_shows_pair(self):
        info = {'model': 'gpt-5.4-mini', 'model_label': MINI, 'token_usage': usage('gpt-5.4-mini')}
        self.assertEqual(web_app.task_ai_model_label_for_values({}, info, planned=True), PAIR)

    def test_finished_run_only_lists_models_that_ran(self):
        # e.g. a run that failed before the report step
        info = {'model': 'gpt-5.4-mini', 'model_label': MINI, 'token_usage': usage('gpt-5.4-mini')}
        self.assertEqual(web_app.task_ai_model_label_for_values({}, info), MINI)

    def test_single_model_option_stays_single_when_planned(self):
        settings = {'survey_api_model': 'deepseek-v4-flash'}
        self.assertEqual(web_app.task_ai_model_label_for_values(settings, {}, planned=True), 'DeepSeek V4 Flash')

    def test_unexpected_fallback_model_is_still_listed(self):
        info = {'model': 'gpt-5.4-mini', 'model_label': MINI, 'token_usage': usage('gpt-5.4-mini', 'gpt-5.4')}
        self.assertEqual(
            web_app.task_ai_model_label_for_values({}, info, planned=True),
            'Chat GPT（Azure）5.4 Mini + 5.5 + 5.4',
        )


class JobStatusModelLabelTests(unittest.TestCase):
    def job(self, status, models):
        return {
            'job_id': f'label-test-{status}',
            'status': status,
            'started_at': 0,
            'form_state': {'survey_api_model': 'gpt-5.4-mini'},
            'ai_model': 'gpt-5.4-mini',
            'token_usage': usage(*models),
            'execution_info': {'model': 'gpt-5.4-mini', 'model_label': MINI, 'token_usage': usage(*models)},
        }

    def test_running_job_label_does_not_change_when_report_step_starts(self):
        screening = web_app.job_status_payload(self.job('running', ['gpt-5.4-mini']))['ai_model_label']
        report = web_app.job_status_payload(self.job('running', ['gpt-5.4-mini', 'gpt-5.5']))['ai_model_label']
        self.assertEqual(screening, PAIR)
        self.assertEqual(report, PAIR)

    def test_failed_job_label_lists_only_models_that_ran(self):
        self.assertEqual(web_app.job_status_payload(self.job('failed', ['gpt-5.4-mini']))['ai_model_label'], MINI)


class PagePairLabelTests(unittest.TestCase):
    def test_page_pair_labels_match_server_labels(self):
        # The page labels a newly submitted row itself until the first status update;
        # its text must equal the server's or the row would visibly change wording.
        frontend = (Path(web_app.__file__).parent / 'static' / 'workspace.js').read_text(encoding='utf-8')
        block = re.search(r'const TASK_MODEL_PAIR_LABELS = \{(.*?)\};', frontend, re.S)
        self.assertIsNotNone(block)
        pairs = re.findall(r"'([^']+)':\s*'([^']+)'", block.group(1))
        self.assertTrue(pairs)
        for model, page_label in pairs:
            with self.subTest(model=model):
                server_label = web_app.task_ai_model_label_for_values({'survey_api_model': model}, {}, planned=True)
                self.assertEqual(page_label, server_label)


if __name__ == '__main__':
    unittest.main()
