"""Keeps a durable copy of the working SQLite database in Firestore, within its free quota.

SQLite answers every request. Triggers note which rows changed, and a background thread copies those rows to a log
in Firestore every few seconds. A new server loads the last snapshot and the log after it. See docs/data-model.md.

Only one server may write. A new server asks the current one to hand over, and `epoch` stops an old one from writing.
"""

from datetime import datetime, timedelta, timezone
import gzip
import io
import json
import logging
import os
from pathlib import Path
import signal
import sqlite3
import threading
import time
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple
import uuid

from . import db as database
from .config import SettingsError, settings
from .services.errors import ServiceError

log = logging.getLogger(__name__)

PART_BYTES = 1_000_000  # A Firestore document holds at most 1 MiB.
LARGEST_BATCH = 7  # Parts in one log entry. More than this becomes a snapshot.
DAILY_WRITES = 18_000  # The free quota is 20,000 writes. The rest is left for files.
FLUSH_SECONDS = 2.0
SNAPSHOT_AFTER = 300  # Log entries. Each one is a read when a server starts.
KEEP_BACKUPS = 7
HANDOVER_SECONDS = 25
LEFTOVER_SECONDS = 600

# The study library is built into the release. Call signals and web excerpts are only useful for minutes.
_NOT_COPIED = {"schema_migrations", "science_dataset_imports", "session_signals", "training_temp", "replica_changes", "replica_state"}
_NOT_COPIED_PREFIXES = ("sqlite_", "math_reference", "learning_materials_fts", "stem_guide")
_LIBRARY = "learning_materials"
_CONTRIBUTED = "contribution-%"
_IGNORED_COLUMNS = {"last_seen_at", "last_active_at"}  # These change every few seconds while a video room is open.


class HandedOver(ServiceError):
    def __init__(self) -> None:
        super().__init__("restarting", "LearnMate is updating. Please try again in a minute.", 503)


class Fenced(RuntimeError):
    """Another server has taken over."""


