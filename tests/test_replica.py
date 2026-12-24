"""Hosted storage: nothing saved is lost across restarts, deployments, and failures.

Runs against an in-memory store, and against the Firestore emulator when FIRESTORE_EMULATOR_HOST is set.
"""

import copy
import io
import os
import sqlite3
import tempfile
import threading
import time
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

from learnmate import app, db as database, library, replica, transfer
from learnmate.config import SettingsError, load, settings
from learnmate.db import db
from learnmate.services import cleanup, outbox, storage
from learnmate.services.integrations import SENDERS
from tests.support import ApiTestCase


class MemoryStore:
    def __init__(self):
        self.state, self.documents, self.lock, self.watchers = None, {}, threading.RLock(), []
        self.failing = self.unclear = False
        self.reads = self.writes = 0

    def head(self):
        return copy.deepcopy(self.state)

    def transact(self, change):
        if self.failing:
            raise ConnectionError()
        with self.lock:
            state, documents = change(copy.deepcopy(self.state))
            if state is not None:
                self.state = copy.deepcopy(state)
                self.documents.update(documents)
                self.writes += 1 + len(documents)
                for watcher in list(self.watchers):
                    watcher(copy.deepcopy(state))
            if self.unclear:
                self.unclear = False
                raise TimeoutError()
            return state

    def put(self, path, content):
        if self.failing:
            raise ConnectionError()
        self.documents[path] = content

    def get(self, paths):
        self.reads += len(paths)
        return {path: self.documents[path] for path in paths if path in self.documents}

    def delete(self, paths):
        for path in paths:
            self.documents.pop(path, None)

    def watch(self, changed):
        self.watchers.append(changed)
        return lambda: self.watchers.remove(changed)


