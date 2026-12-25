"""Optional end-to-end browser test, with fictional accounts and survey data."""
import io
import logging
import os
from pathlib import Path
import threading
import time
from datetime import date
import zipfile

import pytest
from werkzeug.serving import make_server
from test_projects import team
import web_app as w


@pytest.mark.skipif(os.environ.get("INSIGHT_BROWSER_QA")!="1",reason="run explicitly with Playwright installed")
def test_project_journey(team,monkeypatch,tmp_path):
    from playwright.sync_api import sync_playwright
    monkeypatch.setenv("MARKET_NEWS_WEB_LOGIN","1")
    monkeypatch.setattr(w,"ANOMALY_UPLOAD_DIR",tmp_path/"uploads")
    monkeypatch.setattr(w.anomaly_report_utils,"ANOMALY_REPORT_OUTPUT_DIR",tmp_path/"out")
    monkeypatch.setattr(logging.getLogger("werkzeug"),"disabled",True)
    from test_insight_review import study, draft
    import insight_review
    previous=study('26Q2')
    prior=draft()
    prior[0]['rich'][1]['segments'][-1]['url']='https://example.test/article'
    previous['last_report']['platform_briefs']=prior
    insight_review.remember_export(team[1]['writer'],previous,prior)
    folder=Path(os.getenv("INSIGHT_QA_IMAGES") or tmp_path)
    folder.mkdir(parents=True,exist_ok=True)
    errors=[]
    for n,account in enumerate(('writer','editor')):
        t=time.time()-400+n*2
        w.db_store.save_web_job(dict(job_id=account+'-job',task_kind="news",owner_key=account,
            country_code="japan",created_at=t,started_at=t,finished_at=t+15,progress_percent=100,
            status="completed",stage="finished",form_state={
                "task_name":"季度复盘 "+account,"date_mode":"range","start_date":"2026-01-02","end_date":"2026-01-09",
                "news_platforms_text":"Amazon","country_code":"japan","survey_api_model":"gpt-5.4-mini",
                "schedule_email":"old@example.test","schedule_enabled":True}))
    original=w.anomaly_report_utils.generate_anomaly_report
    def fixture(*a,**kw):
        output=original(*a,**kw)
        # Test sharing independently of network access. Use the real generated markup and add one
        # explicit synthetic external reference where a survey-only draft has no news.
        for brief in output.platform_briefs:
            for line in brief["rich"]:
                if line.get("kind")!="group" or line.get("horizon")=="long":
                    continue
                if "配送" not in str(line.get("items")):
                    continue
                line.update(evidence_status="direct",claim="示例仓储调整可能影响配送时效",
                            refs=[dict(text="仅作者可见的原声",sources=[dict(tag="媒体",url="https://example.test/article")])],
                            period="26Q2→26Q3",crosscheck=[],period_review=False,
                            cards=[dict(article_id="qa1",key_fact="示例物流公告",citation_status="located",
                              citation_start=0,citation_end=12,citation_excerpt="配送地域を拡大しました。",
                              published_date="2026-08-10",role="main",role_label="主要依据",url="https://example.test/article",
                              excerpt="配送范围扩大。")])
                line['segments']=w.anomaly_report_utils._rebuild_line(line,line['claim'],line['refs'])
        return output
    monkeypatch.setattr(w.anomaly_report_utils,"generate_anomaly_report",fixture)
    server=make_server("127.0.0.1",0,w.app,threaded=True)
    threading.Thread(target=server.serve_forever,daemon=True).start()
    url=f"http://127.0.0.1:{server.server_port}"
    try:
        with sync_playwright() as pw:
            browser=pw.chromium.launch(headless=True,executable_path=os.getenv("INSIGHT_BROWSER_EXE") or None)
            def login(name):
                page=browser.new_page(viewport={"width":1360,"height":900})
                page.route("**/*",lambda route: route.continue_() if route.request.url.startswith(url+"/") else route.abort())
                page.set_default_timeout(10000)
                page.on("pageerror",lambda exc: errors.append(str(exc)[:180]))
                page.on("response",lambda res: errors.append((res.status,res.url.split('?')[0])) if res.status>=500 else None)
                page.goto(url+"/login")
                page.fill("input[name=username]",name)
                page.fill("input[name=password]","fixture-pass")
                page.locator("form button[type=submit]").first.click()
                page.wait_for_function("()=>window.__marketNewsPrimaryNavReady?.()")
                assert "auth_session" not in page.url
                print("login",name,flush=True)
                return page
            def btn(page,text):
                return page.locator('dialog[open]').get_by_role("button",name=text,exact=True)
            def nps(page):
                page.locator('.app-sidebar [data-target="user-anomaly-section"]').first.click()
                page.locator("#nps-references-toggle").wait_for(state="visible")
                assert not page.locator("#project-browse").is_visible()
                assert page.input_value("#project-context")==""
            def browse(page):
                if not page.locator("#project-browse").is_visible():
                    page.click("#nps-references-toggle")
                page.click("#project-browse")
            def menu(page, name):
                page.locator("#nps-"+name+"-menu > summary").click()
            def modal(page):
                return page.locator("dialog.pr-modal[open]")
            def capture(page,name):
                page.screenshot(path=str(folder/(name+".png")),animations="disabled")
                if name in {"initial-mobile","scope-mobile"}:
                    assert 0 <= page.locator(".nps-shell").bounding_box()["x"] < 35
                assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
                if modal(page).count():
                    assert modal(page).evaluate("e=>e.scrollWidth<=e.clientWidth+1")
                    for label in modal(page).locator(".pr-field > span").all():
                        assert label.evaluate("e=>getComputedStyle(e).color")=="rgb(52, 73, 103)"
            try:
                admin=login("manager")
                admin.locator('.app-sidebar [data-target="user-system-settings-section"]').first.click()
                admin.click("#project-manage")
                btn(admin,"新建项目组").click()
                modal(admin).locator("input.pr-input").first.fill("巴西电商")
                for user in ("writer","editor"):
                    modal(admin).get_by_text(user,exact=True).click()
                capture(admin,"project-members")
                btn(admin,"保存项目组").click()
                modal(admin).get_by_text("巴西电商",exact=True).wait_for()
                btn(admin,"关闭").click()
                writer=login("writer")
                writer.locator('.app-sidebar [data-target="user-home-section"]').first.click()
                writer.locator("#ir-repeat").wait_for()
                country_dates=writer.locator('#user-home-section [data-task-range-value]').first.inner_text()
                assert '2026-01-02' in country_dates and '2026-01-09' in country_dates,country_dates
                assert writer.locator('#user-home-section [data-task-range-value]').first.evaluate(
                    'e=>e.scrollWidth<=e.clientWidth+1 && e.scrollHeight<=e.clientHeight+1')
                writer.locator('#user-home-section .task-flag.ir-iso').first.wait_for()
                capture(writer,"repeat-entry")
                assert "writer" in writer.locator("#ir-repeat").get_attribute("title")
                writer.click("#ir-repeat")
                writer.locator("#create-range-start-date").wait_for()
                begin=date.fromisoformat(writer.input_value("#create-range-start-date"))
                end=date.fromisoformat(writer.input_value("#create-range-end-date"))
                assert (end-begin).days==7 and end==date.today(),(begin,end)
                assert writer.input_value('#schedule-enabled-input') not in ('1','true','on')
                assert '日本' in writer.locator("#create-range-country-chip-list").inner_text()
                assert 'writer' in writer.input_value("#create-task-name-input")
                capture(writer,"repeat-settings")
                writer.locator("#user-create-range-section .create-back").first.click()
                writer.locator("#user-home-section [data-new-create-task]").first.click()
                writer.wait_for_function("()=>document.querySelector('#create-range-country-chip-list').innerText.includes('日本')")
                assert writer.locator('#create-platform-grid .platform-card').count()>0
                assert not writer.input_value('#create-task-name-input').endswith('writer')
                nps(writer)
                writer.wait_for_function("()=>document.querySelector('#project-context').options.length===2")
                assert writer.locator("#project-manage").count()==0
                capture(writer,"initial")
                writer.set_viewport_size({"width":390,"height":844})
                capture(writer,"initial-mobile")
                writer.set_viewport_size({"width":1360,"height":900})
                writer.set_input_files("#anomaly-kpi-file",dict(name="BR_26Q3.csv",mimeType="text/csv",buffer=(
                    "brand,qid,label,26Q2,26Q3,CS反馈\nTikTok Shop,C6_1,配送速度快,43,39,需解释\n"
                    "TikTok Shop,C4_1,价格有竞争力,40,40.1,需解释\nTikTok Shop,NPS,NPS,31,29,\n"
                ).encode("utf-8-sig")))
                writer.locator("#anomaly-pick-panel").wait_for()
                writer.locator("#nps-picked-title").filter(has_text="2 项 CS").wait_for()
                assert not writer.locator("#anomaly-pick-list").is_visible()
                assert "推定" in writer.locator("#anomaly-ctx-strip").inner_text()
                writer.wait_for_function("()=>document.querySelector('#anomaly-task-select').options.length>1")
                capture(writer,"scope")
                writer.set_viewport_size({"width":390,"height":844})
                capture(writer,"scope-mobile")
                writer.set_viewport_size({"width":1360,"height":900})
                prior_panel=writer.locator('#ir-follow')
                prior_panel.wait_for()
                prior_panel.locator('summary').first.click()
                assert "仓库启用新分拣设备" in prior_panel.inner_text()
                prior_panel.locator('select').first.select_option("待核实")
                prior_panel.locator('input[name=note]').first.fill("需要确认覆盖范围")
                prior_panel.locator('form button').first.click()
                prior_panel.get_by_role('button',name='已保存').first.wait_for()
                prior_panel.locator('summary').first.click()
                print("import: confirmed",flush=True)
                if not writer.locator('#anomaly-task-select').is_visible():
                    writer.locator('details:not([open]):has(#anomaly-task-select)>summary').first.click()
                writer.select_option("#anomaly-task-select","__survey_only__")
                writer.click("#anomaly-report-btn")
                writer.locator("#anomaly-draft-panel").wait_for(state="visible",timeout=35000)
                writer.wait_for_selector('#ir-status[data-kind="ok"],#ir-status[data-kind="warning"]',state='attached',timeout=12000)
                assert not writer.locator('#ir-stats,#ir-scores,#ir-file').count()
                assert not writer.locator('#anomaly-legend').is_visible()
                assert not writer.locator('#project-share').is_visible()
                assert not writer.locator('#anomaly-dl-word').is_visible()
                assert writer.locator('.nps-draft-actions :is(button,summary):visible').count()==3
                writer.locator("#ir-review").scroll_into_view_if_needed()
                capture(writer,"quality-draft")
                writer.locator("#anomaly-report-result [data-line]").filter(has_text="示例仓储").first.click()
                writer.locator('#ir-trace [data-ir="cell"]').first.click()
                writer.wait_for_selector('.ir-dialog[open] .ir-selected')
                assert '配送速度' in writer.locator('.ir-dialog').inner_text()
                capture(writer,"quality-source")
                writer.keyboard.press("Escape")
                writer.wait_for_selector('.ir-dialog',state="detached")
                writer.locator('#anomaly-drawer [data-dw="close"]').first.click()
                assert not prior_panel.is_visible()
                menu(writer,"more")
                writer.click('[data-nps-open="ir-follow"]')
                prior_panel.get_by_text('示例仓储',exact=False).first.wait_for()
                assert prior_panel.locator('input[name=note]').first.input_value()=='需要确认覆盖范围'
                prior_panel.locator('[data-ir="line"]').first.click()
                original_claim=writer.input_value('#dw-claim')
                writer.fill('#dw-claim','示例仓储调整后仍需区分不同城市的配送时效')
                writer.click('[data-dw="save-claim"]')
                prior_panel.get_by_text('仍需区分不同城市',exact=False).first.wait_for(timeout=6000)
                capture(writer,"quality-follow")
                writer.fill('#dw-claim',original_claim)
                writer.click('[data-dw="save-claim"]')
                prior_panel.get_by_text('仍需区分不同城市',exact=False).first.wait_for(state="detached",timeout=6000)
                prior_panel.locator('input[name=note]').first.fill('核对这次访谈覆盖范围')
                writer.click('#anomaly-drawer [data-dw="del-line"]')
                prior_panel.get_by_text('示例仓储',exact=False).first.wait_for(state="detached")
                assert '仓库启用新分拣设备' in prior_panel.inner_text()
                assert prior_panel.locator('input[name=note]').first.input_value()=='核对这次访谈覆盖范围'
                writer.click('#anomaly-drawer [data-dw="restore-line"]')
                prior_panel.get_by_text('示例仓储',exact=False).first.wait_for()
                prior_panel.locator('form button').first.click()
                prior_panel.get_by_role('button',name='已保存').first.wait_for()
                writer.locator('#anomaly-drawer [data-dw="close"]').first.click()
                prior_panel.locator('summary').first.click()
                writer.locator("#anomaly-report-result [data-line]").filter(has_text="NPS").first.click()
                initial = writer.input_value("#dw-text")
                writer.fill("#dw-text","TikTok Shop NPS本期提升+9pt")
                writer.click('[data-dw="save-head"]')
                writer.wait_for_selector('#ir-status[data-kind="error"]')
                writer.locator('#ir-issues [data-level="error"] [data-ir="line"]').first.wait_for()
                capture(writer,"quality-correction")
                writer.locator('#ir-issues [data-level="error"] [data-ir="line"]').first.click()
                assert '+9pt' in writer.input_value("#dw-text")
                writer.fill("#dw-text",initial)
                writer.click('[data-dw="save-head"]')
                writer.wait_for_selector('#ir-status:is([data-kind="warning"],[data-kind="ok"])',state='attached')
                if writer.locator('#anomaly-drawer').is_visible():
                    writer.locator('#anomaly-drawer [data-dw="close"]').first.click()
                menu(writer,"more")
                capture(writer,"more")
                writer.click('[data-nps-open="anomaly-tech"]')
                writer.locator("#nps-search-details").wait_for()
                assert "质量对照" not in writer.inner_text("#anomaly-tech")
                writer.locator("#anomaly-tech > summary").click()
                writer.set_viewport_size({"width":390,"height":844})
                writer.locator(".nps-bar").scroll_into_view_if_needed()
                capture(writer,"draft-mobile")
                menu(writer,"export")
                capture(writer,"export-mobile")
                writer.keyboard.press("Escape")
                assert not writer.locator("#anomaly-dl-excel").is_visible()
                writer.set_viewport_size({"width":1360,"height":900})
                menu(writer,"export")
                with writer.expect_download(timeout=15000) as dl:
                    writer.click("#anomaly-dl-word")
                assert dl.value.suggested_filename.endswith('.docx')
                assert '链接' in writer.locator('#ir-verified').text_content()
                menu(writer,"export")
                with writer.expect_download(timeout=15000) as dl:
                    writer.click("#anomaly-dl-excel")
                assert dl.value.suggested_filename.endswith('.xlsx')
                menu(writer,"export")
                with writer.expect_download(timeout=15000) as dl:
                    writer.click("#ir-compact")
                dl.value.save_as(str(folder/"quality-brief.docx"))
                with zipfile.ZipFile(folder/"quality-brief.docx") as z:
                    doc=z.read("word/document.xml").decode("utf8")
                    assert "示例仓储" in doc and "目录" not in doc and "数据来源" not in doc
                    assert "https://example.test/article" in z.read("word/_rels/document.xml.rels").decode()
                menu(writer,"more")
                writer.click("#project-share")
                check=modal(writer).locator(".pr-excerpts input[type=checkbox]")
                check.first.wait_for()
                assert check.count()==1 and not check.first.is_checked()
                assert btn(writer,"确认分享 0 段").is_disabled()
                assert "仅作者可见" not in modal(writer).inner_text()
                check.first.check()
                capture(writer,"project-share")
                btn(writer,"确认分享 1 段").click()
                modal(writer).wait_for(state="detached")
                assert "已分享 1 段" in writer.locator("#project-notice").text_content()
                editor=login("editor")
                nps(editor)
                browse(editor)
                modal(editor).locator('input[type=search]').fill("配送")
                modal(editor).get_by_text("示例仓储",exact=False).first.wait_for()
                assert "仅作者可见" not in modal(editor).inner_text()
                assert btn(editor,"撤回").count()==0
                capture(editor,"project-library")
                editor.set_viewport_size({"width":390,"height":844})
                capture(editor,"project-library-mobile")
                btn(editor,"用作往期参考").click()
                assert editor.input_value("#project-context")
                outside=login("outside")
                nps(outside)
                browse(outside)
                modal(outside).get_by_text("你还没有加入项目组",exact=False).wait_for()
                assert "示例仓储" not in modal(outside).inner_text()
                browse(writer)
                btn(writer,"撤回").click()
                btn(writer,"确认撤回").click()
                modal(writer).get_by_text("共 0 段",exact=True).wait_for()
                browse(editor)
                modal(editor).get_by_text("共 0 段",exact=True).wait_for()
                reopened=login("writer")
                nps(reopened)
                if not reopened.locator("#anomaly-history").is_visible():
                    reopened.click('#nps-history-toggle')
                reopened.locator('#anomaly-history-list button[data-hist-act="open"]').first.click()
                prior_panel=reopened.locator('#nps-draft-follow #ir-follow:not([hidden])')
                prior_panel.wait_for(state='attached')
                menu(reopened,"more")
                reopened.click('[data-nps-open="ir-follow"]')
                assert prior_panel.locator('input[name=note]').first.input_value()=='核对这次访谈覆盖范围'
                assert not errors,errors
                print("PASS: create, upload, draft, opt-in, read, isolate, withdraw, 390 px",flush=True)
            except Exception:
                for i,page in enumerate([p for context in browser.contexts for p in context.pages]):
                    page.screenshot(path=str(folder/f"issue{i}.png"))
                    print(i,"modal:",modal(page).inner_text()[:500] if modal(page).count() else page.inner_text("body")[-280:],flush=True)
                print("errors",errors,flush=True)
                raise
            finally:
                browser.close()
    finally:
        server.shutdown()
        server.server_close()
