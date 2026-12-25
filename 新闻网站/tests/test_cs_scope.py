"""Multi-CS regression tests. Never read real accounts or run any model request."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json
import time

import pytest
from test_projects import team, group, seed, publish, base
import web_app as w
import account_scope
import article_browser
import db_store
import web_settings
import project_library


def test_cookie_login_and_stale_tab(team,monkeypatch):
    clients,ids=team
    monkeypatch.setenv("MARKET_NEWS_WEB_LOGIN","1")
    fresh=w.app.test_client()
    assert fresh.get("/setup-admin").status_code==403
    assert fresh.post("/api/auth/email-code").status_code==403
    response=fresh.post("/login",data={"username":"editor","password":"fixture-pass","next":"https://example.test"})
    assert response.status_code==302 and response.location=="/"
    assert "HttpOnly" in response.headers.get("Set-Cookie","")
    assert fresh.get("/api/auth/me").json["session_id"]==""
    assert fresh.get("/?auth_session=stale").location=="/"
    assert fresh.get("/api/anomaly/projects?auth_session=stale").status_code==401
    assert fresh.post("/setup-admin",data={"username":"fake","password":"fixture-pass"}).status_code==403
    assert fresh.get("/api/anomaly/projects",headers={"X-Workspace-Account":ids["writer"]}).status_code==409
    assert fresh.get("/api/anomaly/projects",headers={"X-Workspace-Account":ids["editor"]}).status_code==200
    assert clients["manager"].post("/api/system/projects",headers={"Origin":"https://example.test"},json={}).status_code==403
    assert clients["manager"].post("/setup-admin",data=dict(username="new_c",password="fixture-pass")).status_code==302
    assert clients["manager"].get("/api/auth/me").json["username"]=="manager"
    fresh.get("/logout")
    assert fresh.get("/api/anomaly/projects").status_code==401


def test_scoped_stars_and_downloads(team,tmp_path,monkeypatch):
    clients,ids=team
    w1,w2=clients["writer"],clients["editor"]
    monkeypatch.setattr(w,'ARTICLE_STAR_STORE_PATH',tmp_path/'legacy.json')
    monkeypatch.setattr(w,'NEWS_SUMMARY_OUTPUT_DIR',tmp_path)
    monkeypatch.setattr(w,'BRIEFING_TABLE_OUTPUT_DIR',tmp_path)
    def star(who,article_id,starred=True):
        return who.post("/api/article-stars",json={"article_id":article_id,"starred":starred}).json["starred_count"]
    assert star(w1,"a")==1
    assert star(w2,"b")==1
    assert star(w2,"a",False)==1
    assert star(w1,"c")==2
    assert star(w2,"b",False)==0
    assert len(db_store.load_star_store())==2
    task="own-only"
    for kind,name in (('briefing-table','briefing_table_japan_a.xlsx'),('news-summary','news_summary_japan_b.docx')):
        p=tmp_path/name
        p.write_bytes(b"private-export")
        account_scope.register_exports("writer",p,task=task)
        path=f"/api/articles/{kind}/download/{name}"
        assert w2.get(path).status_code==404
        assert w2.get(path+"?task_id="+task).status_code==404
        assert w1.get(path+"?task_id=other").status_code==404
        with w1.get(path+"?task_id="+task) as rsp:
            assert rsp.status_code==200 and rsp.data==b"private-export"
    txt=tmp_path/'no-convert.txt'
    txt.write_text("private","utf8")
    account_scope.register_exports("writer",txt)
    assert w2.get("/api/articles/news-summary/download/no-convert.xlsx").status_code==404
    assert not txt.with_suffix(".docx").exists()


def test_jobs_and_sqlite_sources(team,tmp_path,monkeypatch):
    clients,ids=team
    one,other=clients["writer"],clients["editor"]
    now=time.time()
    for name in ('writer','editor'):
        task=name+"-task"
        meta=dict(country_code="japan",country_label="日本",owner_key=name,task_id=task,generated_at="2026-12-01")
        out=tmp_path/(name+"_run")
        out.mkdir()
        (out/"metadata.json").write_text(json.dumps(meta),"utf8")
        db_store.save_run(out,meta,[],[{"article_url":f"https://example.test/{name}","title":name,"platform":"Amazon"}])
        db_store.save_web_job(dict(job_id=task,status="running",stage="crawl",owner_key=name,task_kind="news",
            country_code="japan",created_at=now,started_at=now,form_state={"survey_api_key":"private-1"},
            result={"argv":["--survey-api-key","private-2"]},argv=["--api-key=private-3"]))
        assert "private-" not in json.dumps(db_store.load_web_job(task))
    assert w.completed_job_article_source("japan",now,"writer",task_id="editor-task")==("",0)
    assert w.completed_job_article_source("japan",now,"writer",task_id="writer-task")==("db:writer_run:after",1)
    assert other.get("/api/jobs/writer-task").status_code==404
    assert other.post("/api/jobs/writer-task/cancel").status_code==404
    assert other.post("/api/tasks/delete",data={"id":"writer-task","kind":"job"}).status_code==404
    assert db_store.load_web_job("writer-task")["status"]=="running"
    obj=one.get("/api/jobs/writer-task")
    assert obj.status_code==200 and b'private-' not in obj.data
    data=one.get("/api/article-sources?country_code=japan")
    assert data.status_code==200 and b'writer_run' in data.data and b'editor_run' not in data.data
    for kind in ("briefing-table","news-summary"):
        assert other.post("/api/articles/"+kind,data={"article_source":"db:writer_run:after"}).status_code==404
    with w.app.test_request_context("/"):
        account_scope.bind("editor",False,ids["editor"])
        assert not article_browser.load_article_rows_from_db_source('db:writer_run:after')[0]
        assert article_browser.resolve_article_csv_path(str(tmp_path/"writer_run"/"metadata.json")).exists() is False
    manual,_=db_store.save_manual_article("writer_run","japan",{"title":"private","article_url":"https://example.test/a"})
    assert db_store.manual_article_run_id(manual)=="writer_run"
    with pytest.raises(ValueError):
        db_store.save_manual_article("editor_run","japan",{"title":"edited"},manual_article_id=manual)


def test_account_deletion_withdraws_shares_and_reuse_is_blocked(team):
    clients,ids=team
    project=group(team)
    assert publish(clients['writer'],project,seed()).json['count']==1
    assert clients['manager'].post("/api/system/users/delete",data=dict(username="manager")).status_code!=200
    assert clients['manager'].post("/api/system/users/delete",data=dict(username="writer")).status_code==200
    assert clients['editor'].get(base(project)+"/excerpts").json["count"]==0
    assert clients['writer'].get('/api/anomaly/projects').status_code!=200
    with pytest.raises(ValueError):
        w.save_user_account('WRITER','fixture-pass')


def test_task_context_and_settings(team):
    def execute(name):
        with account_scope.worker(name,name+'-job') as job:
            time.sleep(.02)
            assert account_scope.owner_filter()==name
            assert account_scope.identity() is job
            return job["task_id"]
    with ThreadPoolExecutor(2) as pool:
        assert list(pool.map(execute,('writer','editor')))==['writer-job','editor-job']
    assert account_scope.identity()=={}
    a = web_settings.read_app_settings()
    b = web_settings.read_app_settings()
    a.setdefault('user_options',{}).setdefault("writer",{})["market"]="br"
    b.setdefault('user_options',{}).setdefault("editor",{})["market"]="jp"
    web_settings.write_app_settings(a)
    web_settings.write_app_settings(b)
    assert web_settings.read_app_settings()['user_options']=={'writer':{'market':'br'},'editor':{'market':'jp'}}


def test_two_browser_jobs_finish_with_zero_and_distinct_batches(team,tmp_path,monkeypatch):
    from test_worker_process import isolated_command
    from threading import Event
    clients,_=team
    argv=isolated_command(tmp_path)
    # The child and web interpreter must refer to the same database.
    monkeypatch.setattr(w.db_store,'DEFAULT_DB_PATH',tmp_path/"news_crawler.db")
    monkeypatch.setenv("MARKET_NEWS_ENABLE_GOOGLE_TRANSLATE_FALLBACK","0")
    monkeypatch.setenv("MARKET_NEWS_WEB_LOGIN","1")
    def plan(form):
        owner=account_scope.owner_filter()
        assert owner in ("writer","editor")
        return list(argv),dict(news_sides=["media"],news_platforms_text="Amazon",country_code="japan",
                               task_name="isolated "+owner,skip_export_prebuild=owner=="editor"),{}
    monkeypatch.setattr(w,'build_news_crawler_argv',plan)
    monkeypatch.setattr(w,'persist_app_settings',lambda **kw:None)
    monkeypatch.setattr(w,'assert_token_daily_limit_available',lambda *a:None)
    monkeypatch.setattr(w,'estimate_news_site_counts',lambda *a:(0,0,0,1))
    monkeypatch.setattr(w,'build_news_timing_profile',lambda *a:dict(total_seconds=5))
    monkeypatch.setattr(w,'append_job_timing_history',lambda *a:None)
    monkeypatch.setattr(w,'record_job_token_usage',lambda *a:None)
    monkeypatch.setattr(w,'notify_job_completion',lambda **kw:None)
    done={k:Event() for k in ("writer","editor")}
    monkeypatch.setattr(w,'remember_view_state',lambda **kw:done[kw["owner_key"]].set())
    def submit(owner):
        reply=clients[owner].post('/api/run/news-crawler',data=dict(country_code='japan',task_name="isolated "+owner))
        assert reply.status_code==200
        return reply.json['job_id']
    with ThreadPoolExecutor(max_workers=2) as pool:
        ids=dict(zip(done,pool.map(submit,done)))
    assert len(set(ids.values()))==2
    for owner,job in ids.items():
        for _ in range(250):
            if done[owner].wait(.15) or (w.load_persisted_job(job) or {}).get('status')=="failed":
                break
        result=clients[owner].get('/api/jobs/'+job)
        assert result.status_code==200
        data=result.json
        assert data['status']=="completed",data.get('failure_reason')
        assert data['empty_selection'] and data["progress_percent"]==100
        assert data["acquisition"]["selected"]==0 and data["acquisition_note"]
        assert data["article_source"].startswith('db:') and job[:12] in data['article_source']
        assert clients["outside"].get('/api/jobs/'+job).status_code==404
        assert done[owner].is_set()


def test_crawl_status_cache_uses_only_local_observations(team,tmp_path,monkeypatch):
    folder=tmp_path/"outputs"/"batch"
    folder.mkdir(parents=True)
    report=dict(owner_key="writer",task_id="abc",output_path=str(folder))
    (folder/"metadata.json").write_text(json.dumps(report),"utf8")
    rows=[dict(source_url="https://news.example.org/",status="ok",http_status=200,note="excluded user note"),
          dict(source_url="https://two.example.org/",status="http_error",http_status=429),
          dict(source_url="https://third.example.org/?term=user-query",status="ok",http_status=200)]
    (folder/"sources.json").write_text(json.dumps(rows),"utf8")
    monkeypatch.setattr(w,'country_path',lambda c,k:tmp_path/k)
    monkeypatch.setattr(w.source_manager,"inspect_source_capabilities",lambda *a:pytest.fail("Duplicate request"))
    assert w.refresh_source_capability_cache_for_news(dict(report,owner_key="outside"),"japan")==0
    assert w.refresh_source_capability_cache_for_news(report,"japan")==2
    data=w.source_manager.read_capability_cache(str(tmp_path/"source_capability_cache_path"))
    assert sorted(item["status"] for item in data.values())==["public","rate_limited"]
    assert "user-query" not in str(data) and "excluded user note" not in str(data)
