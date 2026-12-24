"""Authentication and signed-token regression tests."""

import base64
import hashlib
import tempfile
import unittest
from contextlib import ExitStack
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from learnmate.config import settings
from learnmate.db import db, migrate
from learnmate.services import auth
from learnmate.security import password_matches, read_token


class AuthenticationTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        test_settings = replace(
            settings,
            database_path=str(Path(self.temp_dir.name) / "learnmate-test.db"),
            jwt_secret="test-only-secret",
        )
        self.patches = ExitStack()
        self.patches.enter_context(patch("learnmate.db.settings", test_settings))
        self.patches.enter_context(patch("learnmate.services.auth.settings", test_settings))
        self.patches.enter_context(patch("learnmate.security.settings", test_settings))
        migrate()

    def tearDown(self):
        self.patches.close()
        self.temp_dir.cleanup()

    def test_registration_login_refresh_and_logout(self):
        registered = auth.register({
            "email": "learner@example.test",
            "display_name": "Test Learner",
            "password": "correct horse battery",
            "age_bracket": "adult",
        })
        self.assertEqual(registered["user"]["email"], "learner@example.test")
        self.assertTrue(auth.authenticate(registered["tokens"]["access_token"]))

        login = auth.login("learner@example.test", "correct horse battery")
        refreshed = auth.refresh(login["tokens"]["refresh_token"])
        self.assertNotEqual(
            login["tokens"]["refresh_token"],
            refreshed["tokens"]["refresh_token"],
        )
        self.assertTrue(auth.authenticate(refreshed["tokens"]["access_token"]))
        with self.assertRaises(auth.AuthError):
            auth.refresh(login["tokens"]["refresh_token"])

        user = auth.authenticate(refreshed["tokens"]["access_token"])
        auth.logout(user)
        with self.assertRaises(auth.AuthError):
            auth.authenticate(refreshed["tokens"]["access_token"])

    def test_existing_password_hash_format_remains_valid(self):
        password = "correct horse battery"
        salt = bytes(range(16))
        digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 240000)
        salt_text = base64.urlsafe_b64encode(salt).rstrip(b"=").decode("ascii")
        digest_text = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
        legacy_hash = "pbkdf2_sha256$240000$" + salt_text + digest_text

        self.assertTrue(password_matches(password, legacy_hash))
        self.assertFalse(password_matches("incorrect password", legacy_hash))
        with db() as connection:
            connection.execute(
                "INSERT INTO users(id,email,password_hash,display_name,role) VALUES(?,?,?,?,?)",
                ("legacy-user", "legacy@example.test", legacy_hash, "Legacy User", "LEARNER"),
            )
            connection.execute(
                "INSERT INTO learner_profiles(user_id) VALUES(?)",
                ("legacy-user",),
            )
        self.assertEqual(auth.login("legacy@example.test", password)["user"]["id"], "legacy-user")

    def test_malformed_tokens_are_rejected_as_invalid(self):
        for token in ("", "a.b.c", "%%.%%.%%", None):
            with self.subTest(token=token), self.assertRaises(ValueError):
                read_token(token)


if __name__ == "__main__":
    unittest.main()
