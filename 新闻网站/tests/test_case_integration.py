"""Offline acceptance checks for the NPS library, search and report templates."""

import io
import zipfile
from unittest.mock import patch
import pytest
import case_library as library
import research_plan
import hypothesis_search as ideas
import platform_attribution as pa
import anomaly_report as report
import kpi_anomaly as kpi
import xlsx_source_test as crawler
import semantic_retrieval as sem


def document(xml):
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as z:
        z.writestr("word/document.xml", "<document><body>" + xml + "</body></document>")
    return data.getvalue()


def report_table(lines):
    return (
        "<tbl><tr><tc><t>平台</t></tc><tc><t>归因</t></tc></tr><tr><tc><t>TTS</t></tc><tc>"
        + "".join("<p><t>" + s + "</t></p>" for s in lines)
        + "</tc></tr></tbl>"
    )


def test_history_mixed_market_layout_and_untrusted_text(tmp_path, monkeypatch):
    monkeypatch.setenv("MARKET_NEWS_DATA_DIR", str(tmp_path))
    data = document(
        "<p><t>✅BR summary</t></p>"
        + report_table(["✅本季度变化", "[-] 送货速度快：BR9000", "✅长线看", "[+] 卖家：历史记录"])
        + "<p><t>墨西哥总结</t></p>"
        + report_table(["[-]配送速度：MX9001", "[+] MX做平行:整体在线支付体验安全：历史记录"])
    )
    cases = research_plan.read_reference(data, "[MX & BR]2026Q3.docx")
    assert len(cases) == 4 and [c["market"] for c in cases] == ["br", "br", "mx", "mx"]
    assert cases[0]["topics"] == ["物流配送"] and cases[-1]["topics"] == ["支付与安全"]
    owner = dict(run_id="first", country_code="br", owner_key="a")
    assert len(library.library(owner, ("往期稿", cases))) == 2
    assert len(library.library(owner, ("往期稿", cases))) == 2
    second = dict(owner, run_id="two", country_code="mx")
    pool, profile = library.prepare(second, [dict(curr_period="26Q4")])
    assert len(pool) == 2 and profile["compact"] and all(c["market"] == "mx" for c in pool)
    assert not library.library(dict(second, owner_key="b"))
    assert not library.prepare(second, [dict(curr_period="26Q2")])[0]
    assert not library.profile(cases, "br")["compact"]
    brief = {
        "platform": "TikTok Shop",
        "rich": [
            dict(kind="title", horizon="current", segments=[dict(text="✅本季度变化")]),
            dict(kind="headline", segments=[dict(text="本期NPS -1pt")]),
        ],
    }
    both = {
        **brief,
        "rich": brief["rich"] + [dict(kind="title", horizon="long", segments=[dict(text="长线看")])],
    }
    library.apply_profile([brief, both], profile)
    assert brief["compact"] and brief["rich"][0]["kind"] == "headline" and "-1pt" in brief["attribution"]
    assert len(both["rich"]) == 3 and "compact" not in both
    hint = library.guidance(second, "TikTok Shop", pool, profile)
    assert "MX9001" not in hint and "历史记录" not in hint and "归因句" in hint
    opt = dict(
        brand="TikTok Shop",
        dimension="物流配送",
        gap=-1,
        horizon="current",
        label="配送速度",
        question="C6_1",
    )
    with patch.object(sem, "prepare", return_value=(None, "disabled")):
        found, mode = library.rank(pool, [opt])
        assert len(found) == 1 and "MX9001" in found[0]["text"] and "关键词" in mode
        assert not library.rank(pool, [dict(opt, brand="Amazon")])[0]
        assert not library.rank(pool, [dict(opt, horizon="long")])[0]


def test_drafts_and_stale_changes_are_not_learned():
    line = dict(
        kind="group",
        claim="初稿",
        items=[dict(label="退款速度", gap=-0.5)],
        dimension="售后服务",
        period_review=True,
        period_review_key="new",
    )
    run = dict(country_code="br", last_report=dict(platform_briefs=[dict(platform="Amazon", rich=[line])]))
    good = dict(claim="可能与退款积分有关", claim_ok=True, period_ok="new")
    assert library.confirmed(run, {"0-0": good})
    for state in [
        dict(period_ok="old"),
        dict(pending=True),
        dict(deleted=True),
        dict(claim_ok=False),
        dict(claim="初稿。"),
    ]:
        assert not library.confirmed(run, {"0-0": dict(good, **state)})


def test_unidentified_market_is_local_only(tmp_path, monkeypatch):
    monkeypatch.setenv("MARKET_NEWS_DATA_DIR", str(tmp_path))
    rows = research_plan.read_reference(document(report_table(["[-] 配送速度：待确认"])), "往期归因.docx")
    run = dict(run_id="one", owner_key="owner", country_code="japan", writing_cases=rows)
    assert len(library.library(run, ("往期稿", rows))) == 1
    assert not library.library(dict(run, run_id="next", writing_cases=[]))


def target(dim, gap=-1):
    return dict(
        type="平台归因",
        anomaly_id="P0001",
        metric_dimension=dim,
        brands=["Amazon"],
        directions=["logistics" if dim == "物流配送" else "after_sales"],
        items=[dict(brand="Amazon", label=dim, gap=gap, question_id="C6_1" if dim == "物流配送" else "C7_1")],
    )


