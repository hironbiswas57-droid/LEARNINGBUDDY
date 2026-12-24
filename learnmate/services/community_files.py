"""Signed files attached to posts and messages."""

from datetime import datetime, timedelta, timezone
import base64
import json
import re
import uuid
from pathlib import Path
from typing import Any, BinaryIO, Dict, Iterator, List, Tuple

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec, utils

from ..db import db
from . import policy, storage


def claim_files(connection, community_id: str, user_id: str, file_ids: List[str], target_type: str, target_id: str) -> List[Dict[str, Any]]:
    if not isinstance(file_ids, list) or len(file_ids) > 5 or any(not isinstance(item, str) for item in file_ids):
        raise ValueError("Choose up to 5 valid community files.")
    result = []
    for file_id in file_ids:
        row = connection.execute("SELECT f.*,d.fingerprint FROM community_files f JOIN community_devices d ON d.device_id=f.device_id WHERE f.id=? AND f.community_id=? AND f.uploader_id=? AND f.attached_to_id IS NULL AND f.expires_at>CURRENT_TIMESTAMP AND d.revoked_at IS NULL", (file_id, community_id, user_id)).fetchone()
        if not row:
            raise ValueError("An attachment is expired, already used, or does not belong to this account and community.")
        result.append({"id": row["id"], "file_name": row["file_name"], "mime_type": row["mime_type"], "byte_size": row["byte_size"], "sha256": row["sha256"], "device_fingerprint": row["fingerprint"], "signature_verified": True})
        connection.execute("UPDATE community_files SET attached_to_type=?,attached_to_id=?,expires_at=NULL WHERE id=?", (target_type, target_id, file_id))
    return result


MAX_BYTES = 6_000_000
_COMMUNITY_FILE_TYPES = {
    ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif", ".webp": "image/webp",
    ".pdf": "application/pdf", ".txt": "text/plain", ".mp3": "audio/mpeg", ".ogg": "audio/ogg", ".wav": "audio/wav",
    ".m4a": "audio/mp4", ".mp4": "video/mp4", ".webm": "video/webm",
}


def _content_matches(suffix: str, stream: BinaryIO) -> bool:
    """Check the first bytes, and all of a text file, against the file extension."""
    content = stream.read() if suffix == ".txt" else stream.read(16)
    if suffix == ".png": return content.startswith(b"\x89PNG\r\n\x1a\n")
    if suffix in (".jpg", ".jpeg"): return content.startswith(b"\xff\xd8\xff")
    if suffix == ".gif": return content.startswith((b"GIF87a", b"GIF89a"))
    if suffix == ".webp": return len(content) >= 12 and content[:4] == b"RIFF" and content[8:12] == b"WEBP"
    if suffix == ".pdf": return content.startswith(b"%PDF-")
    if suffix == ".txt":
        try: return b"\x00" not in content and content.decode("utf-8") is not None
        except UnicodeDecodeError: return False
    if suffix in (".ogg",): return content.startswith(b"OggS")
    if suffix == ".wav": return len(content) >= 12 and content[:4] == b"RIFF" and content[8:12] == b"WAVE"
    if suffix == ".mp3": return content.startswith(b"ID3") or (len(content) > 1 and content[0] == 0xff and content[1] & 0xe0 == 0xe0)
    if suffix in (".m4a", ".mp4"): return len(content) >= 12 and content[4:8] == b"ftyp"
    if suffix == ".webm": return content.startswith(b"\x1a\x45\xdf\xa3")
    return False


