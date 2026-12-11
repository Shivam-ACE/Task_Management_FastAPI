import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import sessionmaker

with patch.dict(os.environ, {
    "DB_CONNECTION": "sqlite://",
    "SECRET_KEY": "test-key-long-enough-for-jwt-verification",
    "ALGORITHM": "HS256",
    "EXP_TIME": "30",
    "SESSION_COOKIE_SECURE": "true",
    "GOOGLE_CLIENT_ID": "test-client.apps.googleusercontent.com",
    "APP_BASE_URL": "https://taskboard.test",
    "REDIS_URL": "",
    "MAIL_USERNAME": "",
    "MAIL_PASSWORD": "",
}):
    from main import app
    from src.user.router import limiter
    from src.utils.db import enable_sqlite_foreign_keys, get_db
    from src.utils.settings import settings


CSRF = {"X-Task-CSRF": "1"}
ACCOUNT = {"name": "Alice", "username": "alice", "email": "alice@example.com", "password": "some-long-password"}


class AppTest(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        database = f"sqlite:///{Path(folder.name, 'taskboard.db').as_posix()}"
        self.engine = create_engine(database)
        event.listen(self.engine, "connect", enable_sqlite_foreign_keys)
        self.addCleanup(self.engine.dispose)
        with patch.object(settings, "DB_CONNECTION", database):
            command.upgrade(Config("alembic.ini"), "head")
        factory = sessionmaker(bind=self.engine)

        def test_db():
            with factory() as db:
                yield db

        app.dependency_overrides[get_db] = test_db
        self.addCleanup(app.dependency_overrides.clear)
        limiter.reset()
        self.client = TestClient(app, base_url="https://taskboard.test")
        self.addCleanup(self.client.close)

    def register(self, **fields):
        response = self.client.post("/users/register", json={**ACCOUNT, **fields})
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()

    def log_in(self):
        return self.client.post("/users/session", headers=CSRF, json={
            "username": ACCOUNT["username"], "password": ACCOUNT["password"],
        })

    def google_claims(self, subject="google-alice", email=ACCOUNT["email"]):
        config = self.client.get("/users/google/config", headers=CSRF).json()
        return {
            "sub": subject, "email": email, "name": "Google User",
            "email_verified": True, "nonce": config["nonce"],
        }

    def test_revocable_cookie_and_bearer_compatibility(self):
        self.register()
        response = self.log_in()
        self.assertEqual(response.status_code, 200)
        self.assertIn("HttpOnly", response.headers["set-cookie"])
        self.assertIn("Secure", response.headers["set-cookie"])
        cookie = self.client.cookies["task_session"]
        payload = {"title": "Meeting", "description": ""}
        self.assertEqual(self.client.post("/tasks/create", json=payload).status_code, 403)
        task = self.client.post("/tasks/create", headers=CSRF, json=payload).json()
        self.assertEqual(self.client.delete("/users/session").status_code, 403)
        self.assertEqual(self.client.delete("/users/session", headers=CSRF).status_code, 204)
        self.client.cookies.set("task_session", cookie, domain="taskboard.test", path="/")
        self.assertEqual(self.client.get("/tasks/all").status_code, 401)

        login = self.client.post("/users/login", json={
            "username": ACCOUNT["username"], "password": ACCOUNT["password"],
        }).json()
        bearer = {"Authorization": f"Bearer {login['token']}"}
        response = self.client.patch(f"/tasks/{task['id']}", headers=bearer, json={"is_completed": True})
        self.assertEqual(response.json(), {**task, "is_completed": True})
        self.register(username="bob", email="bob@example.com")
        other_login = self.client.post("/users/login", json={"username": "bob", "password": ACCOUNT["password"]}).json()
        other_bearer = {"Authorization": f"Bearer {other_login['token']}"}
        self.assertEqual(self.client.patch(f"/tasks/{task['id']}", headers=other_bearer, json={"title": "Other"}).status_code, 404)
        self.assertEqual(self.client.get("/users/all").status_code, 404)

    def test_password_rate_limit_is_shared(self):
        for _ in range(8):
            response = self.client.post("/users/login", json={"username": "missing", "password": "incorrect"})
            self.assertEqual(response.status_code, 401)
        self.assertEqual(self.log_in().status_code, 429)

    def test_project_lifecycle_keeps_tasks_and_supports_legacy_task_updates(self):
        self.register()
        self.assertEqual(self.log_in().status_code, 200)
        body = {"title": "Existing task", "description": ""}
        task = self.client.post("/tasks/create", headers=CSRF, json=body).json()
        self.assertIsNone(task["project_id"])
        project = self.client.post("/projects", headers=CSRF, json={"name": "Website"}).json()
        project_id = project["id"]
        duplicate = self.client.post("/projects", headers=CSRF, json={"name": "Website"})
        self.assertEqual(duplicate.status_code, 409)

        task_path = f"/tasks/{task['id']}"
        result = self.client.patch(task_path, headers=CSRF, json={"project_id": project_id})
        self.assertEqual(result.json()["project_id"], project_id)
        result = self.client.put(f"/tasks/update/{task['id']}", headers=CSRF, json={**body, "is_completed": True})
        self.assertEqual(result.json()["project_id"], project_id)
        result = self.client.patch(task_path, headers=CSRF, json={"project_id": None})
        self.assertIsNone(result.json()["project_id"])
        self.client.patch(task_path, headers=CSRF, json={"project_id": project_id})

        project_path = f"/projects/{project_id}"
        result = self.client.patch(project_path, headers=CSRF, json={"name": "Website redesign"})
        self.assertEqual(result.json()["name"], "Website redesign")
        self.assertEqual(self.client.delete(project_path, headers=CSRF).status_code, 204)
        remaining_task = self.client.get(task_path).json()
        self.assertEqual(remaining_task["title"], body["title"])
        self.assertTrue(remaining_task["is_completed"])
        self.assertIsNone(remaining_task["project_id"])

    def test_projects_and_assignments_are_private(self):
        self.register()
        self.assertEqual(self.log_in().status_code, 200)
        project_id = self.client.post("/projects", headers=CSRF, json={"name": "Private"}).json()["id"]
        second_user = {"username": "bob", "email": "bob@example.com"}
        self.register(**second_user)
        self.assertEqual(self.client.post(
            "/users/session", headers=CSRF, json={"username": second_user["username"], "password": ACCOUNT["password"]},
        ).status_code, 200)
        self.assertEqual(self.client.get("/projects").json(), [])
        project_path = f"/projects/{project_id}"
        self.assertEqual(self.client.patch(project_path, headers=CSRF, json={"name": "Changed"}).status_code, 404)
        self.assertEqual(self.client.delete(project_path, headers=CSRF).status_code, 404)
        body = {"title": "Bob's task", "description": ""}
        self.assertEqual(self.client.post(
            "/tasks/create", headers=CSRF, json={**body, "project_id": project_id},
        ).status_code, 404)
        task = self.client.post("/tasks/create", headers=CSRF, json=body).json()
        self.assertEqual(self.client.patch(
            f"/tasks/{task['id']}", headers=CSRF, json={"project_id": project_id},
        ).status_code, 404)

    def test_password_login_accepts_username_or_email(self):
        account = self.register()
        for field, value in (
            ("username", ACCOUNT["username"]),
            ("email", "ALICE@EXAMPLE.COM"),
            ("identifier", "Alice@example.com"),
            ("identifier", ACCOUNT["username"]),
        ):
            response = self.client.post(
                "/users/session", headers=CSRF, json={field: value, "password": ACCOUNT["password"]},
            )
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(response.json()["id"], account["id"])
        response = self.client.post("/users/login", json={"email": ACCOUNT["email"], "password": ACCOUNT["password"]})
        self.assertIn("token", response.json())

    def test_login_does_not_pick_between_two_valid_accounts(self):
        username_account = self.register(username="bob@example.com")
        email_account = self.register(username="bob", email="bob@example.com")
        for field, expected in (
            ("identifier", None), ("username", username_account["id"]), ("email", email_account["id"]),
        ):
            result = self.client.post(
                "/users/session", headers=CSRF, json={field: "bob@example.com", "password": ACCOUNT["password"]},
            )
            if expected is None:
                self.assertEqual(result.status_code, 409)
            else:
                self.assertEqual(result.json()["id"], expected)

    def test_google_existing_account_requires_explicit_link(self):
        account = self.register()
        claims = self.google_claims(email="ALICE@example.com")
        with patch("src.user.google.id_token.verify_oauth2_token", return_value=claims):
            response = self.client.post("/users/google", headers=CSRF, json={"credential": "mock", "username": "other"})
            self.assertEqual(response.status_code, 409)
            self.assertEqual(self.client.get("/users/session").status_code, 401)
            self.assertEqual(self.log_in().status_code, 200)
            response = self.client.post("/users/google/link", headers=CSRF, json={"credential": "mock", "password": "wrong"})
            self.assertEqual(response.status_code, 400)
            response = self.client.post("/users/google/link", headers=CSRF, json={"credential": "mock", "password": ACCOUNT["password"]})
            self.assertTrue(response.json()["google_linked"])
            self.client.delete("/users/session", headers=CSRF)
        claims = self.google_claims(email="alice-moved@example.com")
        with patch("src.user.google.id_token.verify_oauth2_token", return_value=claims):
            response = self.client.post("/users/google", headers=CSRF, json={"credential": "mock"})
        self.assertEqual(response.json()["user"]["id"], account["id"])

    def test_google_signup_checks_nonce_and_creates_passwordless_account(self):
        claims = self.google_claims()
        with patch("src.user.google.id_token.verify_oauth2_token", return_value={**claims, "nonce": "wrong"}):
            response = self.client.post("/users/google", headers=CSRF, json={"credential": "mock", "username": "alice"})
            self.assertEqual(response.status_code, 401)

        with patch("src.user.google.id_token.verify_oauth2_token", return_value=claims) as verify:
            response = self.client.post("/users/google", headers=CSRF, json={"credential": "mock"})
            self.assertTrue(response.json()["needs_username"])
            self.assertEqual(verify.call_args.args[2], settings.GOOGLE_CLIENT_ID)
            response = self.client.post("/users/google", headers=CSRF, json={"credential": "mock", "username": "alice"})
            self.assertEqual(response.json()["user"]["username"], "alice")
        self.assertEqual(self.log_in().status_code, 401)
        with self.engine.connect() as db:
            self.assertIsNone(db.execute(text("SELECT hashed_password FROM user_table")).scalar_one())

    def test_google_user_can_add_first_password_using_the_linked_google_account(self):
        claims = self.google_claims()
        with patch("src.user.google.id_token.verify_oauth2_token", return_value=claims):
            signup = self.client.post("/users/google", headers=CSRF, json={"credential": "mock", "username": "alice"})
        user = signup.json()["user"]
        self.assertFalse(user["has_password"])
        response = self.client.post(
            "/users/session", headers=CSRF, json={"identifier": ACCOUNT["email"], "password": "wrong-password"},
        )
        self.assertEqual(response.status_code, 401)
        self.assertIn("Sign in with Google", response.json()["detail"])
        task = self.client.post("/tasks/create", headers=CSRF, json={"title": "Google task", "description": ""}).json()

        claims = self.google_claims()
        body = {"credential": "mock", "password": "new-taskboard-password"}
        with patch("src.user.google.id_token.verify_oauth2_token", return_value={**claims, "sub": "another-google-account"}):
            response = self.client.post("/users/google/password", headers=CSRF, json=body)
            self.assertEqual(response.status_code, 403)
        with patch("src.user.google.id_token.verify_oauth2_token", return_value=claims):
            response = self.client.post("/users/google/password", headers=CSRF, json=body)
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(response.json(), {**user, "has_password": True})

        claims = self.google_claims()
        with patch("src.user.google.id_token.verify_oauth2_token", return_value=claims):
            response = self.client.post(
                "/users/google/password", headers=CSRF, json={**body, "password": "replacement-password"},
            )
            self.assertEqual(response.status_code, 409)
        self.client.delete("/users/session", headers=CSRF)
        response = self.client.post(
            "/users/session", headers=CSRF, json={"identifier": "alice", "password": "wrong-password"},
        )
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["detail"], "Invalid username, email, or password.")
        for login in ("alice", ACCOUNT["email"]):
            response = self.client.post(
                "/users/session", headers=CSRF, json={"identifier": login, "password": body["password"]},
            )
            self.assertEqual(response.json()["id"], user["id"])
            self.assertEqual(self.client.get("/tasks/all").json(), [task])

    def test_password_reset_is_single_use_and_revokes_cookies_and_tokens(self):
        self.register()
        self.assertEqual(self.log_in().status_code, 200)
        login = {"username": ACCOUNT["username"], "password": ACCOUNT["password"]}
        original_token = self.client.post("/users/login", json=login).json()["token"]

        with (
            patch.object(settings, "MAIL_USERNAME", "sender@example.com"),
            patch.object(settings, "MAIL_PASSWORD", "test-mail-password"),
            patch("src.user.password_reset.send_password_reset_email", autospec=True) as mail,
        ):
            unknown = self.client.post(
                "/users/password-reset/request", headers=CSRF, json={"email": "other@example.com"},
            )
            known = self.client.post(
                "/users/password-reset/request", headers=CSRF, json={"email": "ALICE@example.com"},
            )
            repeated = self.client.post(
                "/users/password-reset/request", headers=CSRF, json={"email": ACCOUNT["email"]},
            )
        self.assertEqual((unknown.status_code, known.status_code, repeated.status_code), (202, 202, 202))
        self.assertEqual(unknown.json(), known.json())
        self.assertEqual(repeated.json(), known.json())
        mail.assert_awaited_once()
        recipient, url = mail.call_args.args
        self.assertEqual(recipient, ACCOUNT["email"])
        self.assertTrue(url.startswith("https://taskboard.test/#reset="))

        body = {"token": url.split("#reset=")[1], "password": "different-new-password"}
        response = self.client.post("/users/password-reset/confirm", headers=CSRF, json=body)
        self.assertEqual(response.status_code, 204, response.text)
        self.assertEqual(self.client.get("/users/session").status_code, 401)
        bearer = {"Authorization": f"Bearer {original_token}"}
        self.assertEqual(self.client.get("/users/is_auth", headers=bearer).status_code, 401)
        self.assertEqual(self.client.post("/users/login", json=login).status_code, 401)
        login["password"] = body["password"]
        self.assertEqual(self.client.post("/users/session", headers=CSRF, json=login).status_code, 200)
        self.assertEqual(self.client.post("/users/password-reset/confirm", headers=CSRF, json=body).status_code, 400)

    def test_expired_password_reset_is_rejected(self):
        self.register()
        with (
            patch.object(settings, "MAIL_USERNAME", "sender@example.com"),
            patch.object(settings, "MAIL_PASSWORD", "test-mail-password"),
            patch("src.user.password_reset.send_password_reset_email", autospec=True) as mail,
        ):
            response = self.client.post(
                "/users/password-reset/request", headers=CSRF, json={"email": ACCOUNT["email"]},
            )
            self.assertEqual(response.status_code, 202)
        with self.engine.begin() as db:
            db.execute(text("UPDATE user_table SET password_reset_expires_at = 1"))
        token = mail.call_args.args[1].split("#reset=")[1]
        response = self.client.post(
            "/users/password-reset/confirm", headers=CSRF, json={"token": token, "password": "unusable-password"},
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.log_in().status_code, 200)


