"""HTTP smoke tests for the deployable app shell and API route."""

import json
import threading
import unittest
from http.server import ThreadingHTTPServer
from urllib.error import HTTPError
from urllib.request import urlopen

from learnmate.app import Handler


class DeploymentSmokeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        cls.server.daemon_threads = True
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base_url = "http://127.0.0.1:%d" % cls.server.server_address[1]

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)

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

        status, content_type, body = self.fetch("/workspace")
        self.assertEqual(status, 200)
        self.assertIn("text/html", content_type)
        self.assertIn(b'id="root"', body)

    def test_built_react_assets_are_served(self):
        for path in ("/react-build/learnmate.js", "/react-build/learnmate.css"):
            with self.subTest(path=path):
                status, _, body = self.fetch(path)
                self.assertEqual(status, 200)
                self.assertGreater(len(body), 1000)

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

    def test_api_health_route(self):
        status, content_type, body = self.fetch("/api/v1/health")
        self.assertEqual(status, 200)
        self.assertIn("application/json", content_type)
        self.assertEqual(json.loads(body)["data"]["status"], "ok")


if __name__ == "__main__":
    unittest.main()
