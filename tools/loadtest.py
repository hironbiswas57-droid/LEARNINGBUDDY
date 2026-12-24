"""Measures how one server copes with many learners at once. Everything runs on this computer.

    python -m tools.loadtest --people 200 --seconds 40

It starts a real server with an empty database and a stand-in for the AI provider. Each simulated learner opens
screens, saves things, chats, follows live updates, and sometimes asks the study assistant.
"""

import argparse
from collections import defaultdict
import http.client
import json
import os
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import threading
import time
import uuid

ROOT = Path(__file__).resolve().parent.parent
TARGET_MS = 500
ARRIVE_SECONDS = 8  # People arrive over this long.


def make_people(count):
    """Adds the accounts directly, because sign-up is limited on purpose."""
    from learnmate import app
    from learnmate.db import db
    from learnmate.security import read_token
    from learnmate.services import auth
    app.load_content()
    tokens = []
    with db() as connection:
        communities = [row[0] for row in connection.execute("SELECT id FROM communities WHERE age_min<=18 AND age_max>=18")]
        for number in range(count):
            user, session = {"id": str(uuid.uuid4()), "role": "LEARNER"}, str(uuid.uuid4())
            pair = auth._session_tokens(user, session)
            connection.execute("INSERT INTO users(id,email,password_hash,display_name,role,age_bracket,age_confirmed) VALUES(?,?,'unusable',?,'LEARNER','adult',1)", (user["id"], "load%d@example.test" % number, "Learner %d" % number))
            connection.execute("INSERT INTO learner_profiles(user_id) VALUES(?)", (user["id"],))
            connection.execute("INSERT INTO sessions(id,user_id,refresh_hash,expires_at) VALUES(?,?,?,?)", (session, user["id"], auth._refresh_digest(pair["refresh_token"]), read_token(pair["refresh_token"])["exp"]))
            tokens.append(pair["access_token"])
    return tokens, communities


class Learner(threading.Thread):
    def __init__(self, port, token, community, results, stopping, live):
        super().__init__(daemon=True)
        self.port, self.token, self.community, self.results, self.stopping = port, token, community, results, stopping
        self.live, self.connection = live, None

    def ask(self, method, path, body=None, name=None):
        if self.connection is None:
            self.connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=60)
        started = time.perf_counter()
        try:
            self.connection.request(method, "/api/v1" + path, json.dumps(body) if body is not None else None, {"Authorization": "Bearer " + self.token, "Content-Type": "application/json"})
            response = self.connection.getresponse()
            content, status = response.read(), response.status
        except (OSError, http.client.HTTPException) as error:
            self.connection, content, status = None, b"", type(error).__name__
        self.results.append((name or method + " " + path.split("?")[0], (time.perf_counter() - started) * 1000, status))
        return json.loads(content).get("data") if status in (200, 201) else None

    def run(self):
        place = "/communities/" + self.community
        self.stopping.wait(random.uniform(0, ARRIVE_SECONDS))
        self.ask("POST", place + "/join", {}, "join a community")
        if self.live is not None:
            threading.Thread(target=follow, args=(self.port, self.token, self.community, self.live, self.stopping), daemon=True).start()
        screens = (
            (6, lambda: (self.ask("GET", "/analytics/overview"), self.ask("GET", "/goals"), self.ask("GET", "/learners/me"))),
            (5, lambda: self.ask("GET", "/courses")),
            (5, lambda: self.ask("GET", "/learning/resources?q=" + random.choice(("energy", "atom", "cell", "force", "acid")), name="search the library")),
            (4, lambda: self.ask("GET", "/curation/answers")),
            (5, lambda: self.ask("GET", place + "/discussions", name="read posts")),
            (5, lambda: self.ask("GET", place + "/chat", name="read chat")),
            (3, lambda: self.ask("POST", place + "/chat", {"body": "Has anyone tried question %d?" % random.randrange(99)}, "send a chat message")),
            (2, lambda: self.ask("POST", "/goals", {"title": "Revise chapter %d" % random.randrange(99)}, "add a goal")),
            (2, lambda: self.ask("GET", "/notifications")),
            (1, lambda: self.ask("POST", "/ai/tutor/messages", {"message": "Why does osmosis move water? Example %d" % random.randrange(10**6)}, "ask the study assistant")),
        )
        while not self.stopping.is_set():
            random.choices([action for _, action in screens], [weight for weight, _ in screens])[0]()
            self.stopping.wait(random.uniform(1, 5))  # Reading before the next click.


