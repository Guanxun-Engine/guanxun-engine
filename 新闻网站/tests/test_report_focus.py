"""Synthetic inputs only. No customer files, external services or model calls."""
import base64
import json
import sys
from datetime import date
from pathlib import Path
from unittest.mock import Mock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import claim_review
import report_feishu
import report_focus as focus
import report_library
import survey_bridge


def row():
    return dict(sign='down', dimension='物流', qids=['A1'], platform='Example',
                columns={'performance': [focus.paragraph('配送准时性下降')],
                         'sub_metrics': [focus.paragraph('配送速度下降2pt，服务态度上涨4pt。')],
                         'attribution': [focus.paragraph('可能有助于改善。')]},
                sub_metric_items=[dict(qid='A1', label='准时性', gap=-3),
                                  dict(qid='A2', label='配送速度', gap=-2),
                                  dict(qid='A3', label='服务态度', gap=4)],
                drilldown_tables=[dict(qid='B1', n_curr=100, polarity='negative', note='延迟送达的提及率上升。'),
                                  dict(qid='B2', n_curr=100, polarity='positive', note='配送准时。')])


@pytest.mark.parametrize('value', ['暂缺依据。', '可能有助于提升。', '尚不能证明。', '仍需进一步验证。'])
def test_never_strengthen_a_guess(value):
    assert focus.client_copy('履约评分回落。' + value) == '履约评分回落。'


def test_internal_copy_is_retained():
    r = row()
    focus.finish(r)
    assert not r['columns']['attribution']
    assert r['internal_review'] == ['可能有助于改善。']


def test_locked_copy_unchanged():
    r = dict(row(), editor_locked=True)
    before = json.dumps(r)
    focus.prepare(r)
    focus.finish(r)
    assert before == json.dumps(r)


def test_contribution_and_base():
    def member(label, gap, contribution, n=100):
        return dict(label=label, group='年龄', gap=gap, contribution=contribution,
                    n_prev=n, n_curr=n, partition_ok=True)
    chart = dict(label='准时性', total={'gap': -3}, rows=[
        member('甲组', -8, 20), member('乙组', -3, 80), member('丙组', -10, 98, 12),
        member('丁组', 5, -50)])
    assert focus.segment_note(chart, 50) == '乙组的准时性下滑3pt，在年龄维度内的贡献率为80%。'
    for item in chart['rows']:
        item['partition_ok'] = False
    assert focus.segment_note(chart, 50) == '甲组的准时性下滑8pt。'
    assert not focus.segment_note(chart, 101)


@pytest.mark.parametrize('sign,side,sub', [('up', '配送准时', '服务态度'), ('down', '延迟送达', '配送速度')])
def test_keep_charts_and_focus_prose(sign, side, sub):
    r = dict(row(), sign=sign)
    focus.prepare(r)
    assert len(r['drilldown_tables']) == 2 and len(r['sub_metric_items']) == 3
    assert len(r['columns']['drilldown']) == 1
    assert side in claim_review.evidence(r)['drilldown']
    assert sub in r['sub_note']


def test_wrong_direction_is_not_a_supporting_quote():
    pack = dict(metrics=[dict(q='A1', candidates=['v1'], gap=3)], voices={'v1': '物流越来越慢'})
    assert not survey_bridge.validate(pack, {'links': [dict(q='A1', v='v1', why='配送时效改善')]})


def test_offline_synthesis_and_final_summary():
    r = row()
    r.update(group_id='g1', segment_tables=[], verbatims=[])
    platform = {'platform':'Example', 'is_client': True, 'rows':[r]}
    def model(messages):
        payload = json.loads(messages[-1]['content'])
        assert '配送准时。' in payload[0]['facts']['drilldown']  # the model also sees counter-evidence
        return {'items':[{'id':0,'sentences':[dict(text='配送准时性下降，延迟送达反馈增加',
                                                   refs=['performance','drilldown'])]}]}
    stats = claim_review.process([platform], model)
    assert stats['accepted'] == stats['requests'] == 1 and stats['input_chars'] > 0
    assert stats['comparison_chars']['E'] < stats['comparison_chars']['D']
    assert focus.highlights({'platforms':[platform]}) == '物流｜配送准时性下降，延迟送达反馈增加。'
    r['filtered'] = True
    assert not focus.highlights({'platforms':[platform]})


