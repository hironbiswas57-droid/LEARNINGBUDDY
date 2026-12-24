"""Runs the real HTTP server against a temporary database."""

import json
import socket
import tempfile
import threading
import time
import unittest
import uuid
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import uvicorn

from learnmate import app
from learnmate.api import core
from learnmate.config import settings
from learnmate.db import db, migrate
from learnmate.seed import seed
from learnmate.security import read_token
from learnmate.services import auth, catalog, curiosity


class LiveServer:
    """Runs the application on a free port in a background thread."""

    def __init__(self):
        core.limiter.clear()  # Every server starts with a full request allowance.
        self.socket = socket.create_server(("127.0.0.1", 0))
        self.address = self.socket.getsockname()[:2]
        self.server = uvicorn.Server(uvicorn.Config(app.build_app(), http="h11", access_log=False, log_config=None, proxy_headers=False, timeout_graceful_shutdown=1))
        self.thread = threading.Thread(target=self.server.run, kwargs={"sockets": [self.socket]}, daemon=True)
        self.thread.start()
        while not self.server.started and self.thread.is_alive():
            time.sleep(0.01)

    def stop(self):
        self.server.should_exit = True
        self.thread.join(timeout=5)
        self.socket.close()


def make_pdf(text):
    """Build a small valid PDF with one page of text."""
    page = b"BT /F1 12 Tf 72 700 Td (%s) Tj ET" % text.encode("ascii")
    objects = [b"<</Type/Catalog/Pages 2 0 R>>", b"<</Type/Pages/Kids[3 0 R]/Count 1>>", b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 612 792]/Contents 4 0 R/Resources<</Font<</F1 5 0 R>>>>>>",
               b"<</Length %d>>stream\n%s\nendstream" % (len(page), page), b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>"]
    content, offsets = b"%PDF-1.4\n", []
    for number, item in enumerate(objects, 1):
        offsets.append(len(content))
        content += b"%d 0 obj%s endobj\n" % (number, item)
    start = len(content)
    content += b"xref\n0 6\n0000000000 65535 f \n" + b"".join(b"%010d 00000 n \n" % offset for offset in offsets)
    return content + b"trailer<</Root 1 0 R/Size 6>>\nstartxref\n%d\n%%%%EOF\n" % start


class ApiTestCase(unittest.TestCase):
    """Each class gets its own database and server. Test methods create their own people."""

    overrides = {}

    @classmethod
    def setUpClass(cls):
        cls._directory = tempfile.TemporaryDirectory()
        values = {"database_path": str(Path(cls._directory.name) / "test.db"), "jwt_secret": "test-only-secret", "llm_provider": "mock", "llm_api_key": "", **cls.overrides}
        cls._original = {key: getattr(settings, key) for key in values}
        for key, value in values.items():
            object.__setattr__(settings, key, value)
        migrate()
        seed()
        curiosity.seed_catalog()
        catalog.seed_catalog()
        cls.server = LiveServer()
        cls.base = "http://127.0.0.1:%d" % cls.server.address[1]

    @classmethod
    def tearDownClass(cls):
        cls.server.stop()
        for key, value in cls._original.items():
            object.__setattr__(settings, key, value)
        cls._directory.cleanup()

    def setUp(self):
        core.limiter.clear()

    def person(self, name="Learner", age="adult", role="LEARNER", confirmed=True):
        """Create an account and session directly, skipping the slow password hash."""
        user = {"id": str(uuid.uuid4()), "role": role}
        session_id = str(uuid.uuid4())
        tokens = auth._session_tokens(user, session_id)
        with db() as connection:
            connection.execute("INSERT INTO users(id,email,password_hash,display_name,role,age_bracket,age_confirmed) VALUES(?,?,?,?,?,?,?)", (user["id"], user["id"] + "@example.test", "unusable", name, role, age, int(confirmed)))
            connection.execute("INSERT INTO learner_profiles(user_id) VALUES(?)", (user["id"],))
            connection.execute("INSERT INTO sessions(id,user_id,refresh_hash,expires_at) VALUES(?,?,?,?)", (session_id, user["id"], auth._refresh_digest(tokens["refresh_token"]), read_token(tokens["refresh_token"])["exp"]))
        return {"id": user["id"], "name": name, "token": tokens["access_token"], "refresh": tokens["refresh_token"], "email": user["id"] + "@example.test"}

    def raw(self, method, path, body=None, headers=None):
        request = Request(self.base + path, data=body, headers=headers or {}, method=method)
        try:
            with urlopen(request, timeout=15) as response:
                return response.status, response.read()
        except HTTPError as error:
            with error:
                return error.code, error.read()

    def call(self, method, path, person=None, body=None, headers=None):
        """Return (status, data) on success or (status, error code) on failure."""
        sent = {"Content-Type": "application/json", **(headers or {})}
        if person:
            sent["Authorization"] = "Bearer " + person["token"]
        data = json.dumps(body if body is not None else {}).encode() if method != "GET" else None
        status, content = self.raw(method, "/api/v1" + path, data, sent)
        payload = json.loads(content)
        return status, payload["data"] if "data" in payload else payload["error"]["code"]

    def upload(self, path, person, fields, content):
        """Send a file as a form. Returns the same pair as call()."""
        mark = uuid.uuid4().hex
        parts = [(name, item) for name, value in fields.items() for item in (value if isinstance(value, list) else [value])]
        body = b"".join(b'--%s\r\nContent-Disposition: form-data; name="%s"\r\n\r\n%s\r\n' % (mark.encode(), name.encode(), str(value).encode()) for name, value in parts)
        body += b'--%s\r\nContent-Disposition: form-data; name="file"; filename="upload"\r\n\r\n%s\r\n--%s--\r\n' % (mark.encode(), content, mark.encode())
        headers = {"Content-Type": "multipart/form-data; boundary=" + mark}
        if person:
            headers["Authorization"] = "Bearer " + person["token"]
        status, answer = self.raw("POST", "/api/v1" + path, body, headers)
        payload = json.loads(answer)
        return status, payload["data"] if "data" in payload else payload["error"]["code"]

    def ok(self, method, path, person=None, body=None, headers=None):
        status, data = self.call(method, path, person, body, headers)
        self.assertIn(status, (200, 201), "%s %s returned %s" % (method, path, data))
        return data

    def join(self, community, *people):
        for person in people:
            self.ok("POST", "/communities/%s/join" % community, person)

    def room(self, host, *guests, capacity=6):
        """Create a live room with everyone inside."""
        starts = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        room = self.ok("POST", "/live-sessions", host, {"title": "Room", "starts_at": starts, "capacity": capacity})
        path = "/live-sessions/" + room["id"]
        self.ok("POST", path + "/enter", host)
        for guest in guests:
            self.ok("POST", path + "/join", guest)
            self.ok("POST", path + "/participants/%s/decision" % guest["id"], host, {"decision": "accept"})
            self.ok("POST", path + "/enter", guest)
        return path
