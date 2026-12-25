"""Acquisition and evidence contracts. No external network or real credentials."""
from datetime import date, datetime, timezone
from hashlib import sha256
import json
import os
import socket
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
import requests

import anomaly_report
import article_recovery
import crawler_runtime as runtime
import news_crawler as news
import news_summary
import news_transport as net
import public_pipeline as pipe
import xlsx_source_test as crawler

BASE = "https://news.example.org"
START = datetime(2026,12,1,tzinfo=timezone.utc)
END = datetime(2026,12,16,tzinfo=timezone.utc)
BODY = "アマゾンは宅配便の配送サービスを開始した。\n同居する家族一人まで利用できる。 中文引文不应替换原文。"


def response(url,body="",status=200,**headers):
    reply=requests.Response()
    reply._content=body.encode()
    reply._content_consumed=True
    reply.url=url
    reply.encoding="utf-8"
    reply.status_code=status
    reply.headers.update(headers)
    return reply


@pytest.fixture
def fake_http(monkeypatch):
    requests_seen=[]
    replies={}
    def dispatch(self,url,**kwargs):
        assert not kwargs["allow_redirects"] and kwargs["stream"]
        if url.endswith("/robots.txt"):
            assert not self.auth and not self.trust_env and "Authorization" not in self.headers
            assert self.headers["User-Agent"] == pipe.USER_AGENT
        requests_seen.append(url)
        assert url in replies, url
        return replies[url]
    clock=SimpleNamespace(sec=100.0)
    clock.monotonic=lambda:clock.sec
    clock.sleep=lambda pause:setattr(clock,"sec",clock.sec+pause)
    monkeypatch.setattr(net,"time",clock)
    monkeypatch.setattr(socket,"getaddrinfo",lambda *a,**kw: [(None,None,None,None,("8.8.8.8",443))])
    monkeypatch.setattr(requests.Session,"get",dispatch)
    replies[BASE+"/robots.txt"]=response(BASE+"/robots.txt","User-agent: *\nDisallow: /private/\nDisallow: /*?hidden=*\n")
    with requests.Session() as client:
        yield client,replies,requests_seen


def test_robots_forbidden_and_public_cache(fake_http):
    client,replies,seen=fake_http
    for path in ("/private/a","/x?hidden=1"):
        with pytest.raises(net.Deferred,match="robots_denied"):
            runtime.fetch_response(client,BASE+path)
    target=BASE+"/visible?a=1"
    replies[target]=response(target,"public")
    assert runtime.fetch_response(client,target).text=="public"
    assert runtime.fetch_response(client,target+"&utm_medium=a#x").text=="public"
    assert seen==[BASE+"/robots.txt",target]
    totals=runtime.acquisition_log(client).summary()
    assert totals["network"]["cache_hits"]==1
    assert totals["network"]["robots_denied"]==2


@pytest.mark.parametrize("code,reason",[(401,"login_required"),(403,"blocked"),(429,"rate_limited"),(451,"regional_restriction")])
def test_no_retry_via_summary_or_browser(fake_http,monkeypatch,code,reason):
    client,replies,seen=fake_http
    target=BASE+"/news/1"
    replies[target]=response(target,"",code,**{"Retry-After":"120"})
    render=Mock(side_effect=AssertionError("restricted page must not be rendered"))
    monkeypatch.setattr(article_recovery,"render_response",render)
    monkeypatch.setattr(crawler,"build_session",lambda:client)
    context=news_summary.fetch_article_body_context({"article_url":target,"title":"Example"})
    assert context["article_body_fetch_status"]=="failed"
    assert context["article_body_fetch_error"]==reason
    if code==429:
        with pytest.raises(net.Deferred,match="rate_limited"):
            runtime.fetch_response(client,BASE+"/news/2")
    assert seen==[BASE+"/robots.txt",target]
    render.assert_not_called()


@pytest.mark.parametrize("code,text",[(503,""),(200,"<html>Not robots</html>"),(403,"")])
def test_unavailable_policy_is_not_a_free_pass(fake_http,code,text):
    client,replies,seen=fake_http
    replies[BASE+"/robots.txt"]=response(BASE+"/robots.txt",text,code)
    for path in ("/first","/second"):
        with pytest.raises(net.Deferred,match="robots_unavailable"):
            runtime.fetch_response(client,BASE+path)
    assert len(seen)==1


@pytest.mark.parametrize("location,reason",[
    ("http://news.example.org/weaker","insecure_redirect"),
    ("https://127.0.0.1/","invalid_destination"),
    ("https://other.example.org/","credential_scope"),
    (BASE+"/go","redirect_loop"),
])
def test_stop_before_unsafe_redirect(fake_http,location,reason):
    client,replies,seen=fake_http
    if reason=="credential_scope":
        client.headers["Authorization"]="Simulation"
    target=BASE+"/go"
    replies[target]=response(target,"",302,Location=location)
    with pytest.raises(net.Deferred,match=reason):
        runtime.fetch_response(client,target)
    assert seen==[BASE+"/robots.txt",target]


