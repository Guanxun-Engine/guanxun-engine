from pathlib import Path
import openpyxl
import pytest
import insight_sources as sources
import kpi_anomaly as kpi
from test_nps_attribution_flow import _run


def test_three_quarters_matrix_coordinates(tmp_path):
    run=_run(tmp_path)
    run.update(upload_path=str(tmp_path/'metrics.xlsx'),source_filename='BR 春季.xlsx')
    run['input_sources']=sources.source_files(run)
    row=next(x for x in run['kpi_rows'] if x['brand']=='TikTok Shop' and x['question_id']=='NPS')
    assert {k:d['cell'] for k,d in row['locations'].items()}==dict(prev='G5',curr='H5',baseline='F5')
    assert sources.trace(row,run,True)['delta']==4.6
    assert sources.trace(row,run)['delta']==2.2
    p=sources.preview(run,'current','看数','G5',tmp_path)
    assert p['cells']['G5']['value']==32.4 and p['cells']['H5']['value']==34.6 and not p['warnings']
    assert 'A1' not in p['cells']
    with pytest.raises(ValueError):sources.preview(run,'current','看数','A1',tmp_path)
    with pytest.raises(ValueError):sources.preview(run,'previous','看数','G5',tmp_path)
    assert kpi.records_from_kpi_rows([row])[0].locations==row['locations']
    with (tmp_path/'metrics.xlsx').open('ab') as modified:modified.write(b'different')
    assert sources.changed_inputs(run,tmp_path)[0][0]=='error'


@pytest.mark.parametrize('header,body,points',[
    ('brand,qid,label,上期,本期','Amazon,C6_1,配送,30,31',('D3','E3')),
    ('brand,qid,label,25Q4,26Q2,26Q3','Amazon,C6_1,配送,29,30,31',('E3','F3')),
    ('brand,qid,label,period,value','Amazon,C6_1,配送,26Q2,30\nAmazon,C6_1,配送,26Q3,31',('E3','E4'))])
def test_csv_with_title_row(header,body,points,tmp_path):
    p=tmp_path/'input.csv'
    p.write_text('模拟报告\n'+header+'\n'+body+'\n',encoding='utf-8-sig')
    run=kpi.analyze_kpi_file(p).to_dict()
    row=run['kpi_rows'][0]
    assert tuple(row['locations'][k]['cell'] for k in ('prev','curr'))==points
    assert row['locations']['curr']['sheet']=='CSV'
    assert row['gap']==1


def test_pair_keeps_two_files_apart(tmp_path):
    from test_anomaly import _save_sheets,_lookup_rows
    paths=[]
    for i,period in enumerate(('26Q2','26Q3')):
        vals={'Amazon':{'N':[500,500],'NPS':[29,30+i],'C6_1':[49,50+i]}}
        rows=_lookup_rows(['25Q4',period],['Amazon'],values=vals)
        paths.append(_save_sheets(tmp_path/f'{period}.xlsx',[(f'看数 {period}',rows)]))
    report=kpi.analyze_kpi_file(paths[1],prev_path=paths[0]).to_dict()
    refs=report['kpi_rows'][0]['locations']
    assert refs['curr']['sheet']!=refs['prev']['sheet']
    assert refs['curr']['book']=='current' and refs['prev']['book']=='previous'