def upload_community_file(user: Dict[str, Any], data: Dict[str, Any], stream: BinaryIO) -> Dict[str, Any]:
    community_id = str(data.get("community_id", ""))
    device_id = str(data.get("device_id", ""))
    file_name = re.split(r"[/\\]", str(data.get("file_name", "")))[-1].strip()[:120]
    suffix = Path(file_name).suffix.casefold()
    mime_type = str(data.get("mime_type", "")).casefold()
    policy.require_social(user)
    policy.check_text(user, file_name)
    if suffix not in _COMMUNITY_FILE_TYPES or _COMMUNITY_FILE_TYPES[suffix] != mime_type:
        raise ValueError("This file type is not supported. Use an image, audio, video, PDF, or text file.")
    size = storage.size_of(stream)
    if not 0 < size <= MAX_BYTES or not _content_matches(suffix, stream):
        raise ValueError("The file is empty, larger than 6 MB, or does not match its declared file type.")
    digest = storage.sha256_of(stream)
    if str(data.get("sha256", "")).casefold() != digest:
        raise ValueError("The file hash did not match its contents.")
    signed_payload = json.dumps({"community_id": community_id, "device_id": device_id, "file_name": file_name, "mime_type": mime_type, "size": size, "sha256": digest}, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    with db() as connection:
        age = policy.age(user)
        if not connection.execute("SELECT 1 FROM community_memberships m JOIN communities c ON c.id=m.community_id WHERE m.community_id=? AND m.user_id=? AND m.status='active' AND c.age_min<=? AND c.age_max>=?", (community_id, user["id"], age, age)).fetchone():
            raise PermissionError("Join this community before sharing a file.")
        device = connection.execute("SELECT public_key_jwk,fingerprint FROM community_devices WHERE device_id=? AND user_id=? AND revoked_at IS NULL", (device_id, user["id"])).fetchone()
        if not device:
            raise PermissionError("Register this device before signing a community file.")
        try:
            jwk = json.loads(device["public_key_jwk"])
            x, y = base64.urlsafe_b64decode(jwk["x"] + "==="), base64.urlsafe_b64decode(jwk["y"] + "===")
            public_key = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), b"\x04" + x + y)
            signature_raw = base64.b64decode(str(data.get("signature", "")), validate=True)
            if len(signature_raw) != 64:
                raise ValueError("Invalid signature length.")
            der_signature = utils.encode_dss_signature(int.from_bytes(signature_raw[:32], "big"), int.from_bytes(signature_raw[32:], "big"))
            public_key.verify(der_signature, signed_payload, ec.ECDSA(hashes.SHA256()))
        except (InvalidSignature, ValueError, KeyError, TypeError) as exc:
            raise ValueError("The device signature is invalid; this file was not accepted.") from exc
        expired = connection.execute("SELECT storage_key FROM community_files WHERE uploader_id=? AND attached_to_id IS NULL AND expires_at<=CURRENT_TIMESTAMP", (user["id"],)).fetchall()
    file_id, storage_key = str(uuid.uuid4()), uuid.uuid4().hex
    # Copying a file can take seconds, so it happens outside the database transaction.
    storage.save(storage.COMMUNITY, storage_key, stream, user["id"])
    try:
        with db() as connection:
            connection.executemany("DELETE FROM community_files WHERE storage_key=?", [(old["storage_key"],) for old in expired])
            for old in expired:
                storage.forget(connection, storage.COMMUNITY, old["storage_key"])
            connection.execute("INSERT INTO community_files(id,community_id,uploader_id,device_id,file_name,mime_type,byte_size,sha256,signature,storage_key,expires_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)", (file_id, community_id, user["id"], device_id, file_name, mime_type, size, digest, str(data["signature"]), storage_key, (datetime.now(timezone.utc) + timedelta(hours=1)).strftime("%Y-%m-%d %H:%M:%S")))
    except Exception:
        storage.delete(storage.COMMUNITY, storage_key)
        raise
    for old in expired:
        storage.discard(storage.COMMUNITY, old["storage_key"])
    return {"id": file_id, "file_name": file_name, "mime_type": mime_type, "byte_size": size, "sha256": digest, "device_fingerprint": device["fingerprint"], "signature_verified": True}


def community_file(user: Dict[str, Any], file_id: str) -> Tuple[Dict[str, Any], Path]:
    """Return the details of a file and where it is, after checking that it has not changed."""
    policy.require_social(user)
    with db() as connection:
        row = connection.execute("""SELECT f.*,d.fingerprint FROM community_files f JOIN community_devices d ON d.device_id=f.device_id
            JOIN community_memberships m ON m.community_id=f.community_id AND m.user_id=? AND m.status='active'
            WHERE f.id=? AND f.attached_to_id IS NOT NULL AND
            (f.attached_to_type<>'direct_message' OR EXISTS(SELECT 1 FROM community_direct_messages dm WHERE dm.id=f.attached_to_id AND (dm.sender_id=? OR dm.recipient_id=?)))""", (user["id"], file_id, user["id"], user["id"])).fetchone()
        hidden = connection.execute("SELECT 1 FROM content_moderation WHERE (target_type='file' AND target_id=?) OR (target_type=? AND target_id=?)", (file_id, row["attached_to_type"], row["attached_to_id"])).fetchone() if row else None
        if not row or hidden or not policy.is_member(connection, user, row["community_id"]) or not policy.can_interact(connection, user, row["uploader_id"]):
            raise LookupError("Community file not found.")
    path = storage.path_for(storage.COMMUNITY, row["storage_key"])
    if not path.is_file():
        raise LookupError("Community file is no longer available.")
    with path.open("rb") as stream:
        if storage.size_of(stream) != row["byte_size"] or storage.sha256_of(stream) != row["sha256"]:
            raise ValueError("File integrity check failed. Do not use this attachment.")
    return {"id": row["id"], "file_name": row["file_name"], "mime_type": row["mime_type"], "byte_size": row["byte_size"], "sha256": row["sha256"], "device_fingerprint": row["fingerprint"], "signature_verified": True}, path


def as_json(details: Dict[str, Any], path: Path) -> Iterator[str]:
    """The API answer with the file inside, in pieces, so a large file is never held in memory as a whole."""
    yield json.dumps({"data": details})[:-2] + ', "content_base64": "'
    with path.open("rb") as stream:
        while chunk := stream.read(3 * 32 * 1024):  # A multiple of three, so the pieces join without padding.
            yield base64.b64encode(chunk).decode("ascii")
    yield '"}}'
