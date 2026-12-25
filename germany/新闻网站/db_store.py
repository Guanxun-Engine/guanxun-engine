from __future__ import annotations

import json
import hashlib
import os
import sqlite3
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Sequence

import runtime_paths

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_DB_PATH = runtime_paths.sqlite_db_path()
SCHEMA_VERSION = 1
STAR_JSON_MIGRATION_NAME = "article_star_store_json_migrated"
EMAIL_LOG_RETENTION_DAYS = 3
EMAIL_LOG_RETENTION_SECONDS = EMAIL_LOG_RETENTION_DAYS * 24 * 60 * 60


def normalize_text(value: Any) -> str:
    return str(value or "").strip()


def json_dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def json_loads(value: Any, default: Any = None) -> Any:
    try:
        return json.loads(str(value or ""))
    except Exception:
        return default


class _ClosingConnection(sqlite3.Connection):
    def __exit__(self, exc_type, exc_value, traceback):
        try:
            return super().__exit__(exc_type, exc_value, traceback)
        finally:
            self.close()


def connect(db_path: Path | str | None = None) -> sqlite3.Connection:
    path = Path(db_path or DEFAULT_DB_PATH)
    path.parent.mkdir(parents=True, exist_ok=True)
    # SQLite's first journal-mode transition can return BUSY immediately if two
    # fresh worker processes open the same file. Retry the open, never a user write.
    stop = time.monotonic() + 8
    for attempt in range(10):
        connection = sqlite3.connect(path, timeout=30, factory=_ClosingConnection)
        try:
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA busy_timeout=30000")
            mode = connection.execute("PRAGMA journal_mode").fetchone()[0]
            if str(mode).lower() != "wal":
                connection.execute("PRAGMA journal_mode=WAL").fetchone()
            connection.execute("PRAGMA foreign_keys=ON")
            return connection
        except sqlite3.OperationalError as exc:
            connection.close()
            if (attempt == 9 or time.monotonic() >= stop or
                    not any(x in str(exc).lower() for x in ("locked","busy"))):
                raise
            time.sleep(min(.025 * (2**attempt),.45))
        except Exception:
            connection.close()
            raise


# 建表、补列这套语句有二十多条，每次查库前都跑一遍很慢（首页要跑上百次）。
# 同一个库文件跑过一次就记下来；文件被删掉重建会重跑，另外每分钟复查一次，防止库文件被整体换掉。
_INIT_DB_RECHECK_SECONDS = 60
_INITIALIZED_DB_FILES: dict[str, tuple[Any, float]] = {}
_INIT_DB_LOCK = threading.Lock()


def _db_file_identity(path: Path) -> tuple[str, Any] | None:
    try:
        stat = os.stat(path)
    except OSError:
        return None
    return os.path.normcase(os.path.abspath(path)), (stat.st_dev, stat.st_ino)


def init_db(db_path: Path | str | None = None) -> None:
    path = Path(db_path or DEFAULT_DB_PATH)
    identity = _db_file_identity(path)
    if identity is not None:
        with _INIT_DB_LOCK:
            known = _INITIALIZED_DB_FILES.get(identity[0])
        if known is not None and known[0] == identity[1] and time.monotonic() - known[1] < _INIT_DB_RECHECK_SECONDS:
            return
    _create_db_schema(path)
    identity = _db_file_identity(path)
    if identity is not None:
        with _INIT_DB_LOCK:
            _INITIALIZED_DB_FILES[identity[0]] = (identity[1], time.monotonic())


