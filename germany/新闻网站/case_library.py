"""Owner-scoped local writing examples. No news facts are supplied to the generator."""

import hashlib
import json
import logging
import re
import sqlite3
from collections import Counter
from contextlib import closing, contextmanager
from contextvars import ContextVar
from urllib.parse import urlsplit, parse_qsl, urlencode
import research_plan as plan
import runtime_paths
import kpi_table_reader
import threading

log = logging.getLogger(__name__)
REASONS = {
    "no_body": "缺少可核对的正文",
    "context": "仅背景",
    "invalid_url": "来源不完整",
    "duplicate": "重复材料",
    "period": "不在比较期内",
    "limited_offer": "优惠有条件",
    "other_market": "其他市场",
    "terms_review": "条款待核对",
    "item_offer": "限定商品",
    "flat": "指标持平",
    "brand_unknown": "品牌待核对",
    "unclear": "方向不明确",
    "unavailable": "模型不可用",
}

_SCHEMA = """
CREATE TABLE IF NOT EXISTS imports (
  id INTEGER PRIMARY KEY, owner TEXT NOT NULL, project TEXT NOT NULL, kind TEXT NOT NULL,
  digest TEXT NOT NULL, created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS imports_by_owner ON imports(owner,kind,project,id);
CREATE TABLE IF NOT EXISTS examples (
  batch INTEGER NOT NULL, market TEXT NOT NULL, item TEXT NOT NULL,
  FOREIGN KEY(batch) REFERENCES imports(id)
);
CREATE INDEX IF NOT EXISTS examples_by_market ON examples(batch,market);
"""
_WRITE_LOCK = threading.RLock()
_PROJECT_REFERENCES = ContextVar("nps_project_references", default=())


@contextmanager
def project_references(rows):
    """Temporary writing context only. Never place shared excerpts on the saved personal run."""
    token = _PROJECT_REFERENCES.set(tuple(rows))
    try:
        yield
    finally:
        _PROJECT_REFERENCES.reset(token)


def _save(db, owner, project, kind, batch):
    # Remember each confirmed export revision. An empty revision revokes earlier feedback.
    payload = [
        json.dumps(c, ensure_ascii=False, sort_keys=True)
        for c in batch
        if c.get("market") in plan.MARKET_NAMES
    ]
    if not payload and kind != "CS":
        return
    digest = hashlib.sha256("\n".join(payload).encode()).hexdigest()
    previous = db.execute(
        "SELECT digest FROM imports WHERE owner=? AND project=? AND kind=? ORDER BY id DESC LIMIT 1",
        (owner, project, kind),
    ).fetchone()
    if previous and previous[0] == digest:
        return
    row = db.execute(
        "INSERT INTO imports(owner,project,kind,digest) VALUES(?,?,?,?)", (owner, project, kind, digest)
    )
    db.executemany(
        "INSERT INTO examples(batch,market,item) VALUES(?,?,?)",
        [(row.lastrowid, json.loads(raw)["market"], raw) for raw in payload],
    )


def merge(*sets):
    unique = {}
    for cases in sets:
        for c in cases:
            key = (c.get("market"), c["brand"], c["period"], c["text"], c["long"], c["direction"])
            unique.setdefault(key, c)
    return list(unique.values())


def library(run, save=None):
    owner, project = run.get("owner_key"), run.get("run_id")
    market = run.get("country_code")
    local = list(run.get("writing_cases") or [])
    visible = [c for c in local if c.get("market") in ("", market)]
    if not owner or not project:
        return visible
    owner = hashlib.sha256(str(owner).encode()).hexdigest()
    path = runtime_paths.data_path("runtime_data", "nps_library.sqlite3")
    if save is None and not path.exists():
        return visible
    path.parent.mkdir(exist_ok=True, parents=True)
    with _WRITE_LOCK, closing(sqlite3.connect(path, timeout=6)) as db, db:
        db.executescript(_SCHEMA)
        if save is not None:
            _save(db, owner, project, *save)
        rows = db.execute(
            """
            SELECT i.kind,e.item FROM imports i JOIN examples e ON e.batch=i.id
            WHERE i.owner=? AND e.market=? AND (i.kind!='CS' OR
                (i.project!=? AND i.id IN (SELECT MAX(id) FROM imports WHERE owner=? AND kind='CS' GROUP BY project)))
            ORDER BY i.id DESC, e.rowid""",
            (owner, market, project, owner),
        )
        return merge((dict(json.loads(raw), origin=kind) for kind, raw in rows), visible)


