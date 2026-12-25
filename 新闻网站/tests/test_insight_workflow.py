"""Integration test for owner boundaries, stored drafts, checks and local file downloads."""
from copy import deepcopy
from io import BytesIO
from pathlib import Path
import json
import sqlite3
import time

import pytest
from tests.test_projects import team
import db_store
import web_app as web
import insight_review as review


@pytest.fixture
def work(team,monkeypatch,tmp_path):
    monkeypatch.setattr(web,"ANOMALY_UPLOAD_DIR",tmp_path/"input")
    monkeypatch.setattr(web.anomaly_report_utils,"ANOMALY_REPORT_OUTPUT_DIR",tmp_path/"out")
    clients,ids=team
    return clients


def create(job, market="br"):
    text=("brand,qid,label,25Q4,26Q2,26Q3,CS反馈\nTTS,C6_1,配送速度快,35,45,42,需解释\n"
          "TTS,C4_1,运费优惠,45,46,46.1,需解释\nTTS,NPS,NPS,31,34,35,\n")
    data=job.post("/api/anomaly/analyze",data=dict(country_code=market,
            kpi_file=(BytesIO(text.encode('utf8')),market.upper()+" 26Q3.csv")))
    assert data.json["ok"],data.json.get('error')
    rid=data.json["run"]["run_id"]
    body=dict(run_id=rid,article_source="__survey_only__",
              focus_ids=json.dumps([o["id"] for o in data.json["run"]["focus_options"]
                                    if o['horizon']=="current" and o["is_cs"]]))
    result=job.post("/api/anomaly/report",data=body)
    assert result.json['ok'],result.json.get('error')
    return dict(run_id=rid,report_generated_at=result.json["generated_at"],
                platform_briefs=result.json["platform_briefs"],platform_summary="")


def test_disallowed_unowned_archive_edited_and_roundtrip(work):
    c,o=work['writer'],work['editor']
    valid=create(c)
    rid=valid["run_id"]
    checks=c.post("/api/anomaly/qc",json=valid)
    assert checks.status_code==200 and checks.json['qc']['errors']==0, checks.json.get('error')
    assert set(checks.json) == {"ok", "qc"}
    assert all(rule.rule != "/api/anomaly/benchmark" for rule in web.app.url_map.iter_rules())
    assert c.post("/api/anomaly/price",json={"run_id":rid}).json["prices"] == []
    line=next(l for l in checks.json["qc"]["lines"] if not l["long"] and l["trace"] and l["trace"][0]['qid']=='NPS')
    pt=line["trace"][0]["pair"][-1]
    ref=dict(run_id=rid,book=pt["book"],sheet=pt["sheet"],cell=pt["cell"])
    assert c.post('/api/anomaly/source-cell',json=ref).json['grid']['cells'][ref['cell']]['value']==35
    for bad in [dict(cell="Z88"),dict(sheet="../input/b.xlsx"),dict(book="D:/file"),dict(cell="A-1")]:
        assert c.post('/api/anomaly/source-cell',json={**ref,**bad}).status_code==400
    for endpoint in ('qc','source-cell','price','export-edited','follow-up'):
        assert o.post('/api/anomaly/'+endpoint,json=valid).status_code in (400,403,404)
    assert c.post('/api/anomaly/benchmark',json=valid).status_code in (404,405)
    modified=deepcopy(valid)
    header=next(x for x in modified["platform_briefs"][0]['rich'] if x['kind']=="headline")
    header.update(_line_key="0-1",segments=[dict(text="NPS 本期下降-8pt")])
    assert c.post('/api/anomaly/qc',json=modified).json['qc']['errors']>0
    failed=c.post('/api/anomaly/export-edited',json=modified)
    assert failed.status_code==422
    assert next(it for it in failed.json['qc']['issues'] if it['level']=='error')['key']=="0-1"
    accepted=c.post('/api/anomaly/export-edited',json=valid)
    assert accepted.status_code==200,accepted.json.get('error')
    docurl=accepted.json["word_download_url"]
    digest=accepted.json["verified_documents"]["sha256"]["word"]
    src=c.get(docurl+'?verified='+digest)
    assert src.status_code==200 and src.data.startswith(b"PK")
    assert o.get(docurl+'?verified='+digest).status_code==403
    assert c.get(docurl+'?verified='+'0'*64).status_code==409
    loaded=c.post("/api/anomaly/benchmark",data=dict(run_id=rid,reference=(BytesIO(src.data),"BR26Q3.docx")))
    assert loaded.status_code in (404,405),loaded.json
    c.post("/api/anomaly/report",data=dict(run_id=rid,article_source="__survey_only__"))
    archive=c.post('/api/anomaly/qc',json=valid)
    assert archive.json['qc']['fingerprint']==checks.json['qc']['fingerprint']
    assert c.post('/api/anomaly/qc',json=dict(valid,report_generated_at='missing')).status_code==400
    file=Path(web.anomaly_report_utils.load_run(rid)['upload_path'])
    file.write_bytes(file.read_bytes()+b'\n')
    assert c.post('/api/anomaly/export-edited',json=valid).status_code==422


