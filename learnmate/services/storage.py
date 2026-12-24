"""Where uploaded files are kept. Files live beside the database, outside any public folder.

Hosted deployments also keep a copy in Firestore, because their disk is cleared on restart.
"""

import hashlib
from pathlib import Path
import shutil
import uuid
from typing import BinaryIO

from .. import db as database
from ..config import settings
from . import outbox
from .errors import ServiceError

DOCUMENTS, COMMUNITY = "uploads", "community_uploads"
_CHUNK = 256 * 1024
REMOVAL = "file_removal"
UNRECORDED_SECONDS = 3600


def _local(folder: str, key: str) -> Path:
    return Path(settings.database_path).parent / folder / key


def path_for(folder: str, key: str) -> Path:
    """Where to read a file. It may not exist, for example if it was stored before files were copied."""
    path = _local(folder, key)
    if database.replica and not path.is_file():
        content = database.replica.load_file(folder + "-" + key)
        if content is not None:
            path.parent.mkdir(parents=True, exist_ok=True)
            partial = path.with_name("%s.%s" % (path.name, uuid.uuid4().hex))
            partial.write_bytes(content)
            partial.replace(path)
    return path


def _check_space(size: int, owner: str) -> None:
    with database.db() as connection:
        own = connection.execute("SELECT (SELECT COALESCE(SUM(byte_size),0) FROM learning_documents WHERE user_id=?)+(SELECT COALESCE(SUM(byte_size),0) FROM community_files WHERE uploader_id=?)", (owner, owner)).fetchone()[0]
        used = connection.execute("SELECT (SELECT COALESCE(SUM(byte_size),0) FROM learning_documents)+(SELECT COALESCE(SUM(byte_size),0) FROM community_files)").fetchone()[0]
    if own + size > settings.file_storage_per_person_mb * 1024 * 1024:
        raise ServiceError("storage_full", "You have used your %d MB for files. Delete one you no longer need first." % settings.file_storage_per_person_mb, 507)
    if used + size > settings.file_storage_mb * 1024 * 1024:
        raise ServiceError("storage_full", "LearnMate has no space left for new files. Delete a file you no longer need, or try again later.", 507)


def save(folder: str, key: str, stream: BinaryIO, owner: str = "") -> None:
    if database.replica:
        _check_space(size_of(stream), owner)
    target = _local(folder, key)
    target.parent.mkdir(parents=True, exist_ok=True)
    stream.seek(0)
    try:
        with target.open("xb") as output:
            shutil.copyfileobj(stream, output, _CHUNK)
        if database.replica:
            # If this server stops before the file is recorded, this check removes the stored copy.
            outbox.add(REMOVAL, {"name": folder + "-" + key}, after_seconds=UNRECORDED_SECONDS)
            database.replica.save_file(folder + "-" + key, stream)
    except Exception:
        target.unlink(missing_ok=True)
        raise


def forget(connection, folder: str, key: str) -> None:
    """Queue the removal of a stored copy in the same transaction that removes its record, so neither happens alone."""
    if database.replica:
        outbox.add(REMOVAL, {"name": folder + "-" + key}, connection)


def discard(folder: str, key: str) -> None:
    """Remove the local file. Call after the record is gone."""
    _local(folder, key).unlink(missing_ok=True)


def delete(folder: str, key: str) -> None:
    """Remove a file that was never recorded."""
    discard(folder, key)
    if database.replica:
        outbox.add(REMOVAL, {"name": folder + "-" + key})


def _recorded(name: str) -> bool:
    folder, _, key = name.partition("-")
    table = {DOCUMENTS: "learning_documents", COMMUNITY: "community_files"}[folder]
    with database.db() as connection:
        return bool(connection.execute("SELECT 1 FROM %s WHERE storage_key=?" % table, (key,)).fetchone())


def remove_copy(payload: dict) -> bool:
    """Finish a deletion in hosted storage. Retried by the outbox until it works."""
    if database.replica and not _recorded(payload["name"]):
        database.replica.delete_file(payload["name"])
    return True


def size_of(stream: BinaryIO) -> int:
    size = stream.seek(0, 2)
    stream.seek(0)
    return size


def sha256_of(stream: BinaryIO) -> str:
    stream.seek(0)
    digest = hashlib.sha256()
    while chunk := stream.read(_CHUNK):
        digest.update(chunk)
    stream.seek(0)
    return digest.hexdigest()
