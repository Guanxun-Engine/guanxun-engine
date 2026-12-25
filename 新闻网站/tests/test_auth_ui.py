import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit
from unittest import mock

from flask import session


PROJECT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_DIR))

import web_app  # noqa: E402


class AuthUiTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self._tmpdir.cleanup)
        self._original_settings_path = web_app.APP_SETTINGS_PATH
        self._original_db_path = web_app.db_store.DEFAULT_DB_PATH
        web_app.APP_SETTINGS_PATH = Path(self._tmpdir.name) / "settings.json"
        web_app.db_store.DEFAULT_DB_PATH = Path(self._tmpdir.name) / "news_crawler.db"
        self.addCleanup(lambda: setattr(web_app, "APP_SETTINGS_PATH", self._original_settings_path))
        self.addCleanup(lambda: setattr(web_app.db_store, "DEFAULT_DB_PATH", self._original_db_path))
        web_app.app.config["TESTING"] = True
        self.addCleanup(lambda: web_app.app.config.update(TESTING=False))
        web_app.WEB_VIEW_STATE.clear()
        with web_app.JOB_STORE_LOCK:
            web_app.JOB_STORE.clear()
            web_app.JOB_CANCEL_REQUESTS.clear()
        with web_app.AUTH_BROWSER_SESSIONS_LOCK:
            web_app.AUTH_BROWSER_SESSIONS.clear()
        web_app.WEB_VIEW_STATE.update(
            {
                "result": None,
                "active_tab": "home",
                "country_code": web_app.DEFAULT_COUNTRY_CODE,
                "news_form_state": None,
                "news_platforms_text": None,
                "news_sides": web_app.DEFAULT_NEWS_SIDES.copy(),
                "news_filter_state": None,
                "source_state": None,
            }
        )

    def login_client(self, client) -> None:
        web_app.save_admin_password("password123")
        auth_user = web_app.find_auth_user(web_app.configured_username()) or {}
        with client.session_transaction() as session:
            session[web_app.AUTH_SESSION_KEY] = True
            session[web_app.AUTH_SESSION_USER_KEY] = web_app.configured_username()
            session[web_app.AUTH_SESSION_PASSWORD_UPDATED_KEY] = str(auth_user.get("password_updated_at") or "")

    def login_named_user(self, client, username: str) -> None:
        auth_user = web_app.find_auth_user(username) or {}
        with client.session_transaction() as session:
            session[web_app.AUTH_SESSION_KEY] = True
            session[web_app.AUTH_SESSION_USER_KEY] = username
            session[web_app.AUTH_SESSION_PASSWORD_UPDATED_KEY] = str(auth_user.get("password_updated_at") or "")

    def save_api_settings(self) -> None:
        web_app._sync_web_settings_paths()
        web_app.web_settings_utils.persist_user_survey_api_settings(
            web_app.configured_username(),
            {
                "survey_api_url": "https://api.example.com/chat/completions",
                "survey_api_key": "secret-key",
                "survey_api_model": "test-model",
            }
        )

    def sample_rows(self) -> list[dict[str, str]]:
        return [
            {
                "article_id": "article-1",
                "platform_label": "Amazon",
                "title_original": "Amazon expands cash payment points in Italy",
                "title": "Amazon expands cash payment points in Italy",
                "title_display_zh": "Amazon 扩大意大利现金支付点",
                "survey_dimensions": "Features",
                "survey_indicator_examples": "支付方式更丰富，可能提升便利性感知。",
                "briefing_sentiment": "Positive",
                "published_at_display": "2026-05-18",
                "article_url": "https://example.com/1",
            },
            {
                "article_id": "article-2",
                "platform_label": "IG",
                "title_original": "Instagram tests new shopping tools",
                "title": "Instagram tests new shopping tools",
                "title_display_zh": "Instagram 测试新的购物工具",
                "survey_dimensions": "Features",
                "survey_indicator_examples": "购物工具升级可能影响内容转化。",
                "briefing_sentiment": "Neutral",
                "published_at_display": "2026-05-17",
                "article_url": "https://example.com/2",
            },
        ]

    def test_first_visit_redirects_to_setup_and_api_returns_401(self) -> None:
        client = web_app.app.test_client()
        response = client.get("/")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/setup-admin", response.headers.get("Location", ""))

        api_response = client.get("/api/jobs/missing")
        self.assertEqual(api_response.status_code, 401)
        self.assertEqual(api_response.get_json()["error"], "auth_not_configured")

    def test_page_receives_paywall_countries_from_country_config(self) -> None:
        client = web_app.app.test_client()
        self.login_client(client)
        page = client.get("/", follow_redirects=True).get_data(as_text=True)
        self.assertIn('const paywallModeCountries = new Set(["japan", "germany"]);', page)

    def test_setup_login_user_and_developer_pages(self) -> None:
        client = web_app.app.test_client()
        setup_response = client.post(
            "/setup-admin",
            data={"username": "admin", "password": "password123", "confirm_password": "password123", "next": "/"},
            follow_redirects=True,
        )
        self.assertEqual(setup_response.status_code, 200)
        html = setup_response.get_data(as_text=True)
        self.assertIn("任务管理", html)
        self.assertIn("模型管理", html)
        self.assertIn("新闻抓取", html)
        self.assertIn("成果档案库", html)
        self.assertIn('id="user-home-section"', html)
        self.assertIn('id="create-ai-model-select"', html)
        self.assertIn('id="create-ai-model-select"', html)
        self.assertIn('id="user-date-mode"', html)
        self.assertIn('name="date_mode"', html)
        self.assertIn('id="user-start-date"', html)
        self.assertIn('id="user-end-date"', html)

        developer_response = client.get("/developer")
        self.assertEqual(developer_response.status_code, 302)  # Admin is not the dedicated developer account.

        client.get("/logout")
        blocked_response = client.get("/")
        self.assertEqual(blocked_response.status_code, 302)
        self.assertIn("/login", blocked_response.headers.get("Location", ""))

    def test_successful_login_always_redirects_to_task_management_home(self) -> None:
        client = web_app.app.test_client()
        web_app.save_user_account("member", "realpass1", "member@example.com")

        login_response = client.post(
            "/login",
            data={
                "username": "member",
                "password": "realpass1",
                "next": "/#user-results-section",
            },
        )

        self.assertEqual(login_response.status_code, 302)
        redirect_url = login_response.headers.get("Location") or ""
        self.assertEqual(urlsplit(redirect_url).path, "/")
        self.assertTrue(parse_qs(urlsplit(redirect_url).query).get(web_app.AUTH_REQUEST_ARG))

    def test_first_registered_user_always_redirects_to_task_management_home(self) -> None:
        client = web_app.app.test_client()

        setup_response = client.post(
            "/setup-admin",
            data={
                "username": "first-user",
                "password": "password123",
                "confirm_password": "password123",
                "next": "/#user-system-settings-section",
            },
        )

        self.assertEqual(setup_response.status_code, 302)
        redirect_url = setup_response.headers.get("Location") or ""
        self.assertEqual(urlsplit(redirect_url).path, "/")
        self.assertTrue(parse_qs(urlsplit(redirect_url).query).get(web_app.AUTH_REQUEST_ARG))

    def test_same_browser_tabs_can_keep_different_accounts_by_auth_session(self) -> None:
        client = web_app.app.test_client()
        web_app.save_user_account("admin", "adminpass1", "admin@example.com")
        web_app.save_user_account("member", "memberpass1", "member@example.com")

        admin_login = client.post("/login", data={"username": "admin", "password": "adminpass1"})
        member_login = client.post("/login", data={"username": "member", "password": "memberpass1"})
        admin_token = parse_qs(urlsplit(admin_login.headers.get("Location") or "").query)[web_app.AUTH_REQUEST_ARG][0]
        member_token = parse_qs(urlsplit(member_login.headers.get("Location") or "").query)[web_app.AUTH_REQUEST_ARG][0]

        admin_me = client.get("/api/auth/me", headers={web_app.AUTH_REQUEST_HEADER: admin_token})
        member_me = client.get("/api/auth/me", headers={web_app.AUTH_REQUEST_HEADER: member_token})

        self.assertEqual(admin_me.status_code, 200)
        self.assertEqual(member_me.status_code, 200)
        self.assertEqual(admin_me.get_json()["username"], "admin")
        self.assertEqual(admin_me.get_json()["role"], "admin")
        self.assertEqual(member_me.get_json()["username"], "member")
        self.assertEqual(member_me.get_json()["role"], "user")

        with web_app.AUTH_BROWSER_SESSIONS_LOCK:
            web_app.AUTH_BROWSER_SESSIONS.clear()

        admin_page = client.get(f"/?{web_app.AUTH_REQUEST_ARG}={admin_token}")
        member_page = client.get(f"/?{web_app.AUTH_REQUEST_ARG}={member_token}")

        self.assertEqual(admin_page.status_code, 200)
        self.assertEqual(member_page.status_code, 200)
        admin_html = admin_page.get_data(as_text=True)
        member_html = member_page.get_data(as_text=True)
        self.assertIn('const currentUserStorageKey = "admin";', admin_html)
        self.assertIn('const currentUserRole = "admin";', admin_html)
        self.assertIn('const currentUserStorageKey = "member";', member_html)
        self.assertIn('const currentUserRole = "user";', member_html)

        invalid_token_page = client.get(f"/?{web_app.AUTH_REQUEST_ARG}=old-or-invalid-token")
        self.assertEqual(invalid_token_page.status_code, 302)
        self.assertIn("/login", invalid_token_page.headers.get("Location", ""))

        missing_token_page = client.get("/")
        self.assertEqual(missing_token_page.status_code, 200)
        self.assertIn('const currentUserStorageKey = "member";', missing_token_page.get_data(as_text=True))

    def test_logout_releases_active_account_so_another_account_can_login(self) -> None:
        client = web_app.app.test_client()
        web_app.save_user_account("admin", "adminpass1", "admin@example.com")
        web_app.save_user_account("fjw", "fjwpass1", "fjw@example.com")

        fjw_login = client.post("/login", data={"username": "fjw", "password": "fjwpass1"})
        self.assertEqual(fjw_login.status_code, 302)
        self.assertTrue(parse_qs(urlsplit(fjw_login.headers.get("Location") or "").query).get(web_app.AUTH_REQUEST_ARG))

        client.get("/logout")

        admin_login = client.post("/login", data={"username": "admin", "password": "adminpass1"})
        self.assertEqual(admin_login.status_code, 302)
        redirect_url = admin_login.headers.get("Location") or ""
        self.assertTrue(parse_qs(urlsplit(redirect_url).query).get(web_app.AUTH_REQUEST_ARG))
        self.assertNotIn("当前已有其他账号在线", admin_login.get_data(as_text=True))

    def test_same_account_can_login_from_multiple_windows_browsers_and_devices(self) -> None:
        web_app.save_user_account("fjw", "fjwpass1", "fjw@example.com")
        clients = [web_app.app.test_client() for _ in range(4)]

        tokens = []
        for client in clients:
            response = client.post("/login", data={"username": "fjw", "password": "fjwpass1"})
            self.assertEqual(response.status_code, 302)
            redirect_url = response.headers.get("Location") or ""
            token = parse_qs(urlsplit(redirect_url).query).get(web_app.AUTH_REQUEST_ARG, [""])[0]
            self.assertTrue(token)
            tokens.append(token)

        self.assertEqual(len(set(tokens)), len(tokens))
        with web_app.AUTH_BROWSER_SESSIONS_LOCK:
            active_usernames = {
                web_app.normalize_owner_key(payload.get("username"))
                for payload in web_app.AUTH_BROWSER_SESSIONS.values()
                if isinstance(payload, dict)
            }
        self.assertEqual(active_usernames, {"fjw"})

    def test_auth_template_marks_next_app_load_for_task_management_home(self) -> None:
        client = web_app.app.test_client()
        web_app.save_user_account("member", "realpass1", "member@example.com")

        response = client.get("/login")
        html = response.get_data(as_text=True)

        self.assertIn("marketNewsForceTaskHomeOnNextLoad", html)
        self.assertIn("data-auth-form", html)

    def test_user_page_shows_api_form_when_not_configured(self) -> None:
        client = web_app.app.test_client()
        self.login_client(client)

        response = client.get("/?country_code=italy")
        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn('id="user-survey-api-url"', html)
        self.assertIn('id="user-survey-api-key"', html)
        self.assertIn('id="user-survey-api-model"', html)
        self.assertIn('data-api-model-test', html)
        self.assertIn('id="create-ai-model-select"', html)
        self.assertIn('id="user-run-button"', html)

    def test_user_home_total_articles_is_scoped_to_current_account(self) -> None:
        owner_username = "owner-one"
        mine_dir = Path(self._tmpdir.name) / "mine"
        other_dir = Path(self._tmpdir.name) / "other"
        mine_dir.mkdir()
        other_dir.mkdir()
        (mine_dir / "articles.csv").write_text("title\none\ntwo\n", encoding="utf-8")
        (other_dir / "articles.csv").write_text("title\nthree\nfour\nfive\n", encoding="utf-8")

        def fake_metadata(path: Path) -> dict[str, str]:
            return {
                "owner_key": owner_username if path.parent == mine_dir else "someone-else",
                "country_code": web_app.DEFAULT_COUNTRY_CODE,
            }

        with web_app.app.test_request_context("/"):
            web_app.session[web_app.AUTH_SESSION_KEY] = True
            web_app.session[web_app.AUTH_SESSION_USER_KEY] = owner_username
            with mock.patch(
                "web_app.list_recent_output_dirs",
                return_value=[
                    {"path": str(mine_dir), "updated_at": 1, "name": "mine"},
                    {"path": str(other_dir), "updated_at": 1, "name": "other"},
                ],
            ), mock.patch("web_app.read_output_metadata_for_file", side_effect=fake_metadata):
                state = web_app.build_user_home_state()

        self.assertEqual(state["total_articles"], 2)
        self.assertEqual(state["completed_count"], 1)

    def test_user_home_removes_stale_running_jobs_from_persisted_store(self) -> None:
        client = web_app.app.test_client()
        self.login_client(client)
        stale_job = {
            "job_id": "stale-running-job",
            "status": "running",
            "stage": "crawl_site",
            "task_kind": "news",
            "owner_key": web_app.normalize_owner_key(web_app.configured_username()),
            "started_at": 1000,
            "created_at": 1000,
            "country_code": web_app.DEFAULT_COUNTRY_CODE,
            "form_state": {"task_name": "美国Amazon竞品追踪"},
        }
        with web_app.app.test_request_context("/"):
            web_app.session[web_app.AUTH_SESSION_KEY] = True
            web_app.session[web_app.AUTH_SESSION_USER_KEY] = web_app.configured_username()
            with web_app.JOB_STORE_LOCK:
                web_app.JOB_STORE.clear()
            with mock.patch("web_app.list_recent_output_dirs", return_value=[]), \
                mock.patch("web_app.list_persisted_jobs", return_value=[stale_job]), \
                mock.patch("web_app.delete_persisted_job", return_value=True) as delete_mock:
                state = web_app.build_user_home_state()

        delete_mock.assert_called_once_with("stale-running-job")
        self.assertEqual(state["active_jobs"], [])
        self.assertFalse(any(row.get("task_id") == "stale-running-job" for row in state["task_table_rows"]))

    def test_system_user_password_update_changes_login_password(self) -> None:
        client = web_app.app.test_client()
        self.login_client(client)
        web_app.save_user_account("member", "oldpass1", "member@example.com")

        response = client.post(
            "/api/system/users/password",
            data={"username": "member", "password": "newpass1"},
        )

        self.assertEqual(response.status_code, 200)
        payload = response.get_json()
        self.assertTrue(payload["ok"])
        self.assertTrue(payload["password_set"])
        self.assertNotIn("newpass1", response.get_data(as_text=True))
        self.assertIsNone(web_app.verify_user_credentials("member", "oldpass1"))
        self.assertIsNotNone(web_app.verify_user_credentials("member", "newpass1"))
        member_row = next(row for row in web_app.build_system_account_rows() if row["username"] == "member")
        self.assertNotIn("password", member_row)

    def test_email_template_test_uses_recipient_account_username(self) -> None:
        client = web_app.app.test_client()
        self.login_client(client)
        web_app.save_user_account("member", "oldpass1", "member@example.com")
        with web_app.app.test_request_context("/"):
            web_app.session[web_app.AUTH_SESSION_KEY] = True
            web_app.session[web_app.AUTH_SESSION_USER_KEY] = web_app.configured_username()
            job_id = web_app.create_job(
                active_tab="home",
                argv=[],
                estimate_seconds=60,
                form_state={"task_name": "日本电商新闻监控"},
                task_kind="news",
            )

        sent_messages = []
        with mock.patch("web_app.send_email_message", side_effect=lambda *args, **kwargs: sent_messages.append(args)):
            response = client.post(
                "/api/system/email-templates/task_complete/test",
                data={
                    "recipient": "member@example.com",
                    "job_id": job_id,
                    "name": "任务完成通知",
                    "subject": "你好 {{username}}",
                    "body": "您好，{{username}}：任务 {{task_name}} 已完成。",
                },
            )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(sent_messages)
        self.assertEqual(sent_messages[0][1], "你好 member")
        self.assertIn("您好，member", sent_messages[0][2])
        self.assertIn("任务 日本电商新闻监控 已完成", sent_messages[0][2])

    def test_email_template_variables_resolve_task_name_from_each_job(self) -> None:
        client = web_app.app.test_client()
        self.login_client(client)
        web_app.save_user_account("local-owner", "oldpass1", "local-owner@example.com")
        task_names = ["日本电商新闻监控", "美国Amazon竞品追踪", "英国TikTok Shop分析"]
        with web_app.app.test_request_context("/"):
            web_app.session[web_app.AUTH_SESSION_KEY] = True
            web_app.session[web_app.AUTH_SESSION_USER_KEY] = "local-owner"
            job_ids = [
                web_app.create_job(
                    active_tab="home",
                    argv=[],
                    estimate_seconds=60,
                    form_state={"task_name": task_name},
                    task_kind="news",
                )
                for task_name in task_names
            ]

        resolved = [
            web_app.resolve_email_template_variables("local-owner@example.com", {"job_id": job_id})["task_name"]
            for job_id in job_ids
        ]

        self.assertEqual(resolved, task_names)

    def test_email_template_variables_resolve_username_from_recipient_user_id(self) -> None:
        client = web_app.app.test_client()
        self.login_client(client)
        web_app.save_user_account("local-owner", "oldpass1", "local-owner@example.com")
        web_app.save_user_account("Lily", "oldpass1", "lily@example.com")

        ethan_variables = web_app.resolve_email_template_variables(
            "local-owner@example.com",
            {"recipient_user_id": "local-owner"},
        )
        lily_variables = web_app.resolve_email_template_variables(
            "lily@example.com",
            {"recipient_user_id": "Lily"},
        )
        ethan_body = web_app.render_email_template_text("您好，{{username}}：", ethan_variables)
        lily_body = web_app.render_email_template_text("您好，{{username}}：", lily_variables)

        self.assertEqual(ethan_variables["username"], "local-owner")
        self.assertEqual(lily_variables["username"], "Lily")
        self.assertEqual(ethan_body, "您好，local-owner：")
        self.assertEqual(lily_body, "您好，Lily：")

    def test_email_template_download_url_resolves_from_completed_task_result(self) -> None:
        client = web_app.app.test_client()
        self.login_client(client)
        web_app.save_user_account("member", "oldpass1", "member@example.com")
        with web_app.app.test_request_context("/", base_url="https://system.com"):
            web_app.session[web_app.AUTH_SESSION_KEY] = True
            web_app.session[web_app.AUTH_SESSION_USER_KEY] = "member"
            job_id = web_app.create_job(
                active_tab="home",
                argv=[],
                estimate_seconds=60,
                form_state={"task_name": "日本电商新闻监控"},
                task_kind="news",
            )
            web_app.update_job(
                job_id,
                status="completed",
                task_result={"news_count": 12},
                export_artifacts={"briefing_filename": "briefing.xlsx"},
            )
            variables = web_app.resolve_email_template_variables("member@example.com", {"job_id": job_id})
            empty_job_id = web_app.create_job(
                active_tab="home",
                argv=[],
                estimate_seconds=60,
                form_state={"task_name": "空结果任务"},
                task_kind="news",
            )
            empty_variables = web_app.resolve_email_template_variables("member@example.com", {"job_id": empty_job_id})

        self.assertEqual(variables["download_url"], f"https://system.com/tasks/{job_id}/result")
        html_body = web_app.render_email_template_html("{{download_url}}", variables)
        self.assertIn(f'href="https://system.com/tasks/{job_id}/result"', html_body)
        self.assertIn("查看任务结果", html_body)
        self.assertEqual(empty_variables["download_url"], "")
        self.assertNotIn("下载", web_app.render_email_template_text("您可以下载：\n{{download_url}}", empty_variables))

    def test_email_template_variables_resolve_brand_news_count_and_country_from_task(self) -> None:
        client = web_app.app.test_client()
        self.login_client(client)
        web_app.save_user_account("member", "oldpass1", "member@example.com")
        with web_app.app.test_request_context("/"):
            web_app.session[web_app.AUTH_SESSION_KEY] = True
            web_app.session[web_app.AUTH_SESSION_USER_KEY] = "member"
            job_id = web_app.create_job(
                active_tab="home",
                argv=[],
                estimate_seconds=60,
                form_state={"task_name": "日本电商新闻监控"},
                task_kind="news",
            )
            web_app.update_job(
                job_id,
                country="日本",
                brand_list=["Amazon", "TikTok Shop", "Rakuten", "Qoo10"],
                task_result={"news_count": 128},
            )
            variables = web_app.resolve_email_template_variables("member@example.com", {"task_id": job_id})

        self.assertEqual(variables["country"], "日本")
        self.assertEqual(variables["brand_count"], "4")
        self.assertEqual(variables["news_count"], "128")

    def test_email_template_variables_resolve_status_date_and_time_from_task(self) -> None:
        client = web_app.app.test_client()
        self.login_client(client)
        web_app.save_user_account("member", "oldpass1", "member@example.com")
        with web_app.app.test_request_context("/"):
            web_app.session[web_app.AUTH_SESSION_KEY] = True
            web_app.session[web_app.AUTH_SESSION_USER_KEY] = "member"
            job_id = web_app.create_job(
                active_tab="home",
                argv=[],
                estimate_seconds=60,
                form_state={"task_name": "日本电商新闻监控"},
                task_kind="news",
            )
            web_app.update_job(job_id, status="completed", completed_at="2026-07-26 19:15:30")
            variables = web_app.resolve_email_template_variables("member@example.com", {"task_id": job_id})
            job_id = web_app.create_job(active_tab="home", argv=[], estimate_seconds=60, form_state={}, task_kind="news")
            web_app.update_job(job_id, status="failed", completed_at="2026-07-26 20:01:02")
            failed_variables = web_app.resolve_email_template_variables("member@example.com", {"task_id": job_id})
            job_id = web_app.create_job(active_tab="home", argv=[], estimate_seconds=60, form_state={}, task_kind="news")
            web_app.update_job(job_id, status="partial", completed_at="2026-07-27 08:09")
            partial_variables = web_app.resolve_email_template_variables("member@example.com", {"task_id": job_id, "status": "partial", "completed_at": "2026-07-27 08:09"})

        self.assertEqual(variables["status"], "已完成")
        self.assertEqual(variables["date"], "2026-07-26")
        self.assertEqual(variables["time"], "19:15:30")
        self.assertEqual(failed_variables["status"], "执行失败")
        self.assertEqual(failed_variables["time"], "20:01:02")
        self.assertEqual(partial_variables["status"], "部分完成")
        self.assertEqual(partial_variables["date"], "2026-07-27")
        self.assertEqual(partial_variables["time"], "08:09:00")

    def test_password_update_expires_existing_user_session(self) -> None:
        admin_client = web_app.app.test_client()
        member_client = web_app.app.test_client()
        self.login_client(admin_client)
        web_app.save_user_account("member", "oldpass1", "member@example.com")

        login_response = member_client.post(
            "/login",
            data={"username": "member", "password": "oldpass1"},
        )
        self.assertEqual(login_response.status_code, 302)
        self.assertEqual(member_client.get("/api/auth/session-status").status_code, 200)

        update_response = admin_client.post(
            "/api/system/users/password",
            data={"username": "member", "password": "newpass1"},
        )
        self.assertEqual(update_response.status_code, 200)

        stale_response = member_client.get("/api/auth/session-status")
        self.assertEqual(stale_response.status_code, 401)
        stale_payload = stale_response.get_json()
        self.assertEqual(stale_payload["error"], "auth_stale")
        self.assertIn("/login", stale_payload["redirect_url"])

    def test_disabled_account_login_shows_account_status_error(self) -> None:
        client = web_app.app.test_client()
        web_app.save_user_account("admin", "adminpass1", "admin@example.com")
        web_app.save_user_account("member", "oldpass1", "member@example.com")
        web_app.update_auth_user_fields("member", {"status": "disabled"})

        response = client.post(
            "/login",
            data={"username": "member", "password": "oldpass1"},
        )

        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn("账户状态异常", html)
        self.assertIn("该账号已被禁用，详情请联系管理员！", html)
        self.assertNotIn("密码或用户名或电子邮箱地址错误，请重试。", html)

    def test_login_and_account_rows_never_keep_a_readable_password(self) -> None:
        client = web_app.app.test_client()
        web_app.save_user_account("member", "realpass1", "member@example.com")
        self.assertFalse((web_app.find_auth_user("member") or {}).get("password_plaintext"))

        login_response = client.post(
            "/login",
            data={"username": "member", "password": "realpass1"},
        )

        self.assertEqual(login_response.status_code, 302)
        self.assertFalse((web_app.find_auth_user("member") or {}).get("password_plaintext"))
        member_row = next(row for row in web_app.build_system_account_rows() if row["username"] == "member")
        self.assertNotIn("password", member_row)
        self.assertTrue(member_row["password_set"])

    def test_admin_password_change_returns_no_password(self) -> None:
        client = web_app.app.test_client()
        self.login_client(client)
        web_app.save_user_account("member", "oldpass1", "member@example.com")
        web_app.update_auth_user_fields("member", {"password_plaintext": "oldpass1"})

        response = client.post("/api/system/users/password", data={"username": "member", "password": "newpass1"})

        payload = response.get_json()
        self.assertTrue(payload["ok"])
        self.assertNotIn("newpass1", response.get_data(as_text=True))
        self.assertFalse((web_app.find_auth_user("member") or {}).get("password_plaintext"))
        self.assertIsNotNone(web_app.verify_user_credentials("member", "newpass1"))

    def test_delete_user_stays_on_account_management(self) -> None:
        client = web_app.app.test_client()
        self.login_client(client)
        web_app.save_user_account("member", "oldpass1", "member@example.com")

        response = client.post("/api/system/users/delete", data={"username": "member"})

        self.assertEqual(response.status_code, 200)
        payload = response.get_json()
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["redirect_url"], "")
        self.assertIsNone(web_app.find_auth_user("member"))

    def test_admin_can_assign_power_user_role(self) -> None:
        client = web_app.app.test_client()
        self.login_client(client)
        web_app.save_user_account("member", "oldpass1", "member@example.com")

        response = client.post("/api/system/users/role", data={"username": "member", "role": "power_user"})

        self.assertEqual(response.status_code, 200)
        payload = response.get_json()
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["role"], "power_user")
        self.assertEqual(payload["role_label"], "高级用户")

    def test_power_user_can_view_dashboard_but_not_account_editor(self) -> None:
        client = web_app.app.test_client()
        web_app.save_admin_password("password123")
        web_app.save_user_account("lead", "leadpass1", "lead@example.com")
        web_app.update_auth_user_fields("lead", {"role": "power_user"})
        self.login_named_user(client, "lead")

        response = client.get("/#user-system-settings-section")
        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn('data-target="user-system-settings-section"', html)
        self.assertIn('class="system-token-dashboard"', html)
        self.assertIn('data-system-dashboard-user-rows', html)
        self.assertNotIn('<table class="system-user-table">', html)
        self.assertNotIn('id="system-add-user-button"', html)

        dashboard_response = client.get("/api/dashboard/system-account-summary")
        self.assertEqual(dashboard_response.status_code, 200)
        role_response = client.post("/api/system/users/role", data={"username": "lead", "role": "admin"})
        self.assertEqual(role_response.status_code, 403)

    def test_new_user_gets_fixed_admin_country_template_copy(self) -> None:
        admin_country_settings = {
            "us": {
                "news_form_state": {
                    "task_name": "Admin US baseline",
                    "date_mode": "days",
                    "days": "2",
                    "translate_to": "zh-CN",
                    "output_dir": "outputs",
                    "recall_mode": web_app.xlsx_source_test.DEFAULT_RECALL_MODE,
                    "news_platforms_text": "Amazon\nTikTok Shop",
                    "news_sides": ["media", "seller"],
                },
                "news_filter_state": {
                    "survey_filter_mode": "ai_keyword",
                    "promo_search_engine": "both",
                    "related_news_search_enabled": True,
                    "report_ranking_search_enabled": True,
                },
            }
        }
        web_app.write_app_settings(
            {
                "auth": {"users": [web_app.build_user_account("admin", "password123")]},
                "user_country_settings": {"admin": admin_country_settings},
            }
        )

        web_app.save_user_account("member", "memberpass1", "member@example.com")

        payload = web_app.read_app_settings()
        self.assertEqual(payload["default_user_country_settings_template"], admin_country_settings)
        self.assertEqual(payload["user_country_settings"]["member"], admin_country_settings)

        payload["user_country_settings"]["admin"]["us"]["news_form_state"]["days"] = "9"
        web_app.write_app_settings(payload)

        with web_app.app.test_request_context("/"):
            session[web_app.AUTH_SESSION_KEY] = True
            session[web_app.AUTH_SESSION_USER_KEY] = "member"
            form_state = web_app.build_news_form_state(country_code="us")

        self.assertEqual(form_state["days"], "2")

    def test_direct_api_navigation_redirects_instead_of_showing_json(self) -> None:
        client = web_app.app.test_client()
        self.login_client(client)

        browser_response = client.get(
            "/api/auth/session-status",
            headers={"Accept": "text/html", "Sec-Fetch-Dest": "document"},
        )
        self.assertEqual(browser_response.status_code, 303)
        self.assertEqual(browser_response.headers.get("Location"), "/")

        fetch_response = client.get(
            "/api/auth/session-status",
            headers={"Accept": "application/json", "Sec-Fetch-Dest": "empty"},
        )
        self.assertEqual(fetch_response.status_code, 200)
        self.assertTrue(fetch_response.get_json()["ok"])

    def test_user_page_shows_compact_api_status_when_configured(self) -> None:
        client = web_app.app.test_client()
        self.login_client(client)
        self.save_api_settings()

        response = client.get("/?country_code=italy")
        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn("test-model", html)
        self.assertEqual(web_app.web_settings_utils.read_user_survey_api_settings(web_app.configured_username())["survey_api_key"], "secret-key")
        self.assertIn('id="user-run-button"', html)

    def test_news_form_state_can_save_api_from_user_flow(self) -> None:
        client = web_app.app.test_client()
        self.login_client(client)

        response = client.post(
            "/api/news-form-state",
            data={
                "country_code": "italy",
                "date_mode": "days",
                "days": "30",
                "translate_to": "zh-CN",
                "output_dir": "outputs",
                "recall_mode": "balanced",
                "survey_filter_mode": "ai",
                "related_news_search_enabled": "1",
                "report_ranking_search_enabled": "1",
                "promo_search_engine": "both",
                "news_sides": ["media", "buyer", "seller"],
                "news_builtin_platforms": ["Amazon", "TTS"],
                "survey_api_url": "https://api.example.com/chat/completions",
                "survey_api_key": "saved-key",
                "survey_api_model": "saved-model",
            },
        )
        self.assertEqual(response.status_code, 200)
        payload = response.get_json()
        self.assertTrue(payload["ok"])

        web_app._sync_web_settings_paths()
        saved = web_app.web_settings_utils.read_user_survey_api_settings(web_app.configured_username())
        self.assertEqual(saved["survey_api_url"], "https://api.example.com/chat/completions")
        self.assertEqual(saved["survey_api_key"], "saved-key")
        self.assertEqual(saved["survey_api_model"], "saved-model")

    def test_user_platform_labels_are_full_names_but_values_stay_internal(self) -> None:
        client = web_app.app.test_client()
        self.login_client(client)

        response = client.get("/?country_code=italy")
        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn('value="TTS"', html)
        self.assertIn(">TikTok Shop</span>", html)
        self.assertIn('value="IG"', html)
        self.assertIn(">Instagram</span>", html)

    def test_developer_platform_labels_are_full_names_but_values_stay_internal(self) -> None:
        client = web_app.app.test_client()
        self.login_client(client)

        with mock.patch.object(web_app, "user_can_access_developer", return_value=True):
            response = client.get("/developer?country_code=italy&tab=news")
        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn('value="TTS"', html)
        self.assertIn("TikTok Shop", html)
        self.assertIn('value="IG"', html)
        self.assertIn("Instagram", html)

    def test_platform_display_label_handles_multi_brand_text(self) -> None:
        self.assertEqual(web_app.user_platform_display_label("TTS | IG"), "TikTok Shop | Instagram")
        self.assertEqual(web_app.user_platform_display_label("TTS, IG"), "TikTok Shop, Instagram")
        self.assertEqual(web_app.user_platform_display_label("TTS/IG"), "TikTok Shop/Instagram")

    def test_manual_article_suggest_requires_db_after_and_url(self) -> None:
        client = web_app.app.test_client()
        self.login_client(client)

        csv_response = client.post(
            "/api/articles/manual/suggest",
            data={
                "country_code": "italy",
                "article_source": "outputs/example/after.csv",
                "article_url": "https://example.com/a",
            },
        )
        self.assertEqual(csv_response.status_code, 400)

        missing_url_response = client.post(
            "/api/articles/manual/suggest",
            data={"country_code": "italy", "article_source": "db:test_run:after", "article_url": ""},
        )
        self.assertEqual(missing_url_response.status_code, 400)

    def test_manual_article_suggest_returns_fields_without_saving(self) -> None:
        client = web_app.app.test_client()
        self.login_client(client)
        self.save_api_settings()

        with mock.patch.object(
            web_app,
            "fetch_manual_article_url_context",
            return_value={"title": "Temu safety news"},
        ), mock.patch.object(
            web_app.xlsx_source_test,
            "call_survey_filter_api",
            return_value={
                "title": "Temu faces EU product safety checks",
                "title_translated": "Temu 面临欧盟商品安全检查",
                "article_url": "https://example.com/temu",
                "published_at": "2026-05-20T12:00:00+00:00",
                "source_name": "Example News",
                "platform_label": "TEMU",
                "summary": "EU checks may affect platform trust.",
                "survey_dimensions": "Quality",
                "survey_question_ids": "B1_3",
                "survey_indicator_examples": "商品安全检查可能影响消费者对平台合规的信任。",
                "briefing_sentiment": "Negative",
                "industry_trend_flag": True,
                "industry_trend_category": "regulatory_risk",
                "industry_trend_impact": "Negative",
                "industry_trend_reason": "欧盟监管会影响跨境平台形象。",
            },
        ):
            response = client.post(
                "/api/articles/manual/suggest",
                data={
                    "country_code": "italy",
                    "article_source": "db:test_run:after",
                    "article_url": "https://example.com/temu",
                },
            )

        self.assertEqual(response.status_code, 200)
        payload = response.get_json()
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["fields"]["platform_label"], "TEMU")
        self.assertEqual(payload["fields"]["published_at"], "2026-05-20")
        self.assertEqual(payload["dataset"]["titleTranslated"], "Temu 面临欧盟商品安全检查")

    def test_selected_article_ids_filter_briefing_table_generation(self) -> None:
        client = web_app.app.test_client()
        self.login_client(client)
        self.save_api_settings()
        captured = {}

        def fake_build_article_briefing_table(rows, country_code, api_settings, ai_stats):
            captured["rows"] = rows
            ai_stats.update({"batch_count": 0, "failed_batch_count": 0, "failed_row_count": 0, "ai_completed_row_count": 0})
            output_path = Path(self._tmpdir.name) / "briefing.xlsx"
            output_path.write_bytes(b"test")
            return output_path

        with mock.patch.object(
            web_app,
            "load_article_rows_from_db_source",
            return_value=(self.sample_rows(), [], 2, 2, 0),
        ), mock.patch.object(
            web_app,
            "build_article_briefing_table",
            side_effect=fake_build_article_briefing_table,
        ):
            response = client.post(
                "/api/articles/briefing-table",
                data={
                    "country_code": "italy",
                    "article_source": "db:test_run:after",
                    "article_selection_mode": "selected",
                    "selected_article_ids": ["article-2"],
                },
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual([row["article_id"] for row in captured["rows"]], ["article-2"])

    def test_selected_article_ids_filter_news_summary_generation(self) -> None:
        client = web_app.app.test_client()
        self.login_client(client)
        self.save_api_settings()
        captured = {}

        def fake_generate_news_summary(rows, country_code, api_settings, stats, **kwargs):
            captured["rows"] = rows
            stats.update({"failed_row_count": 0})
            return SimpleNamespace(
                text="summary",
                output_path=Path(self._tmpdir.name) / "summary.txt",
                stats={"failed_row_count": 0},
            )

        with mock.patch.object(
            web_app,
            "load_article_rows_from_db_source",
            return_value=(self.sample_rows(), [], 2, 2, 0),
        ), mock.patch.object(
            web_app.news_summary_utils,
            "generate_news_summary",
            side_effect=fake_generate_news_summary,
        ):
            response = client.post(
                "/api/articles/news-summary",
                data={
                    "country_code": "italy",
                    "article_source": "db:test_run:after",
                    "article_selection_mode": "selected",
                    "selected_article_ids": ["article-1"],
                },
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual([row["article_id"] for row in captured["rows"]], ["article-1"])

    def test_news_summary_download_serves_only_generated_summary_files(self) -> None:
        client = web_app.app.test_client()
        self.login_client(client)
        original_dir = web_app.NEWS_SUMMARY_OUTPUT_DIR
        web_app.NEWS_SUMMARY_OUTPUT_DIR = Path(self._tmpdir.name) / "summaries"
        web_app.NEWS_SUMMARY_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        self.addCleanup(lambda: setattr(web_app, "NEWS_SUMMARY_OUTPUT_DIR", original_dir))

        output_file = web_app.NEWS_SUMMARY_OUTPUT_DIR / "news_summary_test.xlsx"
        output_file.write_bytes(b"fake-xlsx")
        html_file = web_app.NEWS_SUMMARY_OUTPUT_DIR / "news_summary_test.html"
        html_file.write_text("<html>ok</html>", encoding="utf-8")

        ok_response = client.get("/api/articles/news-summary/download/news_summary_test.xlsx")
        self.assertEqual(ok_response.status_code, 200)
        self.assertEqual(ok_response.data, b"fake-xlsx")
        ok_response.close()

        html_response = client.get("/api/articles/news-summary/download/news_summary_test.html")
        self.assertEqual(html_response.status_code, 200)
        self.assertIn(b"<html>ok</html>", html_response.data)
        html_response.close()

        blocked_response = client.get("/api/articles/news-summary/download/..%2Fsettings.json")
        self.assertEqual(blocked_response.status_code, 400)

    def test_selected_article_generation_requires_at_least_one_article(self) -> None:
        client = web_app.app.test_client()
        self.login_client(client)
        self.save_api_settings()

        with mock.patch.object(
            web_app,
            "load_article_rows_from_db_source",
            return_value=(self.sample_rows(), [], 2, 2, 0),
        ):
            response = client.post(
                "/api/articles/news-summary",
                data={
                    "country_code": "italy",
                    "article_source": "db:test_run:after",
                    "article_selection_mode": "selected",
                },
            )

        self.assertEqual(response.status_code, 400)
        self.assertIn("至少选择", response.get_json()["error"])

    def test_user_template_is_utf8_without_bom_and_has_task_controls(self) -> None:
        from bs4 import BeautifulSoup
        raw = (PROJECT_DIR / 'templates' / 'user_app.html').read_bytes()
        self.assertFalse(raw.startswith(b"\xef\xbb\xbf"))
        text = raw.decode('utf-8')
        soup = BeautifulSoup(text, 'html.parser')
        for identifier in ('user-home-section', 'user-create-range-section', 'create-ai-model-select', 'user-date-mode', 'user-start-date', 'user-end-date', 'user-run-button'):
            self.assertIsNotNone(soup.find(id=identifier), identifier)
        self.assertIsNotNone(soup.find(attrs={'data-result-library-row': True}))
        script = (PROJECT_DIR / 'static' / 'workspace.js').read_text(encoding='utf-8')
        self.assertIn('selected_article_ids', script)
        self.assertIn('syncUserDateModeFields', script)
        self.assertIsNotNone(soup.find('script', attrs={'defer': True, 'src': True}))
        self.assertNotIn('name="date_mode" value="days"', text)
        for marker in ("鏅", "閫", "瀵", "鍥", "绛", "锛"):
            self.assertNotIn(marker, text)


if __name__ == "__main__":
    unittest.main()
