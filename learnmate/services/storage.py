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


def _check_space(size: int) -> None:
    with database.db() as connection:
        used = connection.execute("SELECT (SELECT COALESCE(SUM(byte_size),0) FROM learning_documents)+(SELECT COALESCE(SUM(byte_size),0) FROM community_files)").fetchone()[0]
    if used + size > settings.file_storage_mb * 1024 * 1024:
        raise ServiceError("storage_full", "LearnMate has no space left for new files. Delete a file you no longer need, or try again later.", 507)


def save(folder: str, key: str, stream: BinaryIO) -> None:
    if database.replica:
        _check_space(size_of(stream))
    target = _local(folder, key)
    target.parent.mkdir(parents=True, exist_ok=True)
    stream.seek(0)
    try:
        with target.open("xb") as output:
            shutil.copyfileobj(stream, output, _CHUNK)
        if database.replica:
            database.replica.save_file(folder + "-" + key, stream)
    except Exception:
        target.unlink(missing_ok=True)
        raise


def delete(folder: str, key: str) -> None:
    _local(folder, key).unlink(missing_ok=True)
    if database.replica:
        outbox.add(REMOVAL, {"name": folder + "-" + key})


def remove_copy(payload: dict) -> bool:
    """Finish a deletion in hosted storage. Retried by the outbox until it works."""
    if database.replica:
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