@pytest.mark.parametrize("market", list(research_plan.MARKET_NAMES))
def test_batch_and_single_queries_reach_engines(market):
    t = target("物流配送")
    plan = kpi.build_search_keyword_plan([t], country_code=market, tracked_brands=["Amazon"])
    query = next(b for b in plan["blocks"] if b["label"].startswith("external_logistics_cause_down_"))
    tasks = crawler.build_anomaly_search_tasks(
        plan["blocks"], "google", ["Amazon"], [], {}, country_code=market
    )
    task = next(t for t in tasks if t["query_label"] == query["label"])
    assert task["task_type"] == "topic_recall" and task["query_strategy"] == "external_logistics"
    assert "Amazon" not in task["query"]
    blocks = report._pick_single_group_search_blocks(t, country_code=market, include_macro=True)
    assert any(b["label"] == "anomaly_macro_general" and b["block"] == query["block"] for b in blocks)
    assert not any(
        b["label"] == "anomaly_macro_general"
        for b in report._pick_single_group_search_blocks(t, country_code=market, include_macro=False)
    )
    assert " OR " in query["block"] and ") (" in query["block"]


@pytest.mark.parametrize("dim", list(ideas.BY_DIM))
def test_scope_and_sign_are_preserved(dim):
    for gap, sign in ((1, "up"), (-1, "down")):
        t = target(dim, gap)
        plan = kpi.build_search_keyword_plan([t], country_code="br")
        blocks = [b for b in plan["blocks"] if "_cause_" in b["label"]]
        assert len(blocks) == 1
        block = blocks[0]
        assert block["brands"] == (["Amazon"] if ideas.BY_DIM[dim] in ideas.BRAND else [])
        assert f"_{sign}_" in block["label"]
        assert block["direction_label"] == ideas.preview([dict(dimension=dim, gap=gap)])[0]
        tasks = crawler.build_anomaly_search_tasks(blocks, "google", ["Amazon"], [], {}, country_code="br")
        assert tasks and tasks[0]["query_label"] == block["label"]
        assert ("Amazon" in tasks[0]["query"]) == bool(block["brands"])


def test_canonical_url_and_scoped_checks():
    cards = [
        dict(
            url=u,
            article_id=i,
            role="review",
            anomaly_id="P1",
            local_nli=[dict(status="aligned", gap=2, label="配送速度", brand="TTS", question="C6_1")],
        )
        for i, u in enumerate(
            [
                "https://www.example.org/a?utm_source=X&id=1",
                "https://example.org/a?id=1",
                "https://example.org/a?id=2",
                "https://example.org/b",
                "https://example.org/c",
                "javascript:bad",
                "https://example.org/d",
            ]
        )
    ]
    rows = {i: dict(article_body_excerpt="正文段落" + str(i)) for i in range(len(cards))}
    cards[3]["_is_macro_clue"] = True
    rows[4]["content_access"] = "paywall"
    cards[6]["geo_scope"] = "other_country"
    with patch("local_nli.judge", return_value=dict(status="aligned", premise="虚构句子")):
        (g,) = library.crosscheck(cards, rows, "br")["P1"]
    assert len(g["votes"]) == 2 and not any("虚构" in v["excerpt"] for v in g["votes"])
    assert g["excluded"] == dict(duplicate=1, context=2, no_body=1, invalid_url=1)


def test_fallback_without_local_model():
    card = dict(
        url="https://example.org/article",
        article_id=1,
        role="review",
        anomaly_id="P1",
        local_nli=[dict(status="aligned", gap=2, label="售后服务", brand="TTS", question="C7_1")],
    )
    with patch("local_nli.judge", side_effect=OSError()):
        (g,) = library.crosscheck([card], {1: dict(article_body_excerpt="候选新闻原文")})["P1"]
    assert g["result"] == "证据不足" and g["excluded"] == dict(unavailable=1)


def test_selection_drives_plan(tmp_path):
    csv = tmp_path / "BR_26Q4.csv"
    csv.write_text(
        "brand,qid,label,prev,curr,CS反馈\nTikTok Shop,C6_1,配送速度快,43,39,\nTikTok Shop,C7_1,退款速度,40,39.9,需解释\nAmazon,C6_1,配送速度快,32,36,\n",
        encoding="utf-8-sig",
    )
    run = kpi.analyze_kpi_file(csv).to_dict()
    run.update(country_code="br", country_label="巴西")
    options = pa.focus_options(run)
    picked = research_plan.focus_matches("TTS 物流下降", options)["ids"]
    assert len(picked) == 1
    run["cs_focus"] = picked + [o["id"] for o in options if o["is_cs"]]
    run["excluded_focus"] = [o["id"] for o in options if o["id"] not in run["cs_focus"]]
    blocks = [b for b in pa.keyword_plan(run)["blocks"] if "_cause_" in b["label"]]
    assert {b["label"] for b in blocks} == {
        "external_logistics_cause_down_pt",
        "external_refund_cause_down_pt",
    }


def test_recheck_scope_and_do_not_leak_wording():
    votes = [
        dict(status="opposite", published_at="2026-12-05"),
        dict(status="aligned", published_at="2026-11-13"),
    ]
    before = [dict(question="C6_1", votes=votes, result="存在相反证据")]
    after = library.current_evidence(before, lambda v: report.after_fieldwork(v, "2026-12-01"))
    assert after[0]["result"] == "方向一致" and after[0]["excluded"]["period"] == 1
    assert len(before[0]["votes"]) == 2
    group = dict(group_id="P0001", metrics=["配送速度快(+1pt)"], direction="上升", horizon="本期")
    cases = [
        dict(
            text="配送速度：可能因历史旧仓库编号986543",
            origin="CS",
            long=False,
            direction=1,
            market="br",
            brand="TTS",
            topics=["物流配送"],
        )
    ]
    with patch.object(sem, "prepare", return_value=(None, "disabled")):
        library.describe_group(group, {"P0001": after}, cases, "TikTok Shop", "br")
    assert group["writing_style"]["语气"] == "保留不确定性"
    assert "986543" not in str(group)
    assert group["raw_direction_review"][0]["comparison"] == "方向一致"