def confirmed(run, edits):
    result = []
    rep = run.get("last_report") or {}
    for pi, brief in enumerate(rep.get("platform_briefs") or []):
        for li, line in enumerate(brief.get("rich") or []):
            e = edits.get(f"{pi}-{li}") or {}
            if (
                not isinstance(e, dict)
                or e.get("pending")
                or e.get("deleted")
                or e.get("claim_ok") is not True
                or line.get("kind") != "group"
            ):
                continue
            if line.get("period_review") and e.get("period_ok") != (
                line.get("period_review_key") or "reviewed"
            ):
                continue
            if not isinstance(e.get("claim"), str):
                continue
            claim = e["claim"].strip()[:350]
            gaps = {1 if i["gap"] > 0 else -1 for i in line.get("items", []) if i.get("gap")}
            if (
                not claim
                or len(gaps) != 1
                or claim.rstrip("。；;") == str(line.get("claim") or "").strip().rstrip("。；;")
            ):
                continue
            labels = "、".join(i.get("label", "") for i in line["items"])[:110]
            result.append(
                dict(
                    brand=brief["platform"],
                    market=run["country_code"],
                    period=str(line.get("period", "")).split("→")[-1].strip(),
                    direction=gaps.pop(),
                    long=line.get("horizon") == "long",
                    topics=plan.dimensions(labels) + [line.get("dimension", "")],
                    text=labels + "：" + claim,
                    before=str(line.get("claim", ""))[:350],
                    metric=labels,
                    source=str(run.get("source_filename") or "归因稿")[:150],
                    location=line.get("group_id", ""),
                    version=rep.get("generated_at"),
                    heading=line.get("horizon_title", ""),
                )
            )
    return result


