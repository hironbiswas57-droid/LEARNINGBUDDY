"""Where uploaded files are kept. Files live beside the database, outside any public folder."""

import hashlib
from pathlib import Path
import shutil
from typing import BinaryIO

from ..config import settings

DOCUMENTS, COMMUNITY = "uploads", "community_uploads"
_CHUNK = 256 * 1024


def path_for(folder: str, key: str) -> Path:
    return Path(settings.database_path).parent / folder / key


def save(folder: str, key: str, stream: BinaryIO) -> None:
    target = path_for(folder, key)
    target.parent.mkdir(parents=True, exist_ok=True)
    stream.seek(0)
    try:
        with target.open("xb") as output:
            shutil.copyfileobj(stream, output, _CHUNK)
    except Exception:
        target.unlink(missing_ok=True)
        raise


def delete(folder: str, key: str) -> None:
    path_for(folder, key).unlink(missing_ok=True)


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
