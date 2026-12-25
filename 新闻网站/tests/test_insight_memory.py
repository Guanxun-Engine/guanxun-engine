import json
import threading
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
import pytest
import requests
import account_scope
import crawler_runtime as runtime
import insight_memory as mem
import xlsx_source_test as x
from test_public_pipeline import fake_http, response, BASE


@pytest.fixture(autouse=True)
def isolated(tmp_path,monkeypatch):
    monkeypatch.setenv("MARKET_NEWS_DATA_DIR",str(tmp_path))

ARGS=dict(api_url="https://test.invalid/example",api_key="never-write-a-key",api_model="model-one")

def test_text_cache_across_tasks_not_accounts_or_models(tmp_path,monkeypatch):
    calls=[]
    def trans(*a,**kw):
        calls.append(1)
        return {"translations":{"0":"亚马逊配送服务照常开放"}}
    monkeypatch.setattr(x,"call_survey_filter_api",trans)
    translator=SimpleNamespace(target_language="zh-CN",should_skip=lambda s:False)
    def run(user,model):
        with account_scope.worker(user,"task"):
            result=x.apply_ai_batch_translation_fields([dict(title="Amazon delivery service")],translator,
                                                      **dict(ARGS,api_model=model))
            assert result[0]["title_translated"]=="亚马逊配送服务照常开放"
            return mem.current().summary()["layers"]["translation"]
    assert run("a","mini")["new"]==1
    assert run("a","mini")["reused"]==1
    assert run("b","mini")["new"]==1
    assert run("a","pro")["new"]==1
    assert len(calls)==3
    for file in tmp_path.rglob("*.sqlite3*"):
        assert b"never-write-a-key" not in file.read_bytes()


def test_survey_reorders_rechecks_change_and_ignores_failure(monkeypatch):
    rows=[dict(title=f"Amazon 配送速度 {k}",article_url=f"https://example.test/{k}",
               body_excerpt="news",platform_label="Amazon") for k in [1,2]]
    calls=[]
    def classify(batch,*a):
        calls.append(len(batch))
        return {i:x.SurveyAIFilterDecision(True,["Delivery"],["C6_1"],r["title"]) for i,r in batch}
    monkeypatch.setattr(x,"classify_articles_with_ai",classify)
    monkeypatch.setattr(x,"should_apply_hard_filter",lambda *a:False)
    def run(r,question="速度",prompt="one"):
        with account_scope.worker("a","job"):
            return x.apply_survey_indicator_ai_filter(r,[x.SurveyIndicator("Delivery","C6_1","Speed",question)],
                         **ARGS,system_prompt=prompt,ai_workers=1)
    assert run(rows)[-1]["ai_request_count"]==1
    results=run(rows[::-1])
    assert results[-1]["ai_request_count"]==0 and results[-1]["reused_count"]==2
    assert results[0][0]['title']==rows[1]['title']
    assert run([dict(rows[0],body_excerpt="corrected"),rows[1]])[-1]["reused_count"]==1
    run(rows,question="时效")
    run(rows,prompt="two")
    assert calls==[2,1,2,2]
    monkeypatch.setattr(x,"classify_articles_with_ai",lambda *a:(_ for _ in ()).throw(ValueError("timeout")))
    assert run(rows,prompt="error")[-1]["api_error_count"]==1
    assert run(rows,prompt="error")[-1]["reused_count"]==0


def test_sentiment_uses_dimension_and_no_default_neutral():
    calls=[]
    def model(*a):
        calls.append(1)
        if len(calls)==1:raise TimeoutError()
        return {"items":[dict(article_id="0",sentiment="Positive",reason="服务改善")]}
    def run(d):
        with account_scope.worker("a","task"):
            return x.add_briefing_sentiment_fields([dict(title="test",survey_dimensions=d)],
                **ARGS,country_code="japan",call_filter_api=model,ai_workers=1)
    assert run("delivery")[-1]["defaulted_count"]==1
    assert run("delivery")[-1]["request_count"]==1
    assert run("delivery")[-1]["reused_count"]==1
    assert run("seller")[-1]["request_count"]==1
    assert len(calls)==3


def test_conditional_public_page_and_permission_changes(fake_http):
    _,replies,seen=fake_http
    url=BASE+"/daily"
    news="公开正文"*100
    replies[url]=response(url,news,ETag='"abc"')
    def fetch():
        with account_scope.worker("a","job"),requests.Session() as session:
            return runtime.fetch_response(session,url)
    assert fetch().text==news
    replies[url]=response(url,"",304)
    assert fetch().text==news
    replies[url]=response(url,"",403)
    assert fetch().status_code==403
    assert seen.count(url)==3
    with mem.session("other"),requests.Session() as client:
        assert mem.validators(mem.page_key(client,url))==({},{})
        client.headers['Authorization']="test"
        assert not mem.page_key(client,url)


def test_preview_cannot_store_and_no_wrong_user_reuse():
    def pass_once(n,preview=False):
        with mem.session(str(n),preview=preview):
            key=mem.digest("shared")
            before=mem.current().read("mapping",[key])
            if before:assert before[key]==n
            mem.current().write("mapping",{key:n})
            return before
    assert not pass_once(1,True)
    assert not pass_once(1)
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(pass_once,[1,2,3,4]*3))
    for i in range(1,5):assert pass_once(i)


def test_nps_preview_and_cached_matching_do_not_reuse_final_claims(tmp_path,monkeypatch):
    import anomaly_report as report
    from test_nps_attribution_flow import _run
    run=_run(tmp_path)
    run.update(country_label="巴西",field_start="2026-07-01",field_end="2026-09-30")
    news=[dict(platform_label="TikTok Shop",title="TikTok Shop abre centro de distribuição no Brasil",
               published_at="2026-07-15",article_url="https://example.test/delivery",
               source_name="Exame",content_access="body",article_body_excerpt="A TikTok Shop inicia entregas no Brasil com um novo centro de distribuição.")]
    monkeypatch.setattr(report,'ANOMALY_REPORT_OUTPUT_DIR',tmp_path)
    monkeypatch.setattr(report.news_summary,'filter_summary_country_relevant_rows',lambda rows,*a,**k:rows)
    calls=[]
    def call(messages):
        msg=json.loads(messages[-1]["content"])
        if 'articles' in msg:
            calls.append("match")
            return {"items":[{"article_id":r['article_id'],"key_fact":"新闻提及配送中心","matches":[]} for r in msg['articles']]}
        calls.append("synthesis")
        return {}
    def go(owner="a",preview=False,note=""):
        with mem.session(owner,preview=preview):
            return report.generate_anomaly_report([dict(news[0])],dict(run,custom_focus_note=note),country_code="br",
                              api_settings={"survey_api_model":"mini"},hydrate_article_body=False,call_api=call)
    with pytest.raises(mem.PreviewReady) as ready:go(preview=True)
    assert ready.value.payload["new"]==1 and not calls
    assert go().stats['reuse_preview']["new"]==1
    assert go().stats['reuse_preview']["reused"]==1
    assert calls.count("match")==1 and calls.count("synthesis")>=2
    with pytest.raises(mem.PreviewReady) as ready:go(preview=True)
    assert ready.value.payload["reused"]==1
    assert go(note="重点看配送").stats['reuse_preview']["new"]==1
    assert go("b").stats['reuse_preview']["new"]==1
