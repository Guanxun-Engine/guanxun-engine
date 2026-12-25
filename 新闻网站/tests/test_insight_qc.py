from copy import deepcopy
from datetime import date
from openpyxl import load_workbook
import pytest

from tests.test_nps_attribution_flow import _run
import anomaly_report as report
import insight_qc as qc


@pytest.fixture()
def sample(tmp_path, monkeypatch):
    monkeypatch.setattr(report, 'ANOMALY_REPORT_OUTPUT_DIR', tmp_path)
    run = _run(tmp_path)
    run.update(run_id='qa', source_filename='test.xlsx', country_code='br', survey_only=True,
               field_start='2026-07-01', field_end='2026-09-30')
    result = report.generate_anomaly_report([],run,country_code='br',api_settings={},hydrate_article_body=False)
    run['last_report']={'platform_briefs':result.platform_briefs,'generated_at':'2026-10-01 12:10:55'}
    run['last_report_json']=str(result.json_output_path)
    return run,deepcopy(result.platform_briefs)


def one(briefs, kind):
    return next(s for b in briefs if b['platform']=='TikTok Shop' for s in b['rich'] if s['kind']==kind)


def codes(run,briefs):
    return {i['code'] for i in qc.check(run,briefs)['issues'] if i['level']=='error'}


def test_directions_and_delta(sample):
    run, briefs = sample
    checks = qc.check(run, briefs)
    assert not checks['errors'], checks['issues']
    assert checks['counts']['nps']==4
    one(briefs,'headline')['segments']=[{'text':'NPS 本期下降 +1.2pt'}]
    one(briefs,'group')['sign']='up'
    assert {'nps_direction','nps_value','mark'}<=codes(run,briefs)
    row = next(r for r in run['kpi_rows'] if r['brand']=='TikTok Shop' and r['question_id']=='NPS')
    row['gap']=2.4
    assert 'nps_gap' in codes(run,briefs)


def test_bad_claim_sign_and_hidden_wrong_item(sample):
    run, briefs = sample
    group=one(briefs,'group')
    group['segments']=[dict(text='[-] 配送速度快（-2 pt）'),dict(text='：配送速度下降+2.3pt')]
    group['items'][0]['gap']=800
    assert {'item_change','claim_direction'}<=codes(run,briefs)


def test_evidence_timing_requires_original(sample):
    run, briefs = sample
    url='https://example.test/test?a=12&b=5'
    group=one(briefs,'group')
    group['segments'].append(dict(text='媒体',url=url))
    group['evidence_status']='direct'
    card=dict(url=url,role='main',citation_status='located',published_date='2026-10-01')
    old=one(run['last_report']['platform_briefs'],'group')
    old.update(cards=[card],evidence_status='direct')
    group['cards']=[dict(card,published_date='2026-08-09')]
    check=qc.check(run,briefs)
    line=next(c for c in check['lines'] if c['references'])
    assert line['grade']=='context'
    assert line['references'][0]['timing']['label']=='访问期后'
    card['event_date']='2026-08-30'
    assert qc.timing(card,date(2026,7,1),date(2026,9,30))['label']=='访问期内'
    second=qc.check(run,briefs)
    assert 'publication_date' in {i['code'] for i in second['issues']}
    assert next(c for c in second['lines'] if c['references'])['references'][0]['timing']['publication_label']=='访问期后'
    group['_needs_review']=True
    assert next(c for c in qc.check(run,briefs)['lines'] if c['references'])['grade']=='indirect'
    card['role']='contradict'
    assert qc.check(run,briefs)['counts']['conflict']==1
    group['segments'].append(dict(text='媒体',url='javascript:1'))
    assert 'invalid_link' in codes(run,briefs)


def test_manual_exact_metric_and_unmatched_sign(sample):
    run,briefs=sample
    row=next(r for r in run['kpi_rows'] if r['brand']=='TikTok Shop' and r['question_id']=='C6_1')
    line=dict(kind='group',added=True,horizon='current',sign='up',_line_key='extra',
              segments=[dict(text='[+] '+row['label']+'(+5pt)'),dict(text='：还有待核实')])
    block=next(b for b in briefs if b['platform']=='TikTok Shop')
    block['rich'].append(line)
    checked=qc.check(run,briefs)
    assert next(c for c in checked['lines'] if c['key']=='extra')['trace'][0]['qid']=='C6_1'
    assert {'mark','visible_number'}<=codes(run,briefs)
    line.update(sign='down',segments=[dict(text='[-] C6_1(下降2 pt)'),dict(text='：仍待核实')])
    assert not codes(run,briefs)
    line['segments'][0]['text']='[-] 新增指标(+4pt)'
    assert 'manual_mark' in codes(run,briefs)


def test_export_with_link_and_file_tampering(sample):
    run, briefs=sample
    group=one(briefs,'group')
    group['segments'].append(dict(text='媒体',url='https://example.test/test?a=12&b=5',style='link'))
    stamp=run['last_report']['generated_at']
    word,xl=report.export_edited_report(run,briefs,'本期小结',version_stamp=stamp)
    import zipfile
    with zipfile.ZipFile(qc.compact_verified(word.read_bytes())) as compact:
        xml=compact.read('word/document.xml').decode()
        assert '本期小结' in xml and '数据来源' not in xml
        assert '<w:tblHeader' in xml and '<w:keepLines' in xml
        assert b'<Relationships xmlns=' in compact.read('word/_rels/document.xml.rels')
        assert 'https://example.test/test?a=12&amp;b=5' in compact.read('word/_rels/document.xml.rels').decode()
    assert run['_verified_documents']['links']==1
    assert run['_verified_documents']['platforms']==2
    hashes=run['_verified_documents']['sha256']
    assert report.export_edited_report(run,briefs,'下期小结',version_stamp=stamp)[0]==word
    assert run['_verified_documents']['sha256']['excel']!=hashes['excel']
    report.export_edited_report(run,briefs,'本期小结',version_stamp=stamp)
    wb=load_workbook(xl)
    wb['平台归因']['B4']='NPS +9 pt'
    wb.save(xl)
    wb.close()
    with pytest.raises(ValueError,match='Excel'):
        qc.verify_files(word,xl,[dict(briefs=briefs,summary='本期小结')])
