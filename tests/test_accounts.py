"""Passwords, exports, deletion, notifications, and background deliveries."""

import time
from unittest.mock import patch

from learnmate.db import db
from learnmate.security import password_hash
from learnmate.services import accounts, integrations, mail, outbox, storage
from tests.support import ApiTestCase, make_pdf
from tests.test_contract import ContractTests

PASSWORD, NEW = "correct horse battery", "a different long password"


class AccountTests(ApiTestCase):
    overrides = {"public_url": "https://learn.example.test", "smtp_host": "smtp.example.test", "smtp_from": "hello@example.test"}

    def with_password(self, **kwargs):
        person = self.person(**kwargs)
        with db() as connection:
            connection.execute("UPDATE users SET password_hash=? WHERE id=?", (password_hash(PASSWORD), person["id"]))
        return person

    def sign_in(self, person, password):
        return self.call("POST", "/auth/login", body={"email": person["email"], "password": password})[0]

    def test_changing_a_password_ends_other_sessions(self):
        person = self.with_password()
        other = self.ok("POST", "/auth/login", body={"email": person["email"], "password": PASSWORD})["tokens"]["access_token"]
        self.assertEqual(self.call("POST", "/auth/change-password", person, {"current_password": "wrong", "new_password": NEW}), (403, "wrong_password"))
        self.assertEqual(self.call("POST", "/auth/change-password", person, {"current_password": PASSWORD, "new_password": "short"}), (400, "weak_password"))
        self.ok("POST", "/auth/change-password", person, {"current_password": PASSWORD, "new_password": NEW})
        self.ok("GET", "/auth/me", person)
        self.assertEqual(self.call("GET", "/auth/me", {"token": other})[0], 401)
        self.assertEqual((self.sign_in(person, PASSWORD), self.sign_in(person, NEW)), (401, 200))

    def reset_token(self, email):
        with patch.object(mail, "send", return_value=True) as sent:
            accounts.send_reset(email)
        return sent.call_args.args[2].split("#reset=")[1].split()[0] if sent.called else None

    def test_reset_links_work_once_and_expire(self):
        person = self.with_password()
        first, second = self.reset_token(person["email"]), self.reset_token(person["email"])
        use = lambda token: self.call("POST", "/auth/reset-password", body={"token": token, "password": NEW})
        self.assertEqual(use(first), (400, "invalid_reset_link"))
        self.assertEqual(use(second)[0], 200)
        self.assertEqual(use(second), (400, "invalid_reset_link"))
        self.assertEqual(self.call("GET", "/auth/me", person)[0], 401)
        self.assertEqual(self.sign_in(person, NEW), 200)
        expired = self.reset_token(person["email"])
        with db() as connection:
            self.assertFalse(connection.execute("SELECT 1 FROM password_resets WHERE token_hash=?", (expired,)).fetchone())
            connection.execute("UPDATE password_resets SET expires_at=1")
        self.assertEqual(use(expired), (400, "invalid_reset_link"))

    def test_asking_for_a_reset_does_not_reveal_accounts(self):
        person = self.with_password()
        with patch.object(mail, "send", return_value=True) as sent:
            answers = [self.call("POST", "/auth/forgot-password", body={"email": email}) for email in (person["email"], "nobody@example.test")]
            deadline = time.monotonic() + 5
            while not sent.called and time.monotonic() < deadline:
                time.sleep(0.02)
        self.assertEqual(answers, [(200, {"sent": True})] * 2)
        self.assertEqual([call.args[0] for call in sent.call_args_list], [person["email"]])
        self.assertIsNone(self.reset_token("nobody@example.test"))
        with patch.object(mail, "available", return_value=False):
            self.assertEqual(self.call("POST", "/auth/forgot-password", body={"email": person["email"]}), (503, "email_unavailable"))

    def test_documents_can_be_downloaded_and_deleted(self):
        owner, other, content = self.person(), self.person(), make_pdf("Photosynthesis stores energy")
        path = "/documents/" + self.upload("/documents", owner, {"title": "Plants / notes"}, content)[1]["id"]
        self.assertEqual(self.raw("GET", "/api/v1" + path + "/file", headers={"Authorization": "Bearer " + owner["token"]}), (200, content))
        self.assertEqual(self.call("GET", path + "/file", other)[0], 404)
        self.assertEqual(self.call("DELETE", path, other)[0], 404)
        self.ok("DELETE", path, owner)
        self.assertEqual(self.call("GET", path + "/insights", owner)[0], 404)
        self.assertEqual(list(storage.path_for(storage.DOCUMENTS, "").glob("*")), [])

    def test_notifications(self):
        person, other = self.person(), self.person()
        with db() as connection:
            connection.executemany("INSERT INTO notifications(id,user_id,kind,title) VALUES(?,?,?,'Hello')", [("n1", person["id"], "community_dm"), ("n2", person["id"], "community_dm"), ("n3", person["id"], "moderation_notice")])
        self.assertEqual(self.ok("GET", "/notifications", person)["unread"], 3)
        self.assertEqual(self.call("POST", "/notifications/n1/read", other)[0], 404)
        self.ok("POST", "/notifications/n1/read", person)
        self.assertEqual(self.ok("POST", "/notifications/read-all", person), {"read": 1})
        self.assertEqual(self.ok("GET", "/notifications", person)["unread"], 1)

    def test_last_admin_cannot_be_deleted(self):
        admin = self.with_password(role="ADMIN")
        self.assertEqual(self.call("DELETE", "/account", admin, {"password": PASSWORD}), (409, "last_admin"))

    def test_health(self):
        self.ok("GET", "/health/live")
        self.ok("GET", "/health/ready")
        with db() as connection:
            version = connection.execute("SELECT MAX(version) FROM schema_migrations").fetchone()[0]
            connection.execute("DELETE FROM schema_migrations WHERE version=?", (version,))
        self.assertEqual(self.call("GET", "/health/ready"), (503, "not_ready"))
        with db() as connection:
            connection.execute("INSERT INTO schema_migrations(version) VALUES(?)", (version,))