class ReplicaCase(ApiTestCase):
    """Each test starts with an empty store and moves between servers that have separate disks."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.template = Path(settings.database_path).with_name("template.db")
        with db() as connection:
            connection.execute("DELETE FROM users")
        with db() as connection:
            connection.execute("VACUUM INTO ?", (str(cls.template),))

    def setUp(self):
        super().setUp()
        self.store = self.new_store()
        # Most tests replace a server that has already gone, so there is nothing to wait for.
        waiting = patch.object(replica, "HANDOVER_SECONDS", 0)
        waiting.start()
        self.addCleanup(waiting.stop)
        self.original = settings.database_path
        self.running = []
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.addCleanup(self.finish)

    def new_store(self):
        return MemoryStore()

    def finish(self):
        for item in self.running:
            item.stop()
        database.replica = None
        object.__setattr__(settings, "database_path", self.original)

    def disk(self, name=None):
        path = Path(self.folder.name) / (name or uuid.uuid4().hex) / "learnmate.db"
        if not path.parent.exists():
            path.parent.mkdir()
            path.write_bytes(self.template.read_bytes())
        object.__setattr__(settings, "database_path", str(path))
        return path

    def boot(self, disk=None, background=False):
        """Start a server. It becomes the one that database.db() uses."""
        database.replica = None
        self.disk(disk)
        server = replica.Replica(self.store)
        server.restore()
        app.migrate()
        server.begin(background)
        self.running.append(server)
        return server

    def goal(self, person, title):
        with db() as connection:
            connection.execute("INSERT INTO learning_goals(id,user_id,title,due_date) VALUES(?,?,?,'2030-01-01')", (str(uuid.uuid4()), person["id"], title))

    def titles(self):
        with db() as connection:
            return [row[0] for row in connection.execute("SELECT title FROM learning_goals ORDER BY rowid")]

    def contents(self):
        """Every copied row, with its row number."""
        with db() as connection:
            return list(replica._all_rows(connection))


class RestoreTests(ReplicaCase):
    def test_every_kind_of_change_survives_a_new_disk(self):
        server = self.boot()
        ann = self.person("Ann")
        for number in range(5):
            self.goal(ann, "goal %d" % number)
        server.flush()
        with db() as connection:
            connection.execute("UPDATE learning_goals SET title='changed' WHERE title='goal 1'")
            connection.execute("DELETE FROM learning_goals WHERE title='goal 2'")
            connection.execute("INSERT INTO learning_materials(id,subject,title,topic,subtopic,level,summary,explanation,structured_content,source_title,source_url,source_dataset,source_record,verification_status) VALUES('contribution-1','Biology','Leaves','Leaves','x','General','s','Leaves hold chloroplasts','{}','t','','d','r','human_reviewed_contribution')")
        server.flush()
        bob = self.person("Bob")
        self.goal(bob, "gone with the account")
        server.flush()
        with db() as connection:
            connection.execute("DELETE FROM users WHERE id=?", (bob["id"],))
        server.flush()
        before = self.contents()
        self.assertFalse(server.pending())

        self.boot()
        self.assertEqual(self.contents(), before)
        self.assertEqual(self.titles(), ["goal 0", "changed", "goal 3", "goal 4"])
        with db() as connection:
            self.assertEqual(connection.execute("PRAGMA foreign_key_check").fetchall(), [])
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM learning_materials_fts WHERE learning_materials_fts MATCH 'chloroplasts'").fetchone()[0], 1)

    def test_values_that_move_between_rows(self):
        server = self.boot()
        ann, bob = self.person(), self.person()
        server.flush()
        with db() as connection:
            for person, email in ((ann, "temporary"), (bob, ann["email"]), (ann, bob["email"])):
                connection.execute("UPDATE users SET email=? WHERE id=?", (email, person["id"]))
        server.flush()
        before = self.contents()
        self.boot()
        self.assertEqual(self.contents(), before)

    def test_snapshots_replace_the_log_and_keep_one_backup_a_day(self):
        server = self.boot()
        ann, now = self.person(), time.time()
        for day in range(10):
            server.clock = lambda day=day: now + day * 86400
            self.goal(ann, "day %d" % day)
            server.flush()
            server.snapshot()
            server.snapshot()
        self.assertEqual(len(server.head["backups"]), replica.KEEP_BACKUPS)
        stored = {item["id"] for item in [server.head["snapshot"], *server.head["backups"]]}
        paths = self.paths()
        self.assertEqual({path.split("/")[1].rsplit("-", 1)[0] for path in paths if path.startswith("snapshots/")}, stored)
        self.assertEqual([path for path in paths if path.startswith("log/")], [])
        self.assertEqual(server.head["trash"], [])
        self.boot()
        self.assertEqual(len(self.titles()), 10)

    def paths(self):
        return sorted(self.store.documents)

    def test_large_changes_are_split(self):
        server = self.boot()
        ann = self.person()
        with patch.object(replica, "PART_BYTES", 2000), patch.object(replica, "LARGEST_BATCH", 1000):
            with db() as connection:
                for _ in range(20):
                    connection.execute("INSERT INTO learning_goals(id,user_id,title,due_date) VALUES(?,?,?,'2030-01-01')", (str(uuid.uuid4()), ann["id"], "".join(uuid.uuid4().hex for _ in range(20))))
            start = server.head["seq"]
            server.flush()
            self.assertGreater(server.head["seq"] - start, 3)
            before = self.contents()
            self.boot()
            self.assertEqual(self.contents(), before)

    def test_accounts_on_an_unknown_disk_are_kept_aside(self):
        self.boot()
        database.replica = None
        path = self.disk("other")
        self.person("Local only")
        self.boot("other")
        self.assertEqual(len(list(path.parent.glob("learnmate.db.before-restore-*"))), 1)

    def test_an_older_schema_is_upgraded(self):
        latest = max(database._migration_files())
        older = {version: file for version, file in database._migration_files().items() if version < latest}
        with patch.object(database, "_migration_files", return_value=older):
            self.disk("old").unlink()
            database.migrate()
            server = self.boot("old")
            self.goal(self.person(), "from an older release")
            server.flush()
        self.boot()
        self.assertEqual(self.titles(), ["from an older release"])
        self.assertFalse(database.migrations_pending())
        with patch.object(database, "_migration_files", return_value=older), self.assertRaises(SettingsError):
            self.boot()


class FailureTests(ReplicaCase):
    def test_changes_wait_while_storage_is_down(self):
        server = self.boot()
        ann = self.person()
        self.store.failing = True
        self.goal(ann, "during the outage")
        with self.assertRaises(ConnectionError):
            server.flush()
        self.store.failing = False
        self.goal(ann, "after")
        server.flush()
        self.boot()
        self.assertEqual(self.titles(), ["during the outage", "after"])

    def test_repeating_an_unclear_save_changes_nothing(self):
        server = self.boot()
        ann = self.person()
        self.goal(ann, "once")
        self.store.unclear = True
        with self.assertRaises(TimeoutError):
            server.flush()
        server.flush()
        self.boot()
        self.assertEqual(self.titles(), ["once"])

    def test_a_crash_keeps_changes_on_a_disk_that_survived(self):
        server = self.boot("same")
        ann = self.person()
        server.flush()
        self.goal(ann, "not copied yet")
        following = self.boot("same")
        self.assertEqual(self.titles(), ["not copied yet"])
        following.flush()
        self.boot()
        self.assertEqual(self.titles(), ["not copied yet"])

    def test_a_replaced_server_cannot_save(self):
        old = self.boot("old")
        ann = self.person()
        old.flush()
        self.boot("new")
        self.disk("old")
        self.goal(ann, "too late")
        with self.assertRaises(replica.Fenced):
            old.flush()

    def test_storage_that_cannot_be_read_stops_startup(self):
        server = self.boot()
        self.goal(self.person(), "x")
        server.flush()
        self.store.delete(["log/%010d" % server.head["seq"]])
        with self.assertRaises(RuntimeError):
            self.boot()


class HandoverTests(ReplicaCase):
    def test_a_new_server_gets_every_accepted_change(self):
        """One person keeps saving while a new server starts, as in a deployment."""
        old = self.boot("old", background=True)
        old_path, accepted, refused = settings.database_path, [], []
        ann = self.person()

        def save(number):
            # Uses the old server directly, because the tests share one process.
            connection = sqlite3.connect(old_path, timeout=10)
            try:
                connection.execute("INSERT INTO learning_goals(id,user_id,title,due_date) VALUES(?,?,?,'2030-01-01')", (str(uuid.uuid4()), ann["id"], "goal %d" % number))
                old.committing(connection, True)
                accepted.append("goal %d" % number)
            except replica.HandedOver:
                refused.append(number)
            finally:
                connection.close()

        def keep_saving():
            for number in range(2000):
                save(number)
                if len(refused) > 3:
                    return
                time.sleep(0.005)
        original_connect, thread = database.connect, threading.Thread(target=keep_saving)

        def connect():
            # The old server's thread keeps reading its own disk.
            if threading.current_thread().name != "replica":
                return original_connect()
            connection = sqlite3.connect(old_path, timeout=10)
            connection.row_factory = sqlite3.Row
            return connection
        with patch.object(database, "connect", connect), patch.object(replica, "HANDOVER_SECONDS", 10):
            thread.start()
            time.sleep(0.3)
            started = time.monotonic()
            self.boot("new")
            self.assertLess(time.monotonic() - started, 10)
            thread.join()
        self.assertTrue(accepted and refused)
        self.assertEqual(self.titles(), accepted)

    def test_requests_get_a_clear_answer_during_the_change(self):
        server = self.boot()
        ann = self.person()
        server.close()
        self.assertEqual(self.call("POST", "/goals", ann, {"title": "Read", "due_date": "2030-01-01"}), (503, "restarting"))
        self.assertEqual(self.call("GET", "/goals", ann), (200, []))
        self.assertEqual(self.call("GET", "/health/ready")[0], 503)
        self.assertEqual(self.call("GET", "/health/live")[0], 200)


class QuotaTests(ReplicaCase):
    def test_copying_slows_down_to_stay_inside_the_free_quota(self):
        server = self.boot()
        now = 1_800_000_000.0 - (1_800_000_000 - 8 * 3600) % 86400
        written = 0
        server.head = {**server.head, "day": replica._quota_day(now), "writes": 0}
        end = now + 86400
        while now < end:  # Someone changes something all day long.
            server.clock = lambda now=now: now
            now += server.wait_seconds()
            written += 2
            server.head["writes"] = written
        self.assertLessEqual(written, replica.DAILY_WRITES + 2)

    def test_a_restart_reads_little(self):
        server = self.boot()
        ann = self.person()
        for number in range(30):
            self.goal(ann, str(number))
            server.flush()
        self.store.reads = 0
        self.boot()
        self.assertLess(self.store.reads, 40)

    def test_an_open_video_room_does_not_use_the_quota(self):
        server = self.boot()
        host, guest = self.person(), self.person()
        room = self.room(host, guest)
        server.flush()
        for person in (host, guest):
            self.ok("GET", room + "/room-state?after=0", person)
        with db() as connection:
            self.assertEqual([tuple(row) for row in connection.execute("SELECT name,key FROM replica_changes")], [])
            connection.execute("UPDATE live_sessions SET last_active_at=datetime('now','-1 hour')")
            connection.execute("UPDATE session_participants SET last_seen_at=datetime('now','-1 hour')")
        self.boot()
        state = self.ok("GET", room + "/room-state?after=0", host)
        self.assertEqual(len(state["participants"]), 2, "a restart must not end a call")
        self.ok("POST", room + "/signals", guest, {"recipient_id": host["id"], "signal_type": "offer", "payload": {"type": "offer", "sdp": "v=0"}})
        self.assertGreater(self.ok("GET", room + "/room-state?after=0", host)["cursor"], 1_000_000)


class FileTests(ReplicaCase):
    def test_files_move_to_a_new_disk_and_can_be_removed(self):
        self.boot()
        content = os.urandom(2_300_000)
        storage.save(storage.DOCUMENTS, "a.pdf", io.BytesIO(content))
        self.boot()
        self.assertEqual(storage.path_for(storage.DOCUMENTS, "a.pdf").read_bytes(), content)
        storage.delete(storage.DOCUMENTS, "a.pdf")
        self.assertTrue(outbox.deliver_next(SENDERS))
        self.assertFalse(storage.path_for(storage.DOCUMENTS, "a.pdf").exists())
        self.assertFalse(storage.path_for(storage.DOCUMENTS, "missing.pdf").exists())

    def test_expired_records_are_removed(self):
        self.boot()
        ann = self.person()
        with db() as connection:
            connection.execute("INSERT INTO sessions(id,user_id,refresh_hash,expires_at) VALUES('old',?,'x',1)", (ann["id"],))
            for item, kind, read, age in (("a", "community_dm", None, "-91 days"), ("b", "moderation_notice", None, "-91 days"), ("c", "community_dm", None, "-1 day")):
                connection.execute("INSERT INTO notifications(id,user_id,kind,title,read_at,created_at) VALUES(?,?,?,'t',?,datetime('now',?))", (item, ann["id"], kind, read, age))
        self.assertEqual(cleanup.run(), 2)
        self.assertEqual(cleanup.run(), 0)
        self.assertEqual(self.ok("GET", "/auth/me", ann)["id"], ann["id"])
        with db() as connection:
            self.assertEqual([row[0] for row in connection.execute("SELECT id FROM notifications ORDER BY id")], ["b", "c"])

    def test_uploads_stop_before_storage_is_full(self):
        self.boot()
        with patch.object(storage, "settings", type("Limit", (), {"file_storage_mb": 0, "file_storage_per_person_mb": 60, "database_path": settings.database_path})), self.assertRaises(Exception) as caught:
            storage.save(storage.DOCUMENTS, "b.pdf", io.BytesIO(b"x"))
        self.assertEqual(caught.exception.code, "storage_full")


class TransferTests(ReplicaCase):
    def test_backup_and_restore(self):
        server = self.boot()
        ann = self.person("Ann")
        self.goal(ann, "keep me")
        with db() as connection:
            connection.execute("INSERT INTO learning_documents(id,user_id,title,storage_key,byte_size) VALUES('d',?,'Notes','d.pdf',5)", (ann["id"],))
        storage.save(storage.DOCUMENTS, "d.pdf", io.BytesIO(b"%PDF-"))
        server.flush()
        folder = Path(self.folder.name)
        backup = folder / "out" / "backup.db"
        backup.parent.mkdir()
        exported = transfer.export(replica.Replica(self.store), backup)
        self.assertEqual((backup.parent / "uploads" / "d.pdf").read_bytes(), b"%PDF-")

        # Another project's empty storage receives the backup.
        self.store = self.new_store()
        self.assertEqual(transfer.restore(replica.Replica(self.store), backup), exported)
        self.boot()
        self.assertEqual(self.titles(), ["keep me"])
        self.assertEqual(storage.path_for(storage.DOCUMENTS, "d.pdf").read_bytes(), b"%PDF-")
        with self.assertRaises(SettingsError):
            transfer.restore(replica.Replica(self.store), backup)
        with self.assertRaises(SettingsError):
            transfer.export(replica.Replica(self.store), backup)

    def test_a_bad_import_can_be_undone(self):
        server = self.boot()
        self.goal(self.person(), "good")
        server.flush()
        server.snapshot()
        day = server.head["snapshot"]["day"]
        server.close()
        database.replica = None
        wrong = self.disk("wrong")
        copy_of_store = replica.Replica(self.store)
        transfer.restore(copy_of_store, wrong, replace=True)
        self.boot().snapshot()
        self.assertEqual(self.titles(), [])
        (kept,) = [item for item in self.store.head()["backups"] if item["day"] == day]
        transfer.export(replica.Replica(self.store), Path(self.folder.name) / "undo.db", kept["id"])
        self.assertEqual(self.titles(), ["good"])


class LibraryTests(ReplicaCase):
    def test_a_new_server_starts_from_the_prebuilt_library(self):
        prebuilt = Path(self.folder.name) / "library.db"
        with patch.object(library, "PREBUILT", prebuilt):
            prebuilt.write_bytes(self.template.read_bytes())
            target = Path(self.folder.name) / "fresh" / "learnmate.db"
            object.__setattr__(settings, "database_path", str(target))
            library.start_from_prebuilt()
            self.assertFalse(database.migrations_pending())
            person = self.person()
            library.start_from_prebuilt()  # Never replaces a database that exists.
            with db() as connection:
                self.assertTrue(connection.execute("SELECT 1 FROM users WHERE id=?", (person["id"],)).fetchone())


class SettingsTests(unittest.TestCase):
    def test_credentials_are_checked_without_being_shown(self):
        for value in ("secret-text", "[]", '{"project_id":"secret-text"}'):
            with self.subTest(value=value), self.assertRaises(SettingsError) as caught:
                load({"FIRESTORE_CREDENTIALS": value})
            self.assertNotIn("secret-text", str(caught.exception))


@unittest.skipUnless(os.getenv("FIRESTORE_EMULATOR_HOST"), "needs the Firestore emulator")
class EmulatorTests(ReplicaCase):
    """The same promises against Firestore itself."""

    def new_store(self):
        from learnmate.firestore import FirestoreStore
        return FirestoreStore.connect("", "test-" + uuid.uuid4().hex[:8])

    test_changes = RestoreTests.test_every_kind_of_change_survives_a_new_disk
    test_handover = HandoverTests.test_a_new_server_gets_every_accepted_change
    test_fencing = FailureTests.test_a_replaced_server_cannot_save
    test_files = FileTests.test_files_move_to_a_new_disk_and_can_be_removed
    test_snapshots = RestoreTests.test_snapshots_replace_the_log_and_keep_one_backup_a_day

    def paths(self):
        root = self.store._root
        return sorted("%s/%s" % (group.id, item.id) for group in root.collections() for item in group.stream())


if __name__ == "__main__":
    unittest.main()