def profile(cases, market):
    rows = [c for c in cases if c.get("market") == market]
    edits = [c for c in rows if c.get("origin") == "CS"]
    original = [c for c in rows if c.get("origin") != "CS"]
    known_periods = [k for c in original if (k := period_value(c.get("period", "")))]
    latest = max(known_periods, default=None)
    recent = [c for c in original if period_value(c.get("period", "")) == latest] if latest else original
    base = edits[:40] or recent[:100]
    # Only infer a compact layout from an actual unheaded, multi-item Word table.
    compact = len(recent) >= 2 and all(c.get("heading") == "" and not c.get("long") for c in recent)
    heads = {}
    for key, allowed in [
        ("current", ("本季度变化", "本季变化", "本期变化", "本季度表现")),
        ("long", ("长线看", "长期趋势", "长期变化", "长线变化")),
    ]:
        common = Counter(c.get("heading") for c in recent or rows if c.get("heading") in allowed)
        if common:
            heads[key] = common.most_common(1)[0][0]
    lengths = sorted(len(re.split("[（(①]", c["text"].split("：", 1)[-1])[0]) for c in base)
    size = max(40, min(120, lengths[len(lengths) // 2])) if base else None
    cautious = sum(bool(re.search("可能|或与|或受|有待|推测", c["text"])) for c in base)
    layout = (
        "简版总述" if compact else "本期与长线" if heads.get("long") else "本期分组" if heads else "通用格式"
    )
    label = plan.MARKET_NAMES.get(market, market or "") + " · " + layout
    if edits:
        label += f" · 已参考 {len(edits)} 条确认修改"
    return dict(
        label=label,
        heads=heads,
        size=size,
        cautious=bool(base and cautious * 2 >= len(base)),
        compact=compact,
        layout=layout,
        feedback=len(edits),
        example_count=len(rows),
    )


def period_value(label):
    key = kpi_table_reader.period_key(str(label or ""))
    return key[1:3] if key and key[0] == "d" else None


def as_of(cases, period):
    key = period_value(period)
    if not key:
        return cases
    result = []
    for c in cases:
        previous = period_value(c.get("period", ""))
        if not previous or previous <= key:
            result.append(c)
    return result


def prepare(run, sections):
    try:
        cases = library(run)
    except Exception:
        log.exception("Local case index unavailable")
        cases = run.get("writing_cases") or []
    if _PROJECT_REFERENCES.get():
        cases = merge(cases, [c for c in _PROJECT_REFERENCES.get() if c["market"] == run.get("country_code")])
    cases = as_of(cases, next((s["curr_period"] for s in sections if s.get("curr_period")), ""))
    profile_data = profile(cases, run.get("country_code"))
    for s in sections:
        key = s.get("horizon")
        if key in profile_data["heads"] and s.get("title") in ("本季度变化", "长线看"):
            s["title"] = profile_data["heads"][key]
    return cases, profile_data


def apply_profile(briefs, template):
    if not template.get("compact"):
        return
    import platform_attribution

    for brief in briefs:
        rich = brief.get("rich") or []
        titles = [line for line in rich if line.get("kind") == "title"]
        if (
            len(titles) != 1
            or titles[0].get("horizon") != "current"
            or any("（" in s.get("text", "") for s in titles[0].get("segments", []))
        ):
            continue
        brief["compact"] = True
        brief["rich"] = [line for line in rich if line.get("kind") != "title"]
        brief["attribution"] = "\n".join(platform_attribution.rich_line_text(line) for line in brief["rich"])
        if brief["rich"]:
            brief["rich"][0]["compact"] = True


def guidance(run, brand, cases, template):
    same = [
        c for c in cases if c.get("market") == run.get("country_code") and plan.brand_match(c["brand"], brand)
    ]
    feedback = [c for c in same if c.get("origin") == "CS"]
    selected = feedback or same
    hint = plan.style_guidance({**run, "writing_cases": selected}, brand) if selected else ""
    if feedback:
        template = profile(feedback, run.get("country_code"))
    if template["size"]:
        hint = re.sub(r"归因句约\d+字。", "", hint) + f"按本市场写法，归因句约{template['size']}字。"
        if template["cautious"]:
            hint += "对间接证据沿用审慎语气，写明可能性。"
    return hint


def describe_group(group, checks, cases=(), brand="", market=""):
    """Convey bounded review flags, never historical wording or a synthetic truth score."""
    review = checks.get(group.get("group_id"), [])
    if review:
        group["raw_direction_review"] = [
            {"question": g["question"], "comparison": g["result"]} for g in review
        ]
    if not cases or group.get("direction") not in ("上升", "下降"):
        return
    metrics = "、".join(group.get("metrics") or [])
    options = [
        dict(
            brand=brand,
            dimension=d,
            label=metrics[:120],
            question="",
            gap=1 if group["direction"] == "上升" else -1,
            horizon="long" if group.get("horizon", "").startswith("长线") else "current",
        )
        for d in plan.dimensions(metrics)
    ]
    similar, _ = rank([c for c in cases if c.get("market") == market], options)
    if similar:
        style = profile(similar, market)
        group["writing_style"] = {
            "归因句建议字数": style["size"],
            "语气": "保留不确定性" if style["cautious"] else "简洁陈述已知事实",
        }


def messages(base, run, brand, cases, template, checks, groups):
    if cases:
        base[0]["content"] += "\n" + guidance(run, brand, cases, template)
    if any(g.get("writing_style") for g in groups):
        base[0]["content"] += "\n优先参考各组 writing_style 的句长和语气，始终以本组材料为限。"
    if any(checks.get(g.get("group_id")) for g in groups):
        base[0]["content"] += (
            "\n原文方向核查仅对照指标变化。证据不足时保留不确定性。反向或冲突时写明存在不同方向材料，不能断言因果。"
        )
    return base


def rank(cases, options, note=""):
    pool, queries = [], []
    for o in options:
        if not o.get("gap") or o.get("question") == "NPS":
            continue
        queries.append(
            (
                o,
                f"{o['brand']} {o['label']} {o['dimension']} "
                + ("上升" if o["gap"] > 0 else "下降")
                + " "
                + note[:120],
            )
        )
    if not queries:
        return [], "未选择指标"
    topics = [set(plan.dimensions(o["label"])) | {o["dimension"]} for o, _ in queries]
    brands = {}
    for c in cases:
        if c["brand"] not in brands:
            brands[c["brand"]] = [
                i for i, (o, _) in enumerate(queries) if plan.brand_match(c["brand"], o["brand"])
            ]
        indices = [
            i
            for i in brands[c["brand"]]
            if c["direction"] * queries[i][0]["gap"] > 0
            and c["long"] == (queries[i][0]["horizon"] == "long")
            and (topics[i].intersection(c["topics"]) or not any(c["topics"]))
        ]
        if indices:
            pool.append((c, indices))
    if not pool:
        return [], "无匹配"
    try:
        import semantic_retrieval as sem

        vectors, state = sem.prepare([c["text"] for c, _ in pool])
        if vectors is None:
            raise RuntimeError(state)
        active = sorted({i for _, indices in pool for i in indices})
        columns = {i: j for j, i in enumerate(active)}
        scores = vectors @ sem.encode([queries[i][1] for i in active], "query").T
        ranked = [(max(float(scores[j, columns[i]]) for i in idx), c) for j, (c, idx) in enumerate(pool)]
        ranked = [
            (s + (0.025 if c.get("origin") == "CS" else 0), c)
            for s, c in ranked
            if any(c["topics"]) or s >= 0.82
        ]
        mode = "E5 向量检索"
    except Exception:

        def lexical(label, case):
            return sum(label[j : j + 2] in case["text"] for j in range(len(label) - 1))

        ranked = [
            (max(lexical(queries[i][0]["label"], c) for i in idx), c) for c, idx in pool if any(c["topics"])
        ]
        mode = "关键词检索（向量不可用）"
    return [
        {k: v for k, v in c.items() if k not in ("before", "version")}
        for _, c in sorted(ranked, key=lambda x: -x[0])[:6]
    ], mode


def _identity(url):
    try:
        parts = urlsplit(url)
        if parts.scheme not in ("http", "https") or not parts.hostname or parts.username is not None:
            return "", ""
        host = parts.hostname.removeprefix("www.")
        params = [
            (k, v)
            for k, v in parse_qsl(parts.query, keep_blank_values=True)
            if not k.lower().startswith("utm_") and k.lower() not in ("fbclid", "gclid")
        ]
        return host, host + parts.path.rstrip("/") + "?" + urlencode(sorted(params))
    except ValueError:
        return "", ""


def _raw_review(card, row, body, check, market):
    if (
        not body
        or row.get("content_access") in ("snippet", "paywall", "partial_paywall")
        or row.get("content_method") in ("snippet", "paywall", "partial_paywall")
        or row.get("article_body_fetch_status") == "snippet"
    ):
        return "no_body"
    if (
        card.get("_is_macro_clue")
        or card.get("role") == "background"
        or card.get("geo_scope") in ("foreign", "other_market", "other_country", "global")
    ):
        return "context"
    if check.get("status") not in ("aligned", "opposite", "unclear"):
        return check.get("status", "unclear")
    try:
        import local_nli

        result = local_nli.judge(body, check["label"], check["brand"], check["gap"], market)
        excerpt = (result.get("scope_quote") or result.get("premise") or "").strip()
        check["raw_excerpt"] = excerpt[:300] if excerpt and excerpt in body else body[:250]
        check["raw_method"] = result.get("decision_method", "")
        return result["status"]
    except Exception:
        return "unavailable"


def crosscheck(cards, rows, market="", reuse=False, out_of_period=None):
    """Group per indicator. Directional agreement is not a causal conclusion."""
    groups = {}
    for card in cards:
        row = rows.get(card.get("article_id"), {})
        body = str(row.get("article_body_excerpt") or row.get("body_excerpt") or "").strip()
        if reuse and not card.get("raw_reviewed"):
            continue
        url = str(card.get("url") or row.get("article_url") or "")
        if not reuse:
            card["raw_reviewed"] = True
            card["raw_url"] = url
        else:
            url = card.get("raw_url") or url
        host, key = _identity(url)
        digest = (
            card.get("body_hash")
            if reuse
            else hashlib.sha256(re.sub(r"\W", "", body.lower()).encode()).hexdigest()
        )
        if not reuse:
            card["body_hash"] = digest
        for check in card.get("local_nli", []):
            k = (card.get("anomaly_id"), check.get("brand"), check.get("question"), check.get("segment"))
            group = groups.setdefault(
                k,
                dict(
                    label=check.get("label"),
                    votes=[],
                    seen=set(),
                    question=check.get("question"),
                    excluded=Counter(),
                    segment=check.get("segment"),
                    brand=check.get("brand"),
                ),
            )
            status = check.get("raw_status") if reuse else None
            if not reuse:
                status = _raw_review(card, row, body, check, market) if host else "invalid_url"
                check["raw_status"] = status
            if out_of_period and out_of_period(card):
                status = "period"
            if status not in ("aligned", "opposite") or not host or not digest:
                group["excluded"][status or "unclear"] += 1
                continue
            if digest in group["seen"] or key in group["seen"]:
                group["excluded"]["duplicate"] += 1
                continue
            group["seen"].update([digest, key])
            group["votes"].append(
                dict(
                    status=status,
                    source=host,
                    article=card.get("article_id"),
                    url=url,
                    date=card.get("published_at") or "",
                    published_at=card.get("published_at"),
                    effective_date=card.get("effective_date"),
                    event_date=card.get("event_date"),
                    excerpt=check.get("raw_excerpt", ""),
                )
            )
            if (
                (status == "opposite" and card["role"] in ("main", "support"))
                or (status == "aligned" and card["role"] == "contradict")
            ) and not reuse:
                card.update(role="review", role_label="待复核", role_reason="原文单独核查与建议用途相反")
    results = {}
    for k, g in groups.items():
        g.pop("seen")
        g["result"] = conclusion(g["votes"])
        results.setdefault(k[0], []).append(g)
    return results


def conclusion(items):
    votes = {v["status"] for v in items}
    return (
        "存在相反证据"
        if len(votes) > 1
        else "方向一致"
        if "aligned" in votes
        else "方向相反"
        if votes
        else "证据不足"
    )


def current_evidence(audit, expired):
    updated = []
    for g in audit:
        remaining = [v for v in g["votes"] if not expired(v)]
        excluded = Counter(g.get("excluded", {}))
        if len(remaining) < len(g["votes"]):
            excluded["period"] += len(g["votes"]) - len(remaining)
        updated.append(
            {
                **g,
                "votes": remaining,
                "result": conclusion(remaining),
                "excluded": dict(excluded),
                "exclusions": [f"{REASONS.get(k, k)} {n}" for k, n in excluded.items()],
            }
        )
    return updated


def attach_checks(briefs, cross):
    for brief in briefs:
        for line in brief.get("rich", []):
            if line.get("kind") != "group":
                continue
            by_question = {c["question"]: c for c in cross.get(line.get("group_id"), [])}
            audit = [
                by_question.get(i["question_id"])
                or dict(
                    question=i["question_id"],
                    label=i.get("label", ""),
                    brand=brief.get("platform"),
                    votes=[],
                    excluded={},
                    result="证据不足",
                )
                for i in line.get("items", [])
            ]
            for group in audit:
                group["exclusions"] = [f"{REASONS.get(k, k)} {n}" for k, n in group["excluded"].items()]
            line["crosscheck"] = audit
            if any(c["result"] in ("方向相反", "存在相反证据") for c in audit):
                line.update(
                    evidence_status="contradict",
                    evidence_status_label="存在相反证据",
                    evidence_badge_class="evidence-badge-contradict",
                )