def test_context_budget_never_drops_rows():
    records = [dict(id=i, facts={'quotes':'甲'*700,'policy':'乙'*700}) for i in range(11)]
    groups = list(focus.batches(records))
    assert list(map(len,groups)) == [3,3,3,2]
    assert sum(groups, []) == records


def test_shared_news_is_opt_in_and_market_scoped(monkeypatch,tmp_path):
    file = tmp_path / 'catalog.jsonl'
    item = dict(public=True, market='jp', published_at='2026-08-01', article_url='https://example.org/a',
                title='配送', private_notes='private', respondent='not public')
    file.write_text('\n'.join(map(json.dumps, [item, item, dict(item,market='de',article_url='https://example.org/b'),
        dict(item,public=False,article_url='https://example.org/c'), dict(item,published_at='2020-01-01',
        article_url='https://example.org/d')])), encoding='utf8')
    args = ('jp','2026-07-01','2026-09-30')
    monkeypatch.delenv('GX_PUBLIC_NEWS_JSONL', raising=False)
    assert not report_library.public_articles(*args)
    monkeypatch.setenv('GX_PUBLIC_NEWS_JSONL',str(file))
    rows = report_library.public_articles(*args)
    assert len(rows)==1 and 'private_notes' not in rows[0] and 'respondent' not in rows[0]
    report_library.merge(rows,rows.copy(),lambda a:a['article_url'])
    assert len(rows)==1


def test_incremental_window():
    day = lambda n: date(2026,8,n)
    assert report_library.uncovered(day(1),day(31),[(day(1),day(12)),(day(17),day(31))]) == (day(13),day(16))
    assert report_library.uncovered(day(1),day(31),[(day(12),day(17))]) is None


def test_docx_caption_and_table(monkeypatch):
    monkeypatch.setattr(report_feishu.time, 'sleep', lambda t: None)
    session = Mock()
    def response(data):
        reply = Mock()
        reply.json.return_value = {'code':0,'data':data}
        return reply
    def child(block):
        return response({'children':[block]})
    session.request.side_effect = [response({'document':{'document_id':'test'}}),
        child({'table':{'cells':['a','b']}}), child({}), child({'block_id':'img'}),
        response({'file_token':'test-image'}), response({})]
    png = base64.b64encode(b'\x89PNG\r\n\x1a\n').decode()
    html = f'<table><tr><td>表头</td></tr><tr><td><p><img src="data:image/png;base64,{png}" alt="低分原因"></p><p>低分原因</p></td></tr></table>'
    assert report_feishu.Publisher('test', session).publish('folder','test',html) == 'test'
    assert session.request.call_args.kwargs['json']['replace_image'] == {
        'token':'test-image','caption':{'content':'低分原因'}}


def test_docx_never_fetches_external_assets():
    session = Mock()
    with pytest.raises(ValueError):
        report_feishu.Publisher('test', session).publish('folder','title','<table><img src="https://example.org/"></table>')
    session.request.assert_not_called()


def test_feishu_route_requires_admin_and_confirmation(monkeypatch):
    import web_app as app
    monkeypatch.setenv('GX_FEISHU_ACCESS_TOKEN','test')
    monkeypatch.setenv('GX_FEISHU_FOLDER_TOKEN','folder')
    monkeypatch.setattr(app,'logged_in',lambda: True)
    monkeypatch.setattr(app,'current_user_status',lambda: 'active')
    monkeypatch.setattr(app,'load_owned_anomaly_run',lambda run_id: {'country_label':'测试'})
    publish = Mock(return_value='draft')
    monkeypatch.setattr(report_feishu.Publisher,'publish',publish)
    for role, origin, confirm, expected in [
        ('admin','https://elsewhere.example','confirmed',403),
        ('admin','http://localhost','',403),
        ('user','http://localhost','confirmed',403),
        ('admin','http://localhost','confirmed',200),
    ]:
        monkeypatch.setattr(app,'current_user_role',lambda: role)
        with app.app.test_request_context('/api/anomaly/feishu-draft',method='POST',
            json={'run_id':'offline','html':'<table></table>'},
            headers={'Origin':origin,'X-GX-Draft':confirm}):
            response = app.app.make_response(app.api_anomaly_feishu_draft())
            assert response.status_code == expected
    publish.assert_called_once()


