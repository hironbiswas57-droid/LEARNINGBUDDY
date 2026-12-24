"""Audience separation, blocking, reporting, and moderation."""

import base64
import hashlib
import json
import uuid

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec, utils

from learnmate.db import db
from learnmate.services import moderation, policy
from learnmate.services.errors import ServiceError
from tests.support import ApiTestCase

ADULT, TEEN = "community-general-adult", "community-general-teen"


class SocialCase(ApiTestCase):
    def post(self, person, community=ADULT, body="Hello"):
        return self.ok("POST", "/communities/%s/discussions" % community, person, {"title": "Title", "body": body})["id"]

    def register_key(self, person):
        key = ec.generate_private_key(ec.SECP256R1())
        numbers = key.public_key().public_numbers()
        encode = lambda value: base64.urlsafe_b64encode(value.to_bytes(32, "big")).rstrip(b"=").decode()
        jwk = {"kty": "EC", "crv": "P-256", "x": encode(numbers.x), "y": encode(numbers.y)}
        device = str(uuid.uuid4())
        self.ok("POST", "/community/devices", person, {"device_id": device, "public_key": jwk})
        return key, device, jwk

    def signed_fields(self, key, device, community, content=b"study notes"):
        """The form fields for an upload."""
        meta = {"community_id": community, "device_id": device, "file_name": "notes.txt", "mime_type": "text/plain", "sha256": hashlib.sha256(content).hexdigest()}
        signed = json.dumps({**meta, "size": len(content)}, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
        r, s = utils.decode_dss_signature(key.sign(signed, ec.ECDSA(hashes.SHA256())))
        signature = base64.b64encode(r.to_bytes(32, "big") + s.to_bytes(32, "big")).decode()
        return {**meta, "signature": signature}

    def shared_file(self, person, community=ADULT):
        key, device, _ = self.register_key(person)
        status, saved = self.upload("/community/files", person, self.signed_fields(key, device, community), b"study notes")
        self.assertEqual(status, 201, saved)
        file_id = saved["id"]
        post = self.ok("POST", "/communities/%s/discussions" % community, person, {"title": "File", "body": "", "attachments": [file_id]})["id"]
        return file_id, post


class AudienceTests(SocialCase):
    def test_rooms_are_separate_for_each_age_group(self):
        adult, teen = self.person(), self.person(age="teen")
        path = self.room(adult)
        room_id = path.rsplit("/", 1)[1]
        self.assertNotIn(room_id, [room["id"] for room in self.ok("GET", "/live-sessions", teen)])
        self.assertIn(room_id, [room["id"] for room in self.ok("GET", "/live-sessions", self.person())])
        for action, method, body in (("join", "POST", {}), ("enter", "POST", {}), ("room-state", "GET", None), ("consent", "POST", {"granted": True}),
                                     ("notes", "GET", None), ("transcripts", "POST", {"transcript": "x"}), ("signals", "POST", {"recipient_id": adult["id"], "signal_type": "ice", "payload": {}})):
            with self.subTest(action=action):
                self.assertEqual(self.call(method, path + "/" + action, teen, body)[0], 404)

    def test_guests_do_not_see_who_hosts_a_room(self):
        adult, teen = self.person("Private Adult"), self.person("Private Teen", "teen")
        self.room(adult)
        teen_room = self.room(teen).rsplit("/", 1)[1]
        rooms = self.ok("GET", "/live-sessions")
        self.assertTrue(rooms)
        self.assertNotIn("Private", json.dumps(rooms))
        self.assertTrue(all(room["host_id"] is None for room in rooms))
        self.assertNotIn(teen_room, [room["id"] for room in rooms])

    def test_leftover_membership_does_not_cross_age_groups(self):
        adult, teen = self.person(), self.person(age="teen")
        self.join(ADULT, adult)
        post = self.post(adult)
        with db() as connection:
            connection.execute("INSERT INTO community_memberships(community_id,user_id) VALUES(?,?)", (ADULT, teen["id"]))
        self.assert_no_access(teen, adult, post)

    def assert_no_access(self, person, other, post):
        base = "/communities/" + ADULT
        attempts = [("GET", base + "/discussions", None), ("POST", base + "/discussions", {"title": "t", "body": "b"}), ("GET", base + "/members", None),
                    ("GET", base + "/chat", None), ("POST", base + "/chat", {"body": "b"}), ("GET", base + "/direct-messages/" + other["id"], None),
                    ("POST", base + "/direct-messages/" + other["id"], {"body": "b"}), ("POST", base + "/members/%s/follow" % other["id"], {}),
                    ("GET", "/community/profiles/" + other["id"], None), ("GET", "/community/posts/%s/comments" % post, None),
                    ("POST", "/community/posts/%s/comments" % post, {"body": "b"}), ("POST", "/community/posts/%s/likes" % post, {}), ("POST", "/community/posts/%s/reposts" % post, {})]
        for method, path, body in attempts:
            with self.subTest(method=method, path=path):
                self.assertIn(self.call(method, path, person, body)[0], (403, 404))

    def test_guests_and_restricted_accounts_have_no_social_access(self):
        member = self.person()
        self.join(ADULT, member)
        post = self.post(member)
        unconfirmed, suspended = self.person(confirmed=False), self.person()
        self.join(ADULT, suspended)
        with db() as connection:
            connection.execute("INSERT INTO community_memberships(community_id,user_id) VALUES(?,?)", (ADULT, unconfirmed["id"]))
            connection.execute("UPDATE users SET social_suspended=1 WHERE id=?", (suspended["id"],))
        self.assert_no_access(unconfirmed, member, post)
        self.assert_no_access(suspended, member, post)
        self.assertEqual(self.call("GET", "/communities/%s/chat" % ADULT)[0], 401)
        self.assertEqual(self.call("POST", "/live-sessions", unconfirmed, {"title": "t", "starts_at": "2030-01-01T00:00:00Z"})[1], "age_confirmation_required")
        self.assertEqual(self.call("GET", "/communities/%s/chat" % ADULT, suspended)[1], "social_suspended")
        self.ok("GET", "/learners/me", suspended)

    def test_shared_files_stay_inside_the_audience(self):
        owner, member, teen = self.person(), self.person(), self.person(age="teen")
        self.join(ADULT, owner, member)
        file_id, post = self.shared_file(owner)
        self.ok("GET", "/community/files/" + file_id, member)
        with db() as connection:
            connection.execute("INSERT INTO community_memberships(community_id,user_id) VALUES(?,?)", (ADULT, teen["id"]))
        self.assertEqual(self.call("GET", "/community/files/" + file_id, teen)[0], 404)
        self.ok("POST", "/reports", member, {"target_type": "post", "target_id": post, "category": "threat"})
        self.assertEqual(self.call("GET", "/community/files/" + file_id, member)[0], 404)


class BlockTests(SocialCase):
    def test_block_hides_and_prevents_contact_both_ways(self):
        a, b = self.person("Ann"), self.person("Bob")
        self.join(ADULT, a, b)
        posts = {a["id"]: self.post(a), b["id"]: self.post(b)}
        for person in (a, b):
            self.ok("POST", "/communities/%s/chat" % ADULT, person, {"body": "hi"})
        self.ok("POST", "/community/posts/%s/reposts" % self.post(self.joined()), b)
        handle = next(m["handle"] for m in self.ok("GET", "/communities/%s/members" % ADULT, a) if m["id"] == b["id"])
        self.ok("POST", "/blocks", a, {"user_id": b["id"]})
        self.assertEqual([row["id"] for row in self.ok("GET", "/blocks", a)], [b["id"]])
        for person, other in ((a, b), (b, a)):
            with self.subTest(person=person["name"]):
                feed = self.ok("GET", "/communities/%s/discussions" % ADULT, person)
                self.assertNotIn(other["id"], [row["user_id"] for row in feed] + [row["reposted_by"] for row in feed])
                self.assertNotIn(other["id"], [row["user_id"] for row in self.ok("GET", "/communities/%s/chat" % ADULT, person)])
                self.assertNotIn(other["id"], [row["id"] for row in self.ok("GET", "/communities/%s/members" % ADULT, person)])
                self.assertEqual(self.call("GET", "/community/profiles/" + other["id"], person)[0], 404)
                self.assertEqual(self.call("POST", "/communities/%s/direct-messages/%s" % (ADULT, other["id"]), person, {"body": "x"})[0], 403)
                self.assertEqual(self.call("POST", "/communities/%s/members/%s/follow" % (ADULT, other["id"]), person)[0], 403)
                self.assertEqual(self.call("POST", "/community/posts/%s/comments" % posts[other["id"]], person, {"body": "x"})[0], 404)
                self.assertEqual(self.call("POST", self.room(other) + "/join", person)[0], 404)
        self.assertEqual(self.ok("POST", "/communities/%s/chat" % ADULT, a, {"body": "@" + handle})["mentions"], [])
        self.ok("DELETE", "/blocks/" + b["id"], a)
        self.ok("GET", "/community/profiles/" + b["id"], a)

    def joined(self):
        person = self.person()
        self.join(ADULT, person)
        return person

    def test_blocked_person_cannot_share_a_third_persons_room(self):
        host, a, b = self.person(), self.person(), self.person()
        path = self.room(host, a)
        self.ok("POST", "/blocks", a, {"user_id": b["id"]})
        self.assertEqual(self.call("POST", path + "/join", b)[0], 403)


class ModerationTests(SocialCase):
    def reported(self, category="harassment", reporters=1):
        owner = self.person("Owner")
        people = [self.person() for _ in range(reporters)]
        self.join(ADULT, owner, *people)
        post = self.post(owner)
        for person in people:
            self.ok("POST", "/reports", person, {"target_type": "post", "target_id": post, "category": category})
        return owner, people[0], post

    def visible(self, person, post):
        return post in [row["id"] for row in self.ok("GET", "/communities/%s/discussions" % ADULT, person)]

    def report_for(self, moderator, post):
        return next(row for row in self.ok("GET", "/moderation/reports", moderator) if row["target_id"] == post)

    def test_report_hide_restore_flow(self):
        owner, reporter, post = self.reported()
        moderator = self.person(role="MODERATOR")
        self.assertTrue(self.visible(reporter, post), "one ordinary report must not hide a post")
        item = self.report_for(moderator, post)
        self.assertIn("Hello", item["snapshot"])
        path = "/moderation/reports/%s/actions" % item["id"]
        self.ok("POST", path, moderator, {"action": "hide", "note": "Rule 1"})
        self.assertFalse(self.visible(reporter, post))
        notice = self.ok("GET", "/notices", owner)[0]
        self.ok("POST", "/notices/%s/read" % notice["id"], owner)
        self.assertEqual(self.ok("GET", "/notices", owner), [])
        self.ok("POST", path, moderator, {"action": "restore"})
        self.assertTrue(self.visible(reporter, post))
        log = [row for row in self.ok("GET", "/moderation/audit-log", moderator) if row["resource_id"] == post]
        self.assertEqual({row["action"] for row in log}, {"moderation.hide", "moderation.restore"})

    def test_urgent_or_repeated_reports_hide_until_reviewed(self):
        moderator = self.person(role="MODERATOR")
        for arguments in ({"category": "child_safety"}, {"reporters": 3}):
            with self.subTest(**arguments):
                _, reporter, post = self.reported(**arguments)
                self.assertFalse(self.visible(reporter, post))
                self.ok("POST", "/moderation/reports/%s/actions" % self.report_for(moderator, post)["id"], moderator, {"action": "dismiss"})
                self.assertTrue(self.visible(reporter, post))
                self.assertNotIn(post, [row["target_id"] for row in self.ok("GET", "/moderation/reports", moderator)])

    def test_every_target_type_can_be_reported_once(self):
        owner, reporter = self.person("Owner", "teen"), self.person("Reporter", "teen")
        self.join(TEEN, owner, reporter)
        file_id, post = self.shared_file(owner, TEEN)
        room = self.room(owner).rsplit("/", 1)[1]
        targets = {
            "post": post, "file": file_id, "profile": owner["id"], "room": room,
            "comment": self.ok("POST", "/community/posts/%s/comments" % post, owner, {"body": "c"})["id"],
            "chat": self.ok("POST", "/communities/%s/chat" % TEEN, owner, {"body": "c"})["id"],
            "direct_message": self.ok("POST", "/communities/%s/direct-messages/%s" % (TEEN, reporter["id"]), owner, {"body": "c"})["id"],
            "curiosity_message": self.ok("POST", "/communities/rooms/%s/messages" % self.ok("GET", "/communities/rooms", owner)[0]["id"], owner, {"body": "c"})["id"],
        }
        self.assertEqual(set(targets), set(moderation.TARGETS))
        stranger = self.person()
        for target_type, target_id in targets.items():
            with self.subTest(target_type=target_type):
                body = {"target_type": target_type, "target_id": target_id, "category": "spam"}
                self.assertEqual(self.call("POST", "/reports", stranger, body)[0], 404)
                self.assertEqual(self.call("POST", "/reports", owner, body)[0], 404 if target_type == "direct_message" else 400)
                self.assertFalse(self.ok("POST", "/reports", reporter, body)["already_reported"])
                self.assertTrue(self.ok("POST", "/reports", reporter, body)["already_reported"])

    def test_suspension_and_staff_limits(self):
        owner, _, post = self.reported()
        moderator, admin = self.person(role="MODERATOR"), self.person(role="ADMIN")
        path = "/moderation/reports/%s/actions" % self.report_for(moderator, post)["id"]
        self.ok("POST", path, moderator, {"action": "suspend"})
        self.assertEqual(self.call("GET", "/communities/%s/chat" % ADULT, owner)[1], "social_suspended")
        self.ok("POST", path, moderator, {"action": "unsuspend"})
        self.ok("GET", "/communities/%s/chat" % ADULT, owner)
        with db() as connection:
            connection.execute("UPDATE users SET role='ADMIN' WHERE id=?", (owner["id"],))
        self.assertEqual(self.call("POST", path, moderator, {"action": "suspend"})[0], 403)
        for method, route, person in (("GET", "/moderation/reports", self.person()), ("GET", "/moderation/audit-log", self.person()), ("POST", "/admin/roles", moderator), ("GET", "/admin/feedback", moderator)):
            self.assertEqual(self.call(method, route, person)[0], 403)
        self.ok("GET", "/moderation/reports", admin)

    def test_role_changes(self):
        admin, learner, teen = self.person(role="ADMIN"), self.person(), self.person(age="teen")
        self.ok("POST", "/admin/roles", admin, {"email": learner["email"], "role": "MODERATOR"})
        self.ok("GET", "/moderation/reports", learner)
        self.assertEqual(self.call("POST", "/admin/roles", admin, {"email": teen["email"], "role": "MODERATOR"})[0], 400)
        self.assertEqual(self.call("POST", "/admin/roles", admin, {"email": admin["email"], "role": "LEARNER"})[0], 403)


class TextFilterTests(ApiTestCase):
    def test_teen_text(self):
        teen, adult = {"age_bracket": "teen"}, {"age_bracket": "adult"}
        blocked = ["email me at a.b@example.com", "a.b (at) example (dot) com", "+91 98765 43210", "call 5551234567", "(555) 123-4567", "my insta is cool_kid", "snapchat: some.one", "join discord.gg/abc", "kys", "send nudes", "where do you live", "don\u2019t tell your parents"]
        allowed = ["pi is 3.14159265358979", "12345678901234567890 is large", "x = 9876543210 + 1", "10 000 000 000", "f(x)=x+123456789012", "The signal is weak", "Snap the ruler in half", "In 1914 1918 1939 1945 wars began", "@maya-1234 thanks!", "Discuss how social media such as Instagram affects sleep", "6.022 x 10^23 particles", "The telegraph was invented in 1837", "cells that kill bacteria"]
        for text in blocked:
            with self.subTest(text=text):
                self.assertRaises(ServiceError, policy.check_text, teen, text)
                policy.check_text(adult, text)
        for text in allowed:
            with self.subTest(text=text):
                policy.check_text(teen, text)

    def test_filter_applies_to_every_teen_space(self):
        teen, friend = self.person(age="teen"), self.person(age="teen")
        self.join(TEEN, teen, friend)
        text = "text me on +44 7700 900123"
        post = self.ok("POST", "/communities/%s/discussions" % TEEN, teen, {"title": "T", "body": "B"})["id"]
        circle = self.ok("GET", "/communities/rooms", teen)[0]["id"]
        for method, path, body in (("POST", "/communities/%s/discussions" % TEEN, {"title": "T", "body": text}), ("PATCH", "/communities/%s/discussions/%s" % (TEEN, post), {"title": "T", "body": text}),
                                   ("POST", "/communities/%s/chat" % TEEN, {"body": text}), ("POST", "/communities/%s/direct-messages/%s" % (TEEN, friend["id"]), {"body": text}),
                                   ("POST", "/community/posts/%s/comments" % post, {"body": text}), ("POST", "/community/posts/%s/reposts" % post, {"caption": text}), ("PATCH", "/community/profile", {"bio": text}),
                                   ("POST", "/live-sessions", {"title": text, "starts_at": "2030-01-01T00:00:00Z"}), ("POST", "/communities/rooms/%s/messages" % circle, {"body": text})):
            with self.subTest(path=path):
                self.assertEqual(self.call(method, path, teen, body), (422, "contact_details"))
