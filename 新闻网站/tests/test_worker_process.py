"""Run two real, offline child processes against a fresh SQLite file."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sqlite3
from unittest import mock
from uuid import uuid4

import openpyxl
import pytest

import account_scope
import news_worker


def isolated_command(tmp_path):
    book = openpyxl.Workbook()
    book.active.append(["一级指标", "题号", "EN", "CN"])
    book.active.append(["Delivery", "C6_1", "Delivery speed", "配送时效"])
    book.save(tmp_path/"survey.xlsx")
    book.close()
    config = tmp_path/"empty.json"
    config.write_text("[]",encoding="utf-8")
    return ["--country", "japan", "--days", "3", "--platform", "Amazon", "--sides", "media",
            "--xlsx", str(tmp_path/"survey.xlsx"), "--extra-sources", str(config),
            "--only-extra-sources", "--site-credentials", str(config), "--adapter-configs", str(config),
            "--survey-filter-mode", "keyword", "--output-dir", str(tmp_path/"outputs"), "--workers", "1"]


def test_separate_accounts_and_batches(tmp_path, monkeypatch):
    monkeypatch.setenv("MARKET_NEWS_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("MARKET_NEWS_ENABLE_GOOGLE_TRANSLATE_FALLBACK", "0")
    argv = isolated_command(tmp_path)
    def start(owner):
        changes = []
        task = uuid4().hex
        with account_scope.worker(owner,task) as bag:
            result = news_worker.run(argv,bag,changes.append)
            assert result["exit_code"] == 0, result["output"][-450:]
            assert result["token_usage"].get("total_tokens",0)==0
            assert changes[0]["stage"] == "initialize"
            assert changes[-1]["stage"] == "done"
            assert changes[-1]["acquisition"]["network"] == {}
            assert changes[-1]["total_sites"] == 0
            assert bag["article_count"] == 0
            assert bag["article_source"].startswith("db:"), result["output"][-500:]
            assert task[:12] in bag["article_source"]
            folder = Path(bag["output_path"])
            assert folder.parent == tmp_path/"outputs"
            meta = json.loads((folder/"metadata.json").read_text("utf-8"))
            assert meta["owner_key"] == owner and meta["task_id"] == task
            assert not meta["promo_search_enabled"]
        assert not account_scope.identity()
        return owner, task, folder.name

    with ThreadPoolExecutor(max_workers=2) as pool:
        expected = set(pool.map(start, ["cs.one", "cs.two"]))
    assert len(expected)==2 and not account_scope.identity()
    db=sqlite3.connect(tmp_path/"news_crawler.db")
    try:
        rows = db.execute("SELECT metadata_json,run_id FROM runs").fetchall()
        assert {(json.loads(m)["owner_key"], json.loads(m)["task_id"], run) for m,run in rows} == expected
    finally:
        db.close()


def test_queue_cancellation_never_starts_another_process(monkeypatch):
    signals = []
    def report(event):
        signals.append(event)
    report.cancel_check = lambda: len(signals)>0
    semaphore=mock.Mock()
    semaphore.acquire.return_value=False
    monkeypatch.setattr(news_worker, "SLOTS", semaphore)
    with mock.patch.object(news_worker.subprocess, "Popen") as launch:
        with pytest.raises(RuntimeError, match="排队任务已停止"):
            news_worker.run([],{},report)
        launch.assert_not_called()
    semaphore.release.assert_not_called()
    assert [s["stage"] for s in signals]==["queued"]


def test_redaction_and_bounded_log():
    log = news_worker.TailLog()
    log.write("x" * news_worker.MAX_OUTPUT)
    log.write("first_value second_value")
    assert len(log.text)==news_worker.MAX_OUTPUT
    clean = news_worker._redact(log.text,["--survey-api-key","first_value","--api-key=second_value"])
    assert "value" not in clean