def test_policy_scope():
    import deep_dive
    card = dict(source_tier='A',role='main',key_fact='配送调整',url='https://example.org/news',
                event_date='2026-08-01',matched_qids=['A1'])
    def select(**updates):
        return deep_dive._dated_policies(dict(items=[{'question_id':'A1'}], cards=[dict(card,**updates)]))
    assert len(select()) == 1
    assert not select(direction_match=False)
    assert not select(matched_qids=['A2'])
    assert not select(after_fieldwork=True)
    assert not select(geo_scope='other_country')


def test_coverage_only_supplements_a_single_gap(monkeypatch):
    import web_app as app
    monkeypatch.delenv('GX_PUBLIC_NEWS_JSONL', raising=False)
    tasks = [dict(article_count=24,start_date='2026-08-01',end_date='2026-08-10')]
    monkeypatch.setattr(app,'anomaly_completed_tasks',lambda market: tasks)
    options = dict(start_date='2026-08-01',end_date='2026-08-31')
    status = app.anomaly_coverage_status('japan',**options)
    assert status['need_crawl'] and status['crawl_start']=='2026-08-11'
    tasks.append(dict(article_count=20,start_date='2026-08-11',end_date='2026-08-31'))
    assert not app.anomaly_coverage_status('japan',**options)['need_crawl']


def test_period_gap_window_measures_stock_over_the_full_news_window(monkeypatch):
    # 同比新闻窗口（25Q3 对比 26Q3，调研期一个月）：抓取窗口是一整年，库存与缺口也要按一整年判断，
    # 只覆盖调研月的任务不能算“已覆盖”；调研期仍用于报告展示。
    import web_app as app
    monkeypatch.delenv('GX_PUBLIC_NEWS_JSONL', raising=False)
    monkeypatch.setattr(app,'get_country_config',lambda code:{'crawl_window_mode':'period_gap'})
    run = {'kpi_rows':[{'prev_period':'25Q3','curr_period':'26Q3'}]}
    options = dict(start_date='2026-08-01',end_date='2026-08-31')
    month_only = [dict(article_count=15,start_date='2026-08-01',end_date='2026-08-31')]
    monkeypatch.setattr(app,'anomaly_completed_tasks',lambda market:month_only)
    status = app.anomaly_coverage_status('japan',run,**options)
    assert status['crawl_start']=='2025-09-01' and status['window_mode']=='period_gap'
    assert (status['target_start'],status['target_end'])==('2026-08-01','2026-08-31')
    assert status['need_crawl'] and status['status']=='partial' and status['coverage_ratio']==0.08
    assert (status['crawl_start'],status['crawl_end'])==('2025-09-01','2026-07-31')
    full_year = [dict(article_count=60,start_date='2025-09-01',end_date='2026-08-31')]
    monkeypatch.setattr(app,'anomaly_completed_tasks',lambda market:full_year)
    done = app.anomaly_coverage_status('japan',run,**options)
    assert not done['need_crawl'] and done['status']=='covered' and done['coverage_ratio']==1.0
    # 未启用同比新闻窗口：仍按调研期判断，原有行为不变
    monkeypatch.setattr(app,'get_country_config',lambda code:{})
    monkeypatch.setattr(app,'anomaly_completed_tasks',lambda market:month_only)
    plain = app.anomaly_coverage_status('japan',run,**options)
    assert not plain['need_crawl'] and plain['coverage_ratio']==1.0 and plain['crawl_start']=='2026-07-18'
    assert plain['window_mode']=='' and (plain['window_start'],plain['window_end'])==('2026-08-01','2026-08-31')
