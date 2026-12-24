"""Signing keys that prove which device uploaded a file."""

import base64
import hashlib
import json
from typing import Any, Dict, List

from cryptography.hazmat.primitives.asymmetric import ec

from ..db import db


def register_community_device(user: Dict[str, Any], data: Dict[str, Any]) -> Dict[str, Any]:
    device_id = str(data.get("device_id", "")).strip()
    jwk = data.get("public_key")
    if not device_id or len(device_id) > 80 or not isinstance(jwk, dict) or jwk.get("kty") != "EC" or jwk.get("crv") != "P-256":
        raise ValueError("Register a valid P-256 device signing key.")
    try:
        x = base64.urlsafe_b64decode(str(jwk["x"]) + "===")
        y = base64.urlsafe_b64decode(str(jwk["y"]) + "===")
        if len(x) != 32 or len(y) != 32:
            raise ValueError
        ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), b"\x04" + x + y)
    except (KeyError, ValueError, TypeError) as exc:
        raise ValueError("The device public key is malformed.") from exc
    canonical_jwk = {key: str(jwk[key]) for key in ("crv", "kty", "x", "y")}
    jwk_json = json.dumps(canonical_jwk, sort_keys=True, separators=(",", ":"))
    fingerprint = hashlib.sha256(jwk_json.encode("utf-8")).hexdigest()
    with db() as connection:
        existing = connection.execute("SELECT user_id,fingerprint FROM community_devices WHERE device_id=?", (device_id,)).fetchone()
        if existing and (existing["user_id"] != user["id"] or existing["fingerprint"] != fingerprint):
            raise PermissionError("This device identifier is already registered to another key or account.")
        if not existing and connection.execute("SELECT 1 FROM community_devices WHERE user_id=? AND fingerprint=?", (user["id"], fingerprint)).fetchone():
            raise ValueError("This signing key is already registered under another device identifier.")
        # Registering again from a signed-in account makes a revoked device active.
        connection.execute("INSERT INTO community_devices(device_id,user_id,public_key_jwk,fingerprint) VALUES(?,?,?,?) ON CONFLICT(device_id) DO UPDATE SET revoked_at=NULL", (device_id, user["id"], jwk_json, fingerprint))
        return {"device_id": device_id, "fingerprint": fingerprint, "algorithm": "ECDSA P-256 / SHA-256"}


def community_devices(user: Dict[str, Any]) -> List[Dict[str, Any]]:
    with db() as connection:
        return [dict(row) for row in connection.execute("SELECT device_id,fingerprint,created_at,revoked_at FROM community_devices WHERE user_id=? ORDER BY created_at DESC", (user["id"],))]


def revoke_community_device(user: Dict[str, Any], device_id: str) -> Dict[str, Any]:
    with db() as connection:
        result = connection.execute("UPDATE community_devices SET revoked_at=CURRENT_TIMESTAMP WHERE device_id=? AND user_id=? AND revoked_at IS NULL", (device_id, user["id"]))
        if not result.rowcount:
            raise LookupError("Active signing device not found.")
        return {"revoked": True, "device_id": device_id}
