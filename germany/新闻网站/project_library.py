"""Curated attribution excerpts. Personal imports and drafts never enter this database."""
from __future__ import annotations

import hashlib
import json
import math
import re
import sqlite3
import unicodedata
import uuid
from contextlib import contextmanager

import research_plan
import runtime_paths


class LibraryError(ValueError):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


_SCHEMA = """
CREATE TABLE IF NOT EXISTS projects(
  id TEXT PRIMARY KEY, name TEXT NOT NULL, normalized TEXT NOT NULL UNIQUE,
  version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS members(
  project TEXT NOT NULL REFERENCES projects(id), member TEXT NOT NULL,
  PRIMARY KEY(project,member)
);
CREATE INDEX IF NOT EXISTS member_access ON members(member,project);
CREATE TABLE IF NOT EXISTS excerpts(
  id TEXT PRIMARY KEY, project TEXT NOT NULL REFERENCES projects(id),
  author TEXT NOT NULL, source_run TEXT NOT NULL, source_version TEXT NOT NULL,
  line_key TEXT NOT NULL, market TEXT NOT NULL, snapshot TEXT NOT NULL,
  shared_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, withdrawn_at TEXT
);
CREATE UNIQUE INDEX IF NOT EXISTS current_excerpt
 ON excerpts(project,author,source_run,line_key) WHERE withdrawn_at IS NULL;
CREATE INDEX IF NOT EXISTS project_market ON excerpts(project,market,withdrawn_at);
CREATE INDEX IF NOT EXISTS excerpt_source ON excerpts(author,source_run,source_version);
"""


def database_path():
    return runtime_paths.data_path("runtime_data", "nps_projects.sqlite3")


@contextmanager
def connection(write=False):
    path = database_path()
    path.parent.mkdir(exist_ok=True, parents=True)
    db = sqlite3.connect(path, timeout=8)
    db.row_factory = sqlite3.Row
    try:
        db.execute("PRAGMA foreign_keys=ON")
        if not db.execute("PRAGMA user_version").fetchone()[0]:
            db.executescript(_SCHEMA + "PRAGMA user_version=1;")
        with db:
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield db
    finally:
        db.close()


def require_member(db, member, project):
    row = db.execute(
        """SELECT p.* FROM projects p JOIN members m ON p.id=m.project
           WHERE m.member=? AND p.id=?""", (member, project)
    ).fetchone()
    if not row:
        raise LibraryError("你不在这个项目组中，请刷新项目列表。", 403)
    return row


def list_projects(member, *, manage=False):
    with connection() as db:
        if manage:
            groups = [dict(r, members=[]) for r in db.execute(
                "SELECT id,name,version FROM projects ORDER BY name"
            )]
            by_id = {r["id"]: r for r in groups}
            for row in db.execute("SELECT project,member FROM members ORDER BY member"):
                by_id[row["project"]]["members"].append(row["member"])
            return groups
        return [dict(r) for r in db.execute(
            """SELECT p.id,p.name,p.version FROM members m JOIN projects p ON p.id=m.project
               WHERE m.member=? ORDER BY p.name""", (member,)
        )]


def save_project(project, name, members, version, allowed):
    name = " ".join(unicodedata.normalize("NFKC", str(name or "")).split())
    if not 1 <= len(name) <= 60 or re.search(r"[\x00-\x1f<>]", name):
        raise LibraryError("请填写 1 到 60 字的项目名称，不能包含尖括号。")
    if (not isinstance(members, list) or not all(isinstance(m, str) and m in allowed for m in members)):
        raise LibraryError("成员名单已变更，请刷新后重新选择。", 409)
    selected = set(members)
    with connection(write=True) as db:
        if db.execute("SELECT 1 FROM projects WHERE normalized=? AND id!=?", (name.casefold(), project)).fetchone():
            raise LibraryError("项目名称已存在，请换个名称。", 409)
        if project:
            updated = db.execute(
                "UPDATE projects SET name=?,normalized=?,version=version+1 WHERE id=? AND version=?",
                (name, name.casefold(), project, version)
            )
            if not updated.rowcount:
                raise LibraryError("其他管理员已更新这个项目，请刷新后重试。", 409)
        else:
            if not selected:
                raise LibraryError("请至少选择一位项目成员。")
            project = uuid.uuid4().hex
            db.execute("INSERT INTO projects(id,name,normalized) VALUES(?,?,?)", (project, name, name.casefold()))
        old = {r[0] for r in db.execute("SELECT member FROM members WHERE project=?", (project,))}
        for uid in old - selected:
            _remove_member(db, project, uid)
        db.executemany("INSERT INTO members(project,member) VALUES(?,?)", [(project, m) for m in selected - old])
    return project


