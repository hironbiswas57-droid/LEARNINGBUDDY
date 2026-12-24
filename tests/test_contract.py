"""Compares every API route with a recorded copy of its status, response shape, and sign-in requirement.

Record intentional changes with: UPDATE_CONTRACT=1 python -m unittest tests.test_contract
"""

import base64
import hashlib
import hmac
import json
import os
import re
import time
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

from learnmate import app
from learnmate.db import db
from learnmate.security import password_hash
from learnmate.metrics import metrics
from learnmate.services import science, stem_guide
from tests.support import ApiTestCase, make_pdf
from tests.test_social_safety import SocialCase

RECORD = Path(__file__).parent / "contract" / "routes.json"
NOTES = ("Photosynthesis stores light energy in glucose inside the chloroplast. Water supplies electrons and oxygen leaves the leaf. "
         "Carbon dioxide enters through small openings called stomata. The Calvin cycle builds sugars from carbon dioxide.")


def shape(value):
    """Describe a JSON value by its field names and types, ignoring the content."""
    if isinstance(value, dict):
        return {key: shape(item) for key, item in sorted(value.items())}
    if isinstance(value, list):
        merged = None
        for item in value:
            merged = shape(item) if merged is None else merge(merged, shape(item))
        return [] if merged is None else [merged]
    return {bool: "boolean", int: "number", float: "number", str: "string", type(None): "null"}[type(value)]


def merge(left, right):
    if left == right:
        return left
    if isinstance(left, dict) and isinstance(right, dict):
        return {key: merge(left.get(key, "absent"), right.get(key, "absent")) for key in sorted({*left, *right})}
    if isinstance(left, list) and isinstance(right, list):
        return [merge(left[0], right[0])] if left and right else left or right
    return "|".join(sorted({part for item in (left, right) for part in (item if isinstance(item, str) else json.dumps(item, sort_keys=True)).split("|")}))


