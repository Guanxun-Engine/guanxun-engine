"""Project membership is checked on the server at every read, preview and publication."""
from __future__ import annotations

from flask import jsonify, request
import project_library as library


def install(web):
    app = web.app

    def uid():
        user = web.current_auth_user()
        if not user:
            raise library.LibraryError("请重新登录。", 401)
        return web.auth_user_stable_id(user)

    def identities():
        return [
            dict(id=web.auth_user_stable_id(user), name=user.get("username") or "",
                 disabled=web.auth_user_is_disabled(user, index))
            for index, user in enumerate(web.auth_users())
        ]

    @app.errorhandler(library.LibraryError)
    def project_error(exc):
        return jsonify(ok=False, error=str(exc)), exc.status

    @app.get("/api/system/projects")
    @web.require_admin
    def project_admin_index():
        return jsonify(ok=True, projects=library.list_projects(uid(), manage=True), accounts=identities())

    @app.post("/api/system/projects")
    @web.require_admin
    def project_save():
        data = web.request_json_object()
        with web.APP_SETTINGS_RW_LOCK:
            accounts = identities()
            project = str(data.get("id") or "")
            version = data.get("version")
            if project and type(version) is not int:
                raise library.LibraryError("项目版本已失效，请刷新。", 409)
            project = library.save_project(project, data.get("name"), data.get("members"), version,
                                           {account["id"] for account in accounts})
            return jsonify(ok=True, project_id=project, projects=library.list_projects(uid(), manage=True),
                           accounts=accounts)

    @app.get("/api/anomaly/projects")
    def my_projects():
        return jsonify(ok=True, projects=library.list_projects(uid()))

    @app.get("/api/anomaly/projects/<project>/excerpts")
    def project_examples(project):
        offset = max(0, request.args.get("offset", 0, type=int))
        rows, count = library.excerpts(uid(), project, market=request.args.get("market", "")[:16],
                                      query=request.args.get("q", "")[:150],
                                      mine=request.args.get("mine") == "1", offset=offset)
        return jsonify(ok=True, entries=rows, count=count, offset=offset)

    @app.post("/api/anomaly/projects/<project>/preview")
    @app.post("/api/anomaly/projects/<project>/share")
    def project_publish(project):
        body = web.request_json_object()
        actor = uid()
        publish = request.path.endswith("/share")
        if publish and (body.get("confirmed") is not True or not body.get("selected")):
            raise library.LibraryError("请勾选并确认要分享的段落。")
        with web.APP_SETTINGS_RW_LOCK:
            try:
                run = web.load_owned_anomaly_run(str(body.get("run_id") or ""))
            except ValueError:
                raise library.LibraryError("找不到这份归因稿。", 404) from None
            if not run.get("owner_key") or run["owner_key"] != web.current_task_owner_key():
                raise library.LibraryError("只能分享自己的归因稿。", 403)
            report = run.get("last_report") or {}
            if not report.get("generated_at") or body.get("report_generated_at") != report.get("generated_at"):
                raise library.LibraryError("只能分享当前版本。请重新打开归因稿。", 409)
            # An outstanding client edit must never cause a previous draft to be shared.
            record = run.get("report_edits") or {}
            saved = record.get("edits") if record.get("report_generated_at") == report["generated_at"] else {}
            if not publish and body.get("edits", {}) != (saved or {}):
                raise library.LibraryError("页面与已保存的归因稿不一致，请等保存完成或重新打开当前版本。", 409)
            start, end, _ = web.infer_anomaly_period_dates(run)
            reviewed = web.anomaly_report_utils.review_briefs(
                report.get("platform_briefs") or [], run.get("field_end") or end, run.get("field_start") or start
            )
            result = library.review(actor, project, run, reviewed, selected=body.get("selected") if publish else None,
                                    expected=body.get("revision"))
            return jsonify(ok=True, **result)

    @app.post("/api/anomaly/projects/<project>/excerpts/<item_id>/withdraw")
    def withdraw_excerpt(project, item_id):
        library.withdraw(uid(), project, item_id)
        return jsonify(ok=True)
