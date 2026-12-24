"""Checks that a running copy of LearnMate works. It only reads, so it is safe to run against the live site.

    python tools/smoke.py https://learnmate-ai-fullstack.onrender.com
    python tools/smoke.py https://learnmate-ai-fullstack.onrender.com --commit 1a2b3c4 --wait 300
"""

import argparse
import json
import re
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin
from urllib.request import Request, urlopen


def fetch(base, path, **headers):
    request = Request(urljoin(base, path), headers={"User-Agent": "learnmate-smoke-test", **headers})
    try:
        with urlopen(request, timeout=90) as response:  # A sleeping free server needs about a minute to wake up.
            return response.status, response.headers, response.read()
    except HTTPError as error:
        with error:
            return error.code, error.headers, error.read()


def wait_until_ready(base, commit, seconds):
    deadline = time.monotonic() + seconds
    while True:
        try:
            status, _, content = fetch(base, "/api/v1/health")
            running = json.loads(content)["data"].get("commit", "") if status == 200 else ""
            if status == 200 and (not commit or running.startswith(commit)):
                return
            problem = "it answers %d and runs %s" % (status, running[:7] or "an unknown version")
        except (URLError, OSError, ValueError, KeyError) as error:
            problem = type(error).__name__
        if time.monotonic() >= deadline:
            sys.exit("The server is not ready: " + problem)
        time.sleep(5)


def checks(base):
    """Yields the name of each check and whether it passed."""
    status, headers, page = fetch(base, "/")
    yield "the landing page opens", status == 200 and b"LearnMate" in page
    policy = headers.get("Content-Security-Policy", "")
    yield "pages run only our own scripts", "script-src 'self'" in policy and "unsafe-inline" not in policy.split("style-src")[0]
    if base.startswith("https:"):
        yield "browsers are told to use https", "max-age" in headers.get("Strict-Transport-Security", "")
    status, _, page = fetch(base, "/workspace/courses")
    files = re.findall(r'(?:src|href)="(/react-build/assets/[^"]+)"', page.decode())
    yield "the workspace opens", status == 200 and bool(files)
    for name in files:
        status, headers, _ = fetch(base, name)
        yield name + " loads and is kept", status == 200 and "immutable" in headers.get("Cache-Control", "")
    for path in ("/docs", "/research", "/learnmate-sw.js", "/manifest.webmanifest"):
        yield path + " opens", fetch(base, path)[0] == 200
    yield "an unknown address gives 404", fetch(base, "/nothing-here", Accept="text/html")[0] == 404
    yield "source data stays private", fetch(base, "/data/learnmate.db")[0] == 404 and fetch(base, "/data/science_library.json")[0] == 404
    yield "the server is ready", fetch(base, "/api/v1/health/ready")[0] == 200
    status, _, content = fetch(base, "/api/v1/curation/answers")
    yield "the answer library loads", status == 200 and bool(json.loads(content)["data"])
    status, _, content = fetch(base, "/api/v1/learning/resources?limit=1")
    yield "the study library loads", status == 200 and bool(json.loads(content)["data"])
    yield "private pages need an account", fetch(base, "/api/v1/auth/me")[0] == 401


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("address")
    parser.add_argument("--commit", default="", help="wait until this version is running")
    parser.add_argument("--wait", type=int, default=90, help="seconds to wait for the server")
    options = parser.parse_args()
    wait_until_ready(options.address, options.commit, options.wait)
    failed = 0
    try:
        for name, passed in checks(options.address):
            print("%s  %s" % ("ok    " if passed else "FAILED", name), flush=True)
            failed += not passed
    except (OSError, ValueError, KeyError) as problem:  # Includes a lost connection.
        sys.exit("The checks stopped early: " + type(problem).__name__)
    sys.exit("%d checks failed." % failed if failed else 0)


if __name__ == "__main__":
    main()
