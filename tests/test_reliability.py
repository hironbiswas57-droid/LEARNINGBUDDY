"""Regression tests for sessions, limits, tutoring, focus time, input checks, and live rooms."""

import socket
import sqlite3
import tempfile
import threading
import unittest
import uuid
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from learnmate import app, config, db as database
from learnmate.api import core
from learnmate.db import db
from learnmate.ratelimit import RateLimiter, client_address, parse_networks
from learnmate.services import auth, moderation
from learnmate.services.errors import AIUnavailable
from tests.support import ApiTestCase, make_pdf


class SessionTests(ApiTestCase):
    def test_age_group_is_required_and_confirmed_once(self):
        body = {"email": "new@example.test", "display_name": "New", "password": "correct horse battery"}
        self.assertEqual(self.call("POST", "/auth/register", body=body), (400, "age_group_required"))
        created = self.ok("POST", "/auth/register", body={**body, "age_bracket": "teen"})
        self.assertTrue(created["user"]["age_confirmed"])
        person = self.person(confirmed=False)
        self.assertEqual(self.ok("POST", "/auth/age-group", person, {"age_bracket": "teen"})["age_bracket"], "teen")
        self.assertEqual(self.call("POST", "/auth/age-group", person, {"age_bracket": "adult"})[0], 409)

    def test_a_lost_reply_does_not_sign_anyone_out(self):
        person = self.person()
        lost = self.ok("POST", "/auth/refresh", body={"refresh_token": person["refresh"]})["tokens"]
        again = self.ok("POST", "/auth/refresh", body={"refresh_token": person["refresh"]})["tokens"]
        self.ok("GET", "/auth/me", {"token": again["access_token"]})
        # The token from the lost reply has been replaced. If it is used after all, two people hold copies.
        self.assertEqual(self.call("POST", "/auth/refresh", body={"refresh_token": lost["refresh_token"]})[0], 401)
        self.assertEqual(self.call("GET", "/auth/me", {"token": again["access_token"]})[0], 401)

    def test_an_old_refresh_token_ends_the_session(self):
        person = self.person()
        rotated = self.ok("POST", "/auth/refresh", body={"refresh_token": person["refresh"]})["tokens"]
        with db() as connection:
            connection.execute("UPDATE sessions SET rotated_at=rotated_at-? WHERE user_id=?", (auth.REFRESH_GRACE_SECONDS + 1, person["id"]))
        self.assertEqual(self.call("POST", "/auth/refresh", body={"refresh_token": person["refresh"]})[0], 401)
        self.assertEqual(self.call("GET", "/auth/me", {"token": rotated["access_token"]})[0], 401)

    def test_unknown_account_does_the_same_password_work(self):
        with patch.object(auth, "password_matches", return_value=False) as check:
            self.assertEqual(self.call("POST", "/auth/login", body={"email": "nobody@example.test", "password": "x"})[0], 401)
        self.assertEqual(check.call_count, 1)

    def test_a_failed_transaction_leaves_nothing_for_the_next_one(self):
        database.close_idle()
        with self.assertRaises(RuntimeError), database.db() as first:
            first.execute("UPDATE users SET display_name='Half done'")
            raise RuntimeError()
        with database.db() as second:
            self.assertIsNot(first, second)
            self.assertFalse(second.in_transaction)
            self.assertEqual(second.execute("SELECT COUNT(*) FROM users WHERE display_name='Half done'").fetchone()[0], 0)
        with database.db() as third, database.db() as fourth:
            self.assertIs(third, second)  # Reused, but never by two at once.
            self.assertIsNot(third, fourth)

    def test_a_replaced_database_file_is_noticed(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "swap.db"
            with patch.object(database, "settings", replace(config.settings, database_path=str(path))):
                for name in ("first", "second"):
                    with database.db() as connection:
                        connection.execute("CREATE TABLE only_%s(id)" % name)
                    self.assertEqual([row[0] for row in sqlite3.connect(path).execute("SELECT name FROM sqlite_master")], ["only_" + name])
                    database.close_idle()
                    path.rename(path.with_suffix(".old-" + name))

    def test_production_needs_its_own_secret(self):
        local = replace(config.settings, environment="development", host="127.0.0.1", jwt_secret=config.DEFAULT_JWT_SECRET)
        config.check_startup(local)
        for unsafe in (replace(local, environment="production"), replace(local, host="0.0.0.0"), replace(local, environment="production", jwt_secret="")):
            self.assertRaises(RuntimeError, config.check_startup, unsafe)
        config.check_startup(replace(local, environment="production", jwt_secret="a-private-value"))

    def test_bootstrap_admin_never_promotes_an_account(self):
        person = self.person()
        with patch.object(moderation, "settings", replace(config.settings, bootstrap_admin_email=person["email"], bootstrap_admin_password="long enough password")):
            moderation.bootstrap_admin()
        self.assertEqual(self.ok("GET", "/auth/me", person)["role"], "LEARNER")
        with patch.object(moderation, "settings", replace(config.settings, bootstrap_admin_email="root@example.test", bootstrap_admin_password="long enough password")):
            moderation.bootstrap_admin()
            moderation.bootstrap_admin()
        signed_in = self.ok("POST", "/auth/login", body={"email": "root@example.test", "password": "long enough password"})
        self.assertEqual(signed_in["user"]["role"], "ADMIN")


class SettingsTests(unittest.TestCase):
    def test_every_problem_is_named_without_its_value(self):
        broken = {"PORT": "eighty", "LEARNMATE_ENV": "prod-secret", "LLM_PROVIDER": "magic", "TRUSTED_PROXIES": "nowhere", "WEBRTC_TURN_URL": "https://x",
                  "LEARNMATE_BOOTSTRAP_ADMIN_EMAIL": "a@example.test", "JWT_ACCESS_EXPIRY_MINUTES": "-5"}
        with self.assertRaises(config.SettingsError) as raised:
            config.load(broken)
        for name in broken:
            self.assertIn(name, str(raised.exception))
        for value in ("eighty", "prod-secret", "magic", "nowhere"):
            self.assertNotIn(value, str(raised.exception))

    def test_defaults_and_cloudflare(self):
        self.assertEqual((config.load({}).llm_provider, config.load({"PORT": ""}).port), ("mock", 8000))
        self.assertEqual(config.load({"LLM_API_KEY": "k"}).llm_provider, "openai_compatible")
        cloudflare = config.load({"LLM_PROVIDER": "cloudflare", "CLOUDFLARE_ACCOUNT_ID": "abc123", "CLOUDFLARE_API_TOKEN": "t"})
        self.assertIn("/accounts/abc123/", cloudflare.llm_base_url)
        self.assertEqual((cloudflare.llm_api_key, cloudflare.reviewer_model), ("t", cloudflare.llm_model))
        config.load({"WEBRTC_TURN_URL": "turn:turn.example.test:3478"})


class LimitTests(ApiTestCase):
    def test_static_files_do_not_use_the_api_allowance(self):
        statuses = {self.raw("GET", "/manifest.webmanifest")[0] for _ in range(125)}
        self.assertEqual(statuses, {200})
        self.ok("GET", "/health")

    def test_people_on_one_network_have_separate_allowances(self):
        first, second = self.person(), self.person()
        with patch.object(core, "settings", replace(config.settings, request_rate_per_minute=3)):
            self.assertEqual([self.call("GET", "/auth/me", first)[0] for _ in range(4)], [200, 200, 200, 429])
            self.ok("GET", "/auth/me", second)

    def test_sign_in_attempts_are_limited(self):
        with patch.object(auth, "password_matches", return_value=False):
            statuses = [self.call("POST", "/auth/login", body={"email": "a@example.test", "password": "x"})[0] for _ in range(11)]
        self.assertEqual(statuses, [401] * 10 + [429])

    def test_client_address_ignores_spoofed_entries(self):
        trusted = parse_networks("private,cloudflare")
        self.assertEqual(client_address("10.0.0.5", "1.1.1.1, 203.0.113.9, 172.64.0.1", trusted), "203.0.113.9")
        self.assertEqual(client_address("198.51.100.7", "203.0.113.9", trusted), "198.51.100.7")
        self.assertEqual(client_address("10.0.0.5", "203.0.113.9", []), "10.0.0.5")
        self.assertEqual(client_address("10.0.0.5", "nonsense", trusted), "10.0.0.5")

    def test_limiter_is_bounded_and_thread_safe(self):
        limiter = RateLimiter(max_keys=5)
        for index in range(50):
            limiter.allow(str(index), 1)
        self.assertEqual(len(limiter._events), 5)
        allowed = []
        threads = [threading.Thread(target=lambda: allowed.extend(limiter.allow("shared", 100) for _ in range(50))) for _ in range(8)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(sum(allowed), 100)

    def send(self, headers):
        with socket.create_connection(self.server.address, timeout=5) as connection:
            connection.sendall(("POST /api/v1/documents HTTP/1.1\r\nHost: x\r\n" + headers + "\r\n").encode())
            return int(connection.recv(100).split()[1])

    def test_body_limits(self):
        person = self.person()
        signed_in = "Authorization: Bearer %s\r\n" % person["token"]
        self.assertEqual(self.send("Content-Length: 5000000\r\n"), 401)
        self.assertEqual(self.send(signed_in + "Content-Length: -1\r\n"), 400)
        self.assertEqual(self.send(signed_in + "Transfer-Encoding: chunked\r\n"), 411)
        self.assertEqual(self.call("POST", "/feedback", body={"message": "x" * 300_000})[0], 413)


class TutorTests(ApiTestCase):
    def saved(self, person):
        with db() as connection:
            return tuple(connection.execute("SELECT COUNT(DISTINCT c.id),COUNT(m.id) FROM ai_conversations c LEFT JOIN ai_messages m ON m.conversation_id=c.id WHERE c.user_id=?", (person["id"],)).fetchone())

    def ask(self, person, message, conversation=None):
        with patch("learnmate.services.science.web_references", return_value=[]):
            return self.call("POST", "/ai/tutor/messages", person, {"message": message, "conversation_id": conversation})

    def test_outage_returns_503_and_saves_nothing(self):
        person = self.person()
        with patch.object(core.tutor, "_draft", side_effect=AIUnavailable()):
            self.assertEqual(self.ask(person, "Why is the sky blue?"), (503, "ai_unavailable"))
        self.assertEqual(self.saved(person), (0, 0))
        self.assertEqual(self.ask(person, "Why is the sky blue?")[0], 201)
        self.assertEqual(self.saved(person), (1, 2))

    def test_saved_conversations_belong_to_one_person(self):
        person, other = self.person(), self.person()
        first = self.ask(person, "What is gravity?")[1]["conversation_id"]
        second = self.ask(person, "What is an atom?")[1]["conversation_id"]
        self.ask(person, "And a proton?", second)
        listed = self.call("GET", "/ai/tutor/conversations", person)[1]
        self.assertEqual({(row["id"], row["title"], row["message_count"]) for row in listed}, {(first, "What is gravity?", 2), (second, "What is an atom?", 4)})
        self.assertEqual([row["role"] for row in self.call("GET", "/ai/tutor/conversations/%s/messages" % second, person)[1]], ["user", "assistant"] * 2)
        self.assertEqual(self.call("GET", "/ai/tutor/conversations", other)[1], [])
        for method, path in (("GET", "/ai/tutor/conversations/%s/messages"), ("DELETE", "/ai/tutor/conversations/%s")):
            self.assertEqual(self.call(method, path % second, other)[0], 404)
        self.assertEqual(self.call("DELETE", "/ai/tutor/conversations/%s" % second, person)[0], 200)
        self.assertEqual(self.saved(person), (1, 2))

    def test_messages_keep_their_order(self):
        person = self.person()
        conversation = None
        for index in range(6):
            conversation = self.ask(person, "Question %d about gravity" % index, conversation)[1]["conversation_id"]
        with db() as connection:
            rows = connection.execute("SELECT role,content,seq FROM ai_messages WHERE conversation_id=? ORDER BY seq", (conversation,)).fetchall()
        self.assertEqual([row["seq"] for row in rows], list(range(1, 13)))
        self.assertEqual([row["content"] for row in rows if row["role"] == "user"], ["Question %d about gravity" % index for index in range(6)])


class LearningTests(ApiTestCase):
    def focus(self, person, *states, minutes_ago=30):
        session = self.ok("POST", "/focus/sessions", person, {"planned_minutes": 60})
        with db() as connection:
            connection.execute("UPDATE study_sessions SET started_at=datetime('now',?) WHERE id=?", ("-%d minutes" % minutes_ago, session["id"]))
        for state in states:
            result = self.ok("PATCH", "/focus/sessions/" + session["id"], person, {"state": state})
        return session["id"], result

    def test_cancelled_sessions_earn_nothing(self):
        person = self.person()
        self.focus(person, "cancelled")
        overview = self.ok("GET", "/analytics/overview", person)
        self.assertEqual((overview["today_minutes"], overview["streak_days"]), (0, 0))

    def test_paused_time_is_not_counted_and_session_resumes(self):
        person = self.person()
        session, result = self.focus(person, "paused")
        self.assertIsNone(result["ended_at"])
        with db() as connection:
            connection.execute("UPDATE study_sessions SET paused_at=datetime('now','-10 minutes') WHERE id=?", (session,))
        self.ok("PATCH", "/focus/sessions/" + session, person, {"state": "active"})
        self.ok("PATCH", "/focus/sessions/" + session, person, {"state": "completed"})
        self.ok("PATCH", "/focus/sessions/" + session, person, {"state": "completed"})
        overview = self.ok("GET", "/analytics/overview", person)
        self.assertIn(overview["today_minutes"], (19, 20))
        self.assertEqual(overview["streak_days"], 1)

    def test_streaks_expire(self):
        person = self.person()
        today = datetime.now(timezone.utc).date()

        def record(*days_ago):
            with db() as connection:
                connection.execute("DELETE FROM streak_records WHERE user_id=?", (person["id"],))
                connection.executemany("INSERT INTO streak_records VALUES(?,?,10)", [(person["id"], (today - timedelta(days=day)).isoformat()) for day in days_ago])
                connection.execute("UPDATE learner_profiles SET streak_days=9 WHERE user_id=?", (person["id"],))
            return self.ok("GET", "/analytics/overview", person)["streak_days"]

        self.assertEqual([record(1, 2, 3), record(0, 1), record(2, 3), record()], [3, 2, 0, 0])

    def test_dates_follow_the_learner(self):
        person = self.person()
        dates = {self.ok("POST", "/goals", person, {"title": "Read"}, {"X-Timezone": zone})["due_date"] for zone in ("Pacific/Kiritimati", "Pacific/Pago_Pago")}
        self.assertEqual(len(dates), 2)
        self.ok("POST", "/goals", person, {"title": "Read"}, {"X-Timezone": "../../etc/passwd"})

    def test_enrolment_respects_age(self):
        with db() as connection:
            connection.execute("INSERT INTO courses(id,title,age_min) VALUES('adult-only','Adult course',18)")
        self.assertEqual(self.call("POST", "/courses/adult-only/enroll", self.person(age="teen"))[0], 404)
        self.ok("POST", "/courses/adult-only/enroll", self.person())

    def test_votes_never_change_verification(self):
        voters = [self.person() for _ in range(4)]
        for status in ("expert_verified", "community_verified", "ai_reviewed", "unverified"):
            for vote in (-1, 1):
                with db() as connection:
                    connection.execute("UPDATE curated_answers SET verification_status=? WHERE id='answer-fractions'", (status,))
                for voter in voters:
                    self.assertEqual(self.ok("POST", "/curation/answers/answer-fractions/feedback", voter, {"vote": vote})["verification_status"], status)
        path = "/admin/answers/answer-fractions/verification"
        self.assertEqual(self.call("PATCH", path, voters[0], {"status": "expert_verified"})[0], 403)
        self.ok("PATCH", path, self.person(role="ADMIN"), {"status": "expert_verified"})


class InvalidInputTests(ApiTestCase):
    def test_bad_values_are_client_errors(self):
        person = self.person()
        for method, path, body in (("POST", "/curation/answers/answer-fractions/feedback", {"vote": None}), ("POST", "/curation/answers/answer-fractions/feedback", {"vote": 0}),
                                   ("POST", "/goals", {"title": "x", "due_date": "soon"}), ("POST", "/goals", {"title": "x", "due_date": 5}),
                                   ("POST", "/focus/sessions", {"planned_minutes": None}), ("POST", "/documents/none/responses", {"response": "x", "page_number": {"a": 1}}),
                                   ("PATCH", "/learners/me", {"daily_target_minutes": []}), ("POST", "/feedback", {"rating": None, "message": "Some useful feedback", "category": "general"}),
                                   ("POST", "/live-sessions", {"title": "x", "starts_at": "2030-01-01T00:00:00Z", "capacity": None}), ("GET", "/learning/resources?limit=abc", None)):
            with self.subTest(path=path, body=body):
                self.assertIn(self.call(method, path, person, body)[0], (400, 404))

    def test_valid_pdf_is_accepted(self):
        person = self.person()
        status, saved = self.upload("/documents", person, {"title": "Plants", "tags": ["leaf", "light"]}, make_pdf("Photosynthesis stores energy"))
        self.assertEqual((status, saved["tags"]), (201, ["leaf", "light"]))
        self.assertEqual(saved["page_count"], 1)
        self.assertIn("Photosynthesis", self.ok("GET", "/documents/%s/insights" % saved["id"], person)["extracted_text_preview"])

    def test_unusable_files_are_refused(self):
        person = self.person()
        for content in (b"", b"plain text", b"%PDF-1.7\nnot really a pdf"):
            with self.subTest(content=content):
                self.assertEqual(self.upload("/documents", person, {"title": "x"}, content), (400, "invalid_request"))
        self.assertEqual(self.upload("/documents", person, {"title": "x"}, b"%PDF-" + b"0" * 8_000_000), (400, "invalid_request"))
        self.assertEqual(self.upload("/documents", person, {"title": "x"}, b"%PDF-" + b"0" * 8_200_000), (413, "payload_too_large"))
        self.assertEqual(self.upload("/documents", None, {"title": "x"}, b"%PDF-"), (401, "unauthorized"))
        self.assertEqual(self.call("POST", "/documents", person, {"title": "x"}), (400, "invalid_request"))
        self.assertEqual(self.ok("GET", "/documents", person), [])

    def test_devices(self):
        from tests.test_social_safety import SocialCase
        person = self.person()
        _, device, jwk = SocialCase.register_key(self, person)
        self.assertEqual(self.call("POST", "/community/devices", person, {"device_id": str(uuid.uuid4()), "public_key": jwk})[0], 400)
        self.ok("DELETE", "/community/devices/" + device, person)
        self.ok("POST", "/community/devices", person, {"device_id": device, "public_key": jwk})
        self.assertIsNone(self.ok("GET", "/community/devices", person)[0]["revoked_at"])


class LiveRoomTests(ApiTestCase):
    def test_host_can_leave_and_return(self):
        host, guest = self.person(), self.person()
        path = self.room(host, guest)
        self.ok("POST", path + "/leave", host)
        self.ok("POST", path + "/enter", host)
        self.assertEqual(len(self.ok("GET", path + "/room-state", host)["participants"]), 2)

    def test_simultaneous_accepts_respect_capacity(self):
        host = self.person()
        path = self.room(host, capacity=3)
        guests = [self.person() for _ in range(6)]
        for guest in guests:
            self.ok("POST", path + "/join", guest)
        statuses = []
        threads = [threading.Thread(target=lambda g=guest: statuses.append(self.call("POST", path + "/participants/%s/decision" % g["id"], host, {"decision": "accept"})[0])) for guest in guests]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(sorted(statuses), [200, 200, 400, 400, 400, 400])

    def test_disconnected_people_time_out_and_can_return(self):
        host, guest = self.person(), self.person()
        path = self.room(host, guest)
        with db() as connection:
            connection.execute("UPDATE session_participants SET last_seen_at=datetime('now','-5 minutes') WHERE user_id=?", (guest["id"],))
        self.assertEqual(len(self.ok("GET", path + "/room-state", host)["participants"]), 1)
        self.assertEqual(self.ok("POST", path + "/join", guest)["status"], "accepted")
        self.ok("POST", path + "/enter", guest)
        self.ok("POST", path + "/leave", guest)
        self.assertEqual(self.call("POST", path + "/enter", guest)[0], 403)

    def test_rooms_finish(self):
        host = self.person()
        idle, ended = self.room(host), self.room(host)
        self.ok("POST", idle + "/leave", host)
        with db() as connection:
            connection.execute("UPDATE live_sessions SET last_active_at=datetime('now','-1 hour') WHERE id=?", (idle.rsplit("/", 1)[1],))
        self.assertIn(idle.rsplit("/", 1)[1], [room["id"] for room in self.ok("GET", "/live-sessions", host)], "a room opened early stays until its start time")
        with db() as connection:
            connection.execute("UPDATE live_sessions SET starts_at='2020-01-01T00:00:00Z' WHERE id=?", (idle.rsplit("/", 1)[1],))
        self.assertEqual(self.call("POST", ended + "/end", self.person())[0], 404)
        self.ok("POST", ended + "/end", host)
        self.assertEqual([room for room in self.ok("GET", "/live-sessions", host) if room["is_host"]], [])

    def test_transcripts_need_consent_from_everyone_who_attended(self):
        host, guest = self.person(), self.person()
        path = self.room(host, guest)
        save = ("POST", path + "/transcripts", host, {"transcript": "Words", "consent_confirmed": True})
        self.ok("POST", path + "/consent", host, {"granted": True})
        self.assertEqual(self.call(*save)[0], 403)
        self.ok("POST", path + "/leave", guest)
        self.assertEqual(self.call(*save)[0], 403)
        self.ok("POST", path + "/enter", host)
        with db() as connection:
            connection.execute("UPDATE session_participants SET status='joined',last_seen_at=CURRENT_TIMESTAMP WHERE user_id=?", (guest["id"],))
        self.ok("POST", path + "/consent", guest, {"granted": True})
        self.ok(*save)


class StartupTests(ApiTestCase):
    # With the Firestore emulator, the second start also restores from storage.
    overrides = {"firestore_namespace": "startup-" + uuid.uuid4().hex[:8]}

    def test_app_starts_twice_with_its_library(self):
        for _ in range(2):
            app.prepare()
            if database.replica:
                database.replica.stop()
        self.assertTrue(self.ok("GET", "/learning/resources?q=energy"))
        self.assertTrue(all(item for item in self.ok("GET", "/learning/dataset-status")))
        answer = self.ok("POST", "/ai/tutor/messages", self.person(), {"message": "Solve x + 2 = 5", "subject": "Mathematics"})
        self.assertTrue(answer["answer"])


class MigrationTests(unittest.TestCase):
    def test_existing_data_is_upgraded(self):
        with tempfile.TemporaryDirectory() as directory:
            path = str(Path(directory) / "old.db")
            connection = sqlite3.connect(path)
            folder = Path(database.__file__).parent / "migrations"
            connection.execute("CREATE TABLE schema_migrations (version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)")
            for item in sorted(folder.glob("0*.sql")):
                number = int(item.name[:3])
                if number < 17:
                    connection.executescript(item.read_text())
                    connection.execute("INSERT INTO schema_migrations(version) VALUES(?)", (number,))
            connection.executescript("""INSERT INTO users(id,email,password_hash,display_name,role) VALUES('u','u@x.test','h','U','LEARNER'),('r','r@x.test','h','R','LEARNER');
                INSERT INTO ai_conversations(id,user_id) VALUES('c','u'),('d','u');
                INSERT INTO ai_messages(id,conversation_id,role,content) VALUES('z','c','user','1'),('a','c','assistant','2'),('m','d','user','1'),('b','c','user','3');
                INSERT INTO curiosity_rooms(id,name,topic,prompt) VALUES('q','n','t','p');
                INSERT INTO curiosity_room_messages(id,room_id,user_id,body,status) VALUES('k','q','u','text','pending_review');
                INSERT INTO curiosity_message_reports(id,message_id,reporter_id,reason) VALUES('p','k','r','why');""")
            connection.commit()
            connection.close()
            with patch.object(database, "settings", replace(config.settings, database_path=path)):
                database.migrate()
                database.migrate()
                with db() as connection:
                    self.assertEqual([row[0] for row in connection.execute("SELECT content FROM ai_messages WHERE conversation_id='c' ORDER BY seq")], ["1", "2", "3"])
                    self.assertEqual(tuple(connection.execute("SELECT target_id,owner_id,status FROM moderation_reports").fetchone()), ("k", "u", "open"))
                    self.assertEqual(connection.execute("SELECT SUM(age_confirmed) FROM users").fetchone()[0], 0)
                self.assertEqual(moderation.queue()[0]["visibility"], "pending_review")

    def test_failed_migration_leaves_nothing_behind(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "migrations").mkdir()
            (root / "migrations" / "001_bad.sql").write_text("CREATE TABLE half (id TEXT); INSERT INTO missing VALUES(1);")
            with patch.object(database, "settings", replace(config.settings, database_path=str(root / "x.db"))), patch.object(database, "__file__", str(root / "db.py")):
                self.assertRaises(sqlite3.OperationalError, database.migrate)
                with db() as connection:
                    self.assertIsNone(connection.execute("SELECT 1 FROM sqlite_master WHERE name='half'").fetchone())
