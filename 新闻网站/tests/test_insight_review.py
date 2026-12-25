"""Offline regression tests. Use artificial markets, reports and model counters only."""
import pytest
import insight_review as r


@pytest.fixture(autouse=True)
def private_db(tmp_path,monkeypatch):
    monkeypatch.setenv('MARKET_NEWS_DATA_DIR',str(tmp_path))


def draft():
    return [dict(platform='TTS',rich=[dict(kind='title',horizon='current',segments=[{'text':'本季度变化'}]),
        dict(kind='group',group_id='P002',horizon='current',sign='up',dimension='物流配送',
             claim='仓库启用新分拣设备，订单当日出库。',
             items=[dict(question_id='C6_1',label='配送速度快',curr_gap=2,gap=2)],
             segments=[dict(text='[+] 配送速度快(+2 pt)'),dict(text='：仓库启用新分拣设备，订单当日出库。'),
                       dict(text='公告',url='https://example.test/logistics')])])]


def study(q,code='br'):
    return dict(run_id=code+q,country_code=code,owner_key='one',last_report={
        'generated_at':'2026-10-02 11:00','platform_briefs':draft(),
        'stats':dict(research_model='reader',writing_model='writer',reuse={
            'usage':{'reader':dict(total_tokens=3000,input_tokens=2000,output_tokens=1000,requests=3)}})},
        kpi_rows=[dict(brand='TTS',curr_period=q,prev_period='25Q2',question_id='C6_1',
                       curr=4,prev=2,gap=2,label='配送速度快')])


def test_export_history_keeps_only_personal_groups_and_ignores_old_drafts():
    report = study("26Q2")
    other = study("26Q3")
    import json
    with r.database("one") as (db,uid):
        names = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        assert not {"reviews","baselines"} & names
        db.execute("""CREATE TABLE reviews(owner,run,stamp,stage,stamp_time,market,period,facts)""")
        facts=json.dumps(r.from_briefs(draft()))
        fields=(uid,report["run_id"],report["last_report"]["generated_at"],"初稿","2026-07-01",r.market(report),"26Q2",facts)
        db.execute("INSERT INTO reviews VALUES(?,?,?,?,?,?,?,?)",fields)
    assert not r.timeline("one",other)
    with r.database("one") as (db,uid):
        db.execute("UPDATE reviews SET stage='导出'")
    assert len(r.timeline("one",other))==1
    assert not r.timeline("two",other)
    changed=draft()
    changed[0]["rich"][1]["claim"]="本季度物流网络扩建，增加揽收频次。"
    r.remember_export("one",report,changed)
    item,=r.timeline("one",other)
    assert item["claim"] == changed[0]["rich"][1]["claim"]
    with r.database("one") as (db,uid):
        assert db.execute("SELECT COUNT(*) FROM reviews").fetchone()[0]==1
        assert db.execute("SELECT COUNT(*) FROM export_history").fetchone()[0]==1
    r.withdraw("one",report["run_id"])
    assert not r.timeline("one",other)


def test_mixed_sign_and_qualifier():
    metrics=r.metrics('[+] MX做平行：配送(本期下降-2pt，双期+3pt)')
    assert not metrics
    f=r.fact('TTS',False,'group','Total','[-] MX做平行：直播商品(有图片) (-2pt)、短视频(-3pt)：待核对',[])
    assert [m['number'] for m in f['metrics']]==[-2,-3]
    assert f['metrics'][0]['label']=='直播商品'
    f=r.fact('TTS',True,'group','Total','[+] 配送快（本期下降-2pt，双期增长+3pt）：平台新增仓库',[])
    assert f['metrics'][0]['recent']==-2 and f['metrics'][0]['number']==3


def test_followups_no_future_no_leak_no_assumed_end():
    base=study('26Q2')
    latter=study('26Q3')
    assert not r.timeline('one',latter)
    r.remember_export('one',base,draft())
    assert not r.timeline('two',latter)
    assert not r.timeline('one',study('26Q1'))
    assert not r.timeline('one',study('26Q3','mx'))
    event,=r.timeline('one',latter)
    assert event['period']=='26Q2' and '引用重合' in event['hint'] and not event['state']
    changed=draft()
    changed[0]['rich'][1]['claim']='线路临时关闭，货物分流到其他快递公司。'
    changed[0]['rich'][1]['segments'][-1]['url']='https://example.test/new'
    old,new=r.timeline('one',latter,changed)
    assert old['hint']=='未见本期依据' and new['hint']=='本期新线索'
    with pytest.raises(ValueError):
        r.set_state('two',latter,event['ref'],'持续','a')
    r.set_state('one',latter,event['ref'],'已结束','通知已撤销')
    assert r.timeline('one',latter)[0]['note']=='通知已撤销'
    r.withdraw('one',base['run_id'],base['last_report']['generated_at'])
    assert not r.timeline('one',latter)


def test_prices_manual_only():
    run=study('26Q3')
    assert r.usage_prices('one',run)[0]['estimate'] is None
    unit=dict(currency='CNY',model='reader',input=3,output=6)
    assert r.set_price('one',run,unit)[0]['estimate']==.012
    assert r.usage_prices('two',run)[0]['estimate'] is None
    for bad in [dict(input=-10),dict(output='nan'),dict(currency='abc'),dict(model='unknown')]:
        with pytest.raises(ValueError):
            r.set_price('one',run,{**unit,**bad})
