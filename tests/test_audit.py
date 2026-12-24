"""Regression tests for the problems found in the final audit."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import io
import json
import time
from unittest.mock import patch

from learnmate import app
from learnmate.config import settings
from learnmate.db import db
from learnmate.seed import LESSONS
from learnmate.services import accounts, documents, events, maths, science, storage, tutor
from learnmate.services.errors import ServiceError
from learnmate.services.validation import today_in
from tests.support import ApiTestCase, make_pdf
from tests.test_ai import NOTES, ProviderCase, reviewing
from tests.test_replica import ReplicaCase
from tests.test_social_safety import ADULT, TEEN, SocialCase


def drafts(requests):
    return [request for request in requests if not reviewing(request)]


class ConversationTests(ProviderCase):
    def test_follow_ups_keep_their_topic(self):
        history = [{"role": "user", "content": "What is osmosis?"}, {"role": "assistant", "content": "Water moves."}, {"role": "user", "content": "Give me one hint"}, {"role": "assistant", "content": "Think of a membrane."}]
        for question in ("Give me another example", "Explain it more simply", "Why is that?"):
            with self.subTest(question=question):
                self.assertIn("osmosis", tutor._search_text(question, history))
        self.assertEqual(tutor._search_text("How does a lever multiply force?", history), "How does a lever multiply force?")

    def test_the_model_and_the_reviewer_see_the_conversation(self):
        person = self.person()
        first = self.ask(person)[1]
        self.provider.requests = []
        self.assertEqual(self.ask(person, "Explain that more simply", conversation_id=first["conversation_id"])[0], 201)
        self.assertIn("What is osmosis?", json.dumps(drafts(self.provider.requests)[0]))
        self.assertIn("What is osmosis?", json.dumps(next(request for request in self.provider.requests if reviewing(request))))

    def test_a_question_that_failed_does_not_use_the_allowance(self):
        person = self.person()
        with patch.object(tutor.TutorService, "_save", side_effect=RuntimeError("disk")), self.assertLogs(level="ERROR"):
            self.assertEqual(self.ask(person)[0], 500)
        self.assertEqual(self.used(person), 0)

    def test_deleting_a_conversation_removes_the_curiosity_copy(self):
        person = self.person()
        asked = self.ok("POST", "/curiosity/untangle", person, {"question": "What is osmosis?"})
        self.assertEqual(len(self.ok("GET", "/curiosity/questions", person)), 1)
        self.ok("DELETE", "/ai/tutor/conversations/" + asked["conversation_id"], person)
        self.assertEqual(self.ok("GET", "/curiosity/questions", person), [])

    def test_curiosity_questions_share_the_limit(self):
        person = self.person()
        codes = {self.call("POST", "/curiosity/untangle", person, {"question": "What is osmosis?"})[0] for _ in range(14)}
        self.assertIn(429, codes)

    def test_everyday_words_do_not_choose_a_subject(self):
        for question in ("What was the root cause of the French Revolution?", "How do I set a table for guests?"):
            with self.subTest(question=question):
                self.assertFalse(maths.is_math_question(question))
        self.assertTrue(maths.is_math_question("How do I solve a quadratic equation?"))
        for question, subject in (("How does an electrochemical cell work?", "Chemistry"), ("How does a solar cell make electricity?", "Physics"), ("How does a cell make energy?", "Biology"), ("How do enzymes help a cell?", "Biology")):
            with self.subTest(question=question):
                self.assertEqual(science.intent_plan(question)["primary_subject"], subject)

    def test_notes_are_used_only_when_they_cover_the_question(self):
        person = self.person()
        self.assertEqual(self.upload("/documents", person, {"title": "Cells"}, make_pdf(NOTES))[0], 201)
        self.assertTrue(documents.retrieve_private_documents(person, "What is active transport?"))
        self.assertFalse(documents.retrieve_private_documents(person, "How does public transport shape modern cities?"))


class RoomTests(SocialCase):
    def ago(self, room, **times):
        with db() as connection:
            for column, change in times.items():
                table = "live_sessions" if column == "starts_at" else "session_participants"
                connection.execute("UPDATE %s SET %s=strftime('%%Y-%%m-%%dT%%H:%%M:%%SZ','now',?) WHERE %s=?" % (table, column, "id" if table == "live_sessions" else "session_id"), (change, room.rsplit("/", 1)[1]))

    def mine(self, person, room):
        return next(item for item in self.ok("GET", "/live-sessions", person) if item["id"] == room.rsplit("/", 1)[1])

    def test_someone_who_never_came_gives_up_the_place(self):
        host, late, other = self.person(), self.person(), self.person()
        room = self.room(host, capacity=2)
        self.ok("POST", room + "/join", late)
        self.ok("POST", room + "/participants/%s/decision" % late["id"], host, {"decision": "accept"})
        self.assertNotEqual(self.call("POST", room + "/join", other)[0], 201)
        with db() as connection:
            connection.execute("UPDATE live_sessions SET starts_at=strftime('%Y-%m-%dT%H:%M:%SZ','now','-11 minutes') WHERE id=?", (room.rsplit("/", 1)[1],))
            connection.execute("UPDATE session_participants SET updated_at=datetime('now','-11 minutes') WHERE user_id=?", (late["id"],))
        self.assertEqual(self.mine(host, room)["attendee_count"], 1)
        self.assertEqual(self.mine(late, room)["my_status"], "accepted")
        self.ok("POST", room + "/enter", late)

    def test_dates_are_near(self):
        host = self.person()
        for moment in ("2001-01-01T10:00:00Z", (datetime.now(timezone.utc) + timedelta(days=500)).strftime("%Y-%m-%dT%H:%M:%SZ")):
            self.assertEqual(self.call("POST", "/live-sessions", host, {"title": "Room", "starts_at": moment})[0], 400)

    def test_notes_and_transcripts_stay_after_the_end(self):
        host, guest, stranger = self.person(), self.person(), self.person()
        room = self.room(host, guest)
        for person in (host, guest):
            self.ok("POST", room + "/consent", person, {"granted": True})
        self.ok("POST", room + "/transcripts", host, {"transcript": "We compared halves."})
        self.ok("PUT", room + "/notes", guest, {"notes": "First draft"})
        self.ok("POST", room + "/end", host)
        self.ok("PUT", room + "/notes", guest, {"notes": "Halves are equal"})  # Typed just before the end.
        record = self.ok("GET", room + "/record", guest)
        self.assertEqual((record["notes"], [item["transcript"] for item in record["transcripts"]]), ("Halves are equal", ["We compared halves."]))
        self.assertEqual(self.ok("GET", room + "/record", host)["notes"], "")
        past = self.ok("GET", "/live-sessions/past", guest)
        self.assertEqual([(item["has_notes"], item["transcript_count"], item["is_host"]) for item in past], [(1, 1, 0)])
        self.assertEqual(self.ok("GET", "/live-sessions/past", stranger), [])
        for method, action in (("GET", "/record"), ("PUT", "/notes")):
            self.assertEqual(self.call(method, room + action, stranger, {"notes": "x"} if method == "PUT" else None)[0], 404)
        self.ok("POST", "/blocks", guest, {"user_id": host["id"]})
        self.assertEqual(self.call("GET", room + "/record", guest)[0], 404)

    def test_transcripts_are_only_for_people_who_were_there(self):
        host, late = self.person(), self.person()
        room = self.room(host)
        self.ok("POST", room + "/consent", host, {"granted": True})
        self.ok("POST", room + "/transcripts", host, {"transcript": "Before anyone came"})
        with db() as connection:
            connection.execute("UPDATE session_transcripts SET created_at=datetime('now','-1 minute')")
        self.ok("POST", room + "/join", late)
        self.ok("POST", room + "/participants/%s/decision" % late["id"], host, {"decision": "accept"})
        self.ok("POST", room + "/enter", late)
        self.assertEqual(self.ok("GET", room + "/room-state", late)["transcripts"], [])

    def test_teen_transcripts_are_filtered(self):
        host = self.person(age="teen")
        room = self.room(host)
        self.ok("POST", room + "/consent", host, {"granted": True})
        self.assertEqual(self.call("POST", room + "/transcripts", host, {"transcript": "my insta is learner.one"})[1], "contact_details")


class LearningTests(ApiTestCase):
    def test_a_round_counts_on_the_day_it_ended(self):
        moment = datetime(2026, 3, 1, 0, 30, tzinfo=timezone.utc)
        self.assertEqual(str(today_in("America/New_York", moment)), "2026-02-28")

    def test_a_new_round_replaces_the_open_one(self):
        person = self.person()
        first = self.ok("POST", "/focus/sessions", person, {"planned_minutes": 25})
        self.ok("POST", "/focus/sessions", person, {"planned_minutes": 25})
        self.assertEqual(self.ok("PATCH", "/focus/sessions/" + first["id"], person, {"state": "completed"})["focus_state"], "cancelled")

    def test_career_points_are_given_once(self):
        person = self.person()
        body = {"selected_option": "compare-cohorts", "response": "Compare completion rates by group, protect privacy with aggregated counts, and test one change."}
        path = "/career/simulations/sim-learning-data/attempts"
        with ThreadPoolExecutor(4) as pool:
            self.assertEqual({code for code, _ in pool.map(lambda _: self.call("POST", path, person, body), range(4))}, {201})
        self.assertEqual(self.ok("GET", "/learners/me", person)["xp"], 20)

    def test_lab_notes_have_a_clear_limit_and_can_be_read_again(self):
        person, path = self.person(), "/learning/labs/lab-evaporation/runs"
        self.assertEqual(self.call("POST", path, person, {"observations": "x" * 4001})[0], 400)
        self.ok("POST", path, person, {"observations": "x" * 4000})
        self.assertEqual([len(item["observations"]) for item in self.ok("GET", path, person)], [4000])
        self.assertEqual(self.ok("GET", path, self.person()), [])

    def test_visitors_see_courses_with_honest_times(self):
        shown = {item["id"]: item for item in self.ok("GET", "/courses")}
        self.assertEqual(shown, {item["id"]: item for item in self.ok("GET", "/courses", self.person())})
        for course, item in shown.items():
            words = sum(len(text.split()) for _, owner, _, text, _ in LESSONS if owner == course)
            self.assertTrue(words / 160 <= item["duration_minutes"] <= words / 70, (course, words, item["duration_minutes"]))

    def test_recommended_topics_come_first(self):
        person = self.person()
        articles = self.ok("GET", "/curiosity/articles", person)["articles"]
        last = articles[-1]
        self.ok("PATCH", "/curiosity/preferences", person, {"recommendations_enabled": True})
        self.ok("POST", "/curiosity/articles/%s/events" % last["id"], person, {"event": "save"})
        self.assertEqual(self.ok("GET", "/curiosity/articles", person)["articles"][0]["topic"], last["topic"])
        self.ok("POST", "/curiosity/articles/%s/events" % last["id"], person, {"event": "unsave"})
        self.assertNotIn(last["topic"], self.ok("GET", "/curiosity/articles", person)["recommended_topics"])


class CommunityTests(SocialCase):
    def test_notifications_lead_to_what_happened(self):
        ann, bob = self.person("Ann"), self.person("Bob")
        self.join(ADULT, ann, bob)
        post = self.post(ann)
        self.ok("POST", "/community/posts/%s/comments" % post, bob, {"body": "Nice"})
        self.ok("POST", "/communities/%s/direct-messages/%s" % (ADULT, ann["id"]), bob, {"body": "Hi"})
        handle = next(item["handle"] for item in self.ok("GET", "/communities/%s/members" % ADULT, bob) if item["id"] == ann["id"])
        self.ok("POST", "/communities/%s/chat" % ADULT, bob, {"body": "@" + handle})
        self.assertEqual({item["link"] for item in self.ok("GET", "/notifications", ann)["notifications"]},
                         {"/communities/%s?post=%s" % (ADULT, post), "/communities/%s/messages/%s" % (ADULT, bob["id"]), "/communities/%s/chat" % ADULT})

    def test_editing_tells_only_people_who_are_new(self):
        ann, bob = self.person("Ann"), self.person("Bob")
        self.join(ADULT, ann, bob)
        handle = next(item["handle"] for item in self.ok("GET", "/communities/%s/members" % ADULT, ann) if item["id"] == bob["id"])
        post = self.post(ann, body="Hello @" + handle)
        for body in ("Hello again @", "And again @"):
            self.ok("PATCH", "/communities/%s/discussions/%s" % (ADULT, post), ann, {"title": "Title", "body": body + handle})
        self.assertEqual(self.ok("GET", "/notifications", bob)["unread"], 1)

    def test_a_new_report_opens_a_closed_one(self):
        ann, bob, moderator = self.person(), self.person(), self.person(role="MODERATOR")
        self.join(ADULT, ann, bob)
        post = self.post(ann)
        report = {"target_type": "post", "target_id": post, "category": "spam"}
        self.ok("POST", "/reports", bob, report)
        first = self.ok("GET", "/moderation/reports", moderator)[0]
        self.ok("POST", "/moderation/reports/%s/actions" % first["id"], moderator, {"action": "dismiss"})
        self.ok("POST", "/reports", bob, report)
        self.assertEqual([item["target_id"] for item in self.ok("GET", "/moderation/reports", moderator)], [post])

    def test_visitors_see_every_group_and_its_ages(self):
        groups = {item["id"]: (item["age_min"], item["age_max"], item["is_member"]) for item in self.ok("GET", "/communities")}
        self.assertEqual((groups[ADULT], groups[TEEN]), ((18, 99, 0), (13, 17, 0)))

    def test_teen_names_are_filtered(self):
        body = {"email": "t@example.test", "password": "correct horse battery", "display_name": "insta: teen.one", "age_bracket": "teen"}
        self.assertEqual(self.call("POST", "/auth/register", body=body)[1], "contact_details")
        self.assertEqual(self.call("PATCH", "/learners/me", self.person(age="teen"), {"display_name": "insta: teen.one"})[1], "contact_details")


class RequestTests(ApiTestCase):
    def test_strange_requests_get_a_clear_answer(self):
        self.assertEqual(self.call("GET", "/auth/me", {"token": "a" * 5000})[0], 401)
        self.assertEqual(self.call("GET", "/auth/me", {"token": ("[" * 3000) + ".x"})[0], 401)
        self.assertEqual(self.raw("GET", "/" + "a" * 3000)[0], 404)

    def test_two_sign_ups_with_one_address(self):
        body = {"email": "same@example.test", "password": "correct horse battery", "display_name": "Same", "age_bracket": "adult"}
        with ThreadPoolExecutor(4) as pool:
            codes = sorted(pool.map(lambda _: self.call("POST", "/auth/register", body=body)[0], range(4)))
        self.assertEqual(codes, [201, 409, 409, 409])

    def test_feedback_and_open_pages_are_limited(self):
        codes = [self.call("POST", "/feedback", None, {"category": "idea", "rating": 5, "message": "More labs please."})[0] for _ in range(11)]
        self.assertEqual((codes[0], codes[-1]), (201, 429))
        person = self.person()
        crowd = {type("Open", (), {"visitor": "user:" + person["id"]})() for _ in range(events.MAX_FOR_PERSON)}
        with patch.object(events, "_streams", crowd):
            self.assertRaises(ServiceError, events.check, person, ["sessions"], "user:" + person["id"])
            self.assertEqual(events.check(None, ["sessions"], "address:other"), ["sessions"])

    def test_a_slow_pdf_is_stopped(self):
        with patch.object(documents.subprocess, "run", side_effect=documents.subprocess.TimeoutExpired("x", 1)):
            status, _ = self.upload("/documents", self.person(), {"title": "Slow"}, make_pdf("Text"))
        self.assertEqual(status // 100, 4)


class CopyTests(ReplicaCase):
    def test_the_first_admin_survives_a_restart(self):
        """Made before copying started, the account would be missing from the copy."""
        order = []
        with patch.object(app, "check_startup"), patch.object(app, "load_content", lambda: order.append("content")), patch("learnmate.library.start_from_prebuilt"), \
             patch.object(app.replica, "configured", return_value=type("Copy", (), {"restore": lambda _: order.append("restore"), "begin": lambda _: order.append("begin")})()), \
             patch.object(app.moderation, "bootstrap_admin", lambda: order.append("admin")):
            app.prepare()
        self.assertEqual(order, ["restore", "content", "begin", "admin"])

    def test_a_replaced_server_stops_even_during_a_copy(self):
        server = self.boot(background=True)
        before = server.head
        server._head_changed({**before, "epoch": before["epoch"] + 1})
        server.head = before  # A copy that was under way puts back what it had read.
        deadline = time.monotonic() + 5
        while not server.closed and time.monotonic() < deadline:
            time.sleep(0.05)
        self.assertTrue(server.closed)

    def test_each_person_has_a_share_of_the_space(self):
        self.boot()
        ann = self.person()
        limits = type("Limit", (), {"file_storage_mb": 700, "file_storage_per_person_mb": 0, "database_path": settings.database_path})
        with patch.object(storage, "settings", limits), self.assertRaises(ServiceError) as caught:
            storage.save(storage.DOCUMENTS, "b.pdf", io.BytesIO(b"x"), ann["id"])
        self.assertEqual(caught.exception.code, "storage_full")


class ExportTests(ApiTestCase):
    # Kept out of the export on purpose: secrets, short-lived records, staff records, and other people's reports.
    # Text and word lists worked out from someone's own PDFs are left out too, because the PDFs themselves are listed.
    LEFT_OUT = {"learning_document_chunks", "learning_document_topics", "ai_training_examples", "sessions", "password_resets", "session_signals", "audit_logs", "moderation_reports", "content_moderation"}

    # Tables from an early design. Nothing is written to them.
    UNUSED = {"daily_challenges", "guardian_relationships", "messages", "curiosity_message_reports", "consent_records", "projects", "transactions", "marketplace_listings", "career_profiles"}

    def test_the_export_covers_every_table_about_a_person(self):
        with db() as connection:
            tables = [row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite%'")]
            linked = {table for table in tables if any(row["table"] == "users" for row in connection.execute("PRAGMA foreign_key_list(%s)" % table))}
        covered = {table for _, table, _ in accounts.OWNED} | {"ai_messages", "quiz_responses", "ai_answer_quality_events"}
        self.assertEqual(linked - covered - self.LEFT_OUT - self.UNUSED, set())
