"""HTTP smoke tests for the deployable app shell and API route."""

import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import urlopen

from learnmate.api import pages
from tests.support import LiveServer


class DeploymentSmokeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = LiveServer()
        cls.base_url = "http://127.0.0.1:%d" % cls.server.address[1]

    @classmethod
    def tearDownClass(cls):
        cls.server.stop()

    def fetch(self, path):
        try:
            with urlopen(self.base_url + path, timeout=10) as response:
                return response.status, response.headers.get("Content-Type", ""), response.read()
        except HTTPError as response:
            with response:
                return response.code, response.headers.get("Content-Type", ""), response.read()

    def test_public_landing_and_workspace_routes(self):
        status, content_type, body = self.fetch("/")
        self.assertEqual(status, 200)
        self.assertIn("text/html", content_type)
        self.assertIn(b"LearnMate", body)

    def test_every_workspace_address_opens_the_workspace(self):
        with tempfile.TemporaryDirectory() as folder:
            built = Path(folder) / "index.html"
            with patch.object(pages, "WORKSPACE", built):
                self.assertEqual(self.fetch("/workspace")[0], 503)
                built.write_text('<div id="root"></div>')
                for path in ("/workspace", "/workspace/", "/workspace/rooms/abc?from=link"):
                    with self.subTest(path=path):
                        status, content_type, body = self.fetch(path)
                        self.assertEqual(status, 200)
                        self.assertIn("text/html", content_type)
                        self.assertIn(b'id="root"', body)
                self.assertEqual(self.fetch("/workspaces")[0], 404)

    def test_only_built_files_are_kept_without_checking(self):
        self.assertIn("immutable", pages._caching("/react-build/assets/app-1a2b3c.js"))
        for path in ("/workspace", "/learnmate-sw.js", "/react-build/index.html"):
            self.assertEqual(pages._caching(path), "no-cache")

    def test_research_atlas_data_is_served_without_exposing_database(self):
        status, content_type, _ = self.fetch("/research/")
        self.assertEqual(status, 200)
        self.assertIn("text/html", content_type)

        status, content_type, body = self.fetch("/data/research-data.json")
        self.assertEqual(status, 200)
        self.assertIn("application/json", content_type)
        self.assertIn(b'"survey"', body)

        status, _, _ = self.fetch("/data/learnmate.db")
        self.assertEqual(status, 404)

        status, _, _ = self.fetch("/data/%2e%2e/learnmate/config.py")
        self.assertEqual(status, 404)

    def test_the_api_page_lists_real_addresses(self):
        spec = json.loads(self.fetch("/api/v1/openapi.json")[2])["paths"]
        listed = re.findall(r"<code>(GET|POST|PUT|PATCH|DELETE) (/[^<]+)</code>", self.fetch("/docs")[2].decode())
        self.assertGreater(len(listed), 20)
        for method, path in listed:
            self.assertIn(method.lower(), spec.get("/api/v1" + path, {}), path)

    def test_api_health_route(self):
        status, content_type, body = self.fetch("/api/v1/health")
        self.assertEqual(status, 200)
        self.assertIn("application/json", content_type)
        self.assertEqual(json.loads(body)["data"]["status"], "ok")


if __name__ == "__main__":
    unittest.main()