def _remove_member(db, project, uid):
    db.execute("DELETE FROM members WHERE project=? AND member=?", (project, uid))
    db.execute("""UPDATE excerpts SET withdrawn_at=CURRENT_TIMESTAMP
                  WHERE author=? AND project=? AND withdrawn_at IS NULL""", (uid, project))


def remove_account(uid):
    if not database_path().is_file():
        return
    with connection(write=True) as db:
        for row in db.execute("SELECT project FROM members WHERE member=?", (uid,)).fetchall():
            _remove_member(db, row[0], uid)
            db.execute("UPDATE projects SET version=version+1 WHERE id=?", (row[0],))


def withdraw_source(uid, run_id, version=""):
    if not database_path().is_file():
        return
    with connection(write=True) as db:
        db.execute("""UPDATE excerpts SET withdrawn_at=CURRENT_TIMESTAMP
                      WHERE author=? AND source_run=? AND (?='' OR source_version=?) AND withdrawn_at IS NULL""",
                   (uid, run_id, version, version))


def withdraw(member, project, item_id):
    with connection(write=True) as db:
        require_member(db, member, project)
        changed = db.execute("""UPDATE excerpts SET withdrawn_at=CURRENT_TIMESTAMP
            WHERE id=? AND project=? AND author=? AND withdrawn_at IS NULL""", (item_id, project, member))
        if not changed.rowcount:
            raise LibraryError("这条分享已撤回，或不属于当前账号。", 404)


def _signature(payload):
    return hashlib.sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def _clean(text):
    return " ".join(str(text or "").split())


def _candidate(brand, market, line, edit):
    # Copy only text the author previews. Never copy citations, respondent notes or source filenames.
    if (line.get("kind") != "group" or line.get("period_review") or line.get("added")
            or not isinstance(edit, dict) or edit.get("pending") or edit.get("deleted")):
        return None
    changed = "claim" in edit or edit.get("removed") or edit.get("extra")
    if changed and edit.get("claim_ok") is not True:
        return None
    if any(r.get("result") in ("存在相反证据", "方向相反") for r in line.get("crosscheck") or []):
        return None
    if line.get("evidence_status") not in ("direct","indirect","missing"):
        return None
    refs = line.get("refs") or []
    removed = {str(x) for x in (edit.get("removed") or [])}
    kept = [r for i, r in enumerate(refs) if str(i) not in removed]
    extra = [r for r in edit.get("extra") or [] if isinstance(r, dict) and _clean(r.get("text"))]
    if any(r.get("opposite") for r in [*kept, *extra] if isinstance(r, dict)):
        return None
    if (not kept and not extra) or (line.get("evidence_status") == "missing" and not extra):
        return None
    raw_claim = edit.get("claim", line.get("claim"))
    if not isinstance(raw_claim, str):
        return None
    claim = _clean(raw_claim)
    items = line.get("items") or []
    gaps = [i.get("gap") for i in items if isinstance(i.get("gap"), (int, float)) and math.isfinite(i["gap"]) and i["gap"]]
    directions = {1 if gap > 0 else -1 for gap in gaps}
    if not claim or not brand or len(directions) != 1 or len(gaps) != len(items):
        return None
    labels = "、".join(_clean(i.get("label")) for i in items if _clean(i.get("label")))
    period = _clean(line.get("period")).split("→")[-1].strip()
    if not labels or len(labels) > 240 or len(claim) > 600 or len(brand) > 100 or len(period) > 70:
        return None
    if re.search(r"https?://|www\.|\S+@\S+|auth_session=|(?:api[_ -]?key|bearer)\s*[:= ]|待核实|待核查|暂无依据",
                 " ".join((claim, labels, brand, period)), re.I):
        return None
    return dict(brand=brand, market=market, period=period, direction=directions.pop(),
                long=line.get("horizon") == "long", text=labels + "：" + claim,
                metric=labels, topics=list(dict.fromkeys(research_plan.dimensions(labels) + [_clean(line.get("dimension"))])))