def _create_db_schema(db_path: Path) -> None:
    with connect(db_path) as connection:
        connection.executescript(
            """
            BEGIN IMMEDIATE;
            CREATE TABLE IF NOT EXISTS schema_migrations (
                name TEXT PRIMARY KEY,
                applied_at INTEGER NOT NULL
            );

            CREATE TABLE IF NOT EXISTS runs (
                run_id TEXT PRIMARY KEY,
                country_code TEXT NOT NULL,
                country_label TEXT,
                output_dir TEXT NOT NULL,
                generated_at TEXT,
                side_label TEXT,
                metadata_json TEXT NOT NULL,
                created_at INTEGER NOT NULL,
                updated_at INTEGER NOT NULL
            );

            CREATE TABLE IF NOT EXISTS articles (
                run_id TEXT NOT NULL,
                stage TEXT NOT NULL,
                row_index INTEGER NOT NULL,
                country_code TEXT NOT NULL,
                platform_label TEXT,
                matched_brands TEXT,
                title TEXT,
                title_translated TEXT,
                summary TEXT,
                summary_translated TEXT,
                source_name TEXT,
                source_url TEXT,
                article_url TEXT,
                published_at TEXT,
                category TEXT,
                survey_dimensions TEXT,
                survey_question_ids TEXT,
                survey_indicator_examples TEXT,
                briefing_sentiment TEXT,
                briefing_sentiment_reason TEXT,
                raw_json TEXT NOT NULL,
                created_at INTEGER NOT NULL,
                updated_at INTEGER NOT NULL,
                PRIMARY KEY (run_id, stage, row_index),
                FOREIGN KEY (run_id) REFERENCES runs(run_id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_articles_country_stage
                ON articles(country_code, stage, published_at);
            CREATE INDEX IF NOT EXISTS idx_articles_run_stage
                ON articles(run_id, stage);

            CREATE TABLE IF NOT EXISTS article_stars (
                article_id TEXT PRIMARY KEY,
                starred INTEGER NOT NULL DEFAULT 1,
                updated_at INTEGER NOT NULL,
                country_code TEXT,
                title TEXT,
                article_url TEXT,
                payload_json TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS manual_articles (
                manual_article_id TEXT PRIMARY KEY,
                run_id TEXT NOT NULL,
                stage TEXT NOT NULL DEFAULT 'after',
                country_code TEXT NOT NULL,
                article_url TEXT,
                title TEXT,
                platform_label TEXT,
                raw_json TEXT NOT NULL,
                enabled INTEGER NOT NULL DEFAULT 1,
                created_at INTEGER NOT NULL,
                updated_at INTEGER NOT NULL,
                FOREIGN KEY (run_id) REFERENCES runs(run_id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_manual_articles_run_stage
                ON manual_articles(run_id, stage, enabled);
            CREATE INDEX IF NOT EXISTS idx_manual_articles_url
                ON manual_articles(run_id, article_url);

            CREATE TABLE IF NOT EXISTS email_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                template_type TEXT NOT NULL,
                receiver_email TEXT NOT NULL,
                subject TEXT NOT NULL,
                body_text TEXT,
                body_html TEXT,
                template_id TEXT,
                template_version TEXT,
                language TEXT,
                smtp_provider TEXT,
                email_source TEXT,
                error_code TEXT,
                error_message TEXT,
                status TEXT NOT NULL,
                created_at INTEGER NOT NULL,
                sent_at INTEGER,
                task_id TEXT,
                task_name TEXT
            );

            CREATE INDEX IF NOT EXISTS idx_email_logs_created_at
                ON email_logs(created_at DESC);
            CREATE INDEX IF NOT EXISTS idx_email_logs_status
                ON email_logs(status, created_at DESC);

            CREATE TABLE IF NOT EXISTS token_usage_records (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id TEXT NOT NULL,
                provider TEXT NOT NULL,
                model_name TEXT NOT NULL,
                task_id TEXT NOT NULL,
                input_tokens INTEGER NOT NULL DEFAULT 0,
                output_tokens INTEGER NOT NULL DEFAULT 0,
                total_tokens INTEGER NOT NULL DEFAULT 0,
                usage_date TEXT NOT NULL DEFAULT '',
                created_at INTEGER NOT NULL,
                updated_at INTEGER NOT NULL,
                UNIQUE(user_id, provider, model_name, task_id)
            );

            CREATE INDEX IF NOT EXISTS idx_token_usage_user_provider
                ON token_usage_records(user_id, provider);
            CREATE INDEX IF NOT EXISTS idx_token_usage_task
                ON token_usage_records(task_id);

            CREATE TABLE IF NOT EXISTS web_jobs (
                job_id TEXT PRIMARY KEY,
                owner_key TEXT,
                country_code TEXT,
                task_kind TEXT,
                status TEXT NOT NULL,
                stage TEXT,
                payload_json TEXT NOT NULL,
                progress_percent REAL,
                progress_version INTEGER NOT NULL DEFAULT 0,
                last_heartbeat_at INTEGER,
                created_at INTEGER NOT NULL,
                updated_at INTEGER NOT NULL,
                finished_at INTEGER
            );

            CREATE INDEX IF NOT EXISTS idx_web_jobs_owner_updated
                ON web_jobs(owner_key, updated_at DESC);
            CREATE INDEX IF NOT EXISTS idx_web_jobs_status
                ON web_jobs(status, updated_at DESC);

            CREATE TABLE IF NOT EXISTS anomaly_report_jobs (
                run_id TEXT PRIMARY KEY,
                job_id TEXT NOT NULL,
                status TEXT NOT NULL,
                started_at REAL NOT NULL,
                updated_at REAL NOT NULL,
                progress_json TEXT NOT NULL
            );
            """
        )
        try:
            connection.execute("ALTER TABLE token_usage_records ADD COLUMN usage_date TEXT NOT NULL DEFAULT ''")
        except sqlite3.OperationalError:
            pass
        connection.execute(
            """
            UPDATE token_usage_records
            SET usage_date=strftime('%Y-%m-%d', created_at, 'unixepoch', 'localtime')
            WHERE usage_date=''
            """
        )
        connection.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_token_usage_user_provider_date
                ON token_usage_records(user_id, provider, usage_date)
            """
        )
        for column_name, column_type in {
            "body_text": "TEXT",
            "body_html": "TEXT",
            "template_id": "TEXT",
            "template_version": "TEXT",
            "language": "TEXT",
            "smtp_provider": "TEXT",
            "email_source": "TEXT",
            "error_code": "TEXT",
            "error_message": "TEXT",
        }.items():
            try:
                connection.execute(f"ALTER TABLE email_logs ADD COLUMN {column_name} {column_type}")
            except sqlite3.OperationalError:
                pass
        for column_name, column_type in {
            "progress_percent": "REAL",
            "progress_version": "INTEGER NOT NULL DEFAULT 0",
            "last_heartbeat_at": "INTEGER",
        }.items():
            try:
                connection.execute(f"ALTER TABLE web_jobs ADD COLUMN {column_name} {column_type}")
            except sqlite3.OperationalError:
                pass
        connection.execute(
            "INSERT OR IGNORE INTO schema_migrations(name, applied_at) VALUES (?, ?)",
            (f"schema_v{SCHEMA_VERSION}", int(time.time())),
        )


def job_public_data(value):
    """Keep credentials in account settings, never in job state or HTML responses."""
    if isinstance(value,dict):
        result={}
        for k,v in value.items():
            if str(k).lower() in {"api_key","api_key_value","survey_api_key","provider_api_keys",
                                  "password","authorization","access_token","api_secret","cookie","cookie_header"}:
                continue
            if k=="argv" and isinstance(v,(list,tuple)):
                args=[]
                hide=False
                for item in v:
                    key,sep,_=str(item).partition("=")
                    if hide:
                        args.append("***")
                        hide=False
                    elif key in {"--survey-api-key","--api-key"}:
                        args.append(key+("=***" if sep else ""))
                        hide=not sep
                    else:
                        args.append(item)
                result[k]=args
            else:
                result[k]=job_public_data(v)
        return result
    if isinstance(value,(list,tuple)):
        return [job_public_data(v) for v in value]
    return value


def save_web_job(
    job: dict[str, Any],
    db_path: Path | str | None = None,
    *,
    retry_failed_run: str = "",
    cancel_active_run: str = "",
) -> bool:
    job_id = normalize_text(job.get("job_id"))
    if not job_id:
        return False
    init_db(db_path)
    now = int(time.time())
    created_at = int(float(job.get("created_at") or job.get("started_at") or now))
    finished_value = job.get("finished_at")
    finished_at = int(float(finished_value)) if finished_value not in {None, ""} else None
    incoming_job = dict(job)
    incoming_progress = _optional_float(incoming_job.get("progress_percent"))
    status_rank = {
        "draft": 0,
        "queued": 10,
        "running": 20,
        "export_prebuild": 30,
        "finalize": 40,
        "failed": 90,
        "cancelled": 90,
        "completed": 100,
    }
    stage_rank = {
        "initialize": 0,
        "setup": 5,
        "worker_queue": 5,
        "worker_start": 5,
        "discover": 10,
        "crawl_site": 20,
        "crawl": 20,
        "promo_search": 30,
        "translation": 40,
        "survey_filter": 50,
        "filter_dedupe": 50,
        "ai_process": 60,
        "ai_dedupe": 60,
        "translation_summary": 70,
        "finalize_output": 80,
        "capability_refresh": 81,
        "info_export": 85,
        "summary_export": 88,
        "export_prebuild": 90,
        "file_validation": 95,
        "result_finalize": 98,
        "done": 100,
        "completed": 100,
    }
    terminal_statuses = {"completed", "failed", "cancelled"}
    ready_fields = {
        "info_file_ready",
        "summary_file_ready",
        "result_index_ready",
        "download_urls_ready",
        "final_outputs_ready",
    }
    non_empty_once_fields = {
        "briefing_download_url",
        "summary_excel_download_url",
        "info_file_url",
        "summary_file_url",
        "result_index_path",
        "article_source",
    }

    def merge_artifacts(existing: Any, incoming: Any) -> Any:
        if not isinstance(incoming, dict):
            return existing if isinstance(existing, dict) else incoming
        merged = dict(existing) if isinstance(existing, dict) else {}
        for key, value in incoming.items():
            if key in ready_fields:
                merged[key] = bool(merged.get(key)) or bool(value)
            elif key in non_empty_once_fields or key in {"briefing_filename", "summary_excel_filename"}:
                if value not in {None, ""}:
                    merged[key] = value
                elif not merged.get(key):
                    merged[key] = value
            else:
                merged[key] = value
        return merged

    with connect(db_path) as connection:
        connection.execute("BEGIN IMMEDIATE")
        row = connection.execute(
            "SELECT payload_json, progress_percent, progress_version FROM web_jobs WHERE job_id=?",
            (job_id,),
        ).fetchone()
        progress_version = 1
        if row is not None:
            existing_payload = json_loads(row["payload_json"], {})
            if not isinstance(existing_payload, dict):
                existing_payload = {}
            active_run_id = normalize_text(existing_payload.get("active_run_id") or existing_payload.get("run_id") or job_id)
            existing_status = normalize_text(existing_payload.get("status")).lower()
        if retry_failed_run or cancel_active_run:
            # These are explicit transitions. Ordinary progress updates cannot reopen terminal runs.
            if row is None:
                return False
            if retry_failed_run:
                if existing_status != "failed" or active_run_id != retry_failed_run:
                    return False
            elif existing_status not in {"queued", "running"} or active_run_id != cancel_active_run:
                return False
            incoming_job["progress_version"] = int(row["progress_version"] or 0) + 1
        elif row is not None:
            incoming_run_id = normalize_text(incoming_job.get("run_id"))
            if (incoming_run_id and active_run_id and incoming_run_id != active_run_id) or existing_status == "cancelled":
                return False
            existing_progress = _optional_float(row["progress_percent"])
            if existing_progress is None:
                existing_progress = _optional_float(existing_payload.get("progress_percent"))
            merged_job = dict(existing_payload)
            merged_job.update(incoming_job)
            incoming_status = normalize_text(incoming_job.get("status")).lower()
            if existing_status in terminal_statuses and incoming_status and incoming_status != existing_status:
                merged_job["status"] = existing_status
            elif incoming_status and status_rank.get(incoming_status, -1) < status_rank.get(existing_status, -1):
                merged_job["status"] = existing_status
            existing_stage = normalize_text(existing_payload.get("stage")).lower()
            incoming_stage = normalize_text(incoming_job.get("stage")).lower()
            if incoming_stage and stage_rank.get(incoming_stage, 0) < stage_rank.get(existing_stage, 0):
                merged_job["stage"] = existing_payload.get("stage")
            if incoming_progress is not None and existing_progress is not None:
                merged_job["progress_percent"] = max(existing_progress, incoming_progress)
            elif incoming_progress is not None:
                merged_job["progress_percent"] = incoming_progress
            if normalize_text(merged_job.get("status")).lower() == "completed":
                merged_job["progress_percent"] = 100
                merged_job["display_progress_percent"] = 100
            for key in ready_fields:
                if key in incoming_job or key in existing_payload:
                    merged_job[key] = bool(existing_payload.get(key)) or bool(incoming_job.get(key))
            for key in non_empty_once_fields:
                if incoming_job.get(key) in {None, ""} and existing_payload.get(key) not in {None, ""}:
                    merged_job[key] = existing_payload.get(key)
            if "export_artifacts" in incoming_job or "export_artifacts" in existing_payload:
                merged_job["export_artifacts"] = merge_artifacts(
                    existing_payload.get("export_artifacts"),
                    incoming_job.get("export_artifacts"),
                )
            progress_version = int(row["progress_version"] or 0) + 1
            merged_job["progress_version"] = progress_version
            incoming_job = merged_job
        else:
            incoming_job["progress_version"] = progress_version
        heartbeat = int(float(incoming_job.get("last_heartbeat_at") or now))
        incoming_job["last_heartbeat_at"] = heartbeat
        payload = json_dumps(job_public_data(incoming_job))
        final_progress = _optional_float(incoming_job.get("progress_percent"))
        connection.execute(
            """
            INSERT INTO web_jobs(
                job_id, owner_key, country_code, task_kind, status, stage,
                payload_json, progress_percent, progress_version, last_heartbeat_at,
                created_at, updated_at, finished_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(job_id) DO UPDATE SET
                owner_key=excluded.owner_key,
                country_code=excluded.country_code,
                task_kind=excluded.task_kind,
                status=excluded.status,
                stage=excluded.stage,
                payload_json=excluded.payload_json,
                progress_percent=excluded.progress_percent,
                progress_version=excluded.progress_version,
                last_heartbeat_at=excluded.last_heartbeat_at,
                updated_at=excluded.updated_at,
                finished_at=excluded.finished_at
            """,
            (
                job_id,
                normalize_text(incoming_job.get("owner_key")),
                normalize_text(incoming_job.get("country_code")),
                normalize_text(incoming_job.get("task_kind")),
                normalize_text(incoming_job.get("status")) or "queued",
                normalize_text(incoming_job.get("stage")),
                payload,
                final_progress,
                progress_version,
                heartbeat,
                created_at,
                now,
                finished_at,
            ),
        )

    return True


def claim_anomaly_report_job(run_id: str, job_id: str, stale_seconds: int) -> tuple[dict[str, Any], bool]:
    """Atomically claim one report generation per KPI analysis record."""
    init_db()
    now = time.time()
    with connect() as connection:
        connection.execute("BEGIN IMMEDIATE")
        active = connection.execute("SELECT * FROM anomaly_report_jobs WHERE run_id=?", (run_id,)).fetchone()
        if active and active["status"] == "running" and now - active["updated_at"] < stale_seconds:
            return dict(active), False
        job = {
            "run_id": run_id, "job_id": job_id, "status": "running",
            "started_at": now, "updated_at": now,
            "progress_json": json_dumps({"phase": "prepare"}),
        }
        connection.execute(
            """INSERT INTO anomaly_report_jobs VALUES (:run_id, :job_id, :status, :started_at, :updated_at, :progress_json)
            ON CONFLICT(run_id) DO UPDATE SET job_id=excluded.job_id, status=excluded.status,
                started_at=excluded.started_at, updated_at=excluded.updated_at, progress_json=excluded.progress_json""",
            job,
        )
    return job, True


def load_anomaly_report_job(run_id: str) -> dict[str, Any]:
    init_db()
    with connect() as connection:
        row = connection.execute("SELECT * FROM anomaly_report_jobs WHERE run_id=?", (run_id,)).fetchone()
    if row is None:
        return {}
    job = dict(row)
    job["progress"] = json_loads(job.pop("progress_json"), {})
    return job


def update_anomaly_report_job(run_id: str, job_id: str, progress: dict[str, Any], status: str = "running") -> bool:
    with connect() as connection:
        updated = connection.execute(
            """UPDATE anomaly_report_jobs SET status=?, updated_at=?, progress_json=?
            WHERE run_id=? AND job_id=? AND status='running'""",
            (status, time.time(), json_dumps(progress), run_id, job_id),
        )
    return updated.rowcount == 1


def _optional_int(value: Any) -> int | None:
    if value in {None, ""}:
        return None


def _optional_float(value: Any) -> float | None:
    if value in {None, ""}:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def load_web_job(job_id: str, db_path: Path | str | None = None) -> dict[str, Any] | None:
    normalized_job_id = normalize_text(job_id)
    if not normalized_job_id:
        return None
    init_db(db_path)
    with connect(db_path) as connection:
        row = connection.execute(
            "SELECT payload_json FROM web_jobs WHERE job_id=?",
            (normalized_job_id,),
        ).fetchone()
    if row is None:
        return None
    payload = json_loads(row["payload_json"], {})
    return payload if isinstance(payload, dict) else None


def list_web_jobs(
    *,
    owner_key: str = "",
    limit: int = 120,
    db_path: Path | str | None = None,
) -> list[dict[str, Any]]:
    init_db(db_path)
    normalized_owner = normalize_text(owner_key)
    limit_value = max(1, min(int(limit or 120), 100000))
    query = "SELECT payload_json FROM web_jobs"
    params: list[Any] = []
    if normalized_owner:
        query += " WHERE owner_key=?"
        params.append(normalized_owner)
    query += " ORDER BY updated_at DESC LIMIT ?"
    params.append(limit_value)
    with connect(db_path) as connection:
        rows = connection.execute(query, params).fetchall()
    jobs: list[dict[str, Any]] = []
    for row in rows:
        payload = json_loads(row["payload_json"], {})
        if isinstance(payload, dict):
            jobs.append(payload)
    return jobs


def delete_web_job(job_id: str, db_path: Path | str | None = None) -> bool:
    normalized_job_id = normalize_text(job_id)
    if not normalized_job_id:
        return False
    init_db(db_path)
    with connect(db_path) as connection:
        cursor = connection.execute("DELETE FROM web_jobs WHERE job_id=?", (normalized_job_id,))
        return cursor.rowcount > 0


_TOKEN_USAGE_UPSERT_SQL = """
    INSERT INTO token_usage_records(
        user_id, provider, model_name, task_id,
        input_tokens, output_tokens, total_tokens, usage_date,
        created_at, updated_at
    )
    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    ON CONFLICT(user_id, provider, model_name, task_id) DO UPDATE SET
        input_tokens=excluded.input_tokens,
        output_tokens=excluded.output_tokens,
        total_tokens=excluded.total_tokens,
        usage_date=excluded.usage_date,
        updated_at=excluded.updated_at
"""


def _token_usage_row(
    *,
    user_id: str,
    provider: str,
    model_name: str,
    task_id: str,
    input_tokens: int = 0,
    output_tokens: int = 0,
    total_tokens: int = 0,
    created_at: int | None = None,
    now: int | None = None,
) -> tuple[Any, ...] | None:
    normalized_user_id = normalize_text(user_id)
    normalized_provider = normalize_text(provider)
    normalized_model_name = normalize_text(model_name)
    normalized_task_id = normalize_text(task_id)
    if not normalized_user_id or not normalized_provider or not normalized_task_id:
        return None
    input_value = max(0, int(input_tokens or 0))
    output_value = max(0, int(output_tokens or 0))
    total_value = max(0, int(total_tokens or 0)) or input_value + output_value
    if total_value <= 0:
        return None
    now_value = int(now or time.time())
    created_value = int(created_at or now_value)
    usage_date = datetime.fromtimestamp(created_value).strftime("%Y-%m-%d")
    return (
        normalized_user_id,
        normalized_provider,
        normalized_model_name or normalized_provider,
        normalized_task_id,
        input_value,
        output_value,
        total_value,
        usage_date,
        created_value,
        now_value,
    )


def upsert_token_usage_record(
    *,
    user_id: str,
    provider: str,
    model_name: str,
    task_id: str,
    input_tokens: int = 0,
    output_tokens: int = 0,
    total_tokens: int = 0,
    created_at: int | None = None,
    db_path: Path | str | None = None,
) -> None:
    upsert_token_usage_records(
        [
            {
                "user_id": user_id,
                "provider": provider,
                "model_name": model_name,
                "task_id": task_id,
                "input_tokens": input_tokens,
                "output_tokens": output_tokens,
                "total_tokens": total_tokens,
                "created_at": created_at,
            }
        ],
        db_path=db_path,
    )


def upsert_token_usage_records(records: list[dict[str, Any]], db_path: Path | str | None = None) -> int:
    """和 upsert_token_usage_record 一样逐条写入，但共用一个连接、一次提交。返回写入条数。"""
    now = int(time.time())
    rows = [row for row in (_token_usage_row(**record, now=now) for record in records) if row is not None]
    if not rows:
        return 0
    init_db(db_path)
    with connect(db_path) as connection:
        connection.executemany(_TOKEN_USAGE_UPSERT_SQL, rows)
    return len(rows)


def aggregate_token_usage_by_provider(
    user_id: str,
    *,
    date_start: str = "",
    date_end: str = "",
    db_path: Path | str | None = None,
) -> dict[str, dict[str, int]]:
    normalized_user_id = normalize_text(user_id)
    if not normalized_user_id:
        return {}
    init_db(db_path)
    with connect(db_path) as connection:
        query = """
            SELECT provider,
                   COALESCE(SUM(input_tokens), 0) AS input_tokens,
                   COALESCE(SUM(output_tokens), 0) AS output_tokens,
                   COALESCE(SUM(total_tokens), 0) AS total_tokens
            FROM token_usage_records
            WHERE user_id=?
        """
        params: list[Any] = [normalized_user_id]
        if normalize_text(date_start) and normalize_text(date_end):
            query += " AND usage_date>=? AND usage_date<=?"
            params.extend([normalize_text(date_start), normalize_text(date_end)])
        query += " GROUP BY provider"
        rows = connection.execute(query, params).fetchall()
    return {
        str(row["provider"] or ""): {
            "input_tokens": int(row["input_tokens"] or 0),
            "output_tokens": int(row["output_tokens"] or 0),
            "total_tokens": int(row["total_tokens"] or 0),
        }
        for row in rows
    }


def aggregate_token_usage_by_provider_for_day(
    user_id: str,
    day_start: int,
    day_end: int,
    *,
    db_path: Path | str | None = None,
) -> dict[str, dict[str, int]]:
    normalized_user_id = normalize_text(user_id)
    if not normalized_user_id:
        return {}
    usage_date = datetime.fromtimestamp(int(day_start)).strftime("%Y-%m-%d")
    init_db(db_path)
    with connect(db_path) as connection:
        rows = connection.execute(
            """
            SELECT provider,
                   COALESCE(SUM(input_tokens), 0) AS input_tokens,
                   COALESCE(SUM(output_tokens), 0) AS output_tokens,
                   COALESCE(SUM(total_tokens), 0) AS total_tokens
            FROM token_usage_records
            WHERE user_id=?
              AND usage_date=?
            GROUP BY provider
            """,
            (normalized_user_id, usage_date),
        ).fetchall()
    return {
        str(row["provider"] or ""): {
            "input_tokens": int(row["input_tokens"] or 0),
            "output_tokens": int(row["output_tokens"] or 0),
            "total_tokens": int(row["total_tokens"] or 0),
        }
        for row in rows
    }


def aggregate_token_usage_by_date(
    date_start: str,
    date_end: str,
    *,
    user_id: str = "",
    db_path: Path | str | None = None,
) -> dict[str, int]:
    start_value = normalize_text(date_start)
    end_value = normalize_text(date_end)
    user_value = normalize_text(user_id)
    if not start_value or not end_value:
        return {}
    init_db(db_path)
    with connect(db_path) as connection:
        query = """
            SELECT usage_date,
                   COALESCE(SUM(total_tokens), 0) AS total_tokens
            FROM token_usage_records
            WHERE usage_date>=?
              AND usage_date<=?
        """
        params: list[Any] = [start_value, end_value]
        if user_value:
            query += " AND user_id=?"
            params.append(user_value)
        query += " GROUP BY usage_date"
        rows = connection.execute(query, params).fetchall()
    return {
        str(row["usage_date"] or ""): int(row["total_tokens"] or 0)
        for row in rows
    }


def aggregate_token_usage_total(
    *,
    usage_date: str = "",
    db_path: Path | str | None = None,
) -> int:
    date_value = normalize_text(usage_date)
    init_db(db_path)
    with connect(db_path) as connection:
        if date_value:
            row = connection.execute(
                """
                SELECT COALESCE(SUM(total_tokens), 0) AS total_tokens
                FROM token_usage_records
                WHERE usage_date=?
                """,
                (date_value,),
            ).fetchone()
        else:
            row = connection.execute(
                """
                SELECT COALESCE(SUM(total_tokens), 0) AS total_tokens
                FROM token_usage_records
                """
            ).fetchone()
    return int((row or {})["total_tokens"] or 0)


def aggregate_token_usage_by_model(
    *,
    date_start: str = "",
    date_end: str = "",
    user_id: str = "",
    db_path: Path | str | None = None,
) -> dict[str, int]:
    init_db(db_path)
    with connect(db_path) as connection:
        query = """
            SELECT model_name,
                   COALESCE(SUM(total_tokens), 0) AS total_tokens
            FROM token_usage_records
            WHERE total_tokens > 0
        """
        params: list[Any] = []
        if normalize_text(date_start) and normalize_text(date_end):
            query += " AND usage_date>=? AND usage_date<=?"
            params.extend([normalize_text(date_start), normalize_text(date_end)])
        if normalize_text(user_id):
            query += " AND user_id=?"
            params.append(normalize_text(user_id))
        query += " GROUP BY model_name"
        rows = connection.execute(query, params).fetchall()
    return {
        str(row["model_name"] or ""): int(row["total_tokens"] or 0)
        for row in rows
    }


def aggregate_token_task_count_by_model(
    *,
    date_start: str = "",
    date_end: str = "",
    user_id: str = "",
    db_path: Path | str | None = None,
) -> dict[str, int]:
    init_db(db_path)
    with connect(db_path) as connection:
        query = """
            SELECT model_name,
                   COUNT(DISTINCT task_id) AS task_count
            FROM token_usage_records
            WHERE total_tokens > 0
        """
        params: list[Any] = []
        if normalize_text(date_start) and normalize_text(date_end):
            query += " AND usage_date>=? AND usage_date<=?"
            params.extend([normalize_text(date_start), normalize_text(date_end)])
        if normalize_text(user_id):
            query += " AND user_id=?"
            params.append(normalize_text(user_id))
        query += " GROUP BY model_name"
        rows = connection.execute(query, params).fetchall()
    return {
        str(row["model_name"] or ""): int(row["task_count"] or 0)
        for row in rows
    }


def aggregate_token_call_count_by_user(
    *,
    db_path: Path | str | None = None,
) -> dict[str, int]:
    init_db(db_path)
    with connect(db_path) as connection:
        rows = connection.execute(
            """
            SELECT user_id,
                   COUNT(*) AS call_count
            FROM token_usage_records
            WHERE total_tokens > 0
            GROUP BY user_id
            """
        ).fetchall()
    return {
        str(row["user_id"] or ""): int(row["call_count"] or 0)
        for row in rows
    }


def create_email_log(
    template_type: str,
    receiver_email: str,
    subject: str,
    *,
    body_text: str = "",
    body_html: str = "",
    template_id: str = "",
    template_version: str = "",
    language: str = "",
    smtp_provider: str = "",
    email_source: str = "",
    task_id: str = "",
    task_name: str = "",
    status: str = "sending",
    db_path: Path | str | None = None,
) -> int:
    init_db(db_path)
    prune_email_logs(db_path=db_path)
    now = int(time.time())
    with connect(db_path) as connection:
        cursor = connection.execute(
            """
            INSERT INTO email_logs(
                template_type, receiver_email, subject, body_text, body_html, template_id, template_version,
                language, smtp_provider, email_source, status, created_at, sent_at, task_id, task_name
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                normalize_text(template_type),
                normalize_text(receiver_email),
                normalize_text(subject),
                str(body_text or ""),
                str(body_html or ""),
                normalize_text(template_id),
                normalize_text(template_version),
                normalize_text(language),
                normalize_text(smtp_provider),
                normalize_text(email_source),
                normalize_text(status) or "sending",
                now,
                now if status in {"success", "failed"} else None,
                normalize_text(task_id),
                normalize_text(task_name),
            ),
        )
        return int(cursor.lastrowid)