class ContractTests(ApiTestCase):
    overrides = {"tally_signing_secret": "tally-test-secret", "request_rate_per_minute": 100_000}
    maxDiff = None

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        metrics.reset()  # Other tests in the same run cause errors on purpose, and the service screen lists them.
        # Without this, answers would depend on a live Wikipedia lookup.
        offline = patch.object(science, "web_references", return_value=[])
        offline.start()
        cls.addClassCleanup(offline.stop)
        science.seed_library()

    def send(self, method, path, person, body, content=None):
        if content is not None:
            status, answer = self.upload(path, person, body, content)
            return status, {"data": answer} if status < 300 else {"error": {"code": answer}}
        headers = {"Content-Type": "application/json"}
        if person:
            headers["Authorization"] = "Bearer " + person["token"]
        status, content = self.raw(method, "/api/v1" + path, None if method == "GET" else json.dumps(body or {}).encode(), headers)
        return status, json.loads(content)

    def step(self, method, path, person=None, body=None, denied=None, content=None, **ids):
        """Record a route as a visitor, as someone without the role, and as the intended person."""
        real = path
        for name, value in ids.items():
            real = real.replace("{%s}" % name, value)
        key = "%s %s" % (method, path)
        self.assertNotIn(key, self.seen)
        entry = self.seen[key] = {}
        for role, who in (("visitor", None), ("without_role", denied), ("allowed", person)):
            if role == "visitor" or who:
                status, payload = self.send(method, real, who, body, content)
                entry[role] = {"status": status, "body": {"error": payload["error"]["code"]} if "error" in payload else shape(payload)}
        if person:
            self.assertLess(status, 300, "%s returned %s" % (key, payload))
        return payload.get("data")

    def test_routes_match_the_record(self):
        self.seen = {}
        self.accounts()
        self.learning()
        self.tutoring_and_training()
        self.library_and_quizzes()
        self.communities()
        self.live_rooms()
        self.curiosity_and_career()
        self.other_responses()
        known = {re.sub(r"{\w+}", "{}", key) for key in self.seen}
        routes = {"%s %s" % (method.upper(), re.sub(r"{\w+}", "{}", path.removeprefix("/api/v1"))) for path, methods in app.build_app().openapi()["paths"].items() for method in methods}
        # These do not return JSON. test_accounts, test_events, and test_ai cover them.
        self.assertEqual(sorted(routes - known), ["GET /documents/{}/file", "GET /events", "POST /ai/tutor/messages/stream"], "routes without a recorded contract")
        self.assertNotIn("rate_limited", json.dumps(self.seen))
        if os.getenv("UPDATE_CONTRACT"):
            RECORD.parent.mkdir(exist_ok=True)
            RECORD.write_text(json.dumps(self.seen, indent=1, sort_keys=True) + "\n", encoding="utf-8")
        recorded = json.loads(RECORD.read_text(encoding="utf-8"))
        self.assertEqual(sorted(recorded), sorted(self.seen))
        for key, entry in self.seen.items():
            with self.subTest(route=key):
                self.assertEqual(recorded[key], entry)

    def accounts(self):
        self.ann, self.bob, self.teen = self.person("Ann"), self.person("Bob"), self.person("Tia", age="teen")
        self.admin = self.person("Admin", role="ADMIN")
        account = {"email": "new@example.test", "password": "correct horse battery", "display_name": "New", "age_bracket": "adult"}
        self.step("GET", "/health")
        self.step("GET", "/health/live")
        self.step("GET", "/health/ready")
        self.step("GET", "/health/status")
        self.step("POST", "/screen-errors", body={"error": "TypeError", "screen": "rooms"})
        self.step("GET", "/integrations/public-config")
        self.step("POST", "/auth/register", body=account)
        self.step("POST", "/auth/login", body=account)
        self.step("POST", "/auth/refresh", body={"refresh_token": self.person()["refresh"]})
        self.step("POST", "/auth/logout", self.person())
        self.step("GET", "/auth/me", self.ann)
        self.step("POST", "/auth/age-group", self.person(confirmed=False), {"age_bracket": "adult"})

        owner = self.person()
        with db() as connection:
            connection.execute("UPDATE users SET password_hash=? WHERE id=?", (password_hash(account["password"]), owner["id"]))
        self.step("POST", "/auth/change-password", owner, {"current_password": account["password"], "new_password": "another long password"})
        self.step("POST", "/auth/forgot-password", body={"email": owner["email"]})
        self.step("POST", "/auth/reset-password", body={"token": "unknown", "password": "another long password"})
        self.step("GET", "/account/export", owner)
        self.step("DELETE", "/account", owner, {"password": "another long password"})

    def learning(self):
        self.step("GET", "/learners/me", self.ann)
        self.step("PATCH", "/learners/me", self.ann, {"display_name": "Ann", "daily_target_minutes": 30})
        self.step("GET", "/courses", self.ann)
        self.step("POST", "/courses/{id}/enroll", self.ann, id="course-design")
        lessons = self.step("GET", "/courses/{id}/lessons", self.ann, id="course-design")
        self.step("POST", "/lessons/{id}/complete", self.ann, id=lessons[0]["id"])
        for lesson in lessons[1:]:
            self.ok("POST", "/lessons/%s/complete" % lesson["id"], self.ann)
        self.step("GET", "/courses/{id}/certificate", self.ann, id="course-design")
        goal = self.step("POST", "/goals", self.ann, {"title": "Read", "due_date": "2030-01-01"})
        self.step("GET", "/goals", self.ann)
        self.step("PATCH", "/goals/{id}", self.ann, {"completed": True}, id=goal["id"])
        self.step("DELETE", "/goals")
        extra = self.call("POST", "/goals", self.ann, {"title": "Extra"})[1]["id"]
        self.assertEqual(self.call("DELETE", "/goals/" + extra, self.bob)[0], 404)
        self.step("DELETE", "/goals/{id}", self.ann, id=extra)
        focus = self.step("POST", "/focus/sessions", self.ann, {"planned_minutes": 25})
        self.step("PATCH", "/focus/sessions/{id}", self.ann, {"state": "paused"}, id=focus["id"])
        self.step("GET", "/analytics/overview", self.ann)

    def tutoring_and_training(self):
        reply = self.step("POST", "/ai/tutor/messages", self.ann, {"message": "How does photosynthesis store energy in biology?", "subject": "Biology"})
        message, conversation = reply["message_id"], reply["conversation_id"]
        self.step("POST", "/ai/tutor/messages/{id}/subject-feedback", self.ann, {"helpful": True}, id=message)
        self.step("POST", "/ai/tutor/messages/{id}/quality-feedback", self.ann, {"issue": next(iter(stem_guide.ISSUES))}, id=message)
        self.step("GET", "/ai/tutor/conversations/{id}/retrievals", self.ann, id=conversation)
        self.step("GET", "/ai/tutor/conversations", self.ann)
        self.step("GET", "/ai/tutor/conversations/{id}/messages", self.ann, id=conversation)
        extra = self.call("POST", "/ai/tutor/messages", self.ann, {"message": "What is a leaf?"})[1]["conversation_id"]
        self.step("DELETE", "/ai/tutor/conversations/{id}", self.ann, id=extra)
        document = self.step("POST", "/documents", self.ann, {"title": "Plants", "subject": "Biology", "tags": ["leaf"], "contribute_for_refinement": True, "rights_confirmed": True}, content=make_pdf(NOTES))
        self.step("GET", "/documents", self.ann)
        self.step("POST", "/documents/{id}/responses", self.ann, {"prompt": "What stores energy?", "response": "Glucose stores the energy.", "page_number": 1, "contribute_for_refinement": True}, id=document["id"])
        self.step("GET", "/documents/{id}/insights", self.ann, id=document["id"])
        extra = self.upload("/documents", self.ann, {"title": "Extra"}, make_pdf(NOTES))[1]["id"]
        self.step("DELETE", "/documents/{id}", self.ann, id=extra)
        contribution = self.step("GET", "/ai/training/contributions", self.ann)[0]["id"]
        self.step("GET", "/admin/ai-training/contributions", self.admin, denied=self.bob)
        self.step("GET", "/admin/ai-training/contributions/{id}", self.admin, denied=self.bob, id=contribution)
        self.step("PATCH", "/admin/ai-training/contributions/{id}", self.admin, {"decision": "approve", "note": "Clear"}, denied=self.bob, id=contribution)
        example = self.step("GET", "/admin/ai-training/examples", self.admin, denied=self.bob)[0]["id"]
        self.step("PATCH", "/admin/ai-training/examples/{id}", self.admin, {"decision": "approve"}, denied=self.bob, id=example)
        self.step("GET", "/admin/ai-training/export", self.admin, denied=self.bob)
        self.step("GET", "/admin/ai-training/subject-feedback", self.admin, denied=self.bob)
        self.step("GET", "/admin/ai-usage", self.admin, denied=self.bob)
        self.step("GET", "/admin/service", self.admin, denied=self.bob)
        self.step("DELETE", "/ai/training/contributions/{id}", self.ann, id=contribution)

    def library_and_quizzes(self):
        resource = self.step("GET", "/learning/resources")[0]["id"]
        self.step("GET", "/learning/resources/{id}", id=resource)
        self.step("GET", "/learning/dataset-status")
        self.step("GET", "/learning/illustrations")
        self.step("POST", "/learning/illustrations/generate", self.ann, {"material_id": resource})
        self.step("GET", "/curation/answers", self.ann)
        self.step("POST", "/curation/answers/{id}/feedback", self.ann, {"vote": 1}, id="answer-blue-light")
        self.step("PATCH", "/admin/answers/{id}/verification", self.admin, {"status": "expert_verified"}, denied=self.bob, id="answer-blue-light")
        self.step("GET", "/learning/guides")
        self.step("GET", "/learning/labs")
        self.step("POST", "/learning/labs/{id}/runs", self.ann, {"observations": "The puddle shrank."}, id="lab-evaporation")
        self.step("GET", "/learning/labs/{id}/runs", self.ann, id="lab-evaporation")
        self.step("POST", "/learning/artifacts", self.ann, {"artifact_type": "flashcards", "title": "Cards", "content": {"cards": [{"front": "a", "back": "b"}]}})
        self.step("GET", "/learning/artifacts", self.ann)
        self.step("GET", "/learning/quizzes", self.ann)
        self.step("POST", "/learning/quizzes/generate", self.ann, {"title": "Leaves", "notes": NOTES})
        question = self.step("GET", "/learning/quizzes/{id}/questions", self.ann, id="quiz-science-signals")[0]
        self.step("POST", "/learning/quizzes/{id}/attempts", self.ann, {"responses": {question["id"]: "x"}}, id="quiz-science-signals")

    def communities(self):
        spaces = self.step("GET", "/communities", self.ann)
        space = spaces[0]["id"]
        self.step("POST", "/communities/{id}/join", self.ann, id=space)
        self.join(space, self.bob)
        self.step("GET", "/communities/{id}/members", self.ann, id=space)
        self.step("POST", "/communities/{id}/members/{peer}/follow", self.ann, {"follow": True}, id=space, peer=self.bob["id"])
        self.step("GET", "/community/profile", self.ann)
        self.step("PATCH", "/community/profile", self.ann, {"bio": "Hello"})
        self.step("GET", "/community/profiles/{id}", self.ann, id=self.bob["id"])
        key, device, jwk = SocialCase.register_key(self, self.ann)
        self.step("POST", "/community/devices", self.ann, {"device_id": device, "public_key": jwk})
        self.step("GET", "/community/devices", self.ann)
        uploaded = self.step("POST", "/community/files", self.ann, SocialCase.signed_fields(self, key, device, space), content=b"study notes")
        post = self.step("POST", "/communities/{id}/discussions", self.ann, {"title": "Bridges", "body": "Why triangles?", "attachments": [uploaded["id"]]}, id=space)["id"]
        self.step("GET", "/community/files/{id}", self.ann, id=uploaded["id"])
        self.step("PATCH", "/communities/{id}/discussions/{post}", self.ann, {"title": "Bridges", "body": "Why do triangles help?"}, id=space, post=post)
        self.step("POST", "/community/posts/{id}/comments", self.bob, {"body": "They stay rigid."}, id=post)
        self.step("GET", "/community/posts/{id}/comments", self.ann, id=post)
        self.step("POST", "/community/posts/{id}/likes", self.bob, {"liked": True}, id=post)
        self.step("POST", "/community/posts/{id}/reposts", self.bob, {"caption": "Good question"}, id=post)
        self.step("GET", "/communities/{id}/discussions", self.ann, id=space)
        self.step("POST", "/communities/{id}/chat", self.ann, {"body": "Hello everyone"}, id=space)
        self.step("GET", "/communities/{id}/chat", self.bob, id=space)
        self.step("POST", "/communities/{id}/direct-messages/{peer}", self.ann, {"body": "Hi Bob"}, id=space, peer=self.bob["id"])
        self.step("GET", "/communities/{id}/direct-messages/{peer}", self.bob, id=space, peer=self.ann["id"])
        self.step("DELETE", "/community/devices/{id}", self.ann, id=device)
        self.step("POST", "/reports", self.bob, {"target_type": "post", "target_id": post, "category": "threat"})
        report = self.step("GET", "/moderation/reports", self.admin, denied=self.bob)[0]["id"]
        self.step("POST", "/moderation/reports/{id}/actions", self.admin, {"action": "hide", "note": "Checked"}, denied=self.bob, id=report)
        self.step("GET", "/moderation/audit-log", self.admin, denied=self.bob)
        notice = self.step("GET", "/notices", self.ann)[0]["id"]
        self.step("GET", "/notifications", self.ann)
        self.step("POST", "/notifications/{id}/read", self.ann, id=notice)
        self.step("POST", "/notifications/read-all", self.ann)
        self.step("POST", "/notices/{id}/read", self.ann, id=notice)
        carl = self.person("Carl")
        self.step("POST", "/blocks", self.bob, {"user_id": carl["id"]})
        self.step("GET", "/blocks", self.bob)
        self.step("DELETE", "/blocks/{id}", self.bob, id=carl["id"])
        self.step("POST", "/admin/roles", self.admin, {"email": carl["email"], "role": "MODERATOR"}, denied=self.bob)

    def live_rooms(self):
        room = self.step("POST", "/live-sessions", self.ann, {"title": "Fractions", "starts_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())})["id"]
        self.step("GET", "/live-sessions/ice-config", self.ann)
        self.step("POST", "/live-sessions/{id}/enter", self.ann, id=room)
        self.step("POST", "/live-sessions/{id}/join", self.bob, id=room)
        self.step("POST", "/live-sessions/{id}/participants/{peer}/decision", self.ann, {"decision": "accept"}, id=room, peer=self.bob["id"])
        self.ok("POST", "/live-sessions/%s/enter" % room, self.bob)
        self.step("GET", "/live-sessions", self.ann)
        self.step("POST", "/live-sessions/{id}/signals", self.bob, {"recipient_id": self.ann["id"], "signal_type": "offer", "payload": {"type": "offer", "sdp": "v=0"}}, id=room)
        self.step("GET", "/live-sessions/{id}/room-state", self.ann, id=room)
        self.step("PUT", "/live-sessions/{id}/notes", self.ann, {"notes": "Halves"}, id=room)
        self.step("GET", "/live-sessions/{id}/notes", self.ann, id=room)
        self.step("POST", "/live-sessions/{id}/consent", self.ann, {"granted": True}, id=room)
        self.ok("POST", "/live-sessions/%s/consent" % room, self.bob, {"granted": True})
        self.step("POST", "/live-sessions/{id}/transcripts", self.ann, {"transcript": "We compared halves."}, id=room)
        self.step("POST", "/live-sessions/{id}/leave", self.bob, id=room)
        self.step("POST", "/live-sessions/{id}/end", self.ann, id=room)
        self.step("GET", "/live-sessions/past", self.ann)
        self.step("GET", "/live-sessions/{id}/record", self.ann, id=room)

    def curiosity_and_career(self):
        article = self.step("GET", "/curiosity/articles", self.ann)["articles"][0]["id"]
        self.step("POST", "/curiosity/articles/{id}/events", self.ann, {"event": "save"}, id=article)
        self.step("PATCH", "/curiosity/preferences", self.ann, {"recommendations_enabled": True})
        self.step("GET", "/curiosity/preferences", self.ann)
        self.step("POST", "/curiosity/questions", self.ann, {"question": "Why is the sky blue?"})
        self.step("POST", "/curiosity/untangle", self.ann, {"question": "Why do ice cubes crack?"})
        question = self.step("GET", "/curiosity/questions", self.ann)[0]["id"]
        self.step("POST", "/curiosity/questions/{id}/feedback", self.ann, {"helpful": True}, id=question)
        self.step("GET", "/communities/rooms", self.teen)
        message = self.step("POST", "/communities/rooms/{id}/messages", self.teen, {"body": "Why do cats purr?"}, id="room-wild-science")["id"]
        self.step("GET", "/communities/rooms/{id}/messages", self.teen, id="room-wild-science")
        self.step("POST", "/communities/messages/{id}/report", self.person(age="teen"), {"reason": "Rude"}, id=message)
        work = {"selected_option": "compare-cohorts", "response": "Compare completion rates by group, protect privacy with aggregated counts, and test one change."}
        self.step("GET", "/career/simulations", self.ann)
        self.step("POST", "/career/simulations/{id}/attempts", self.ann, work, id="sim-learning-data")
        self.step("GET", "/career/portfolio", self.ann)
        self.step("GET", "/career/credentials/{id}", id="none")
        feedback = self.step("POST", "/feedback", self.ann, {"category": "idea", "rating": 5, "message": "Please add more labs."})
        self.step("GET", "/admin/feedback", self.admin, denied=self.bob)
        self.step("PATCH", "/admin/feedback/{id}", self.admin, {"status": "planned"}, denied=self.bob, id=feedback["id"])

    def other_responses(self):
        """Behaviour outside the normal JSON routes."""
        def note(key, method, path, body=None, headers=None):
            status, content = self.raw(method, path, body, {"Content-Type": "application/json", **(headers or {})})
            self.seen[key] = {"status": status, "body": json.loads(content)}
            if "data" in self.seen[key]["body"]:
                self.seen[key]["body"] = shape(self.seen[key]["body"])
        note("unknown API route", "GET", "/api/v1/nothing-here")
        note("unknown file", "GET", "/nothing-here")
        note("write outside the API", "POST", "/nothing-here", b"{}")
        note("broken JSON", "POST", "/api/v1/feedback", b"{")
        note("JSON that is not an object", "POST", "/api/v1/feedback", b"[]")
        for method in ("POST", "DELETE"):
            note("%s on a read-only route" % method, method, "/api/v1/learning/guides", b"{}")
        event = json.dumps({"eventId": str(uuid.uuid4()), "eventType": "FORM_RESPONSE", "data": {"fields": [{"label": "Rating", "value": 5}, {"label": "Feedback", "value": "A useful set of labs."}]}}).encode()
        signature = base64.b64encode(hmac.new(b"tally-test-secret", event, hashlib.sha256).digest()).decode()
        note("webhook", "POST", "/webhooks/tally", event, {"Tally-Signature": signature})
        note("webhook with a wrong signature", "POST", "/webhooks/tally", event, {"Tally-Signature": "wrong"})


if __name__ == "__main__":
    unittest.main()
