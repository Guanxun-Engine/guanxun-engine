"""Account-scoped research review. These routes make no external calls."""
from __future__ import annotations

from flask import jsonify
import insight_qc as qc
import insight_sources as sources
import insight_review as review


def install(web):
    app = web.app

    def uid():
        user = web.current_auth_user()
        if not user:
            raise ValueError("请重新登录。")
        return web.auth_user_stable_id(user)

    def owned(body):
        run_id = str(body.get("run_id") or "").strip()
        if not run_id:
            raise ValueError("请先导入指标表。")
        run = web.load_owned_anomaly_run(run_id)
        requested = str(body.get("report_generated_at") or "").strip()
        current = str((run.get("last_report") or {}).get("generated_at") or "")
        if requested and requested != current:
            snapshot = web._find_anomaly_report_version(run, requested)
            if not snapshot:
                raise ValueError("这份归因稿已不存在，请重新打开历史记录。")
            run = web._view_archived_anomaly_report(run, snapshot)
        start, end, _ = web.infer_anomaly_period_dates(run)
        return {**run, "run_id": run_id, "_inferred_field_start": start, "_inferred_field_end": end}

    def checked(run, body):
        briefs = body.get("platform_briefs")
        if not isinstance(briefs, list) or not briefs:
            raise ValueError("请保留至少一个平台。")
        summary = body.get("platform_summary")
        if summary is None:
            summary = ((run.get("last_report") or {}).get("stats") or {}).get("platform_summary") or ""
        return qc.check(run, briefs, summary, uploads=web.ANOMALY_UPLOAD_DIR)

    @app.post("/api/anomaly/qc")
    def insight_preflight():
        body = web.request_json_object()
        try:
            run = owned(body)
            checks = checked(run, body)
            return jsonify(ok=True, qc=checks)
        except ValueError as exc:
            return jsonify(ok=False, error=str(exc)), 400
        except (AttributeError, IndexError, TypeError, KeyError):
            return jsonify(ok=False, error="稿件结构异常，请重新打开归因稿。"), 400

    @app.post("/api/anomaly/source-cell")
    def insight_source_cell():
        body = web.request_json_object()
        try:
            run = owned(body)
            grid = sources.preview(run, str(body.get("book") or ""), str(body.get("sheet") or ""),
                                   str(body.get("cell") or ""), web.ANOMALY_UPLOAD_DIR)
            return jsonify(ok=True, grid=grid)
        except ValueError as exc:
            return jsonify(ok=False, error=str(exc)), 400

    @app.post("/api/anomaly/follow-up")
    def insight_follow():
        body=web.request_json_object()
        try:
            run=owned(body)
            owner=uid()
            briefs=body.get("platform_briefs")
            if briefs is not None:
                if not isinstance(briefs,list) or not (run.get('last_report') or {}).get('generated_at'):
                    raise ValueError("请重新打开本期归因稿。")
                if body.get("report_generated_at")!=run["last_report"]["generated_at"]:
                    raise ValueError("这份归因稿已更新，请重新打开。")
            scope=dict(account=web.current_task_owner_key(),admin=web.current_user_role()=="admin",briefs=briefs)
            if "state" in body:
                review.set_state(owner,run,str(body.get("ref") or ""),body.get("state"),body.get("note"),**scope)
                return jsonify(ok=True)
            return jsonify(ok=True,period=review.period(run),items=review.timeline(owner,run,**scope))
        except ValueError as exc:
            return jsonify(ok=False,error=str(exc)),400
        except (KeyError,TypeError,AttributeError,IndexError):
            return jsonify(ok=False,error="跟进内容格式有误，请重新打开归因稿。"),400

    @app.post("/api/anomaly/price")
    def insight_price():
        try:
            body=web.request_json_object()
            run = owned(body)
            if not any(k in body for k in ("model", "currency", "input", "output")):
                return jsonify(ok=True, prices=review.usage_prices(uid(), run))
            return jsonify(ok=True, prices=review.set_price(uid(), run, body))
        except ValueError as exc:
            return jsonify(ok=False,error=str(exc)),400
