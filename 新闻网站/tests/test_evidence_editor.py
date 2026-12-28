import report_editor as editor
import survey_bridge as sb
import report_focus as focus
import news_recall
import deep_dive


def test_split_row_uses_own_evidence_only():
    row = dict(
        filtered=True,
        sign="up",
        group_id="x",
        source_group_id="g",
        period="Q3",
        qids=["a"],
        columns=dict(
            performance=[focus.paragraph("商品质量上升")],
            segment=[focus.paragraph("老用户商品质量上涨")],
        ),
    )
    line = dict(
        group_id="g",
        sign="up",
        period="Q3",
        items=[dict(question_id="a", label="商品质量")],
    )
    _, items = editor.material(
        [dict(platform="A", rich=[line])],
        dict(platforms=[dict(platform="A", rows=[row])]),
    )
    assert len(items) == 1 and items[0]["id"] == "detail0"
    assert not editor.valid(items[0], dict(copy="老用户商品质量上涨10pt", use=["人群"]))
    assert not editor.valid(items[0], dict(copy="商品质量可能上涨", use=["人群"]))
    assert not editor.valid(items[0], dict(copy="商品质量明显上涨。", use=["不存在"]))


def test_retry_only_weak_rows_and_preserve_quotes():
    def line(key):
        return dict(
            group_id=key,
            sign="up",
            items=[dict(question_id="a", label="质量")],
            claim="旧稿",
            refs=[dict(survey_qid="a", text="原声 a｜E4A 鞋子材质更扎实")],
        )

    good, weak, manual = line("1"), line("2"), line("3")
    manual["manual"] = True
    writes = []

    def api(messages):
        import json

        batch = json.loads(messages[1]["content"])
        if messages[0]["content"] == editor.WRITER:
            writes.append(len(batch))
            return dict(
                items=[
                    dict(id=x["id"], copy="有买家反馈鞋子材质更扎实。", use=["反馈0"])
                    for x in batch
                ]
            )
        return dict(
            items=[
                dict(
                    id=x["id"],
                    direction=95,
                    clarity=95,
                    synthesis=95,
                    support=45 if x["id"] == "brief1" else 95,
                )
                for x in batch
            ]
        )

    result = editor.polish(
        [dict(platform="A", rich=[good, weak, manual])],
        {},
        api,
        lambda l, v, r: r,
        lambda lines: "",
    )
    assert result["accepted"] == 1 and writes == [2, 1]
    assert good["refs"] and not good["segments"]
    assert weak["claim"] == manual["claim"] == "旧稿"


def test_direction_and_verified_highlight():
    assert not sb.allowed_detail_voice(
        dict(zh="商品质量有波动，希望加强质量管理。"), {"C1_1": 2}, []
    )
    assert not sb.allowed_detail_voice(
        dict(en="The quality varies, there are hits and misses."), {"C1_1": 2}, []
    )
    q = dict(
        text="Faster service.",
        en="Faster service.",
        zh="服务响应更快了。",
        verified_excerpt="响应更快",
        verified_sign="up",
    )
    original = deep_dive.verbatim_reader.report_quote(q)
    parts = deep_dive._quote_paragraphs({}, [q])[0]
    assert focus.text(parts) == original and any(p.get("style") == "up" for p in parts)
    q["verified_excerpt"] = "客服响应更快"
    assert len(deep_dive._quote_paragraphs({}, [q])[0]) == 1


def test_policy_terms_and_scope():
    assert news_recall.pattern("商品正品保真", "japan").search("偽造品の流通防止")
    assert news_recall.pattern("包裹完好", "japan").search("梱包方法の改善")
    assert (
        "出店審査"
        in news_recall.search_terms(dict(items=[dict(label="商家正规可信")]), "japan")[
            0
        ]
    )