def test_prefs_survive_new_session_but_stay_separate(work):
    first,second=work["writer"],work["editor"]
    first.get("/?country_code=japan")
    second.get("/?country_code=france")
    web.USER_WEB_VIEW_STATES.clear()
    for client,code in [(first,'japan'),(second,'france')]:
        with client:
            page=client.get("/")
            assert page.status_code==200
            assert web.current_view_state()["country_code"]==code
            assert web.read_last_country_code()==code


def test_events_old_store_limited_to_article_in_same_run(work,tmp_path):
    for name in ["writer","editor","private"]:
        meta=dict(country_code="japan",country_label="日本",generated_at="2026-10-01")
        if name!="private":meta["owner_key"]=name
        out=tmp_path/name
        out.mkdir()
        public=dict(article_url="https://example.test/"+name,title=name+" event",
                    platform_label="Amazon",published_at="2026-09-02")
        db_store.save_run(out,meta,[],[public])
    with db_store.connect() as db:
        db.execute("CREATE TABLE event_articles (event_id TEXT, raw_json TEXT)")
        db.execute("CREATE TABLE event_run_members (event_id TEXT, run_id TEXT)")
        db.execute("INSERT INTO event_run_members VALUES ('unowned', 'private')")
        db.execute("INSERT INTO event_articles VALUES ('unowned',?)",(json.dumps(dict(public,title="no pooled text")),))
    run=dict(run_id="r",country_code="japan",owner_key="writer",kpi_rows=[
        dict(curr_period="26Q4",prev_period="26Q3",brand="Amazon")])
    lead,=review.timeline("writer",run,account='writer')
    assert lead["claim"]=="writer event"
    own,=review.timeline("editor",run,account='editor')
    assert own["claim"]=="editor event"
    assert not review.timeline("unrelated",run,account="unrelated")
    historic,=review.timeline("manager",run,account="manager",admin=True)
    assert historic['lead'] and historic['claim']=="private event"
    import runtime_paths
    folder=runtime_paths.outputs_dir()/'private'
    folder.mkdir(exist_ok=True,parents=True)
    with db_store.connect() as db:
        db.execute("UPDATE runs SET output_dir=? WHERE run_id='private'",(str(folder),))
    (folder/'metadata.json').write_text(json.dumps(dict(owner_username="outside")),encoding="utf-8-sig")
    assert not review.timeline("manager",run,account="manager",admin=True)
    assert review.timeline("outside",run,account="outside")[0]["claim"]=="private event"
    (folder/'metadata.json').write_text("[]",encoding="utf8")
    assert not review.timeline("manager",run,account="manager",admin=True)
    review.set_state("writer",run,lead["ref"],"持续","新季度仍在执行",account='writer')
    assert review.timeline("writer",run,account="writer")[0]['state']=="持续"
    assert not review.timeline("editor",run,account="editor")[0]['state']