def update_email_log_status(
    log_id: int,
    status: str,
    *,
    error_code: str = "",
    error_message: str = "",
    db_path: Path | str | None = None,
) -> None:
    init_db(db_path)
    with connect(db_path) as connection:
        connection.execute(
            "UPDATE email_logs SET status=?, sent_at=?, error_code=?, error_message=? WHERE id=?",
            (normalize_text(status) or "failed", int(time.time()), normalize_text(error_code), str(error_message or ""), int(log_id)),
        )


def list_email_logs(limit: int = 20, *, db_path: Path | str | None = None) -> list[dict[str, Any]]:
    init_db(db_path)
    prune_email_logs(db_path=db_path)
    safe_limit = max(1, min(int(limit or 20), 100))
    with connect(db_path) as connection:
        rows = connection.execute(
            """
            SELECT id, template_type, receiver_email, subject, status, created_at, sent_at, task_id, task_name, email_source
            FROM email_logs
            ORDER BY created_at DESC, id DESC
            LIMIT ?
            """,
            (safe_limit,),
        ).fetchall()
    return [dict(row) for row in rows]


def prune_email_logs(*, retention_days: int = EMAIL_LOG_RETENTION_DAYS, db_path: Path | str | None = None) -> int:
    init_db(db_path)
    try:
        days = max(1, int(retention_days or EMAIL_LOG_RETENTION_DAYS))
    except (TypeError, ValueError):
        days = EMAIL_LOG_RETENTION_DAYS
    cutoff = int(time.time()) - days * 24 * 60 * 60
    with connect(db_path) as connection:
        cursor = connection.execute("DELETE FROM email_logs WHERE created_at < ?", (cutoff,))
        return int(cursor.rowcount or 0)


