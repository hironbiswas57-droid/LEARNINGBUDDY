"""Sign-in cookies, security headers, caching, and the numbers admins see."""

import gzip
import json
import re
import unittest
from dataclasses import replace
from http.cookies import SimpleCookie
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from learnmate.api import headers, pages
from learnmate.metrics import Metrics, metrics, problems
from tests.support import ApiTestCase

ROOT = Path(__file__).resolve().parent.parent


class WebTestCase(ApiTestCase):
    def fetch(self, path, method="GET", body=None, **sent):
        content = json.dumps(body).encode() if body is not None else None
        request = Request(self.base + path, content, {"Content-Type": "application/json", **{name.replace("_", "-"): value for name, value in sent.items()}}, method=method)
        try:
            with urlopen(request, timeout=15) as response:
                return response.status, response.headers, response.read()
        except HTTPError as response:
            with response:
                return response.code, response.headers, response.read()


class CookieTests(WebTestCase):
    def register(self, **fields):
        type(self).made = getattr(type(self), "made", 0) + 1
        return self.fetch("/api/v1/auth/register", "POST", {"email": "cookie%d@example.test" % self.made, "display_name": "Cookie", "password": "correct horse battery", "age_bracket": "adult", **fields}, X_Session_Mode="cookie")

    def refresh(self, cookie, **sent):
        return self.fetch("/api/v1/auth/refresh", "POST", {}, Cookie="learnmate_refresh=" + cookie, **sent)

    @staticmethod
    def cookie(answer):
        return SimpleCookie(answer[1]["Set-Cookie"])["learnmate_refresh"]

    def test_the_refresh_token_is_only_in_the_cookie(self):
        answer = self.register()
        cookie = self.cookie(answer)
        self.assertNotIn("refresh_token", json.loads(answer[2])["data"]["tokens"])
        self.assertTrue(cookie["httponly"])
        self.assertEqual((cookie["samesite"].lower(), cookie["path"], cookie["max-age"]), ("strict", "/api/v1/auth", ""))
        self.assertEqual(self.cookie(self.register(keep_signed_in=True))["max-age"], str(14 * 86400))

    def test_the_cookie_is_secure_everywhere_but_this_computer(self):
        body = {"email": "secure@example.test", "display_name": "Secure", "password": "correct horse battery", "age_bracket": "adult"}
        self.assertTrue(self.cookie(self.fetch("/api/v1/auth/register", "POST", body, X_Session_Mode="cookie", Host="learnmate.example"))["secure"])
        self.assertFalse(self.cookie(self.register())["secure"])

    def test_the_cookie_alone_is_not_enough(self):
        """Another website can make the browser send a cookie, but not our header."""
        cookie = self.cookie(self.register()).value
        self.assertEqual(self.refresh(cookie)[0], 401)
        renewed = self.refresh(cookie, X_Session_Mode="cookie")
        self.assertEqual(renewed[0], 200)
        self.assertNotEqual(self.cookie(renewed).value, cookie)

    def test_a_dead_session_and_signing_out_remove_the_cookie(self):
        answer = self.register()
        cookie, token = self.cookie(answer).value, json.loads(answer[2])["data"]["tokens"]["access_token"]
        ended = self.fetch("/api/v1/auth/logout", "POST", {}, Cookie="learnmate_refresh=" + cookie, Authorization="Bearer " + token)
        self.assertEqual((ended[0], self.cookie(ended)["max-age"]), (200, "0"))
        refused = self.refresh(cookie, X_Session_Mode="cookie")
        self.assertEqual((refused[0], self.cookie(refused)["max-age"]), (401, "0"))

    def test_other_programs_still_get_the_token_in_the_answer(self):
        person = self.person()
        status, sent, content = self.fetch("/api/v1/auth/refresh", "POST", {"refresh_token": person["refresh"]})
        self.assertEqual(status, 200)
        self.assertIsNone(sent["Set-Cookie"])
        self.assertIn("refresh_token", json.loads(content)["data"]["tokens"])


class HeaderTests(WebTestCase):
    def test_pages_allow_only_our_own_code(self):
        for path in ("/", "/docs", "/research", "/nothing-here"):
            with self.subTest(path=path):
                _, sent, content = self.fetch(path, Accept="text/html")
                policy = dict(rule.split(" ", 1) for rule in sent["Content-Security-Policy"].split("; "))
                self.assertEqual((policy["script-src"], policy["style-src"], policy["frame-ancestors"]), ("'self'", "'self'", "'none'"))
                # The policy blocks these, so the page would look or work wrong.
                self.assertIsNone(re.search(rb"<style|\sstyle=|\son\w+=|<script(?![^>]*\bsrc=)", content))
                for name, value in headers.ALWAYS.items():
                    self.assertEqual(sent[name], value)
        self.assertEqual(self.fetch("/api/v1/health")[1]["Content-Security-Policy"], headers.API_POLICY)

    def test_https_is_required_only_when_hosted(self):
        with patch.object(headers, "settings", replace(headers.settings, environment="production")):
            self.assertIn("max-age", self.fetch("/", Host="learnmate.example")[1]["Strict-Transport-Security"])
            self.assertIsNone(self.fetch("/")[1]["Strict-Transport-Security"])

    def test_the_voice_service_is_allowed_only_when_configured(self):
        self.assertNotIn("vapi", headers.for_response(False, "")["Content-Security-Policy"])
        with patch.object(headers, "settings", replace(headers.settings, vapi_public_key="key", vapi_assistant_id="id")):
            policy = headers.for_response(False, "")["Content-Security-Policy"]
        self.assertIn("script-src 'self' https://unpkg.com/@vapi-ai/", policy)
        self.assertIn("wss://*.vapi.ai", policy)

    def test_vercel_sends_the_same_headers(self):
        rules = json.loads((ROOT / "vercel.json").read_text())["headers"]
        sent = {item["key"]: item["value"] for rule in rules if rule["source"] == "/((?!api/).*)" for item in rule["headers"]}
        self.assertEqual(sent, {**headers.ALWAYS, "Content-Security-Policy": headers.page_policy(), "Strict-Transport-Security": headers.HTTPS_ONLY})


