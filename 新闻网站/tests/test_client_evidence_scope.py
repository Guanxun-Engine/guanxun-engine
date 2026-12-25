from datetime import date
from zipfile import ZipFile

import pytest
from openpyxl import load_workbook

import anomaly_report
import briefing_table
import platform_attribution
import web_app


def test_search_convenience_requires_search_evidence():
    card = {'key_fact': 'TikTok Shop 在 Hot Sale 直播销售额增长8倍', 'title': 'AI直播战报',
            'scores': {'metric': 2}, 'news_detail': '可能与搜索便捷有关'}
    assert not platform_attribution.on_topic(card, '搜索与发现', ['商品搜索便捷'], 'TikTok Shop')
    card['key_fact'] = 'TikTok Shop 新增按尺寸搜索商品的筛选功能'
    assert platform_attribution.on_topic(card, '搜索与发现', ['商品搜索便捷'], 'TikTok Shop')
    assert platform_attribution._attribution_dimension({'label': 'Fast delivery'}) == '物流配送'


def test_old_campaign_results_cannot_explain_current_wave():
    match = {'scores': {'metric': 2}, 'total_score': 9, 'mechanism': '', 'explains_direction': True}
    card = {'published_at': '2026-06-01', 'key_fact': 'TikTok Shop直播销量增长8倍', 'geo_scope': 'national'}
    role, _ = anomaly_report.assign_role(match, card, date(2026, 9, 30), date(2026, 9, 1),
                                         '墨西哥', {'anomaly_id': 'P1', 'brands': ['TikTok Shop']})
    assert role == 'background'


@pytest.mark.parametrize('include', ['N', 'Y'])
def test_prebuilt_client_files_share_selection(tmp_path, monkeypatch, include):
    rows = [{'article_id': '1', 'article_url': 'https://example.com/item', 'country_code': 'japan',
             'title': 'Amazon日本新增配送中心', 'summary': 'Amazon日本启用新物流中心，为当地消费者提供配送服务。',
             'platform_label': 'Amazon'}]
    flags = {'1': {'Include in Client Readout (Y/N)': include}}
    monkeypatch.setattr(briefing_table, 'generate_briefing_ai_fields', lambda *a, **kw: flags)
    monkeypatch.setattr(web_app, 'load_rows_for_article_source', lambda *a: rows)
    monkeypatch.setattr(web_app, 'read_export_cache_entry', lambda key: None)
    monkeypatch.setattr(web_app, 'write_export_cache_entry', lambda *a: None)
    monkeypatch.setattr(web_app, 'BRIEFING_TABLE_OUTPUT_DIR', tmp_path)
    monkeypatch.setattr(web_app, 'NEWS_SUMMARY_OUTPUT_DIR', tmp_path)
    monkeypatch.setattr(briefing_table, 'BRIEFING_TABLE_OUTPUT_DIR', tmp_path)
    monkeypatch.setattr(web_app.news_summary_utils, 'NEWS_SUMMARY_OUTPUT_DIR', tmp_path)
    result = web_app.prebuild_completed_job_exports(country_code='japan', article_source='sample',
        api_settings={}, task_form_state={'forced_article_urls': [rows[0]['article_url']]})
    assert result['final_outputs_ready']
    book = load_workbook(tmp_path / result['briefing_filename'], read_only=True)
    try:
        headers, data = list(book.active.values)
        assert data[headers.index('Include in Client Readout (Y/N)')] == include
    finally:
        book.close()
    with ZipFile(tmp_path / result['summary_excel_filename']) as doc:
        xml = doc.read('word/document.xml').decode()
        assert ('Amazon' in xml) == (include == 'Y')
        assert ('没有可纳入' in xml) == (include == 'N')


def test_export_cache_tracks_model_and_explicit_selection():
    def key(model, urls):
        return web_app.export_cache_key([], country_code='japan', api_settings={'survey_api_model': model},
                                        task_form_state={'forced_article_urls': urls})
    assert key('model-a', []) != key('model-b', [])
    assert key('model-a', []) != key('model-a', ['https://example.com/item'])
