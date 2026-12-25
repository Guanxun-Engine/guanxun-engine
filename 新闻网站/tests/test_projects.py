"""Exercises sharing with independent browser sessions and synthetic reports only."""
import json
from concurrent.futures import ThreadPoolExecutor

import pytest

import web_app as w
import project_library as lib
import case_library


@pytest.fixture
def team(tmp_path, monkeypatch):
    monkeypatch.setenv("MARKET_NEWS_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(w, "APP_SETTINGS_PATH", tmp_path / "cs_settings.json")
    monkeypatch.setattr(w, "APP_SECRET_PATH", tmp_path / "cs_secret.key")
    monkeypatch.setattr(w.db_store, "DEFAULT_DB_PATH", tmp_path / "news.db")
    monkeypatch.setattr(w.anomaly_report_utils, "ANOMALY_RUN_DIR", tmp_path / "reports")
    monkeypatch.setattr(w, "PASSWORD_HASH_ITERATIONS", 800)
    monkeypatch.setattr(w, "USER_WEB_VIEW_STATES", {})
    monkeypatch.setattr(w, "AUTH_BROWSER_SESSIONS", {})
    monkeypatch.setattr(w.web_settings_utils, "APP_SETTINGS_PATH", w.APP_SETTINGS_PATH)
    monkeypatch.setattr(w.web_settings_utils, "APP_SECRET_PATH", w.APP_SECRET_PATH)
    monkeypatch.setattr(w, "JOB_STORE", {})
    monkeypatch.setitem(w.app.config, "TESTING", True)
    accounts = [w.build_user_account(name,"fixture-pass") for name in ("manager","writer","editor","outside")]
    accounts[0]["role"] = "admin"
    accounts[3]["role"] = "power_user"
    w.write_app_settings({"auth":{"users":accounts}})
    clients, ids = {}, {}
    for a in accounts:
        user = a["username"]
        client = w.app.test_client()
        assert client.post("/login",data=dict(username=user,password="fixture-pass")).status_code == 302
        clients[user] = client
        ids[user] = a["user_id"]
    return clients, ids


def group(team, name="BR 电商组", members=("writer","editor")):
    clients, ids = team
    response = clients["manager"].post("/api/system/projects",json=dict(name=name,members=[ids[n] for n in members]))
    assert response.status_code == 200, response.get_json()
    return response.json["project_id"]


def seed(owner="writer", version="2026-12-01 12:00:00.999", market="br"):
    line = dict(kind="group",claim="本季配送时效可能受到暴雪影响",dimension="物流配送",
                items=[dict(label="配送速度",gap=-2,question_id="C6_1")],period="26Q2→26Q3",horizon="current",
                evidence_status="direct",refs=[dict(text="不得共享用户原声")],segments=[dict(text="配送速度")])
    record = dict(owner_key=owner,country_code=market,source_filename="机密文件名.csv",writing_cases=[dict(text="机密历史稿")],
                  last_report=dict(generated_at=version,platform_briefs=[
                      dict(platform="TikTok Shop",rich=[line,dict(line,claim="私有段落"),dict(line,evidence_status="missing")])
                  ]))
    run_id = w.anomaly_report_utils.save_run(record)
    return dict(run_id=run_id,report_generated_at=version)


def base(p):
    return "/api/anomaly/projects/"+p


def publish(writer,p,data,keys=None):
    response = writer.post(base(p)+"/preview",json=data)
    assert response.status_code==200,response.get_json()
    assert response.json["excluded"]>=1
    body=dict(**data,selected=keys or ["0-0"],revision=response.json["revision"],confirmed=True)
    return writer.post(base(p)+"/share",json=body)


def test_project_permissions_snapshot_search_and_withdraw(team):
    clients, ids = team
    p=group(team)
    assert clients["outside"].get("/api/anomaly/projects").json["projects"]==[]
    for name in ("writer","editor","outside"):
        assert clients[name].post("/api/system/projects",json={"members":[ids[name]]}).status_code==403
    path=base(p)
    data=seed()
    assert clients["editor"].get(path+"/excerpts").json["count"]==0
    assert clients["editor"].post(path+"/preview",json=data).status_code==404
    assert clients["writer"].post(path+"/share",json=data).status_code==400
    assert publish(clients["writer"],p,data,["0-2"]).status_code==400
    assert publish(clients["writer"],p,data).json["count"]==1
    assert publish(clients["writer"],p,data).json["count"]==0
    rows=clients["editor"].get(path+"/excerpts?q=配送%20TikTok").json
    assert rows["count"]==1 and not rows["entries"][0]["mine"]
    assert clients["editor"].get(path+"/excerpts?mine=1").json["count"]==0
    assert clients["writer"].get(path+"/excerpts?mine=1").json["count"]==1
    for unsafe in ("机密","原声","私有段落",data["run_id"],ids["writer"],"source_version","writer"):
        assert unsafe not in json.dumps(rows,ensure_ascii=False)
    assert clients["editor"].get(path+"/excerpts?market=mx").json["count"]==0
    for name in ("manager","outside"):
        assert clients[name].get(path+"/excerpts").status_code==403
    assert clients["editor"].get("/api/anomaly/run/"+data["run_id"]).status_code!=200
    assert not clients["editor"].get("/api/anomaly/history").json.get("items")
    reader=dict(owner_key="editor",run_id="separate",country_code="br")
    refs=lib.references(ids["editor"],p,reader)
    assert len(refs)==1 and refs[0]["origin"]=="项目精选"
    assert not case_library.library(reader)
    assert not lib.references(ids["editor"],p,dict(reader,country_code="mx"))
    with case_library.project_references(refs):
        assert case_library.prepare(reader,[dict(curr_period="26Q4")])[0]
        assert not case_library.prepare(reader,[dict(curr_period="26Q1")])[0]
    assert not case_library.prepare(reader,[])[0]
    locator=path+"/excerpts/"+rows["entries"][0]["id"]+"/withdraw"
    assert clients["editor"].post(locator,json={}).status_code==404
    assert clients["writer"].post(locator,json={}).status_code==200
    assert not lib.references(ids["editor"],p,reader)
    assert clients["writer"].get("/api/anomaly/history").status_code==200


def test_stale_and_edited(team):
    clients,_=team
    p=group(team)
    writer=clients["writer"]
    data=seed()
    before=writer.post(base(p)+"/preview",json=data).json
    edits={"0-0":dict(claim="已修改的句子",claim_ok=False),"0-1":dict(deleted=True)}
    assert writer.post("/api/anomaly/save-edits",json=dict(data,edits=edits)).status_code==200
    assert writer.post(base(p)+"/preview",json=data).status_code==409
    assert not writer.post(base(p)+"/preview",json=dict(data,edits=edits)).json["entries"]
    assert writer.post(base(p)+"/share",json=dict(data,selected=["0-0"],confirmed=True,revision=before["revision"])).status_code==409
    edits["0-0"]["claim_ok"]=True
    assert writer.post("/api/anomaly/save-edits",json=dict(data,edits=edits)).status_code==200
    assert publish(writer,p,dict(data,edits=edits)).json["count"]==1
    edits["0-0"]["claim"]="未分享的新改稿"
    assert writer.post("/api/anomaly/save-edits",json=dict(data,edits=edits)).status_code==200
    entry=clients["editor"].get(base(p)+"/excerpts").json["entries"][0]
    assert "已修改的句子" in entry["text"] and "未分享" not in entry["text"]
    assert publish(writer,p,dict(data,edits=edits)).json["count"]==1
    assert clients["editor"].get(base(p)+"/excerpts").json["count"]==1
    assert writer.post("/api/anomaly/delete-history",json=dict(run_id=data["run_id"],delete_all=True)).status_code==200
    assert clients["editor"].get(base(p)+"/excerpts").json["count"]==0


def test_membership_and_stale_admin(team):
    clients, ids=team
    p=group(team)
    q=group(team,"JP",("writer","outside"))
    manager=clients["manager"]
    body=dict(id=p,name="BR",version=1,members=[ids["editor"]])
    data=seed()
    assert publish(clients["writer"],p,data).status_code==200
    assert not clients["outside"].get(base(q)+"/excerpts").json["count"]
    assert manager.post("/api/system/projects",json=body).status_code==200
    assert manager.post("/api/system/projects",json=body).status_code==409
    assert manager.post("/api/system/projects",json=dict(name="br",members=[ids["outside"]])).status_code==409
    assert manager.post("/api/system/projects",json=dict(name="new",members=["bogus"])).status_code==409
    assert clients["writer"].get(base(p)+"/excerpts").status_code==403
    assert clients["editor"].get(base(p)+"/excerpts").json["count"]==0
    assert clients["writer"].post("/api/anomaly/research-plan",data=dict(run_id=data["run_id"],project_id=p)).status_code==403
    assert clients["writer"].post("/api/anomaly/report",data=dict(run_id=data["run_id"],project_id=p)).status_code==403
    assert manager.post("/api/system/projects",json=dict(body,version=2,members=list(ids.values()))).status_code==200
    assert clients["writer"].get(base(p)+"/excerpts").json["count"]==0


def test_simultaneous_confirmation(team):
    clients,ids=team
    p=group(team)
    run=w.anomaly_report_utils.load_run(seed()["run_id"])
    briefs=run["last_report"]["platform_briefs"]
    revision=lib.review(ids["writer"],p,run,briefs)["revision"]
    def share(_):
        try:
            return lib.review(ids["writer"],p,run,briefs,selected=["0-0"],expected=revision)["count"]
        except lib.LibraryError as e:
            return e.status
    with ThreadPoolExecutor(max_workers=4) as pool:
        assert sorted(pool.map(share,range(4)))==[1,409,409,409]
    assert lib.excerpts(ids["editor"],p)[1]==1
