"""SQLite connection and schema migration helpers."""

from contextlib import contextmanager
import sqlite3
from pathlib import Path
from typing import Any, Dict, Iterator, Optional

from .config import settings

replica: Any = None  # Set while changes are also copied to hosted storage. See replica.py.


def connect() -> sqlite3.Connection:
    path = Path(settings.database_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(str(path), timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA journal_mode = WAL")
    return connection


@contextmanager
def db(immediate: bool = False) -> Iterator[sqlite3.Connection]:
    """Open a transaction. Use immediate=True when a check and a write must not be interleaved."""
    connection = connect()
    try:
        if immediate:
            connection.execute("BEGIN IMMEDIATE")
        yield connection
        if replica:
            replica.committing(connection)
        else:
            connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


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
