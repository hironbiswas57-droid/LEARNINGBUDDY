"""SQLite connection and schema migration helpers."""

from contextlib import contextmanager
import os
import sqlite3
from pathlib import Path
import threading
from typing import Any, Dict, Iterator, List, Optional

from .config import settings

replica: Any = None  # Set while changes are also copied to hosted storage. See replica.py.


def connect() -> sqlite3.Connection:
    path = Path(settings.database_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(str(path), timeout=10, check_same_thread=False)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA journal_mode = WAL")
    return connection


class _Idle:
    """Connections ready for the next transaction. Opening one reads the whole schema, which costs more than most queries."""

    KEEP = 8

    def __init__(self) -> None:
        self._lock, self._file, self._ready = threading.Lock(), None, []  # type: ignore[var-annotated]

    def take(self) -> Optional[sqlite3.Connection]:
        with self._lock:
            if self._ready and self._file != _file():
                self._empty()  # The settings or the file changed.
            return self._ready.pop() if self._ready else None

    def give(self, connection: sqlite3.Connection, file: Any) -> None:
        with self._lock:
            if self._ready and self._file != file:
                self._empty()
            if file and file == _file() and len(self._ready) < self.KEEP:
                self._file = file
                self._ready.append(connection)
                return
        connection.close()

    def _empty(self) -> None:
        ready: List[sqlite3.Connection] = self._ready
        self._ready = []
        for connection in ready:
            connection.close()

    def close(self) -> None:
        with self._lock:
            self._empty()


def _file() -> Any:
    try:
        details = os.stat(settings.database_path)
    except OSError:
        return None
    return settings.database_path, details.st_dev, details.st_ino


_idle = _Idle()
close_idle = _idle.close  # Call before moving or deleting the database file.


@contextmanager
def db(immediate: bool = False) -> Iterator[sqlite3.Connection]:
    """Open a transaction. Use immediate=True when a check and a write must not be interleaved."""
    connection = _idle.take() or connect()
    file, before = _file(), connection.total_changes
    try:
        if immediate:
            connection.execute("BEGIN IMMEDIATE")
        yield connection
        if replica:
            replica.committing(connection, connection.total_changes != before)
        else:
            connection.commit()
    except BaseException:
        # Closing also undoes the transaction. A connection that saw an error is never used again.
        connection.close()
        raise
    _idle.give(connection, file)


def _migration_files() -> Dict[int, Path]:
    return {int(path.name.split("_", 1)[0]): path for path in sorted((Path(__file__).parent / "migrations").glob("[0-9]*.sql"))}


def migrations_pending() -> bool:
    with db() as connection:
        applied = {row[0] for row in connection.execute("SELECT version FROM schema_migrations")}
    return bool(_migration_files().keys() - applied)


def migrate(up_to: Optional[int] = None) -> None:
    with db() as connection:
        connection.execute("CREATE TABLE IF NOT EXISTS schema_migrations (version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)")
        applied = {row[0] for row in connection.execute("SELECT version FROM schema_migrations")}
        for version, migration in _migration_files().items():
            if version not in applied and (up_to is None or version <= up_to):
                # One transaction per file, so a failed migration leaves nothing half applied.
                connection.executescript("BEGIN IMMEDIATE;\n%s\n;INSERT INTO schema_migrations(version) VALUES (%d);\nCOMMIT;" % (migration.read_text(encoding="utf-8"), version))