class CachingTests(WebTestCase):
    def test_unchanged_files_are_not_sent_again(self):
        for path in ("/assets/site/site.css", "/assets/learnmate-app-icon-192.png"):
            with self.subTest(path=path):
                status, sent, content = self.fetch(path)
                self.assertEqual(status, 200)
                self.assertTrue(content)
                self.assertEqual(self.fetch(path, If_None_Match='"other", ' + sent["ETag"])[::2], (304, b""))
                self.assertEqual(self.fetch(path, If_None_Match='"other"')[0], 200)

    def test_text_is_compressed_and_video_can_be_read_in_parts(self):
        plain = self.fetch("/assets/site/site.css")
        small = self.fetch("/assets/site/site.css", Accept_Encoding="gzip, br")
        self.assertIsNone(plain[1]["Content-Encoding"])
        self.assertEqual((small[1]["Content-Encoding"], small[1]["Vary"]), ("gzip", "Accept-Encoding"))
        self.assertEqual(gzip.decompress(small[2]), plain[2])
        self.assertLess(len(small[2]), len(plain[2]) / 2)
        scene = next((ROOT / "assets" / "scenes").glob("*.mp4")).name
        status, _, content = self.fetch("/assets/scenes/" + scene, Range="bytes=0-9", Accept_Encoding="gzip")
        self.assertEqual((status, len(content)), (206, 10))

    def test_only_the_research_summary_is_public(self):
        self.assertEqual(self.fetch("/data/research-data.json")[0], 200)
        for name in ("math_k12_to_college.json", "academic_stem_tutoring_qa.json", "science_library.json", "learnmate.db", "%2e%2e/README.md"):
            self.assertEqual(self.fetch("/data/" + name)[0], 404, name)

    def test_people_get_a_page_and_programs_get_json_when_nothing_is_there(self):
        status, sent, _ = self.fetch("/nothing-here", Accept="text/html,*/*")
        self.assertEqual((status, sent["Content-Type"]), (404, pages.CONTENT_TYPES[".html"]))
        self.assertEqual(json.loads(self.fetch("/nothing-here")[2])["error"]["code"], "not_found")


class ServiceTests(WebTestCase):
    def setUp(self):
        super().setUp()
        metrics.reset()

    def test_admins_see_failing_routes_without_private_text(self):
        person, admin = self.person(), self.person(role="ADMIN")
        with patch("learnmate.services.auth.public_user", side_effect=RuntimeError("private words")):
            self.assertEqual(self.call("GET", "/auth/me", person)[0], 500)
        self.ok("POST", "/screen-errors", body={"error": "TypeError", "screen": "rooms"})
        self.ok("POST", "/screen-errors", body={"error": "Ann's private note", "screen": "/rooms/123?key=1"})
        report = self.ok("GET", "/admin/service", admin)
        self.assertEqual(report["hour"]["failing_routes"], [{"route": "/auth/me", "errors": 1}])
        self.assertEqual(report["hour"]["screen_errors"], [{"error": "TypeError", "screen": "rooms", "count": 1}, {"error": "Error", "screen": "other", "count": 1}])
        self.assertNotIn("private", json.dumps(report))
        self.assertEqual(self.call("GET", "/admin/service", person)[0], 403)

    def test_the_public_status_names_the_kind_of_problem_only(self):
        self.assertEqual(self.ok("GET", "/health/status"), {"status": "ok", "problems": []})
        for _ in range(6):
            metrics.request("/api/v1/courses", 500, 10)
            metrics.ai_call(True)
        self.assertEqual(self.ok("GET", "/health/status"), {"status": "problem", "problems": ["errors", "ai"]})

    def test_a_few_failures_or_slow_ai_answers_raise_no_alarm(self):
        now = [1_000_000.0]
        kept = Metrics(lambda: now[0])
        for _ in range(100):
            kept.request("/api/v1/courses", 200, 40)
            kept.request("/api/v1/ai/tutor/messages", 200, 30_000)
        for _ in range(2):
            kept.request("/api/v1/courses", 500, 40)
            kept.ai_call(True)
        self.assertEqual(problems(kept.summary(15), kept.summary(), 0), [])
        self.assertEqual((kept.summary()["slow_ms"], kept.summary()["timed"]), (50, 102))
        self.assertEqual(problems(kept.summary(15), kept.summary(), 3), ["storage"])
        now[0] += 3600
        self.assertEqual(kept.summary()["requests"], 0)


if __name__ == "__main__":
    unittest.main()