def test_bounded_body_and_same_origin_empty_refresh(fake_http):
    client,replies,seen=fake_http
    target=BASE+"/go"
    html='<meta http-equiv="refresh" content="0; url=/published">'
    replies[target]=response(target,html)
    replies[BASE+"/published"]=response(BASE+"/published","News")
    assert runtime.fetch_response(client,target).text=="News"
    assert seen[-1]==BASE+"/published"
    assert not net.listing_refresh((html+"<form></form>").encode(),target)
    assert not net.listing_refresh(html.replace("/published","https://example.net/read").encode(),target)
    assert not net.listing_refresh(html.replace("0;","4;").encode(),target)
    with pytest.raises(net.Deferred,match="response_too_large"):
        runtime.fetch_response(client,BASE+"/published",max_bytes=3)


def test_optional_login_box_differs_from_a_login_page():
    widget='<div id="popup-member"><input type="password"></div>'
    content='<main><h1>News</h1><a href="/n/1">'+BODY*6+'</a></main>'
    assert news.detect_source_status(BASE,200,BASE,content+widget)[0]=="public"
    assert news.detect_source_status(BASE,200,BASE+"/login",content+widget)[0]=="login_required"
    assert news.detect_source_status(BASE,200,BASE,widget)[0]=="login_required"
    assert news.detect_source_status(BASE,200,BASE,content+"<form><input type='password'></form>")[0]=="login_required"


def test_thumbnail_and_navigation_do_not_take_the_only_slot(monkeypatch):
    html = '''<main><a href="/docs/news/12901.html">Amazonランキングをもっと見る</a>
    <a href="/docs/news/73001.html"><img src="/i.jpg"></a>
    <a href="/docs/news/51000.html">Other topic</a>
    <a href="/docs/news/73001.html">Amazon、プライム会員特典を家族と共有</a></main>'''
    fetched=[]
    def take(url,*args,**kwargs):
        fetched.append((url,kwargs["title_hint"]))
        return {"article_url":url}
    monkeypatch.setattr(crawler,"extract_article_metadata",take)
    out=crawler.collect_generic_listing_articles([BASE],object(),START,END,source_discovery="public_listing",
            search_terms=["Amazon"],require_search_term_match=False,max_links_per_page=1,
            response_overrides={BASE:response(BASE,html)})
    assert [r["article_url"] for r in out]==[BASE+"/docs/news/73001.html"]
    assert len(fetched)==1 and "プライム" in fetched[0][1]


def test_unlabelled_news_text_is_not_proof_of_body(monkeypatch):
    monkeypatch.setattr(crawler,"build_session",requests.Session)
    monkeypatch.setattr(crawler,"extract_article_metadata",lambda *a,**kw:{"body_excerpt":BODY*9,"summary":"Summary"})
    context=news_summary.fetch_article_body_context({"article_url":BASE+"/sample"})
    assert context["article_body_fetch_status"]=="snippet"
    assert context["content_access"]=="snippet"
    assert news_summary.resolve_article_url(BASE+"/news?url=https://example.com/")[1]=="direct"


def test_feed_content_is_not_inferred_from_description(monkeypatch):
    long=BODY*9
    encoded='<content:encoded>'+long+'</content:encoded>'
    when="2026-12-09T11:00:00Z"
    rss=f'''<rss xmlns:content="http://purl.org/rss/1.0/modules/content/"><channel>
    <item><title>News article</title><link>/full</link><pubDate>{when}</pubDate><description>Intro</description>{encoded}</item>
    <item><title>Preview article</title><link>/summary</link><pubDate>{when}</pubDate><description>{long}</description></item>
    </channel></rss>'''
    rdf=f'''<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#" xmlns="http://purl.org/rss/1.0/"
    xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:content="http://purl.org/rss/1.0/modules/content/">
    <item><title>Long article</title><link>/full</link><dc:date>{when}</dc:date>{encoded}</item></rdf:RDF>'''
    atom=f'''<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>Long article</title>
    <link rel="self" href="/api"/><link rel="alternate" href="/full"/><published>{when}</published>
    <summary>Short description</summary><content>{long}</content></entry></feed>'''
    for markup,expected in ((rss,["body","snippet"]),(rdf,["body"]),(atom,["body"])):
        monkeypatch.setattr(crawler,"fetch",lambda *a:response(BASE+"/feed",markup))
        rows=crawler.parse_feed_articles(BASE+"/feed",object(),START,END)
        assert [r["content_access"] for r in rows]==expected
        assert rows[0]["article_url"]==BASE+"/full"
    assert pipe.feed_fields("rss","Summary",long+"…")["content_access"]=="snippet"
    assert pipe.feed_fields("rss",long,long)["body_chars"]==0


