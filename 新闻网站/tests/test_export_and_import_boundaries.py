from datetime import date
from xml.etree import ElementTree

from openpyxl import Workbook, load_workbook

import anomaly_report
import kpi_table_reader as reader
import news_summary
import web_app
from output_writer import write_export_cell


def test_excel_displays_percentages_in_a_single_indicator_file(tmp_path):
    path = tmp_path / 'input.xlsx'
    book = Workbook()
    sheet = book.active
    sheet.append(['brand', 'qid', 'prev', 'curr'])
    sheet.append(['TTS', 'C1_1', 0.31, 0.33])
    sheet['C2'].number_format = sheet['D2'].number_format = '0.0%'
    book.save(path)
    table = reader.parse_long_grid(reader.open_table_file(path)[0].rows)
    assert (table.rows[0].prev, table.rows[0].curr) == (31, 33)


def test_export_text_survives_control_characters_and_remains_literal(tmp_path):
    path = tmp_path / 'briefing.xlsx'
    book = Workbook()
    for index, value in enumerate(['=SUM(1,2)', '#N/A', '甲\x0c乙'], 1):
        write_export_cell(book.active.cell(index, 1), value)
    book.save(path)
    result = load_workbook(path)
    try:
        assert [(c[0].data_type, c[0].value) for c in result.active.rows] == [
            ('s', '=SUM(1,2)'), ('s', '#N/A'), ('s', '甲 乙')]
    finally:
        result.close()
    url = 'https://example.org/?q="日本"&page=1'
    rels = ElementTree.fromstring(news_summary.word_document_relationships_xml([url]))
    assert rels[-1].get('Target') == url
    text = news_summary.word_text_runs('甲\x0c乙')
    assert ElementTree.fromstring('<r xmlns:w="w">' + text + '</r>')[0].text == '甲 乙'


def test_export_cache_detects_body_mapping_and_tail_edits():
    def key(**row):
        return web_app.export_cache_key([row], country_code='japan')
    assert key(article_body_excerpt='A') != key(article_body_excerpt='B')
    assert key(survey_question_ids='C1_1') != key(survey_question_ids='C1_2')
    assert key(summary='A' * 500 + '1') != key(summary='A' * 500 + '2')


def test_invalid_model_scores_and_unspecified_title_range():
    for score in ['Infinity', '-Infinity', 'NaN', None]:
        assert anomaly_report.clamp_score(score) == 0
    assert news_summary.summary_date_range_label({}) == '本期'
    assert news_summary.summary_date_range_label({'days': '-1'}) == '本期'
    assert news_summary.summary_date_range_label({'days': 1}) == f'{date.today().month}月{date.today().day}日'


def test_cache_is_scoped_to_owner_and_skips_model_failures(tmp_path, monkeypatch):
    assert web_app.export_cache_key([], country_code='japan', user_id='a') != web_app.export_cache_key(
        [], country_code='japan', user_id='b')
    path = tmp_path / 'cache.json'
    monkeypatch.setattr(web_app, 'EXPORT_CACHE_PATH', path)
    artifacts = {'briefing_filename': 'a.xlsx', 'summary_excel_filename': 'b.docx'}
    for name in ('briefing_stats', 'summary_stats'):
        web_app.write_export_cache_entry('sample', {**artifacts, name: {'failed_row_count': 1}})
        assert not path.exists()
    web_app.write_export_cache_entry('sample', artifacts)
    assert 'sample' in web_app.read_export_cache_payload()['entries']


def test_incidental_words_do_not_establish_a_metric_link():
    import platform_attribution

    samples = [
        ('搜索与发现', '商品搜索便捷', 'Amazon published annual research on packaging waste', False),
        ('搜索与发现', '商品搜索便捷', 'Amazon added filters for product searches', True),
        ('支付与安全', '支付安全可靠', '监管部门通报平台食品安全问题', False),
        ('支付与安全', '支付安全可靠', '平台新增账户安全验证，拦截盗刷', True),
        ('物流配送', '配送速度快', 'Amazon 页面新增 Full HD 商品图片', False),
        ('物流配送', '配送速度快', '台风期间，承运商通知包裹配送延迟两天', True),
    ]
    for dimension, label, fact, expected in samples:
        assert platform_attribution.on_topic({'key_fact': fact}, dimension, [label], 'Amazon') == expected, fact