def candidates(run, briefs):
    report = run.get("last_report") or {}
    version = report.get("generated_at")
    market = run.get("country_code")
    if not version or market not in research_plan.MARKET_NAMES:
        raise LibraryError("请先生成有明确市场和版本的归因稿。")
    saved = run.get("report_edits") or {}
    valid = saved.get("report_generated_at") == version
    edits = (saved.get("edits") or {}) if valid else {}
    eligible = {}
    total = 0
    for pi, brief in enumerate(briefs):
        for li, line in enumerate(brief.get("rich") or []):
            if line.get("kind") != "group":
                continue
            key = f"{pi}-{li}"
            total += 1
            item = _candidate(_clean(brief.get("platform")), market, line, edits.get(key, {}))
            if item:
                eligible[key] = item
    return eligible, total


def review(member, project, run, briefs, *, selected=None, expected=None):
    run_id = run["run_id"]
    version = run["last_report"]["generated_at"]
    options, total = candidates(run, briefs)
    with connection(write=selected is not None) as db:
        group = require_member(db, member, project)
        previous = {r["line_key"]: r for r in db.execute(
            """SELECT id,line_key,source_version,snapshot FROM excerpts
               WHERE author=? AND project=? AND source_run=? AND withdrawn_at IS NULL""",
            (member, project, run_id))}
        revision = _signature([member, project, group["version"], run_id, version, options,
                               sorted(row["id"] for row in previous.values())])
        if selected is None:
            return dict(revision=revision, excluded=total - len(options), entries=[
                dict(key=k, **{f: v[f] for f in ("brand", "market", "period", "text", "direction", "long")},
                     shared=k in previous and previous[k]["source_version"] == version
                     and json.loads(previous[k]["snapshot"]) == v) for k, v in options.items()
            ])
        if revision != expected:
            raise LibraryError("项目成员、分享或归因稿有更新，请重新预览。", 409)
        if not isinstance(selected, list) or not selected or not all(isinstance(k, str) and k in options for k in selected):
            raise LibraryError("请只勾选预览中可分享的段落。")
        published = 0
        for key in dict.fromkeys(selected):
            entry = options[key]
            old = previous.get(key)
            if old and old["source_version"] == version and json.loads(old["snapshot"]) == entry:
                continue
            if old:
                db.execute("UPDATE excerpts SET withdrawn_at=CURRENT_TIMESTAMP WHERE id=?", (old["id"],))
            db.execute("""INSERT INTO excerpts(id,project,author,source_run,source_version,line_key,market,snapshot)
                        VALUES(?,?,?,?,?,?,?,?)""",
                       (uuid.uuid4().hex, project, member, run_id, version, key, entry["market"],
                        json.dumps(entry, ensure_ascii=False)))
            published += 1
        return dict(count=published)


def excerpts(member, project, *, market="", query="", mine=False, exclude_run="", offset=0, limit=40):
    with connection() as db:
        group = require_member(db, member, project)
        args = [project]
        where = ["project=?", "withdrawn_at IS NULL"]
        for clause, value in [("market=?", market), ("author=?", member if mine else ""), ("source_run<>?", exclude_run)]:
            if value:
                where.append(clause)
                args.append(value)
        if query:
            for token in _clean(query).split()[:6]:
                where.append("instr(lower(json_extract(snapshot,'$.brand')||' '||json_extract(snapshot,'$.period')||' '||json_extract(snapshot,'$.text')||' '||market),lower(?))>0")
                args.append(token)
        condition = " AND ".join(where)
        count = db.execute("SELECT count(*) FROM excerpts WHERE " + condition, args).fetchone()[0]
        rows = db.execute("""SELECT id,snapshot,author,shared_at FROM excerpts WHERE """ + condition +
                          " ORDER BY shared_at DESC,rowid DESC LIMIT ? OFFSET ?", (*args, limit, offset))
        result = []
        for row in rows:
            item = json.loads(row["snapshot"])
            item.update(id=row["id"], mine=row["author"] == member, shared_at=row["shared_at"],
                        source=group["name"], origin="项目精选")
            result.append(item)
        return result, count


def references(member, project, run):
    if not project:
        return []
    rows, _ = excerpts(member, project, market=run["country_code"], exclude_run=run["run_id"], limit=-1)
    return [{k: v for k, v in row.items() if k not in ("id", "mine", "shared_at")} for row in rows]