def get_email_log(log_id: int, *, db_path: Path | str | None = None) -> dict[str, Any] | None:
    init_db(db_path)
    prune_email_logs(db_path=db_path)
    with connect(db_path) as connection:
        row = connection.execute(
            """
            SELECT id, template_type, receiver_email, subject, body_text, body_html, template_id, template_version,
                   language, smtp_provider, error_code, error_message, status, created_at, sent_at, task_id, task_name
                   , email_source
            FROM email_logs
            WHERE id=?
            """,
            (int(log_id),),
        ).fetchone()
    return dict(row) if row else None


def list_table_names(db_path: Path | str | None = None) -> list[str]:
    init_db(db_path)
    with connect(db_path) as connection:
        rows = connection.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name").fetchall()
    return [str(row["name"]) for row in rows]


def article_column_value(row: dict[str, Any], *keys: str) -> str:
    for key in keys:
        value = row.get(key)
        if value not in (None, ""):
            if isinstance(value, (list, tuple, dict)):
                return json_dumps(value)
            return normalize_text(value)
    return ""


def save_run(
    output_dir: Path | str,
    metadata: dict[str, Any],
    before_articles: list[dict[str, Any]],
    after_articles: list[dict[str, Any]],
    *,
    db_path: Path | str | None = None,
) -> str:
    init_db(db_path)
    output_path = Path(output_dir)
    run_id = output_path.name
    now = int(time.time())
    with _RUN_METADATA_SUMMARY_LOCK:
        # 同一秒内重存同一运行时更新时间不变，直接清掉摘要缓存
        _RUN_METADATA_SUMMARY_CACHE.clear()
    country_code = normalize_text(metadata.get("country_code") or metadata.get("country"))
    country_label = normalize_text(metadata.get("country_label") or metadata.get("country"))
    with connect(db_path) as connection:
        connection.execute(
            """
            INSERT INTO runs(run_id, country_code, country_label, output_dir, generated_at, side_label, metadata_json, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(run_id) DO UPDATE SET
                country_code=excluded.country_code,
                country_label=excluded.country_label,
                output_dir=excluded.output_dir,
                generated_at=excluded.generated_at,
                side_label=excluded.side_label,
                metadata_json=excluded.metadata_json,
                updated_at=excluded.updated_at
            """,
            (
                run_id,
                country_code,
                country_label,
                str(output_path),
                normalize_text(metadata.get("generated_at")),
                normalize_text(metadata.get("side_label")),
                json_dumps(metadata),
                now,
                now,
            ),
        )
        for stage, rows in (("before", before_articles), ("after", after_articles)):
            connection.execute("DELETE FROM articles WHERE run_id=? AND stage=?", (run_id, stage))
            for index, row in enumerate(rows):
                raw = dict(row)
                connection.execute(
                    """
                    INSERT INTO articles(
                        run_id, stage, row_index, country_code, platform_label, matched_brands,
                        title, title_translated, summary, summary_translated, source_name,
                        source_url, article_url, published_at, category, survey_dimensions,
                        survey_question_ids, survey_indicator_examples, briefing_sentiment,
                        briefing_sentiment_reason, raw_json, created_at, updated_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        run_id,
                        stage,
                        index,
                        country_code,
                        article_column_value(raw, "platform_label", "platform", "brand"),
                        article_column_value(raw, "matched_brands"),
                        article_column_value(raw, "title"),
                        article_column_value(raw, "title_translated"),
                        article_column_value(raw, "summary"),
                        article_column_value(raw, "summary_translated"),
                        article_column_value(raw, "source_name", "source_site"),
                        article_column_value(raw, "source_url"),
                        article_column_value(raw, "verification_final_url", "article_url"),
                        article_column_value(raw, "published_at"),
                        article_column_value(raw, "category"),
                        article_column_value(raw, "survey_dimensions"),
                        article_column_value(raw, "survey_question_ids"),
                        article_column_value(raw, "survey_indicator_examples"),
                        article_column_value(raw, "briefing_sentiment"),
                        article_column_value(raw, "briefing_sentiment_reason"),
                        json_dumps(raw),
                        now,
                        now,
                    ),
                )
    return run_id


# 运行记录的 metadata_json 每份平均 250 KB，下拉框只要其中几项。按 (库, 运行编号, 更新时间, 字段) 缓存摘要。
_RUN_METADATA_SUMMARY_CACHE: dict[tuple[str, str, Any, tuple[str, ...]], str] = {}
_RUN_METADATA_SUMMARY_LOCK = threading.Lock()


def _fill_run_metadata_summaries(
    connection: sqlite3.Connection,
    rows: list[dict[str, Any]],
    fields: tuple[str, ...],
    db_path: Path | str | None,
) -> None:
    if not fields:
        for row in rows:
            row["metadata_json"] = "{}"
        return
    db_key = os.path.normcase(os.path.abspath(Path(db_path or DEFAULT_DB_PATH)))

    def cache_key(run_id: Any, updated_at: Any) -> tuple[str, str, Any, tuple[str, ...]]:
        return db_key, str(run_id), updated_at, fields

    with _RUN_METADATA_SUMMARY_LOCK:
        missing = [row["run_id"] for row in rows if cache_key(row["run_id"], row["updated_at"]) not in _RUN_METADATA_SUMMARY_CACHE]
    if missing:
        pairs = ", ".join("?, json_extract(metadata_json, ?)" for _ in fields)
        field_params = [value for field in fields for value in (field, '$."' + field.replace('"', '') + '"')]
        placeholders = ", ".join("?" for _ in missing)
        found = connection.execute(
            f"""
            SELECT run_id, updated_at,
                CASE WHEN json_valid(metadata_json) AND json_type(metadata_json)='object'
                    THEN json_object({pairs}) ELSE '{{}}' END AS summary
            FROM runs WHERE run_id IN ({placeholders})
            """,
            [*field_params, *missing],
        ).fetchall()
        with _RUN_METADATA_SUMMARY_LOCK:
            if len(_RUN_METADATA_SUMMARY_CACHE) > 4000:
                _RUN_METADATA_SUMMARY_CACHE.clear()
            for found_row in found:
                _RUN_METADATA_SUMMARY_CACHE[cache_key(found_row[0], found_row[1])] = found_row[2]
    with _RUN_METADATA_SUMMARY_LOCK:
        for row in rows:
            row["metadata_json"] = _RUN_METADATA_SUMMARY_CACHE.get(cache_key(row["run_id"], row["updated_at"]), "{}")


def list_runs(
    country_code: str | None = None,
    *,
    db_path: Path | str | None = None,
    limit: int | None = None,
    metadata_fields: Sequence[str] | None = None,
) -> list[dict[str, Any]]:
    """metadata_fields 不传时 metadata_json 是整份；传了就只含这几项（空元组则为 '{}'），省掉读整份的时间。"""
    init_db(db_path)
    params: list[Any] = []
    where = ""
    if normalize_text(country_code):
        where = "WHERE r.country_code=?"
        params.append(normalize_text(country_code))
    metadata_column = "r.metadata_json" if metadata_fields is None else "'' AS metadata_json"
    sql = f"""
        SELECT
            r.run_id, r.country_code, r.country_label, r.output_dir, r.generated_at,
            r.side_label, r.updated_at, {metadata_column},
            COALESCE(article_counts.before_count, 0) AS before_count,
            COALESCE(article_counts.after_count, 0) + COALESCE(manual_counts.after_count, 0) AS after_count
        FROM runs r
        LEFT JOIN (
            SELECT
                run_id,
                SUM(CASE WHEN stage='before' THEN 1 ELSE 0 END) AS before_count,
                SUM(CASE WHEN stage='after' THEN 1 ELSE 0 END) AS after_count
            FROM articles
            GROUP BY run_id
        ) article_counts ON article_counts.run_id = r.run_id
        LEFT JOIN (
            SELECT run_id, COUNT(*) AS after_count
            FROM manual_articles
            WHERE stage='after' AND enabled=1
            GROUP BY run_id
        ) manual_counts ON manual_counts.run_id = r.run_id
        {where}
        ORDER BY r.updated_at DESC
    """
    if limit is not None:
        sql += " LIMIT ?"
        params.append(int(limit))
    with connect(db_path) as connection:
        rows = [dict(row) for row in connection.execute(sql, params).fetchall()]
        if metadata_fields is not None:
            _fill_run_metadata_summaries(connection, rows, tuple(metadata_fields), db_path)
    return rows


def get_run(run_id: str, *, db_path: Path | str | None = None) -> dict[str, Any] | None:
    init_db(db_path)
    with connect(db_path) as connection:
        row = connection.execute("SELECT * FROM runs WHERE run_id=?", (run_id,)).fetchone()
    return dict(row) if row else None


def load_articles(run_id: str, stage: str = "after", *, db_path: Path | str | None = None) -> list[dict[str, Any]]:
    init_db(db_path)
    normalized_stage = "before" if stage == "before" else "after"
    with connect(db_path) as connection:
        rows = connection.execute(
            """
            SELECT raw_json
            FROM articles
            WHERE run_id=? AND stage=?
            ORDER BY row_index ASC
            """,
            (run_id, normalized_stage),
        ).fetchall()
    articles: list[dict[str, Any]] = []
    for row in rows:
        payload = json_loads(row["raw_json"], {})
        if isinstance(payload, dict):
            articles.append(payload)
    return articles


def manual_article_identity(run_id: str, article: dict[str, Any]) -> str:
    url = normalize_text(article.get("verification_final_url") or article.get("article_url")).lower()
    if url:
        raw = f"{normalize_text(run_id)}|url|{url}"
    else:
        raw = "|".join(
            [
                normalize_text(run_id),
                normalize_text(article.get("platform_label") or article.get("platform")),
                normalize_text(article.get("published_at")),
                normalize_text(article.get("title")),
                normalize_text(article.get("source_name") or article.get("source_site")),
            ]
        ).lower()
    return "manual_" + hashlib.sha1(raw.encode("utf-8")).hexdigest()


def manual_article_run_id(manual_article_id: str, *, db_path: Path | str | None = None) -> str:
    init_db(db_path)
    with connect(db_path) as connection:
        row = connection.execute("SELECT run_id FROM manual_articles WHERE manual_article_id=?",
                                 (normalize_text(manual_article_id),)).fetchone()
        return str(row[0]) if row else ""


def save_manual_article(
    run_id: str,
    country_code: str,
    article: dict[str, Any],
    *,
    manual_article_id: str | None = None,
    db_path: Path | str | None = None,
) -> tuple[str, bool]:
    init_db(db_path)
    normalized_run_id = normalize_text(run_id)
    if not normalized_run_id:
        raise ValueError("missing_run_id")
    if not get_run(normalized_run_id, db_path=db_path):
        raise ValueError("run_not_found")

    raw = dict(article)
    raw["manual_added"] = True
    raw["source_discovery"] = raw.get("source_discovery") or "manual_added"
    raw["stage"] = "after"
    raw["country_code"] = normalize_text(country_code)
    normalized_id = normalize_text(manual_article_id) or manual_article_identity(normalized_run_id, raw)
    raw["manual_article_id"] = normalized_id
    now = int(time.time())

    with connect(db_path) as connection:
        existing = connection.execute(
            "SELECT run_id FROM manual_articles WHERE manual_article_id=?",
            (normalized_id,),
        ).fetchone()
        if existing and existing[0]!=normalized_run_id:
            raise ValueError("手动新闻不属于当前批次。")
        connection.execute(
            """
            INSERT INTO manual_articles(
                manual_article_id, run_id, stage, country_code, article_url, title,
                platform_label, raw_json, enabled, created_at, updated_at
            )
            VALUES (?, ?, 'after', ?, ?, ?, ?, ?, 1, ?, ?)
            ON CONFLICT(manual_article_id) DO UPDATE SET
                country_code=excluded.country_code,
                article_url=excluded.article_url,
                title=excluded.title,
                platform_label=excluded.platform_label,
                raw_json=excluded.raw_json,
                enabled=1,
                updated_at=excluded.updated_at
            WHERE manual_articles.run_id=excluded.run_id
            """,
            (
                normalized_id,
                normalized_run_id,
                normalize_text(country_code),
                article_column_value(raw, "verification_final_url", "article_url"),
                article_column_value(raw, "title"),
                article_column_value(raw, "platform_label", "platform", "brand"),
                json_dumps(raw),
                now,
                now,
            ),
        )
    return normalized_id, bool(existing)


def load_manual_articles(
    run_id: str,
    stage: str = "after",
    *,
    include_disabled: bool = False,
    db_path: Path | str | None = None,
) -> list[dict[str, Any]]:
    init_db(db_path)
    normalized_stage = "before" if stage == "before" else "after"
    sql = """
        SELECT raw_json, manual_article_id, enabled
        FROM manual_articles
        WHERE run_id=? AND stage=?
    """
    params: list[Any] = [normalize_text(run_id), normalized_stage]
    if not include_disabled:
        sql += " AND enabled=1"
    sql += " ORDER BY updated_at ASC"
    with connect(db_path) as connection:
        rows = connection.execute(sql, params).fetchall()

    articles: list[dict[str, Any]] = []
    for row in rows:
        payload = json_loads(row["raw_json"], {})
        if not isinstance(payload, dict):
            payload = {}
        payload["manual_added"] = True
        payload["manual_article_id"] = normalize_text(payload.get("manual_article_id") or row["manual_article_id"])
        payload["manual_enabled"] = bool(row["enabled"])
        articles.append(payload)
    return articles


def set_manual_article_enabled(
    manual_article_id: str,
    enabled: bool,
    *,
    db_path: Path | str | None = None,
) -> bool:
    init_db(db_path)
    with connect(db_path) as connection:
        cursor = connection.execute(
            "UPDATE manual_articles SET enabled=?, updated_at=? WHERE manual_article_id=?",
            (1 if enabled else 0, int(time.time()), normalize_text(manual_article_id)),
        )
        return cursor.rowcount > 0


def migration_applied(name: str, *, db_path: Path | str | None = None) -> bool:
    init_db(db_path)
    with connect(db_path) as connection:
        row = connection.execute("SELECT 1 FROM schema_migrations WHERE name=?", (name,)).fetchone()
    return bool(row)


def mark_migration_applied(name: str, *, db_path: Path | str | None = None) -> None:
    init_db(db_path)
    with connect(db_path) as connection:
        connection.execute(
            "INSERT OR IGNORE INTO schema_migrations(name, applied_at) VALUES (?, ?)",
            (name, int(time.time())),
        )


def migrate_star_json_if_needed(json_path: Path | str, *, db_path: Path | str | None = None) -> int:
    init_db(db_path)
    if migration_applied(STAR_JSON_MIGRATION_NAME, db_path=db_path):
        return 0
    path = Path(json_path)
    migrated_count = 0
    if path.exists():
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            payload = {}
        if isinstance(payload, dict):
            for article_id, value in payload.items():
                if not isinstance(value, dict):
                    continue
                set_article_star(str(article_id), value, True, db_path=db_path)
                migrated_count += 1
    mark_migration_applied(STAR_JSON_MIGRATION_NAME, db_path=db_path)
    return migrated_count


def load_star_store(*, db_path: Path | str | None = None) -> dict[str, dict[str, Any]]:
    init_db(db_path)
    with connect(db_path) as connection:
        rows = connection.execute(
            "SELECT article_id, payload_json, updated_at FROM article_stars WHERE starred=1"
        ).fetchall()
    store: dict[str, dict[str, Any]] = {}
    for row in rows:
        payload = json_loads(row["payload_json"], {})
        if not isinstance(payload, dict):
            payload = {}
        payload["starred"] = True
        payload["updated_at"] = int(payload.get("updated_at") or row["updated_at"] or 0)
        store[str(row["article_id"])] = payload
    return store


def load_starred_article_ids(*, db_path: Path | str | None = None) -> set[str]:
    return set(load_star_store(db_path=db_path))


def set_article_star(
    article_id: str,
    payload: dict[str, Any] | None,
    starred: bool,
    *,
    db_path: Path | str | None = None,
) -> None:
    init_db(db_path)
    normalized_id = normalize_text(article_id)
    if not normalized_id:
        return
    now = int(time.time())
    payload = dict(payload or {})
    payload["starred"] = bool(starred)
    payload["updated_at"] = int(payload.get("updated_at") or now)
    with connect(db_path) as connection:
        if starred:
            connection.execute(
                """
                INSERT INTO article_stars(article_id, starred, updated_at, country_code, title, article_url, payload_json)
                VALUES (?, 1, ?, ?, ?, ?, ?)
                ON CONFLICT(article_id) DO UPDATE SET
                    starred=1,
                    updated_at=excluded.updated_at,
                    country_code=excluded.country_code,
                    title=excluded.title,
                    article_url=excluded.article_url,
                    payload_json=excluded.payload_json
                """,
                (
                    normalized_id,
                    int(payload["updated_at"]),
                    normalize_text(payload.get("country_code")),
                    normalize_text(payload.get("title")),
                    normalize_text(payload.get("article_url")),
                    json_dumps(payload),
                ),
            )
        else:
            connection.execute("DELETE FROM article_stars WHERE article_id=?", (normalized_id,))