def test_task_list_only_own_config(work):
    for i,name in enumerate(("writer","editor")):
        t=time.time()-800+i
        db_store.save_web_job(dict(job_id=name+"-job",task_kind="news",owner_key=name,
            country_code="japan",created_at=t,started_at=t,finished_at=t+40,progress_percent=100,
            status="completed",stage="finished",form_state={
                "task_name":"study-"+name,"days":"7","news_platforms_text":"Amazon",
                "country_code":"japan","survey_api_key":"do-not-store-this"}))
    with work["writer"] as client:
        page=client.get('/')
        assert page.status_code==200
        assert b"do-not-store-this" not in page.data and b"editor-job" not in page.data
        own=web.build_user_home_state('japan')['task_table_rows']
        assert len(own)==1 and own[0]['task_id']=='writer-job'
        assert 'Amazon' in own[0]['copy_config']['platforms']


def test_private_preview_no_inference_and_reuse_on_next_run(work,monkeypatch):
    client=work['writer']
    baseline=create(client)
    report=web.anomaly_report_utils
    calls=[]
    def model(messages):
        payload=json.loads(messages[-1]["content"])
        if 'articles' in payload:
            calls.append('match')
            return {'items':[dict(article_id=a['article_id'],key_fact='巴西配送中心',matches=[])
                             for a in payload['articles']]}
        calls.append('write')
        return {}
    article=dict(platform_label="TikTok Shop",title="TikTok Shop abre centro de distribuição no Brasil",
                 published_at="2026-07-15",article_url="https://example.test/delivery",source_name="Exame",
                 content_access="body",article_body_excerpt="A TikTok Shop inicia entregas no Brasil com um novo centro de distribuição.")
    monkeypatch.setattr(web,"anomaly_completed_tasks",lambda *a,**k:[dict(article_source='news-1')])
    monkeypatch.setattr(web,"load_anomaly_task_rows",lambda *a,**k:[dict(article)])
    monkeypatch.setattr(web,"_resolved_anomaly_api_settings",lambda *a,**k:dict(survey_api_model="mini"))
    monkeypatch.setattr(report,"_api_callers_from_settings",lambda *a,**k:(model,model,False))
    monkeypatch.setattr(report.news_summary,"filter_summary_country_relevant_rows",lambda rows,*a,**k:rows)
    form=dict(run_id=baseline['run_id'],article_source="__auto__",field_start="2026-07-01",field_end="2026-09-30")
    def preview():
        result=client.post('/api/anomaly/reuse-preview',data=form)
        assert result.status_code==200,result.json
        return result.json['preview']
    assert preview()['new']==1 and not calls
    assert web.anomaly_report_utils.load_run(baseline['run_id'])['last_report']['generated_at']==baseline['report_generated_at']
    assert work['editor'].post('/api/anomaly/reuse-preview',data=form).status_code in (400,403,404)
    result=client.post('/api/anomaly/report',data=form)
    assert result.status_code==200,result.json.get('error')
    assert result.json['stats']['reuse_preview']['new']==1
    n=len(calls)
    assert preview()['reused']==1 and len(calls)==n
    assert client.post('/api/anomaly/report',data=form).json['stats']['reuse_preview']['reused']==1
    assert calls.count('match')==1
    article['article_body_excerpt']+=' Novo serviço de logística.'
    assert preview()['new']==1 and calls.count('match')==1


def test_merge_detects_edition_changed_source_and_wrong_owner(work):
    c=work['writer']
    one=create(c)
    two=create(c,'mx')
    ids=[one['run_id'],two['run_id']]
    url='/api/anomaly/export-merged'
    assert work['editor'].post(url,json=dict(run_ids=ids)).status_code in (400,403,404)
    stale=dict(run_ids=ids,edits={ids[1]:dict(report_generated_at='missing')})
    assert c.post(url,json=stale).status_code==409
    merged=c.post(url,json=dict(run_ids=ids))
    assert merged.status_code==200,merged.json.get("error")
    for k in ('word_download_url','excel_download_url'):
        assert c.get(merged.json[k]).data.startswith(b'PK')
        assert work['editor'].get(merged.json[k]).status_code==403
    assert c.get(merged.json['word_download_url']+'?compact=1').status_code==400
    file=Path(web.anomaly_report_utils.load_run(ids[1])['upload_path'])
    file.write_bytes(file.read_bytes()+b'\n')
    assert c.post(url,json=dict(run_ids=ids)).status_code==422