class MigrationTest(unittest.TestCase):
    def test_existing_unstamped_tables_keep_users_and_task_ownership(self):
        with TemporaryDirectory() as folder:
            database = f"sqlite:///{Path(folder, 'existing.db').as_posix()}"
            engine = create_engine(database)
            try:
                with engine.begin() as db:
                    db.execute(text("CREATE TABLE user_table (id INTEGER PRIMARY KEY, name VARCHAR NOT NULL, username VARCHAR NOT NULL, hashed_password VARCHAR NOT NULL, email VARCHAR)"))
                    db.execute(text("CREATE TABLE user_tasks (id INTEGER PRIMARY KEY, title VARCHAR, description VARCHAR, is_completed BOOLEAN, user_id INTEGER REFERENCES user_table(id))"))
                    db.execute(text("INSERT INTO user_table VALUES (7, 'Alice', 'alice', 'old hash', 'alice@example.com')"))
                    db.execute(text("INSERT INTO user_tasks VALUES (12, 'Keep this', '', false, 7)"))
                with patch.object(settings, "DB_CONNECTION", database):
                    command.upgrade(Config("alembic.ini"), "head")
                with engine.connect() as db:
                    self.assertEqual(db.execute(text("SELECT hashed_password FROM user_table WHERE id=7")).scalar_one(), "old hash")
                    self.assertEqual(db.execute(text("SELECT auth_version FROM user_table WHERE id=7")).scalar_one(), 0)
                    self.assertEqual(
                        db.execute(text("SELECT user_id, title, project_id FROM user_tasks WHERE id=12")).one(),
                        (7, "Keep this", None),
                    )
            finally:
                engine.dispose()
