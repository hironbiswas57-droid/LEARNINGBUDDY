"""Small standard-library HTTP application for the versioned LearnMate API."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import base64
import hashlib
import hmac
import json
import mimetypes
import re
import time
from typing import Any, Dict, Optional, Tuple
from urllib.parse import parse_qs, unquote, urlparse

from . import __version__
from .config import ROOT, check_startup, settings
from .db import migrate
from .ratelimit import RateLimiter, client_address, parse_networks
from .security import read_token
from .seed import seed
from .services import auth, career, curiosity, feedback, integrations, learning, maths, moderation, science, stem_guide, studio, training
from .services.errors import ServiceError
from .services.tutor import TutorService
from .services.validation import integer


API_PREFIX = "/api/v1"
STATIC = ROOT / "static"
_LIMITER = RateLimiter()
_TRUSTED_PROXIES = parse_networks(settings.trusted_proxies)
_DEFAULT_BODY_LIMIT = 256_000
_BODY_LIMITS = {API_PREFIX + "/documents": 11_000_000, API_PREFIX + "/community/files": 8_500_000}
_TUTOR = TutorService()


class APIError(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


class Handler(BaseHTTPRequestHandler):
    server_version = "LearnMate"
    sys_version = ""
    timeout = 30  # Seconds a connection may stay silent.

    def log_message(self, fmt: str, *args: Any) -> None:
        # Keep local logs concise and avoid logging user message bodies.
        print("%s - %s" % (self.address_string(), fmt % args))

    def _client(self) -> str:
        return client_address(self.client_address[0], self.headers.get("X-Forwarded-For", ""), _TRUSTED_PROXIES)

    def _limit(self, key: str, limit: int, window: float = 60) -> None:
        if not _LIMITER.allow(key, limit, window):
            raise APIError(429, "rate_limited", "Too many requests. Please try again shortly.")

    def _rate_limit(self, path: str) -> None:
        """Limit signed-in people by account, so a shared network does not share one allowance."""
        room = path.startswith(API_PREFIX + "/live-sessions/")
        limit = max(settings.request_rate_per_minute, 300) if room else settings.request_rate_per_minute
        kind = "room:" if room else "api:"
        try:
            self._limit(kind + "user:" + str(read_token(self._bearer())["sub"]), limit)
        except (ValueError, KeyError):
            self._limit(kind + "address:" + self._client(), limit)

    def _limit_sign_in(self, email: str) -> None:
        email = email.strip().lower()[:254]
        self._limit("sign-in:address:" + self._client(), 30)
        # The account-wide limit is higher, so a stranger cannot easily lock someone out.
        self._limit("sign-in:pair:" + self._client() + ":" + email, 10, 900)
        self._limit("sign-in:account:" + email, 60, 900)

    def _json(self, status: int, payload: Dict[str, Any]) -> None:
        body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "same-origin")
        self.send_header("X-Frame-Options", "DENY")
        self.end_headers()
        self.wfile.write(body)

    def _data(self, data: Any, status: int = 200, meta: Optional[Dict[str, Any]] = None) -> None:
        payload: Dict[str, Any] = {"data": data}
        if meta is not None:
            payload["meta"] = meta
        self._json(status, payload)

    def _content_length(self, maximum: int) -> int:
        if self.headers.get("Transfer-Encoding"):
            raise APIError(411, "length_required", "Send the request with a Content-Length header.")
        raw = self.headers.get("Content-Length", "0").strip()
        if not (raw.isascii() and raw.isdigit()):
            raise APIError(400, "invalid_length", "Content-Length must be a whole number.")
        length = int(raw)
        if length > maximum:
            # Read a little so most clients receive this answer instead of a dropped connection.
            self.rfile.read(min(length, _DEFAULT_BODY_LIMIT))
            raise APIError(413, "payload_too_large", "This request is too large.")
        return length

    def _body(self, path: str) -> Dict[str, Any]:
        if path in _BODY_LIMITS:
            self._user()  # Check the account before accepting a large upload.
        length = self._content_length(_BODY_LIMITS.get(path, _DEFAULT_BODY_LIMIT))
        if length == 0:
            return {}
        try:
            value = json.loads(self.rfile.read(length).decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError, RecursionError) as exc:
            raise APIError(400, "invalid_json", "Request body must be valid JSON.") from exc
        if not isinstance(value, dict):
            raise APIError(400, "invalid_body", "Request body must be a JSON object.")
        return value

    def _bearer(self) -> str:
        scheme, _, token = self.headers.get("Authorization", "").partition(" ")
        return token.strip() if scheme.lower() == "bearer" else ""

    def _user(self, roles: Tuple[str, ...] = ()) -> Dict[str, Any]:
        token = self._bearer()
        if not token:
            raise APIError(401, "unauthorized", "Sign in to continue.")
        user = auth.authenticate(token)
        # Staff keep their own learning tools, and admins can do everything moderators can.
        granted = {"ADMIN": ("ADMIN", "MODERATOR", "LEARNER"), "MODERATOR": ("MODERATOR", "LEARNER")}.get(user["role"], (user["role"],))
        if roles and not set(roles) & set(granted):
            raise APIError(403, "forbidden", "Your account does not have permission to access this resource.")
        user["timezone"] = self.headers.get("X-Timezone", "")
        return user

    def _optional_user(self) -> Optional[Dict[str, Any]]:
        if not self.headers.get("Authorization", "").strip():
            return None
        return self._user(("LEARNER",))

    def _dispatch(self, method: str) -> None:
        try:
            parsed = urlparse(self.path)
            path = unquote(parsed.path)
            if path.startswith((API_PREFIX, "/webhooks/")):
                self._rate_limit(path)
            if method == "POST" and path == "/webhooks/tally":
                raw = self.rfile.read(self._content_length(1_000_000))
                try:
                    payload = json.loads(raw.decode("utf-8"))
                except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                    raise APIError(400, "invalid_json", "Tally webhook body must be valid JSON.") from exc
                if not integrations.verify_tally_signature(raw, self.headers.get("Tally-Signature", ""), payload):
                    raise APIError(401, "invalid_signature", "Tally signature could not be verified.")
                self._data(feedback.ingest_tally(payload), 201)
                return
            if not path.startswith(API_PREFIX):
                if method == "GET":
                    self._static(path)
                    return
                raise APIError(404, "not_found", "This route does not exist.")
            query = parsed.query
            body = self._body(path) if method in ("POST", "PUT", "PATCH", "DELETE") else {}
            self._route(method, path, query, body)
        except APIError as exc:
            self._json(exc.status, {"error": {"code": exc.code, "message": exc.message}})
        except ServiceError as exc:
            self._json(exc.status, {"error": {"code": exc.code, "message": exc.message}})
        except PermissionError as exc:
            self._json(403, {"error": {"code": "forbidden", "message": str(exc)}})
        except LookupError as exc:
            message = str(exc) if type(exc) is LookupError else "The requested item was not found."
            self._json(404, {"error": {"code": "not_found", "message": message}})
        except ValueError as exc:
            self._json(400, {"error": {"code": "invalid_request", "message": str(exc)}})
        except (ConnectionError, TimeoutError):
            self.close_connection = True
        except Exception as exc:
            print("Unhandled API error: %s" % type(exc).__name__)
            self._json(500, {"error": {"code": "internal_error", "message": "Something went wrong. Please try again."}})

    def do_GET(self) -> None:
        self._dispatch("GET")

    def do_POST(self) -> None:
        self._dispatch("POST")

    def do_PUT(self) -> None:
        self._dispatch("PUT")

    def do_PATCH(self) -> None:
        self._dispatch("PATCH")

    def do_DELETE(self) -> None:
        self._dispatch("DELETE")

    def _static(self, path: str) -> None:
        if path in ("/", "/index.html"):
            target = ROOT / "index.html"
        elif path in ("/workspace", "/workspace/"):
            target = STATIC / "index.html"
        elif path == "/docs":
            target = STATIC / "docs.html"
        elif path == "/architecture":
            target = ROOT / "docs" / "architecture.md"
        elif path in ("/research", "/research/"):
            target = ROOT / "docs" / "research" / "index.html"
        elif path.startswith("/research/"):
            research_root = (ROOT / "docs" / "research").resolve()
            target = (research_root / path.removeprefix("/research/")).resolve()
            if research_root not in target.parents:
                raise APIError(404, "not_found", "File not found.")
        elif path.startswith("/data/"):
            data_root = (ROOT / "data").resolve()
            target = (data_root / path.removeprefix("/data/")).resolve()
            if data_root not in target.parents or target.suffix.lower() != ".json":
                raise APIError(404, "not_found", "File not found.")
        elif path == "/assets" or path.startswith("/assets/"):
            target = (ROOT / path.lstrip("/")).resolve()
            if ROOT.joinpath("assets").resolve() not in target.parents:
                raise APIError(404, "not_found", "File not found.")
        else:
            target = (STATIC / path.lstrip("/")).resolve()
            if STATIC.resolve() not in target.parents:
                raise APIError(404, "not_found", "File not found.")
        if not target.is_file():
            raise APIError(404, "not_found", "File not found.")
        content = target.read_bytes()
        self.send_response(200)
        if target.suffix == ".md":
            content_type = "text/markdown; charset=utf-8"
        elif target.suffix == ".webmanifest":
            content_type = "application/manifest+json; charset=utf-8"
        else:
            content_type = mimetypes.guess_type(str(target))[0] or "application/octet-stream"
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "same-origin")
        self.send_header("Content-Security-Policy", "default-src 'self'; img-src 'self' data: blob:; media-src 'self' blob:; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; script-src 'self' 'unsafe-inline' https://unpkg.com; connect-src 'self' https://*.vapi.ai wss://*.vapi.ai; font-src 'self' data: https://fonts.gstatic.com")
        self.end_headers()
        self.wfile.write(content)

    def _safety_route(self, method: str, path: str, query: str, body: Dict[str, Any]) -> bool:
        """Reports, blocks, notices, and staff tools. Returns False for any other path."""
        route = path.removeprefix(API_PREFIX)
        params = parse_qs(query)
        item = re.fullmatch(r"/(blocks|notices|moderation/reports|admin/answers)/([A-Za-z0-9-]+)(?:/(read|actions|verification))?", route)
        key = (method, route) if not item else (method, item.group(1) + "/*" + ("/" + item.group(3) if item.group(3) else ""))
        target = item.group(2) if item else ""
        if key == ("POST", "/auth/age-group"):
            self._data(auth.confirm_age(self._user(), str(body.get("age_bracket", ""))))
        elif key == ("POST", "/reports"):
            self._data(moderation.report(self._user(), body), 201)
        elif key == ("GET", "/blocks"):
            self._data(moderation.blocks(self._user()))
        elif key == ("POST", "/blocks"):
            self._data(moderation.block(self._user(), str(body.get("user_id", ""))), 201)
        elif key == ("DELETE", "blocks/*"):
            self._data(moderation.unblock(self._user(), target))
        elif key == ("GET", "/notices"):
            self._data(moderation.notices(self._user()))
        elif key == ("POST", "notices/*/read"):
            self._data(moderation.read_notice(self._user(), target))
        elif key == ("GET", "/moderation/reports"):
            self._user(("MODERATOR",))
            self._data(moderation.queue(params.get("status", ["open"])[0]))
        elif key == ("POST", "moderation/reports/*/actions"):
            self._data(moderation.act(self._user(("MODERATOR",)), target, str(body.get("action", "")), str(body.get("note", ""))))
        elif key == ("GET", "/moderation/audit-log"):
            self._user(("MODERATOR",))
            self._data(moderation.audit_log())
        elif key == ("POST", "/admin/roles"):
            self._data(moderation.set_role(self._user(("ADMIN",)), str(body.get("email", "")), str(body.get("role", "")).upper()))
        elif key == ("PATCH", "admin/answers/*/verification"):
            self._data(studio.set_answer_verification(self._user(("ADMIN",)), target, str(body.get("status", ""))))
        else:
            return False
        return True

    def _route(self, method: str, path: str, query: str, body: Dict[str, Any]) -> None:
        if self._safety_route(method, path, query, body):
            return
        if method == "GET" and path == API_PREFIX + "/integrations/public-config":
            self._data(integrations.public_config())
            return
        if method == "GET" and path == API_PREFIX + "/career/simulations":
            user = self._optional_user()
            self._data(career.simulations(user["id"] if user else None))
            return
        match = re.fullmatch(re.escape(API_PREFIX) + r"/career/simulations/([A-Za-z0-9-]+)/attempts", path)
        if method == "POST" and match:
            self._data(career.submit(self._optional_user(), match.group(1), body), 201)
            return
        if method == "GET" and path == API_PREFIX + "/career/portfolio":
            user = self._user(("LEARNER",))
            self._data(career.portfolio(user["id"]))
            return
        match = re.fullmatch(re.escape(API_PREFIX) + r"/career/credentials/([A-Za-z0-9-]+)", path)
        if method == "GET" and match:
            user = self._user(("LEARNER",))
            self._data(career.credential(user["id"], match.group(1)))
            return
        if method == "POST" and path == API_PREFIX + "/feedback":
            user = self._optional_user()
            self._data(feedback.submit(user, body), 201)
            return
        if method == "GET" and path == API_PREFIX + "/admin/feedback":
            self._user(("ADMIN",))
            self._data(feedback.queue())
            return
        match = re.fullmatch(re.escape(API_PREFIX) + r"/admin/feedback/([A-Za-z0-9-]+)", path)
        if method == "PATCH" and match:
            self._user(("ADMIN",))
            self._data(feedback.update_status(match.group(1), str(body.get("status", ""))))
            return
        if method == "GET" and path == API_PREFIX + "/health":
            self._data({"status": "ok", "version": __version__})
            return
        if method == "POST" and path == API_PREFIX + "/auth/register":
            self._limit("register:address:" + self._client(), 20, 3600)
            self._data(auth.register(body), 201)
            return
        if method == "POST" and path == API_PREFIX + "/auth/login":
            self._limit_sign_in(str(body.get("email", "")))
            self._data(auth.login(str(body.get("email", "")), str(body.get("password", ""))))
            return
        if method == "POST" and path == API_PREFIX + "/auth/refresh":
            self._data(auth.refresh(str(body.get("refresh_token", ""))))
            return
        if method == "POST" and path == API_PREFIX + "/auth/logout":
            user = self._user()
            auth.logout(user)
            self._data({"signed_out": True})
            return
        if method == "GET" and path == API_PREFIX + "/auth/me":
            user = self._user()
            self._data(auth.public_user(user))
            return
        if method == "GET" and path == API_PREFIX + "/learners/me":
            user = self._user(("LEARNER",))
            self._data(learning.profile_for(user["id"], user["timezone"]))
            return
        if path == API_PREFIX + "/learners/me" and method == "PATCH":
            user = self._user(("LEARNER",))
            self._data(learning.update_profile(user["id"], body))
            return
        if method == "GET" and path == API_PREFIX + "/analytics/overview":
            user = self._user(("LEARNER",))
            self._data(learning.overview(user))
            return
        if method == "GET" and path == API_PREFIX + "/courses":
            user = self._user()
            courses = learning.courses_for(user)
            self._data(courses, meta={"count": len(courses)})
            return
        match = re.fullmatch(re.escape(API_PREFIX) + r"/courses/([A-Za-z0-9-]+)/enroll", path)
        if method == "POST" and match:
            user = self._user(("LEARNER",))
            self._data(learning.enroll(user, match.group(1)), 201)
            return
        match = re.fullmatch(re.escape(API_PREFIX) + r"/courses/([A-Za-z0-9-]+)/lessons", path)
        if method == "GET" and match:
            user = self._user(("LEARNER",))
            self._data(learning.lessons_for(match.group(1), user["id"]))
            return
        match = re.fullmatch(re.escape(API_PREFIX) + r"/courses/([A-Za-z0-9-]+)/certificate", path)
        if method == "GET" and match:
            user = self._user(("LEARNER",))
            self._data(learning.course_certificate(user["id"], match.group(1)))
            return
        match = re.fullmatch(re.escape(API_PREFIX) + r"/lessons/([A-Za-z0-9-]+)/complete", path)
        if method == "POST" and match:
            user = self._user(("LEARNER",))
            self._data(learning.complete_lesson(user["id"], match.group(1)))
            return
        if path == API_PREFIX + "/goals":
            user = self._user(("LEARNER",))
            if method == "GET":
                self._data(learning.goals_for(user["id"]))
            elif method == "POST":
                self._data(learning.create_goal(user["id"], body, user["timezone"]), 201)
            else:
                raise APIError(405, "method_not_allowed", "This method is not supported for goals.")
            return
        match = re.fullmatch(re.escape(API_PREFIX) + r"/goals/([A-Za-z0-9-]+)", path)
        if method == "PATCH" and match:
            user = self._user(("LEARNER",))
            if not isinstance(body.get("completed"), bool):
                raise APIError(400, "invalid_request", "completed must be true or false.")
            self._data(learning.update_goal(user["id"], match.group(1), body["completed"]))
            return
        if method == "POST" and path == API_PREFIX + "/focus/sessions":
            user = self._user(("LEARNER",))
            self._data(learning.start_focus(user["id"], body), 201)
            return
        match = re.fullmatch(re.escape(API_PREFIX) + r"/focus/sessions/([A-Za-z0-9-]+)", path)
        if method == "PATCH" and match:
            user = self._user(("LEARNER",))
            self._data(learning.update_focus(user["id"], match.group(1), str(body.get("state", "completed")), user["timezone"]))
            return
        if method == "POST" and path == API_PREFIX + "/ai/tutor/messages":
            user = self._user(("LEARNER",))
            self._data(_TUTOR.reply(user, str(body.get("message", "")), str(body.get("conversation_id") or "") or None, str(body.get("subject", "")), use_my_documents=body.get("use_my_documents") is True), 201)
            return
        match = re.fullmatch(re.escape(API_PREFIX) + r"/ai/tutor/messages/([A-Za-z0-9-]+)/subject-feedback", path)
        if method == "POST" and match:
            user = self._user(("LEARNER",))
            self._data(training.record_plan_feedback(user, match.group(1), body.get("helpful"), str(body.get("note", ""))))
            return
        match = re.fullmatch(re.escape(API_PREFIX) + r"/ai/tutor/messages/([A-Za-z0-9-]+)/quality-feedback", path)
        if method == "POST" and match:
            user = self._user(("LEARNER",))
            self._data(stem_guide.record_feedback(user, match.group(1), str(body.get("issue", ""))))
            return
        if path == API_PREFIX + "/ai/training/contributions":
            user = self._user(("LEARNER",))
            if method == "GET":
                self._data(training.own_contributions(user))
            else:
                raise APIError(405, "method_not_allowed", "Use GET to list your own refinement contributions.")
            return
        match = re.fullmatch(re.escape(API_PREFIX) + r"/ai/training/contributions/([A-Za-z0-9-]+)", path)
        if method == "DELETE" and match:
            user = self._user(("LEARNER",))
            self._data(training.revoke(user, match.group(1)))
            return
        if path == API_PREFIX + "/admin/ai-training/contributions" and method == "GET":
            self._user(("ADMIN",))
            self._data(training.review_queue())
            return
        match = re.fullmatch(re.escape(API_PREFIX) + r"/admin/ai-training/contributions/([A-Za-z0-9-]+)", path)
        if match and method in ("GET", "PATCH"):
            reviewer = self._user(("ADMIN",))
            if method == "GET":
                self._data(training.review_detail(match.group(1)))
            else:
                self._data(training.review_contribution(reviewer, match.group(1), str(body.get("decision", "")), str(body.get("note", ""))))
            return
        if path == API_PREFIX + "/admin/ai-training/examples" and method == "GET":
            self._user(("ADMIN",))
            self._data(training.example_queue())
            return
        match = re.fullmatch(re.escape(API_PREFIX) + r"/admin/ai-training/examples/([A-Za-z0-9-]+)", path)
        if method == "PATCH" and match:
            reviewer = self._user(("ADMIN",))
            self._data(training.review_example(reviewer, match.group(1), str(body.get("decision", "")), str(body.get("note", ""))))
            return
        if method == "GET" and path == API_PREFIX + "/admin/ai-training/export":
            self._user(("ADMIN",))
            self._data(training.export_approved_examples())
            return
        if method == "GET" and path == API_PREFIX + "/admin/ai-training/subject-feedback":
            self._user(("ADMIN",))
            self._data(training.subject_feedback_queue())
            return
        match = re.fullmatch(re.escape(API_PREFIX) + r"/ai/tutor/conversations/([A-Za-z0-9-]+)/retrievals", path)
        if method == "GET" and match:
            user = self._user(("LEARNER",))
            self._data(science.retrieval_history(user, match.group(1)))
            return
        if method == "GET" and path == API_PREFIX + "/learning/resources":
            params = parse_qs(query)
            self._data(science.resources(params.get("q", [""])[0], params.get("subject", [""])[0], integer(params.get("limit", ["40"])[0], "limit", 1, 100, clamp=True)))
            return
        if method == "GET" and path == API_PREFIX + "/learning/dataset-status":
            self._data(science.dataset_status() + [maths.status(), stem_guide.status()])
            return
        if method == "GET" and path == API_PREFIX + "/learning/illustrations":
            params = parse_qs(query)
            self._data(science.illustration_gallery(params.get("q", [""])[0], params.get("subject", [""])[0], integer(params.get("limit", ["36"])[0], "limit", 1, 100, clamp=True)))
            return
        match = re.fullmatch(re.escape(API_PREFIX) + r"/learning/resources/([A-Za-z0-9-]+)", path)
        if method == "GET" and match:
            self._data(science.resource(match.group(1)))
            return
        if method == "POST" and path == API_PREFIX + "/learning/illustrations/generate":
            user = self._optional_user()
            self._data(science.illustration(user, str(body.get("title", "")), str(body.get("notes", "")), str(body.get("material_id", ""))), 201)
            return
        if method == "GET" and path == API_PREFIX + "/curation/answers":
            user = self._optional_user()
            params = parse_qs(query)
            self._data(studio.answers(user, params.get("q", [""])[0], params.get("subject", [""])[0]))
            return
        match = re.fullmatch(re.escape(API_PREFIX) + r"/curation/answers/([A-Za-z0-9-]+)/feedback", path)
        if method == "POST" and match:
            user = self._user(("LEARNER",))
            self._data(studio.vote_answer(user, match.group(1), integer(body.get("vote"), "Vote", -1, 1), str(body.get("note", ""))), 201)
            return
        if method == "GET" and path == API_PREFIX + "/learning/guides":
            self._data(studio.guides())
            return
        if method == "GET" and path == API_PREFIX + "/learning/labs":
            self._data(studio.labs())
            return
        match = re.fullmatch(re.escape(API_PREFIX) + r"/learning/labs/([A-Za-z0-9-]+)/runs", path)
        if method == "POST" and match:
            user = self._user(("LEARNER",))
            self._data(studio.save_lab_run(user, match.group(1), body), 201)
            return
        if path == API_PREFIX + "/documents":
            user = self._user(("LEARNER",))
            if method == "GET":
                self._data(studio.documents(user))
            elif method == "POST":
                self._data(studio.save_document(user, body), 201)
            else:
                raise APIError(405, "method_not_allowed", "This method is not supported for documents.")
            return
        match = re.fullmatch(re.escape(API_PREFIX) + r"/documents/([A-Za-z0-9-]+)/responses", path)
        if match:
            user = self._user(("LEARNER",))
            if method == "POST":
                self._data(studio.save_document_response(user, match.group(1), body), 201)
            else:
                raise APIError(405, "method_not_allowed", "This method is not supported for document responses.")
            return
        match = re.fullmatch(re.escape(API_PREFIX) + r"/documents/([A-Za-z0-9-]+)/insights", path)
        if method == "GET" and match:
            user = self._user(("LEARNER",))
            self._data(studio.document_insights(user, match.group(1)))
            return
        if path == API_PREFIX + "/learning/artifacts":
            user = self._user(("LEARNER",))
            if method == "GET":
                self._data(studio.artifacts(user))
            elif method == "POST":
                self._data(studio.create_artifact(user, body), 201)
            else:
                raise APIError(405, "method_not_allowed", "This method is not supported for study artifacts.")
            return
        if method == "GET" and path == API_PREFIX + "/learning/quizzes":
            user = self._optional_user()
            self._data(studio.quizzes(user))
            return
        if method == "POST" and path == API_PREFIX + "/learning/quizzes/generate":
            user = self._user(("LEARNER",))
            self._data(studio.generate_quiz(user, body), 201)
            return
        match = re.fullmatch(re.escape(API_PREFIX) + r"/learning/quizzes/([A-Za-z0-9-]+)/questions", path)
        if method == "GET" and match:
            user = self._optional_user()
            self._data(studio.quiz_questions(user, match.group(1)))
            return
        match = re.fullmatch(re.escape(API_PREFIX) + r"/learning/quizzes/([A-Za-z0-9-]+)/attempts", path)
        if method == "POST" and match:
            user = self._optional_user()
            self._data(studio.submit_quiz(user, match.group(1), body.get("responses", {})), 201)
            return
        if method == "GET" and path == API_PREFIX + "/communities":
            user = self._optional_user()
            self._data(studio.communities(user))
            return
        if method == "GET" and path == API_PREFIX + "/community/devices":
            user = self._user(("LEARNER",))
            self._data(studio.community_devices(user))
            return
        if method == "POST" and path == API_PREFIX + "/community/devices":
            user = self._user(("LEARNER",))
            self._data(studio.register_community_device(user, body), 201)
            return
        match = re.fullmatch(re.escape(API_PREFIX) + r"/community/devices/([A-Za-z0-9-]+)", path)
        if method == "DELETE" and match:
            user = self._user(("LEARNER",))
            self._data(studio.revoke_community_device(user, match.group(1)))
            return
        if path == API_PREFIX + "/community/profile" and method in ("GET", "PATCH"):
            user = self._user(("LEARNER",))
            if method == "GET":
                self._data(studio.community_profile(user, user["id"]))
            else:
                self._data(studio.update_community_profile(user, str(body.get("bio", ""))))
            return
        match = re.fullmatch(re.escape(API_PREFIX) + r"/community/profiles/([A-Za-z0-9-]+)", path)
        if method == "GET" and match:
            user = self._user(("LEARNER",))
            self._data(studio.community_profile(user, match.group(1)))
            return
        if method == "POST" and path == API_PREFIX + "/community/files":
            user = self._user(("LEARNER",))
            self._data(studio.upload_community_file(user, body), 201)
            return
        match = re.fullmatch(re.escape(API_PREFIX) + r"/community/files/([A-Za-z0-9-]+)", path)
        if method == "GET" and match:
            user = self._user(("LEARNER",))
            self._data(studio.community_file(user, match.group(1)))
            return
        match = re.fullmatch(re.escape(API_PREFIX) + r"/communities/([A-Za-z0-9-]+)/members", path)
        if method == "GET" and match:
            user = self._user(("LEARNER",))
            self._data(studio.community_members(user, match.group(1)))
            return
        match = re.fullmatch(re.escape(API_PREFIX) + r"/communities/([A-Za-z0-9-]+)/members/([A-Za-z0-9-]+)/follow", path)
        if method == "POST" and match:
            user = self._user(("LEARNER",))
            follow = body.get("follow", True)
            if not isinstance(follow, bool):
                raise APIError(400, "invalid_request", "follow must be true or false.")
            self._data(studio.follow_community_member(user, match.group(1), match.group(2), follow))
            return
        match = re.fullmatch(re.escape(API_PREFIX) + r"/communities/([A-Za-z0-9-]+)/chat", path)
        if match:
            user = self._user(("LEARNER",))
            if method == "GET":
                self._data(studio.community_chat(user, match.group(1)))
            elif method == "POST":
                self._data(studio.community_chat(user, match.group(1), body), 201)
            else:
                raise APIError(405, "method_not_allowed", "This method is not supported for community chat.")
            return
        match = re.fullmatch(re.escape(API_PREFIX) + r"/communities/([A-Za-z0-9-]+)/direct-messages/([A-Za-z0-9-]+)", path)
        if match:
            user = self._user(("LEARNER",))
            community_id, peer_id = match.groups()
            community_id = parse_qs(query).get("community_id", [community_id])[0]
            if method == "GET":
                self._data(studio.direct_messages(user, peer_id, community_id))
            elif method == "POST":
                self._data(studio.direct_messages(user, peer_id, community_id, body), 201)
            else:
                raise APIError(405, "method_not_allowed", "This method is not supported for direct messages.")
            return
        match = re.fullmatch(re.escape(API_PREFIX) + r"/communities/([A-Za-z0-9-]+)/join", path)
        if method == "POST" and match:
            user = self._user(("LEARNER",))
            self._data(studio.join_community(user, match.group(1)), 201)
            return
        match = re.fullmatch(re.escape(API_PREFIX) + r"/communities/([A-Za-z0-9-]+)/discussions", path)
        if match:
            user = self._user(("LEARNER",))
            if method == "GET":
                self._data(studio.discussions(user, match.group(1)))
            elif method == "POST":
                self._data(studio.create_discussion(user, match.group(1), body), 201)
            else:
                raise APIError(405, "method_not_allowed", "This method is not supported for discussions.")
            return
        match = re.fullmatch(re.escape(API_PREFIX) + r"/communities/([A-Za-z0-9-]+)/discussions/([A-Za-z0-9-]+)", path)
        if method == "PATCH" and match:
            user = self._user(("LEARNER",))
            self._data(studio.edit_discussion(user, match.group(2), body))
            return
        match = re.fullmatch(re.escape(API_PREFIX) + r"/community/posts/([A-Za-z0-9-]+)/(comments|likes|reposts)", path)
        if match:
            user = self._user(("LEARNER",))
            post_id, action = match.groups()
            if action == "comments":
                if method == "GET":
                    self._data(studio.community_post_comments(user, post_id))
                elif method == "POST":
                    self._data(studio.community_post_comments(user, post_id, body), 201)
                else:
                    raise APIError(405, "method_not_allowed", "This method is not supported for post comments.")
            elif action == "likes" and method == "POST":
                liked = body.get("liked", True)
                if not isinstance(liked, bool):
                    raise APIError(400, "invalid_request", "liked must be true or false.")
                self._data(studio.react_to_community_post(user, post_id, liked))
            elif action == "reposts" and method == "POST":
                self._data(studio.repost_community_post(user, post_id, body), 201)
            else:
                raise APIError(405, "method_not_allowed", "This method is not supported for this post action.")
            return
        if path == API_PREFIX + "/live-sessions":
            user = self._user(("LEARNER",)) if method == "POST" else self._optional_user()
            if method == "GET":
                self._data(studio.live_sessions(user))
            elif method == "POST":
                self._data(studio.create_live_session(user, body), 201)
            else:
                raise APIError(405, "method_not_allowed", "This method is not supported for live sessions.")
            return
        if method == "GET" and path == API_PREFIX + "/live-sessions/ice-config":
            user = self._user(("LEARNER",))
            ice_servers = [{"urls": ["stun:stun.l.google.com:19302"]}]
            if settings.webrtc_turn_url and settings.webrtc_turn_shared_secret:
                expires = int(time.time()) + 3600
                username = "%s:%s" % (expires, user["id"])
                credential = base64.b64encode(hmac.new(settings.webrtc_turn_shared_secret.encode("utf-8"), username.encode("utf-8"), hashlib.sha1).digest()).decode("ascii")
                ice_servers.append({"urls": [settings.webrtc_turn_url], "username": username, "credential": credential})
            self._data({"ice_servers": ice_servers, "turn_configured": len(ice_servers) > 1})
            return
        match = re.fullmatch(re.escape(API_PREFIX) + r"/live-sessions/([A-Za-z0-9-]+)/participants/([A-Za-z0-9-]+)/decision", path)
        if method == "POST" and match:
            user = self._user(("LEARNER",))
            self._data(studio.session_decide(user, match.group(1), match.group(2), str(body.get("decision", ""))))
            return
        match = re.fullmatch(re.escape(API_PREFIX) + r"/live-sessions/([A-Za-z0-9-]+)/(enter|leave|end|consent|room-state|signals|notes|transcripts)", path)
        if match:
            user = self._user(("LEARNER",))
            session_id, action = match.groups()
            if action == "enter" and method == "POST":
                self._data(studio.session_join_accepted(user, session_id))
            elif action == "leave" and method == "POST":
                self._data(studio.session_leave(user, session_id))
            elif action == "end" and method == "POST":
                self._data(studio.end_live_session(user, session_id))
            elif action == "consent" and method == "POST":
                if not isinstance(body.get("granted"), bool):
                    raise APIError(400, "invalid_request", "granted must be true or false.")
                self._data(studio.session_consent(user, session_id, body["granted"]))
            elif action == "room-state" and method == "GET":
                after_id = integer(parse_qs(query).get("after", ["0"])[0], "after", 0, 2**53)
                self._data(studio.session_room_state(user, session_id, after_id))
            elif action == "signals" and method == "POST":
                self._data(studio.session_signal(user, session_id, body), 201)
            elif action == "notes" and method == "GET":
                self._data(studio.session_notes(user, session_id))
            elif action == "notes" and method == "PUT":
                self._data(studio.session_notes(user, session_id, str(body.get("notes", ""))))
            elif action == "transcripts" and method == "POST":
                self._data(studio.session_transcript(user, session_id, body), 201)
            else:
                raise APIError(405, "method_not_allowed", "This method is not supported for this live-room resource.")
            return
        match = re.fullmatch(re.escape(API_PREFIX) + r"/live-sessions/([A-Za-z0-9-]+)/join", path)
        if method == "POST" and match:
            user = self._user(("LEARNER",))
            self._data(studio.join_live_session(user, match.group(1)), 201)
            return
        if method == "GET" and path == API_PREFIX + "/curiosity/articles":
            if self.headers.get("Authorization", "").lower().startswith("bearer "):
                user = self._user(("LEARNER",))
                self._data(curiosity.get_articles(user))
            else:
                self._data({"articles": curiosity.get_public_articles(), "recommendations_enabled": False, "recommended_topics": []})
            return
        if method == "GET" and path == API_PREFIX + "/curiosity/preferences":
            user = self._user(("LEARNER",))
            self._data(curiosity.preferences(user))
            return
        if method == "PATCH" and path == API_PREFIX + "/curiosity/preferences":
            user = self._user(("LEARNER",))
            if not isinstance(body.get("recommendations_enabled"), bool):
                raise APIError(400, "invalid_request", "recommendations_enabled must be true or false.")
            self._data(curiosity.preferences(user, body["recommendations_enabled"]))
            return
        if method == "POST" and path == API_PREFIX + "/curiosity/questions":
            user = self._user(("LEARNER",))
            self._data(curiosity.ask(user, body, _TUTOR), 201)
            return
        if method == "POST" and path == API_PREFIX + "/curiosity/untangle":
            user = self._user(("LEARNER",))
            self._data(curiosity.untangle(user, body, _TUTOR), 201)
            return
        if method == "GET" and path == API_PREFIX + "/curiosity/questions":
            user = self._user(("LEARNER",))
            self._data(curiosity.history(user))
            return
        match = re.fullmatch(re.escape(API_PREFIX) + r"/curiosity/questions/([A-Za-z0-9-]+)/feedback", path)
        if method == "POST" and match:
            user = self._user(("LEARNER",))
            if not isinstance(body.get("helpful"), bool):
                raise APIError(400, "invalid_request", "helpful must be true or false.")
            self._data(curiosity.feedback(user, match.group(1), body["helpful"]))
            return
        match = re.fullmatch(re.escape(API_PREFIX) + r"/curiosity/articles/([A-Za-z0-9-]+)/events", path)
        if method == "POST" and match:
            user = self._user(("LEARNER",))
            self._data(curiosity.article_event(user, match.group(1), str(body.get("event", ""))), 201)
            return
        if method == "GET" and path == API_PREFIX + "/communities/rooms":
            if self.headers.get("Authorization", "").lower().startswith("bearer "):
                user = self._user(("LEARNER",))
                self._data(curiosity.rooms(user))
            else:
                self._data(curiosity.rooms())
            return
        match = re.fullmatch(re.escape(API_PREFIX) + r"/communities/rooms/([A-Za-z0-9-]+)/messages", path)
        if match:
            user = self._user(("LEARNER",))
            if method == "GET":
                limit = integer(parse_qs(query).get("limit", ["60"])[0], "limit", 1, 100, clamp=True)
                self._data(curiosity.messages(user, match.group(1), limit))
            elif method == "POST":
                self._data(curiosity.post_message(user, match.group(1), str(body.get("body", ""))), 201)
            else:
                raise APIError(405, "method_not_allowed", "This method is not supported for room messages.")
            return
        match = re.fullmatch(re.escape(API_PREFIX) + r"/communities/messages/([A-Za-z0-9-]+)/report", path)
        if method == "POST" and match:
            user = self._user(("LEARNER",))
            self._data(curiosity.report_message(user, match.group(1), str(body.get("reason", ""))), 201)
            return
        raise APIError(404, "not_found", "This API route does not exist.")


def create_app() -> None:
    check_startup(settings)
    migrate()
    moderation.bootstrap_admin()
    seed()
    curiosity.seed_catalog()
    studio.seed_catalog()
    science.seed_library()
    maths.seed_library()
    stem_guide.seed_library()


def serve() -> None:
    create_app()
    server = ThreadingHTTPServer((settings.host, settings.port), Handler)
    print("LearnMate AI listening on http://%s:%s" % (settings.host, settings.port))
    print("API documentation: http://%s:%s/docs" % (settings.host, settings.port))
    server.serve_forever()
