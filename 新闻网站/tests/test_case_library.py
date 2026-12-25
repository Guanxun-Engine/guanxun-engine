import case_library as lib
import research_context as context
from unittest.mock import patch
import semantic_retrieval as sem


def test_learning(tmp_path, monkeypatch):
    monkeypatch.setenv("MARKET_NEWS_DATA_DIR", str(tmp_path))
    old = dict(
        owner_key="p",
        run_id="one",
        country_code="br",
        last_report=dict(
            platform_briefs=[
                dict(
                    platform="TikTok Shop",
                    rich=[
                        dict(
                            kind="group",
                            claim="old",
                            horizon="current",
                            horizon_title="本季变化",
                            items=[dict(label="配送速度", gap=-2)],
                            dimension="物流配送",
                            period="26Q2 → 26Q3",
                        )
                    ],
                )
            ]
        ),
    )
    assert not lib.confirmed(old, {"0-0": dict(claim="草稿")})
    records = lib.confirmed(old, {"0-0": dict(claim="或与物流积压有关", claim_ok=True)})
    assert not lib.library(old, ("CS", records))
    current = dict(old, run_id="two")
    assert not lib.library(dict(current, owner_key="other"))
    assert not lib.library(dict(current, country_code="mx"))
    sections = [dict(horizon="current", title="本季度变化")]
    pool, template = lib.prepare(current, sections)
    assert sections[0]["title"] == "本季变化"
    hint = lib.guidance(current, "TikTok Shop", pool, template)
    assert "审慎" in hint and "积压" not in hint
    opts = [
        dict(
            question="C1",
            brand="TikTok Shop",
            label="配送速度",
            gap=-2,
            horizon="current",
            dimension="物流配送",
        )
    ]
    with patch.object(sem, "CACHE", tmp_path / "cache.db"):
        hits, mode = lib.rank(pool, opts)
        assert hits[0]["origin"] == "CS" and "before" not in hits[0]
        if sem.MODEL_DIR.exists():
            assert "E5" in mode
        assert not lib.rank(pool, [dict(opts[0], gap=1)])[0]
    lib.library(old, ("CS", []))
    assert not lib.library(current)
    lib.library(old, ("CS", records))
    assert len(lib.library(current)) == 1
    assert not lib.as_of(records, "26Q2")


def test_context():
    target = dict(
        anomaly_id="t", items=[dict(gap=-1, brand="Shopee")], directions=["after_sales", "logistics"]
    )
    blocks = context.query_blocks([target], ["Shopee"], ["ja"])
    assert any("倉庫混雑" in b["block"] and "配送遅延" in b["block"] for b in blocks)
    assert any("ストライキ" in b["block"] and "返金遅延" in b["block"] for b in blocks)
    assert not context.evidence(dict(article_body_excerpt="客服罢工。"), ["refund"])
    assert context.evidence(dict(article_body_excerpt="客服罢工引发退款延迟。"), ["refund"])


def test_dedup_and_conflict():
    cards = [
        dict(
            article_id=i,
            url=f"https://host{i}.test/story",
            anomaly_id="k",
            role="review",
            local_nli=[dict(status="aligned", label="配送速度", gap=-2, brand="Shopee", question="C5")],
        )
        for i in range(4)
    ]
    rows = {i: dict(article_body_excerpt=t) for i, t in enumerate(["delay", "delay", "faster", "delay"])}
    rows[3]["content_access"] = "snippet"
    with patch(
        "local_nli.judge",
        side_effect=lambda text, *args: dict(status="aligned" if text == "delay" else "opposite"),
    ):
        result = lib.crosscheck(cards, rows)
    assert result["k"][0]["result"] == "存在相反证据" and len(result["k"][0]["votes"]) == 2
    assert len(lib.crosscheck(cards, {}, reuse=True)["k"][0]["votes"]) == 2


def test_real_crosscheck(tmp_path):
    import local_nli
    import pytest
    import runpy
    from pathlib import Path
    from openpyxl import load_workbook

    if not (local_nli.MODEL_DIR / "model_quantized.onnx").exists():
        pytest.skip("requires installed local model")
    with patch.object(sem, "CACHE", tmp_path / "vectors.db"):
        rep = runpy.run_path(str(Path(__file__).with_name("test_local_nli.py")))["sample_report"](tmp_path)
    groups = [line for b in rep.platform_briefs for line in b["rich"] if line["kind"] == "group"]
    audit = groups[0]["crosscheck"][0]
    assert audit["result"] == "存在相反证据", audit
    assert not any(v["url"].endswith(("/4", "/5")) for v in audit["votes"])
    book = load_workbook(rep.excel_output_path, read_only=True)
    try:
        values = book["本地方向核查"].values
        columns = next(values)
        row = next(values)
        assert row[columns.index("原文交叉核查")] == audit["result"]
        assert row[columns.index("同向篇数（去重）")] == 1
        assert row[columns.index("反向篇数（去重）")] == 2
    finally:
        book.close()
