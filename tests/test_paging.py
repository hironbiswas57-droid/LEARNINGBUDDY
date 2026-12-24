"""Lists return cursor pages without skipping, repeating, or exposing items."""

import json
import uuid

from learnmate.db import db
from tests.support import ApiTestCase


class PagingTests(ApiTestCase):
    def pages(self, path, person, limit=3, key="id"):
        """Follow the cursor and return the identifiers on each page."""
        found, cursor = [], ""
        while True:
            status, content = self.raw("GET", "/api/v1%s%slimit=%d&cursor=%s" % (path, "&" if "?" in path else "?", limit, cursor), None, {"Authorization": "Bearer " + person["token"]})
            self.assertEqual(status, 200, content)
            payload = json.loads(content)
            rows = payload["data"]["notifications"] if isinstance(payload["data"], dict) else payload["data"]
            found.append([row[key] for row in rows])
            cursor = payload["meta"]["next_cursor"]
            if not cursor:
                return found
            self.assertLess(len(found), 50)

    def check(self, path, person, expected, key="id", reverse=False):
        """Reading order is kept inside a page; chats show the newest page first."""
        found = self.pages(path, person, key=key)
        self.assertTrue(all(len(page) == 3 for page in found[:-1]), found)
        rows = [item for page in (reversed(found) if reverse else found) for item in page]
        self.assertEqual(rows, expected)

    def insert(self, table, rows):
        with db() as connection:
            for row in rows:
                connection.execute("INSERT INTO %s(%s) VALUES(%s)" % (table, ",".join(row), ",".join("?" * len(row))), tuple(row.values()))

    def test_every_order(self):
        ann, bob = self.person("Ann"), self.person("bob")
        space = self.ok("GET", "/communities", ann)[0]["id"]
        self.join(space, ann, bob)
        ids = [str(uuid.uuid4()) for _ in range(8)]
        same = "2026-01-01 00:00:00"  # Items saved in the same second must still have one order.
        people = {"community_id": space, "created_at": same}
        self.insert("community_chat_messages", [{"id": item, "sender_id": ann["id"], "body": "x", **people} for item in ids])
        self.check("/communities/%s/chat" % space, bob, ids, reverse=True)
        self.insert("community_direct_messages", [{"id": item, "sender_id": ann["id"], "recipient_id": bob["id"], "body": "x", **people} for item in ids])
        self.check("/communities/%s/direct-messages/%s" % (space, ann["id"]), bob, ids, reverse=True)
        self.insert("discussions", [{"id": item, "user_id": ann["id"], "title": "t", "body": "x", **people} for item in ids])
        self.insert("community_post_reposts", [{"discussion_id": ids[0], "user_id": bob["id"], "created_at": same}])
        self.check("/communities/%s/discussions" % space, bob, sorted([*ids, ids[0] + "-repost-" + bob["id"]], reverse=True), key="feed_key")
        self.insert("community_post_comments", [{"id": item, "discussion_id": ids[0], "user_id": ann["id"], "body": "x", "created_at": same} for item in ids])
        self.check("/community/posts/%s/comments" % ids[0], bob, ids)
        self.insert("notifications", [{"id": item, "user_id": ann["id"], "kind": "k", "title": "t", "body": "b", "created_at": same} for item in ids])
        self.check("/notifications", ann, ids[::-1])
        self.insert("learning_goals", [{"id": item, "user_id": ann["id"], "title": "t", "due_date": "2030-01-01" if index < 4 else "2030-02-01", "created_at": same} for index, item in enumerate(ids)])
        self.check("/goals", ann, ids)
        self.insert("moderation_reports", [{"id": item, "reporter_id": bob["id"], "target_type": "post", "target_id": item, "category": "spam" if index < 5 else "threat", "reason": "", "created_at": same} for index, item in enumerate(ids)])
        self.check("/moderation/reports", self.person(role="MODERATOR"), ids[5:] + ids[:5])

    def test_members_are_sorted_without_regard_to_case(self):
        people = [self.person(name) for name in ("Zed", "amy", "Bea", "bea", "Cal")]
        space = self.ok("GET", "/communities", people[0])[1]["id"]
        self.join(space, *people)
        names = [name.lower() for page in self.pages("/communities/%s/members" % space, people[0], limit=2, key="display_name") for name in page]
        self.assertEqual(names, ["amy", "bea", "bea", "cal", "zed"])

    def test_a_cursor_gives_no_extra_access(self):
        ann, bob = self.person("Ann"), self.person("Bob")
        for person in (ann, bob):
            self.insert("learning_goals", [{"id": str(uuid.uuid4()), "user_id": person["id"], "title": person["name"], "due_date": "2030-01-01"} for _ in range(4)])
        _, content = self.raw("GET", "/api/v1/goals?limit=1", None, {"Authorization": "Bearer " + ann["token"]})
        cursor = json.loads(content)["meta"]["next_cursor"]
        self.assertTrue(all(goal["title"] == "Bob" for goal in self.ok("GET", "/goals?limit=100&cursor=" + cursor, bob)))

    def test_bad_values(self):
        ann = self.person()
        for cursor in ("nonsense", "e30", "W10", "WzEsMiwzXQ%3D%3D%3D", "W251bGwsMSwxXQ", "WzEwMDAwMDAwMDAwMDAwMDAwMDAwMDAwLDEsMV0", "%C3%A9"):
            with self.subTest(cursor=cursor):
                self.assertEqual(self.call("GET", "/goals?cursor=" + cursor, ann)[0], 400)
        self.assertEqual(self.call("GET", "/goals?limit=many", ann)[0], 400)
        self.assertEqual(self.call("GET", "/goals?limit=-5", ann), (200, []))
        self.assertEqual(self.call("GET", "/goals?limit=99999999999999999999999", ann), (200, []))
