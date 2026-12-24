"""Live updates reach the right people and carry no content."""

import socket
import time
from contextlib import contextmanager

from learnmate.services import events
from tests.support import ApiTestCase


class EventTests(ApiTestCase):
    @contextmanager
    def following(self, person, topic):
        connection = socket.create_connection(self.server.address, timeout=5)
        token = "Authorization: Bearer %s\r\n" % person["token"] if person else ""
        connection.sendall(("GET /api/v1/events?topic=%s HTTP/1.1\r\nHost: test\r\n%s\r\n" % (topic, token)).encode())
        try:
            self.assertIn("event: open", self.until(connection, "event: open"))
            yield connection
        finally:
            connection.close()

    def until(self, connection, text, seconds=5):
        received = ""
        connection.settimeout(seconds)
        while text not in received:
            try:
                part = connection.recv(4096)
            except TimeoutError:
                return received
            if not part:
                return received
            received += part.decode()
        return received

    def test_changes_arrive_quickly_and_without_content(self):
        ann, bob, other = self.person("Ann"), self.person("Bob"), self.person("Other")
        spaces = [item["id"] for item in self.ok("GET", "/communities", ann)[:2]]
        self.join(spaces[0], ann, bob, other)
        self.join(spaces[1], other)
        started = time.monotonic()
        with self.following(bob, "chat:" + spaces[0]) as chat, self.following(bob, "messages:%s:%s" % (spaces[0], ann["id"])) as private, \
                self.following(other, "messages:%s:%s" % (spaces[0], ann["id"])) as stranger, self.following(bob, "notifications") as notices:
            self.ok("POST", "/communities/%s/chat" % spaces[0], ann, {"body": "public words"})
            self.assertNotIn("public words", self.until(chat, "event: change"))
            self.ok("POST", "/communities/%s/direct-messages/%s" % (spaces[0], bob["id"]), ann, {"body": "secret words"})
            answer = self.until(private, "event: change")
            self.assertIn("event: change", answer)
            self.assertNotIn("secret", answer)
            self.assertIn("event: change", self.until(notices, "event: change"))
            self.assertLess(time.monotonic() - started, 3)
            self.assertEqual(self.until(stranger, "event: change", 0.4), "")

    def test_signals_and_admission(self):
        host, guest = self.person(), self.person()
        with self.following(None, "sessions") as listing:
            room = self.room(host, guest)
            self.assertIn("event: change", self.until(listing, "event: change"))
        with self.following(host, "session:" + room.rsplit("/", 1)[1]) as stream:
            self.ok("POST", room + "/signals", guest, {"recipient_id": host["id"], "signal_type": "offer", "payload": {"type": "offer", "sdp": "v=0"}})
            self.assertIn("event: change", self.until(stream, "event: change"))

    def test_nobody_follows_what_they_cannot_open(self):
        ann, teen, outsider = self.person(), self.person(age="teen"), self.person()
        space = self.ok("GET", "/communities", ann)[0]["id"]
        self.join(space, ann)
        room = self.room(ann).rsplit("/", 1)[1]
        for person, topic, status in ((None, "chat:" + space, 401), (outsider, "chat:" + space, 403), (teen, "chat:" + space, 403), (outsider, "session:" + room, 403), (teen, "session:" + room, 404),
                                      (outsider, "messages:%s:%s" % (space, ann["id"]), 403), (ann, "messages:%s:%s" % (space, teen["id"]), 403), (ann, "circle:nowhere", 403), (ann, "everything", 403)):
            with self.subTest(topic=topic):
                self.assertEqual(self.call("GET", "/events?topic=" + topic, person)[0], status)
        self.assertEqual(self.call("GET", "/events", ann)[0], 400)
        self.assertEqual(self.call("GET", "/events?" + "&".join(["topic=sessions"] * 5), ann)[0], 400)

    def test_closed_pages_are_forgotten(self):
        with self.following(None, "sessions"):
            pass
        ends = time.monotonic() + 5
        while events._streams and time.monotonic() < ends:
            events.publish("sessions")
            time.sleep(0.05)
        self.assertEqual(len(events._streams), 0)