class DeletionTests(ContractTests):
    """Uses the contract scenario, which touches every feature, and then removes its main person."""

    test_routes_match_the_record = None

    def test_nothing_personal_is_left_behind(self):
        self.seen = {}
        for part in (self.accounts, self.learning, self.tutoring_and_training, self.library_and_quizzes, self.communities, self.live_rooms, self.curiosity_and_career):
            part()
        with db() as connection:
            connection.execute("UPDATE users SET password_hash=? WHERE id=?", (password_hash(PASSWORD), self.ann["id"]))
        exported = self.ok("GET", "/account/export", self.ann)
        for section in ("posts", "documents", "tutor_messages", "goals", "chat_messages", "live_session_notes"):
            self.assertTrue(exported[section], section)
        for secret in ("password_hash", "refresh_hash", "storage_key"):
            self.assertNotIn(secret, str(exported))
        self.assertEqual(self.call("DELETE", "/account", self.ann, {"password": "wrong"}), (403, "wrong_password"))
        self.ok("DELETE", "/account", self.ann, {"password": PASSWORD})
        self.assertEqual(self.call("GET", "/auth/me", self.ann)[0], 401)
        with db() as connection:
            self.assertEqual(connection.execute("PRAGMA foreign_key_check").fetchall(), [])
            for (table,) in connection.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite%' AND sql NOT LIKE 'CREATE VIRTUAL%'").fetchall():
                rows = [str(tuple(row)) for row in connection.execute("SELECT * FROM " + table)]
                self.assertFalse([row[:300] for row in rows if self.ann["id"] in row or self.ann["email"] in row], table)
            report = connection.execute("SELECT owner_id,snapshot FROM moderation_reports WHERE target_type='post'").fetchone()
            self.assertEqual((report["owner_id"], "Bridges" in report["snapshot"]), (None, True))
        for folder in (storage.DOCUMENTS, storage.COMMUNITY):
            self.assertEqual(list(storage.path_for(folder, "").glob("*")), [])
        self.ok("GET", "/moderation/reports?status=resolved", self.admin)


class OutboxTests(ApiTestCase):
    overrides = {"slack_feedback_webhook": "https://hooks.slack.com/services/test"}

    def waiting(self):
        with db() as connection:
            return [tuple(row) for row in connection.execute("SELECT attempts,failed_at IS NOT NULL FROM outbox")]

    def test_requests_queue_messages_and_failures_stop_retrying(self):
        with patch.object(integrations, "_post_json", return_value=False) as posted:
            self.ok("POST", "/feedback", body={"category": "idea", "rating": 5, "message": "Please add more labs.", "share_with_team": True})
            posted.assert_not_called()
            self.assertEqual(self.waiting(), [(0, 0)])
            now = 2_000_000_000
            for _ in range(outbox.MAX_ATTEMPTS):
                self.assertTrue(outbox.deliver_next(integrations.SENDERS, now))
                self.assertFalse(outbox.deliver_next(integrations.SENDERS, now), "retried without waiting")
                now += 100_000
            self.assertEqual(self.waiting(), [(outbox.MAX_ATTEMPTS, 1)])
            self.assertNotIn("Please add", str(posted.call_args))
            outbox.deliver_next(integrations.SENDERS, now + outbox.KEEP_FAILED_SECONDS)
        self.assertEqual(self.waiting(), [])

    def test_delivered_messages_are_removed(self):
        outbox.add("slack", {"text": "hello"})
        with patch.object(integrations, "_post_json", return_value=True):
            self.assertTrue(outbox.deliver_next(integrations.SENDERS))
        self.assertEqual(self.waiting(), [])
