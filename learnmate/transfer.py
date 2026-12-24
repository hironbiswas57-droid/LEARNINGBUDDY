"""Inspect, back up, and restore hosted storage.

    python -m learnmate.transfer status
    python -m learnmate.transfer export backup.db [--backup 2026-01-31]
    python -m learnmate.transfer import backup.db [--replace]

Uses the same FIRESTORE_CREDENTIALS and FIRESTORE_NAMESPACE as the app. Import stops the running server from saving,
so restart it afterwards. Uploaded files are read from and written to the folders beside the database file.
"""

import argparse
from pathlib import Path
import shutil
import sys
import tempfile
from typing import Any, Dict, List, Optional

from . import db as database, replica
from .config import SettingsError, settings
from .services import storage


def _use(path: Path) -> None:
    object.__setattr__(settings, "database_path", str(path))


def _files() -> List[Any]:
    with database.db() as connection:
        rows = connection.execute("SELECT 'uploads' AS folder,storage_key FROM learning_documents UNION ALL SELECT 'community_uploads',storage_key FROM community_files").fetchall()
    return [(row[0], row[1]) for row in rows]


def counts() -> Dict[str, int]:
    with database.db() as connection:
        found = {}
        for table in replica._tables(connection):
            only = " WHERE id LIKE '%s'" % replica._CONTRIBUTED if table == replica._LIBRARY else ""
            if number := connection.execute("SELECT COUNT(*) FROM %s%s" % (table, only)).fetchone()[0]:
                found[table] = number
        return found


def export(copy: replica.Replica, target: Path, day: Optional[str] = None) -> Dict[str, int]:
    """Write stored data to a new database file. Changes nothing in storage."""
    if target.exists():
        raise SettingsError("%s already exists. Choose a new file name." % target)
    head = copy.store.head()
    if not head or not head["snapshot"]:
        raise SettingsError("Nothing is stored yet.")
    if day:
        chosen = next((item for item in [head["snapshot"], *head["backups"]] if day in (item["day"], item["id"])), None)
        if not chosen:
            raise SettingsError("There is no such backup. Run status to see the list.")
        head = {**head, "snapshot": chosen, "seq": chosen["seq"], "schema": chosen["schema"]}
    _use(target)
    copy.load(head)
    for folder, key in _files():
        content = copy.load_file(folder + "-" + key)
        if content is None:
            print("Missing file: %s/%s" % (folder, key), file=sys.stderr)
            continue
        path = target.parent / folder / key
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    return counts()


def restore(copy: replica.Replica, source: Path, replace: bool = False) -> Dict[str, int]:
    """Make a database file the stored data. The data it replaces stays in the list of backups."""
    if not source.is_file():
        raise SettingsError("%s was not found." % source)
    head = copy.store.head()
    if head and head["snapshot"] and not replace:
        raise SettingsError("Storage already has data. Export a backup first, then add --replace.")
    with tempfile.TemporaryDirectory() as folder:
        # Work on a copy, so the original is never upgraded or changed.
        _use(source)
        working = Path(folder) / "import.db"
        connection = database.connect()
        try:
            connection.execute("VACUUM INTO ?", (str(working),))
        finally:
            connection.close()
        _use(working)
        with database.db() as connection:
            replica.remove_triggers(connection)
        database.migrate()
        for name, key in _files():
            path = source.parent / name / key
            if path.is_file():
                with path.open("rb") as stream:
                    copy.save_file(name + "-" + key, stream)
            else:
                print("Missing file: %s/%s" % (name, key), file=sys.stderr)
        copy.claim()
        with database.db(immediate=True) as connection:
            replica.install_triggers(connection)
        copy.snapshot(keep_previous=True)
        result = counts()
        copy.close()
        # Read everything back and compare it with what was sent.
        check = Path(folder) / "check.db"
        _use(check)
        copy.load(copy.store.head())
        if counts() != result:
            raise RuntimeError("The stored copy does not match the file. The earlier data is still in the backups.")
        shutil.rmtree(Path(folder) / storage.DOCUMENTS, ignore_errors=True)
        return result


def main(arguments: Optional[List[str]] = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m learnmate.transfer", description="Inspect, back up, and restore hosted storage.")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("status", help="show what is stored")
    command = commands.add_parser("export", help="save stored data to a new database file")
    command.add_argument("file", type=Path)
    command.add_argument("--backup", help="use this backup: a day or an ID from status")
    command = commands.add_parser("import", help="replace stored data with a database file")
    command.add_argument("file", type=Path)
    command.add_argument("--replace", action="store_true", help="allow replacing data that is already stored")
    options = parser.parse_args(arguments)
    try:
        copy = replica.configured()
        if not copy:
            raise SettingsError("Set FIRESTORE_CREDENTIALS first.")
        if options.command == "status":
            head = copy.store.head()
            if not head or not head["snapshot"]:
                print("Nothing is stored yet.")
                return
            print("Server running: %s\nLog entries since the last snapshot: %d\nWrites on %s: %d" % ("yes" if head["owner"] else "no", head["seq"] - head["snapshot"]["seq"], head["day"], head["writes"]))
            print("Backups: " + ", ".join("%s (%s)" % (item["day"], item["id"]) for item in [head["snapshot"], *head["backups"]]))
            return
        result = export(copy, options.file, options.backup) if options.command == "export" else restore(copy, options.file, options.replace)
        for table, number in result.items():
            print("%8d  %s" % (number, table))
    except SettingsError as exc:
        sys.exit(str(exc))


if __name__ == "__main__":
    main()