def follow(port, token, community, open_streams, stopping):
    """Holds a live connection open, as the community screen does."""
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
    try:
        connection.request("GET", "/api/v1/events?topic=chat:%s" % community, headers={"Authorization": "Bearer " + token})
        response = connection.getresponse()
        if response.status == 200:
            open_streams.append(1)
            while not stopping.is_set() and response.readline():
                pass
    except (OSError, http.client.HTTPException):
        pass
    finally:
        connection.close()


def at(times, share):
    return sorted(times)[min(len(times) - 1, int(len(times) * share))]


def processor_seconds(pid):
    """How long a process has kept a processor busy. Reads like 1:02.50 on a Mac and 00:01:02 on Linux."""
    shown = subprocess.run(["ps", "-o", "time=", "-p", str(pid)], capture_output=True, text=True).stdout.strip()
    total = 0.0
    for part in shown.replace("-", ":").split(":"):
        total = total * 60 + float(part or 0)
    return total


def report(results, seconds):
    groups = defaultdict(list)
    for name, ms, status in results:
        groups[name].append((ms, status))
    print("%-32s %7s %8s %8s %8s %7s" % ("", "count", "half", "95%", "slowest", "failed"))
    for name, rows in sorted(groups.items(), key=lambda item: -at([row[0] for row in item[1]], .95)):
        times = [row[0] for row in rows]
        print("%-32s %7d %5.0f ms %5.0f ms %5.0f ms %7d" % (name[:32], len(rows), at(times, .5), at(times, .95), max(times), sum(status not in (200, 201) for _, status in rows)))
    ordinary = [ms for name, ms, _ in results if "assistant" not in name]
    statuses = defaultdict(int)
    for _, _, status in results:
        statuses[status] += 1
    p95 = at(ordinary, .95)
    failed = sum(count for status, count in statuses.items() if status not in (200, 201))
    print("\n%.0f requests a second. Answers: %s" % (len(results) / seconds, dict(statuses)))
    print("Without AI: half within %.0f ms, 95%% within %.0f ms (target %d ms)." % (at(ordinary, .5), p95, TARGET_MS))
    return p95 <= TARGET_MS and not failed


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--people", type=int, default=200)
    parser.add_argument("--seconds", type=int, default=40)
    options = parser.parse_args()
    from tests.fake_provider import FakeProvider
    from tests.support import socket
    with tempfile.TemporaryDirectory() as folder:
        with socket.create_server(("127.0.0.1", 0)) as free:
            port = free.getsockname()[1]
        provider = FakeProvider(delay=0.05)
        environment = {**os.environ, "DATABASE_PATH": str(Path(folder) / "load.db"), "JWT_SECRET": uuid.uuid4().hex, "LEARNMATE_ENV": "test", "HOST": "127.0.0.1", "PORT": str(port),
                       "LLM_PROVIDER": "openai_compatible", "LLM_API_KEY": "stand-in", "LLM_BASE_URL": provider.url, "LLM_MODEL": "stand-in", "FIRESTORE_CREDENTIALS": ""}
        made = subprocess.run([sys.executable, "-c", "import json;from tools.loadtest import make_people;print(json.dumps(make_people(%d)))" % options.people], cwd=ROOT, env=environment, capture_output=True, text=True, check=True)
        tokens, communities = json.loads(made.stdout.splitlines()[-1])
        log = open(Path(folder) / "server.log", "w+")
        server = subprocess.Popen([sys.executable, "-m", "learnmate"], cwd=ROOT, env=environment, stdout=log, stderr=log)
        try:
            for _ in range(200):
                try:
                    socket.create_connection(("127.0.0.1", port), 1).close()
                    break
                except OSError:
                    time.sleep(0.1)
            results, streams, stopping = [], [], threading.Event()
            # One in four keeps a chat open, with live updates.
            people = [Learner(port, token, communities[number % len(communities)], results, stopping, streams if number % 4 == 0 else None) for number, token in enumerate(tokens)]
            before = processor_seconds(server.pid)
            for person in people:
                person.start()
            time.sleep(options.seconds)
            stopping.set()
            for person in people:
                person.join(60)
            print("%d people for %d seconds, %d with live updates open.\n" % (options.people, options.seconds, len(streams)))
            passed = report(results, options.seconds)
            busy = processor_seconds(server.pid) - before
            print("The server used %.0f%% of one processor, about %.1f ms for each request." % (busy / options.seconds * 100, busy * 1000 / len(results)))
        finally:
            server.terminate()
            server.wait(20)
            provider.stop()
            log.close()
    sys.exit(0 if passed else 1)


if __name__ == "__main__":
    main()
