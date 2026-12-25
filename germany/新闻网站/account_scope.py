"""Local account boundaries for the existing Flask UI and its background jobs."""
from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
import hashlib
import json
import os
from pathlib import Path
import sqlite3
from contextlib import closing
from urllib.parse import urlsplit

from flask import g, has_request_context, request

import db_store
import runtime_paths

_worker = ContextVar("news_worker_identity", default=None)


@contextmanager
def worker(owner, task):
    result = {"owner_key": owner.strip().lower(), "task_id": task}
    token = _worker.set(result)
    try:
        import insight_memory
        with insight_memory.session(("crawl/"+result["owner_key"]) if result["owner_key"] else ""):
            yield result
    finally:
        _worker.reset(token)


def identity():
    return _worker.get() or {}


def web_login():
    if os.getenv("MARKET_NEWS_WEB_LOGIN", "").strip().lower() in {"1","yes","true"}:
        return True
    if not has_request_context():
        return False
    return (request.remote_addr not in ("127.0.0.1", "::1")
            or urlsplit(request.host_url).hostname not in ("localhost","127.0.0.1","::1")
            or bool(request.headers.get("X-Forwarded-For")) or request.is_secure)


def wrong_origin():
    if request.method in ("GET","HEAD","OPTIONS"):
        return False
    origin = request.headers.get("Origin")
    # Chromium omits the origin on native forms submitted from no-referrer URLs.
    if origin=="null" and request.headers.get("Sec-Fetch-Site")=="same-origin":
        return False
    return ((origin is not None and origin.rstrip("/").lower() != request.host_url.rstrip("/").lower())
            or request.headers.get("Sec-Fetch-Site") == "cross-site")


def bind(owner, admin, uid):
    g.cs_owner = owner.lower()
    g.cs_admin = admin
    g.cs_uid = uid


def owner_filter():
    if _worker.get():
        return identity().get("owner_key") or None
    if has_request_context() and getattr(g,"cs_uid",None) and not getattr(g,"cs_admin",False):
        return g.cs_owner
    return None


def owns(metadata, owner):
    if not owner or not isinstance(metadata,dict):
        return False
    stored = (metadata.get("owner_key") or metadata.get("owner_username") or metadata.get("created_by")
              or metadata.get("account_username"))
    return bool(stored and str(stored).strip().lower()==owner)


def run_owner(run):
    """Return a named owner, '' for legacy unassigned rows, or None for corrupt metadata."""
    if not run:
        return None
    def key(metadata):
        if not isinstance(metadata,dict):
            return None
        return str(metadata.get("owner_key") or metadata.get("owner_username") or
                   metadata.get("created_by") or metadata.get("account_username") or "").strip().lower()
    try:
        assigned=key(json.loads(run.get("metadata_json") or "{}"))
        if assigned!="":
            return assigned
        directory = Path(run.get("output_dir") or ".")
        if not directory.is_absolute():
            directory = runtime_paths.get_data_dir() / directory
        directory = directory.resolve()
        if (not directory.is_relative_to(runtime_paths.outputs_dir().resolve())
                or directory.name != run.get("run_id")):
            return ""
        record=(directory/"metadata.json").resolve()
        if record.parent!=directory:
            return None
        if not record.is_file():
            return ""
        return key(json.loads(record.read_text("utf-8-sig")))
    except (ValueError,TypeError,OSError,RuntimeError):
        return None


def matches_run(run, owner):
    return bool(owner and run_owner(run)==owner)


def can_read_source(source, browser):
    owner=owner_filter()
    if not owner:
        return True
    parsed = browser.parse_db_article_source(source)
    if parsed:
        return matches_run(db_store.get_run(parsed[0]),owner)
    if not source:
        return False
    path = (browser.BASE_DIR/str(source)).resolve()
    return (path.is_file() and path.suffix.lower()==".csv" and browser.is_article_browser_csv(path)
            and any(path.is_relative_to(root) for root in browser.iter_output_dirs())
            and owns(browser.read_output_metadata_for_file(path),owner))


def star_prefix():
    if has_request_context() and getattr(g, "cs_uid", None):
        return "acct:" + hashlib.sha256(g.cs_uid.encode()).hexdigest() + ":"
    return ""


def star_store():
    store = db_store.load_star_store()
    prefix = star_prefix()
    if not prefix:
        return {k:v for k,v in store.items() if not k.startswith("acct:")}
    result = {k[len(prefix):]:v for k,v in store.items() if k.startswith(prefix)}
    if getattr(g,"cs_admin",False):
        # Unattributed legacy stars stay available to the administrator.
        for key,value in store.items():
            if not key.startswith("acct:"):
                result.setdefault(key,value)
    return result


def set_star(article_id, payload, value):
    db_store.set_article_star(star_prefix()+article_id,payload,value)
    if not value and has_request_context() and getattr(g,"cs_admin",False) and not article_id.startswith("acct:"):
        db_store.set_article_star(article_id,{},False)


@contextmanager
def _registry():
    path=runtime_paths.data_path("runtime_data","account_exports.sqlite3")
    path.parent.mkdir(exist_ok=True,parents=True)
    with closing(sqlite3.connect(path,timeout=8)) as db,db:
        db.execute("""CREATE TABLE IF NOT EXISTS exports(
                      name TEXT PRIMARY KEY,owner TEXT NOT NULL,task TEXT NOT NULL DEFAULT '')""")
        yield db


def register_exports(owner, *files, task=""):
    owner=str(owner or '').strip().lower()
    if not owner:
        return
    names={Path(p).name for p in files if p}
    if not names:
        return
    with _registry() as db:
        for name in names:
            db.execute("INSERT OR IGNORE INTO exports(name,owner,task) VALUES(?,?,?)",(name,owner,task))
            if db.execute("SELECT owner FROM exports WHERE name=?",(name,)).fetchone()[0]!=owner:
                raise ValueError("导出文件重名，请重新导出。")


def owned_task_file(name,task,owner):
    if not task or not owner:
        return False
    with _registry() as db:
        return bool(db.execute("SELECT 1 FROM exports WHERE name=? AND task=? AND owner=?",
                              (name,task,owner)).fetchone())


def can_download(name, task="", *, owner=""):
    owner=str(owner or owner_filter() or '').strip().lower()
    if not owner:
        return True
    with _registry() as db:
        row=db.execute("SELECT owner,task FROM exports WHERE name=?",(name,)).fetchone()
    if row:
        return row[0]==owner and (not task or row[1]==task)
    # A legacy file must occur explicitly in this user's persisted job. Never infer access by time.
    jobs=[db_store.load_web_job(task)] if task else db_store.list_web_jobs(owner_key=owner, limit=10000)
    for job in jobs:
        if not job or not owns(job,owner):
            continue
        artifacts=job.get("export_artifacts") or {}
        if name and name in (artifacts.get("briefing_filename"),artifacts.get("summary_excel_filename"),
                             artifacts.get("summary_word_filename"),artifacts.get("summary_html_filename")):
            return True
    return False