def test_anchor_exact_unicode_and_disagreement():
    text="  📦 "+BODY+" 中文第二句  \n"+"配送"*230
    row={"article_body_excerpt":text,"content_access":"body"}
    for key,val in pipe.anchor_payload(text).items():
        anchor,problem=pipe.ground_match(row,{"sentence_id":key},require_anchor=True)
        assert not problem
        assert text[anchor["citation_start"]:anchor["citation_end"]]==val==anchor["evidence_excerpt"]
        assert anchor["citation_body_hash"]==sha256(text.encode()).hexdigest()
    for bad in ({"sentence_id":"s999"},{"sentence_id":None},{},{"sentence_id":"s1","evidence_excerpt":"配送費は無料になりました"}):
        meta,problem=pipe.ground_match(row,bad,require_anchor=True)
        assert problem and "evidence_excerpt" not in meta
    for label in ({"content_access":"snippet"},{"article_body_fetch_status":"no_body"},{"content_method":"partial_paywall"}):
        meta,problem=pipe.ground_match({**row,**label},{"sentence_id":"s1"},require_anchor=True)
        assert problem and meta["citation_status"]=="snippet"


def test_late_event_and_unanchored_card_cannot_be_main(monkeypatch):
    target={"anomaly_id":"P1","brands":["Amazon"],"title":"会员权益提升"}
    row={"_anomaly_article_id":"a1","article_url":BASE+"/doc","article_body_excerpt":BODY,
         "title":"Amazon Prime family offer","platform_label":"Amazon","content_access":"body"}
    monkeypatch.setattr(anomaly_report,"mechanism_direction",lambda value:("up","rule"))
    def card(day,anchor):
        item={"_require_citation":True,"event_date":day,"geo_scope":"national","key_fact":"Amazon 在日本上线会员共享",
              "matches":[dict(sentence_id=anchor,anomaly_id="P1",explains_direction=True,
                              scores={k:2 for k in anomaly_report.SCORE_KEYS}, mechanism="会员权益增加")]}
        cards,_=anomaly_report.build_cards([row],{"a1":item},{"P1":target},field_start=date(2026,12,1),
                                           field_end=date(2026,12,15),country_code="japan",country_label="日本")
        return cards[0]
    assert card("2026-12-03","s1")["role"]=="main"
    assert card("2026-12-03","s200")["role"]=="review"
    assert "最后 2 天" in card("2026-12-14","s1")["timing_review"]
    assert card("2026-12-14","s1")["role"]=="review"


def test_research_scope_empty_means_empty_and_topic_is_separate():
    def keep(row):
        return crawler.in_research_scope(row,["Amazon"],"japan")
    assert not keep({"title":"ホテル開業","matched_brands":["Rakuten"]})
    assert not keep({"title":"ホテル開業"})
    assert keep({"title":"アマゾン 配送時間を短縮"})
    assert keep({"title":"暴雪与道路封闭","search_query_strategy":"external_logistics"})
    assert keep({"search_task_type":"report_ranking"})
    assert keep({"candidate_type":"topic"})
    assert keep({"side":"buyer","source_platform":"Amazon"})


def test_results_count_distinct_articles_and_explain_zero():
    audit=pipe.AcquisitionLog()
    audit.mark(BASE+"/doc?utm_source=x","snippet")
    audit.mark(BASE+"/doc#f","body")
    audit.mark(BASE+"/doc?part=2","login_required")
    stats=audit.summary()
    assert (stats["total"],stats["body"],stats["snippet"])==(2,1,0)
    assert BASE not in json.dumps(stats)
    assert "登录" in pipe.empty_result_note(stats)
    assert "模型" in pipe.empty_result_note(dict(stats,model_errors=1))
    assert "候选" in pipe.empty_result_note(dict(stats,before_filter=2))
    assert "限流" in pipe.empty_result_note({"network":{"http_429":1}})
    assert "日期" in pipe.empty_result_note({"network":{"outside_period":2}})


@pytest.mark.skipif(os.getenv("INSIGHT_BROWSER_QA")!="1", reason="explicit offline browser check")
def test_offline_snapshot_renders_inline_content_only():
    markup = """<html><body><div id="news"></div><div hidden>hidden part</div>
        <script>document.querySelector('#news').textContent="公開の物流情報".repeat(85);
        fetch('https://example.invalid/').then(()=>document.body.innerText="network was allowed")
        .catch(()=>document.body.dataset.blocked="yes");</script></body></html>"""
    initial=response(BASE+"/post",markup)
    with requests.Session() as session:
        rendered=article_recovery.render_response(initial.url,session,max_seconds=22,original=initial)
    assert rendered is not None and rendered.status_code==200
    assert "公開の物流情報" in rendered.text and "hidden part" not in rendered.text
    assert 'data-blocked="yes"' in rendered.text and "<script" not in rendered.text
    denied=response(BASE+"/post",markup,403)
    assert article_recovery.render_response(denied.url,object(),original=denied) is None