def _tables(connection) -> List[str]:
    names = [row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
    return [name for name in names if name not in _NOT_COPIED and not name.startswith(_NOT_COPIED_PREFIXES)]


def _columns(connection, table: str) -> List[str]:
    return [row[1] for row in connection.execute("PRAGMA table_info(%s)" % table)]


def _key(table: str) -> str:
    # Library rows are renumbered by each release, so contributed notes are identified by their own ID.
    return "id" if table == _LIBRARY else "rowid"


def install_triggers(connection) -> None:
    connection.execute("CREATE TABLE IF NOT EXISTS replica_changes(seq INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, key NOT NULL)")
    connection.execute("CREATE TABLE IF NOT EXISTS replica_state(one INTEGER PRIMARY KEY CHECK(one=1), epoch INTEGER NOT NULL, seq INTEGER NOT NULL)")
    for table in _tables(connection):
        key = _key(table)
        columns = ",".join(name for name in _columns(connection, table) if name not in _IGNORED_COLUMNS)
        for event, row in (("INSERT", "NEW"), ("UPDATE OF " + columns, "NEW"), ("DELETE", "OLD")):
            only = " WHEN %s.id LIKE '%s'" % (row, _CONTRIBUTED) if table == _LIBRARY else ""
            connection.execute("CREATE TRIGGER replica_%s_%s AFTER %s ON %s%s BEGIN INSERT INTO replica_changes(name,key) VALUES('%s',%s.%s); END"
                               % (event.split()[0].lower(), table, event, table, only, table, row, key))


def remove_triggers(connection) -> None:
    for row in connection.execute("SELECT name FROM sqlite_master WHERE type='trigger' AND name LIKE 'replica~_%' ESCAPE '~'").fetchall():
        connection.execute("DROP TRIGGER " + row[0])


# --- Encoding: one JSON list per line. ["t", table, columns] applies to the lines after it, until the next one.

def _pack(lines: Iterable[list]) -> bytes:
    buffer = io.BytesIO()
    with gzip.GzipFile(fileobj=buffer, mode="wb", compresslevel=6, mtime=0) as stream:
        for line in lines:
            stream.write(json.dumps(line, ensure_ascii=False, separators=(",", ":")).encode() + b"\n")
    return buffer.getvalue()


def _split(content: bytes) -> List[bytes]:
    return [content[start:start + PART_BYTES] for start in range(0, len(content), PART_BYTES)]


def _all_rows(connection) -> Iterable[list]:
    for table in _tables(connection):
        columns = _columns(connection, table)
        yield ["t", table, columns]
        only = " WHERE id LIKE '%s'" % _CONTRIBUTED if table == _LIBRARY else ""
        for row in connection.execute("SELECT %s,%s FROM %s%s ORDER BY rowid" % (_key(table), ",".join(columns), table, only)):
            yield ["r", row[0], list(row)[1:]]


def _changed_rows(connection, last: int) -> Iterable[list]:
    changed: Dict[str, list] = {}
    for row in connection.execute("SELECT DISTINCT name,key FROM replica_changes WHERE seq<=?", (last,)):
        changed.setdefault(row[0], []).append(row[1])
    present: Dict[str, list] = {}
    # Deletions come first, so a value that moved between two rows never clashes.
    for table, keys in changed.items():
        columns = _columns(connection, table)
        yield ["t", table, columns]
        for key in keys:
            row = connection.execute("SELECT %s FROM %s WHERE %s=?" % (",".join(columns), table, _key(table)), (key,)).fetchone()
            if row is None:
                yield ["d", key]
            else:
                present.setdefault(table, []).append(key)
    for table, keys in present.items():
        columns = _columns(connection, table)
        yield ["t", table, columns]
        for key in keys:
            row = connection.execute("SELECT %s FROM %s WHERE %s=?" % (",".join(columns), table, _key(table)), (key,)).fetchone()
            yield ["r", key, list(row)]


def _apply(connection, content: bytes) -> None:
    table, insert = "", ""
    with gzip.GzipFile(fileobj=io.BytesIO(content)) as stream:
        for raw in stream:
            line = json.loads(raw)
            if line[0] == "t":
                table = line[1]
                names = line[2] if table == _LIBRARY else ["rowid", *line[2]]
                insert = "INSERT OR REPLACE INTO %s(%s) VALUES(%s)" % (table, ",".join(names), ",".join("?" * len(names)))
            elif line[0] == "r":
                connection.execute(insert, line[2] if table == _LIBRARY else [line[1], *line[2]])
            else:
                connection.execute("DELETE FROM %s WHERE %s=?" % (table, _key(table)), (line[1],))


def _quota_day(now: float) -> str:
    # The free quota resets at midnight Pacific time. An hour of difference in summer does not matter here.
    return datetime.fromtimestamp(now, timezone(timedelta(hours=-8))).date().isoformat()


class Replica:
    def __init__(self, store: Any, clock: Callable[[], float] = time.time):
        self.store, self.clock = store, clock
        self.owner = uuid.uuid4().hex
        self.head: Dict[str, Any] = {}
        self.closed = False  # No local change may be saved once this is set.
        self._commit = threading.Lock()  # Held while saving locally.
        self._sync = threading.RLock()  # Held while copying.
        self._stopping, self._wake = threading.Event(), threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._unwatch: Callable[[], None] = lambda: None
        self._extra_writes = 0
        self.failures = 0  # Copies that failed in a row.
        self._released = False
        self._wanted = self._replaced = False  # Set by the watcher, and never cleared.
        self._unfinished: Dict[str, int] = {}  # Snapshots that may not have been recorded, and their parts.

    # --- Starting

    def restore(self) -> None:
        """Take over from any other server, then make the local database match the stored copy."""
        previous = self.claim()
        if not previous:
            return
        latest = max(database._migration_files())
        if previous["schema"] > latest:
            raise SettingsError("LearnMate cannot start:\n- The stored data was saved by a newer release. Deploy that release or a later one.")
        if self._local_is_ahead(previous):
            if previous["schema"] != latest:
                with database.db() as connection:  # They name columns that a migration may change.
                    remove_triggers(connection)
            log.info("Continuing with the local database, which has every stored change.")
            return
        self._set_aside(rebuild=previous["schema"] != latest)
        self.load(previous)
        log.info("Restored the database from storage (log entry %d).", previous["seq"])

    def load(self, head: Dict[str, Any]) -> None:
        """Fill the local database, at the version the data was saved with."""
        database.migrate(head["schema"])
        connection = database.connect()
        try:
            connection.execute("PRAGMA foreign_keys = OFF")
            connection.execute("BEGIN IMMEDIATE")
            remove_triggers(connection)
            for table in _tables(connection):
                connection.execute("DELETE FROM " + table + (" WHERE id LIKE '%s'" % _CONTRIBUTED if table == _LIBRARY else ""))
            for content in self._stored(head):
                _apply(connection, content)
            # Activity times are not copied, so treat open rooms as active now. People who really left time out again.
            connection.execute("UPDATE session_participants SET last_seen_at=CURRENT_TIMESTAMP WHERE status='joined'")
            connection.execute("UPDATE live_sessions SET last_active_at=CURRENT_TIMESTAMP WHERE status='live'")
            # Browsers remember the last signal they read, so numbering must never go back.
            connection.execute("DELETE FROM sqlite_sequence WHERE name='session_signals'")
            connection.execute("INSERT INTO sqlite_sequence(name,seq) VALUES('session_signals',?)", (int(self.clock() * 1000),))
            connection.commit()
        finally:
            connection.close()

    def begin(self, background: bool = True) -> None:
        """Start noting changes. Call after migrations and built-in content are in place."""
        with database.db(immediate=True) as connection:
            remove_triggers(connection)
            install_triggers(connection)
        snapshot = self.head.get("snapshot")
        # Migrations and seeding run before the triggers exist, so save their result as a whole when it may differ.
        if not snapshot or self.head["seq"] - snapshot["seq"] > 50 or self.head["release"] != _release():
            self.snapshot()
        else:
            self._remember(0)
        database.replica = self
        if background:
            self._unwatch = self.store.watch(self._head_changed)
            self._thread = threading.Thread(target=self._run, name="replica", daemon=True)
            self._thread.start()

    def claim(self) -> Dict[str, Any]:
        """Become the only writer. Returns the state before this server took over, or nothing for a new deployment."""
        def ask(head):
            return ({**head, "wanted": self.owner}, {}) if head and head.get("owner") else (None, {})
        waiting = self.store.transact(ask)
        deadline = time.monotonic() + HANDOVER_SECONDS
        while waiting and time.monotonic() < deadline:
            time.sleep(0.5)
            waiting = (self.store.head() or {}).get("owner")
        before: Dict[str, Any] = {}

        def take(head):
            before.clear()
            before.update(head or {})
            start = head or {"epoch": 0, "seq": 0, "schema": 0, "release": "", "snapshot": None, "backups": [], "trash": [], "day": "", "writes": 0}
            return {**start, "epoch": start["epoch"] + 1, "owner": self.owner, "wanted": None}, {}
        self.head = self.store.transact(take)
        return before if before.get("snapshot") else {}

    def _local_is_ahead(self, previous: Dict[str, Any]) -> bool:
        """True after a crash on a disk that survived: changes that were not copied yet are still here."""
        if not Path(settings.database_path).is_file():
            return False
        connection = database.connect()
        try:
            state = connection.execute("SELECT epoch,seq FROM replica_state").fetchone()
        except sqlite3.OperationalError:
            return False
        finally:
            connection.close()
        return bool(state) and tuple(state) == (previous["epoch"], previous["seq"])

    @staticmethod
    def _set_aside(rebuild: bool) -> None:
        """Never delete a database that holds accounts this copy does not know about."""
        path = Path(settings.database_path)
        if not path.is_file():
            return
        database.close_idle()
        connection = database.connect()
        try:
            has_people = bool(connection.execute("SELECT 1 FROM users LIMIT 1").fetchone())
        except sqlite3.OperationalError:
            has_people = False
        finally:
            connection.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            connection.close()
        if has_people:
            path.rename(path.with_name("%s.before-restore-%d" % (path.name, time.time())))
        elif rebuild:
            path.unlink()
        else:
            return
        for suffix in ("-wal", "-shm"):
            Path(str(path) + suffix).unlink(missing_ok=True)

    def _stored(self, head: Dict[str, Any]) -> Iterable[bytes]:
        snapshot = head["snapshot"]
        yield self._read_parts(["snapshots/%s-%d" % (snapshot["id"], part) for part in range(snapshot["parts"])])
        paths = ["log/%010d" % seq for seq in range(snapshot["seq"] + 1, head["seq"] + 1)]
        found = self.store.get(paths)
        pending: List[bytes] = []
        for path in paths:
            if path not in found:
                raise RuntimeError("A stored change is missing: " + path)
            pending.append(found[path]["data"])
            if found[path]["last"]:
                yield b"".join(pending)
                pending = []

    def _read_parts(self, paths: List[str]) -> bytes:
        found = self.store.get(paths)
        if len(found) != len(paths):
            raise RuntimeError("Part of a stored snapshot is missing.")
        return b"".join(found[path]["data"] for path in paths)

    # --- Copying

    def committing(self, connection, changed: bool) -> None:
        """Save a local transaction, unless this server has handed over."""
        with self._commit:
            if self.closed and changed:
                raise HandedOver()
            connection.commit()

    def pending(self) -> bool:
        connection = database.connect()
        try:
            return bool(connection.execute("SELECT 1 FROM replica_changes LIMIT 1").fetchone())
        finally:
            connection.close()

    def _remember(self, last: int) -> None:
        connection = database.connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute("DELETE FROM replica_changes WHERE seq<=?", (last,))
            connection.execute("INSERT OR REPLACE INTO replica_state(one,epoch,seq) VALUES(1,?,?)", (self.head["epoch"], self.head["seq"]))
            connection.commit()
        finally:
            connection.close()

    def _read(self, rows: Callable[[Any, int], Iterable[list]]) -> Tuple[int, bytes]:
        connection = database.connect()
        try:
            connection.execute("BEGIN")
            last = connection.execute("SELECT COALESCE(MAX(seq),0) FROM replica_changes").fetchone()[0]
            return last, _pack(rows(connection, last))
        finally:
            connection.close()

    def _change_head(self, change: Callable[[Dict[str, Any]], Tuple[Dict[str, Any], Dict[str, Any]]], writes: int) -> None:
        day, extra = _quota_day(self.clock()), self._extra_writes

        def step(head):
            if not head or head["epoch"] != self.head["epoch"]:
                raise Fenced("Another server has taken over.")
            changed, documents = change(head)
            used = head["writes"] if head["day"] == day else 0
            return {**changed, "day": day, "writes": used + writes + extra + 1}, documents
        self.head = self.store.transact(step)
        self._extra_writes -= extra

    def flush(self) -> bool:
        """Copy the rows that changed. Safe to repeat after an unclear failure, because rows are stored whole."""
        with self._sync:
            last, content = self._read(_changed_rows)
            if not last:
                return False
            parts = _split(content)
            if len(parts) > LARGEST_BATCH:
                self.snapshot()
                return True

            def add(head):
                documents = {"log/%010d" % (head["seq"] + number): {"data": part, "last": number == len(parts)} for number, part in enumerate(parts, 1)}
                return {**head, "seq": head["seq"] + len(parts)}, documents
            self._change_head(add, len(parts))
            self._remember(last)
            return True

    def snapshot(self, keep_previous: bool = False) -> None:
        """Save everything as one compressed copy, so a new server has less to read. Also serves as a daily backup."""
        with self._sync:
            last, content = self._read(lambda connection, _last: _all_rows(connection))
            parts, name, now = _split(content), uuid.uuid4().hex[:12], self.clock()
            self._unfinished[name] = len(parts)
            for number, part in enumerate(parts):
                self.store.put("snapshots/%s-%d" % (name, number), {"data": part})
            with database.db() as connection:
                schema = connection.execute("SELECT MAX(version) FROM schema_migrations").fetchone()[0]

            def replace(head):
                current = {"id": name, "parts": len(parts), "seq": head["seq"], "day": _quota_day(now), "schema": schema}
                kept: List[Dict[str, Any]] = []
                old = [item for item in [head["snapshot"], *head["backups"]] if item]
                if keep_previous and head["snapshot"]:
                    kept.append({**old.pop(0), "replaced": True})
                days = {current["day"]}
                for item in old:  # Newest first: keep the last one of each earlier day, and anything an import replaced.
                    if len(kept) < KEEP_BACKUPS and (item.get("replaced") or item["day"] not in days):
                        days.add("" if item.get("replaced") else item["day"])
                        kept.append(item)
                trash = ["snapshots/%s-%d" % (item["id"], number) for item in old if item not in kept for number in range(item["parts"])]
                first = head["snapshot"]["seq"] + 1 if head["snapshot"] else 1
                trash += ["log/%010d" % seq for seq in range(first, head["seq"] + 1)]
                # A failed attempt may still have been recorded, so check before removing its parts.
                known = {name, *(item["id"] for item in [head["snapshot"], *head["backups"]] if item)}
                trash += ["snapshots/%s-%d" % (other, number) for other, count in self._unfinished.items() if other not in known for number in range(count)]
                return {**head, "snapshot": current, "backups": kept, "schema": schema, "release": _release(), "trash": head["trash"] + trash}, {}
            self._change_head(replace, len(parts))
            self._unfinished.clear()
            self._remember(last)
            self._empty_trash()

    def _empty_trash(self) -> None:
        trash = self.head["trash"]
        if not trash:
            return
        try:
            self.store.delete(trash)
            self._change_head(lambda head: ({**head, "trash": [path for path in head["trash"] if path not in set(trash)]}, {}), 0)
        except Fenced:
            raise
        except Exception as exc:
            log.warning("Old stored data will be removed later (%s).", type(exc).__name__)

    def wait_seconds(self) -> float:
        """Copy every two seconds, then slow down once half of the day's free writes are used."""
        now = self.clock()
        if self.head["day"] != _quota_day(now) or self.head["writes"] < DAILY_WRITES / 2:
            return FLUSH_SECONDS
        left_today = 86_400 - (now - 8 * 3600) % 86_400
        return max(FLUSH_SECONDS, left_today / max(1.0, (DAILY_WRITES - self.head["writes"]) / 2))

    def _run(self) -> None:
        allowed = 0.0
        while not self._stopping.is_set():
            self._wake.wait(0.5)
            self._wake.clear()
            try:
                if self._replaced:
                    raise Fenced("Another server has taken over.")
                if self._wanted or self.head.get("wanted") not in (None, self.owner):
                    self.close()
                    return self._leave()
                if time.monotonic() < allowed or not self.pending():
                    continue
                self.flush()
                snapshot = self.head["snapshot"]
                if self.head["seq"] - snapshot["seq"] >= SNAPSHOT_AFTER or snapshot["day"] != _quota_day(self.clock()):
                    self.snapshot()
                self.failures, allowed = 0, time.monotonic() + self.wait_seconds()
            except Fenced:
                log.error("Another server has taken over. This one stopped saving changes.")
                with self._commit:
                    self.closed = True
                return self._leave()
            except Exception as exc:
                self.failures += 1
                allowed = time.monotonic() + min(300, 5 * 2 ** self.failures)
                log.error("Changes could not be copied to storage (%s). Attempt %d.", type(exc).__name__, self.failures)

    def _head_changed(self, head: Dict[str, Any]) -> None:
        # Kept apart from self.head, which a copy that is under way replaces.
        self._replaced = self._replaced or head.get("epoch", 0) > self.head["epoch"]
        self._wanted = self._wanted or head.get("wanted") not in (None, self.owner)
        if self._replaced or self._wanted:
            self._wake.set()

    def close(self) -> None:
        """Stop accepting changes, copy what is left, and let another server take over."""
        with self._commit:
            self.closed = True
        with self._sync:
            if self._released:
                return
            while self.flush():
                pass
            self._change_head(lambda head: ({**head, "owner": None}, {}), 0)
            self._released = True
        log.info("Every change is stored. Another server can take over.")

    def _leave(self) -> None:
        """The host normally stops a replaced server. If it does not, stop, so that a fresh one can start."""
        if not self._stopping.wait(LEFTOVER_SECONDS):
            log.error("This server was replaced but is still running, so it is stopping.")
            os.kill(os.getpid(), signal.SIGTERM)

    def stop(self) -> None:
        self._stopping.set()
        self._wake.set()
        if self._thread:
            self._thread.join(timeout=15)
        try:
            self.close()
        except Exception as exc:
            log.error("The last changes could not be stored (%s).", type(exc).__name__)
        self._unwatch()
        if database.replica is self:
            database.replica = None

    # --- Files

    def save_file(self, name: str, stream: Any) -> None:
        stream.seek(0)
        size = stream.seek(0, 2)
        stream.seek(0)
        parts = max(1, -(-size // PART_BYTES))
        for number in range(parts):
            self.store.put("files/%s-%d" % (name, number), {"data": stream.read(PART_BYTES), "parts": parts})
        self._extra_writes += parts

    def load_file(self, name: str) -> Optional[bytes]:
        first = self.store.get(["files/%s-0" % name])
        if not first:
            return None
        (start,) = first.values()
        rest = ["files/%s-%d" % (name, number) for number in range(1, start["parts"])]
        return start["data"] + (self._read_parts(rest) if rest else b"")

    def delete_file(self, name: str) -> None:
        first = self.store.get(["files/%s-0" % name])
        for document in first.values():
            # The first part goes last, so an interrupted deletion can be repeated.
            self.store.delete(["files/%s-%d" % (name, number) for number in reversed(range(document["parts"]))])


def _release() -> str:
    """Changes when a migration or the built-in content may have changed."""
    return os.getenv("RENDER_GIT_COMMIT", "")[:12] or "schema-%d" % max(database._migration_files())


def configured() -> Optional[Replica]:
    if not settings.firestore_credentials and not os.getenv("FIRESTORE_EMULATOR_HOST"):
        return None
    from .firestore import FirestoreStore  # The Windows app does not include this client.
    return Replica(FirestoreStore.connect(settings.firestore_credentials, settings.firestore_namespace))
