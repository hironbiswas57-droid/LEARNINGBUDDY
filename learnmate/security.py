"""Password and signed-token helpers using only the Python standard library."""

import base64
import binascii
import hashlib
import hmac
import json
import secrets
import time
from typing import Any, Dict

from .config import settings


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _unb64(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def password_hash(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 240000)
    return "$".join(("pbkdf2_sha256", "240000", _b64(salt), _b64(digest)))


def password_matches(password: str, encoded: str) -> bool:
    try:
        parts = encoded.split("$")
        if len(parts) == 4:
            algorithm, iterations, salt, expected = parts
        elif len(parts) == 3:
            # Earlier releases omitted the separator between the encoded salt and digest.
            algorithm, iterations, combined = parts
            salt_length = len(_b64(bytes(16)))
            digest_length = len(_b64(bytes(32)))
            if len(combined) != salt_length + digest_length:
                return False
            salt, expected = combined[:salt_length], combined[salt_length:]
        else:
            return False
        if algorithm != "pbkdf2_sha256":
            return False
        rounds = int(iterations)
        if rounds < 1:
            return False
        actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), _unb64(salt), rounds)
        return hmac.compare_digest(actual, _unb64(expected))
    except (ValueError, TypeError, binascii.Error, UnicodeError):
        return False


def issue_token(payload: Dict[str, Any]) -> str:
    header = _b64(json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode())
    body = _b64(json.dumps(payload, separators=(",", ":")).encode())
    message = (header + "." + body).encode("ascii")
    signature = hmac.new(settings.jwt_secret.encode(), message, hashlib.sha256).digest()
    return header + "." + body + "." + _b64(signature)


def read_token(token: str) -> Dict[str, Any]:
    try:
        if not isinstance(token, str):
            raise ValueError("Invalid token")
        if len(token) > 4096:
            raise ValueError("Invalid token")
        header, body, signature = token.split(".")
        header_claims = json.loads(_unb64(header).decode("utf-8"))
        if not isinstance(header_claims, dict):
            raise ValueError("Invalid token header")
        if header_claims.get("alg") != "HS256" or header_claims.get("typ") != "JWT":
            raise ValueError("Invalid token header")
        message = (header + "." + body).encode("ascii")
        expected = hmac.new(settings.jwt_secret.encode(), message, hashlib.sha256).digest()
        if not hmac.compare_digest(expected, _unb64(signature)):
            raise ValueError("Invalid token signature")
        claims = json.loads(_unb64(body).decode("utf-8"))
        if not isinstance(claims, dict):
            raise ValueError("Invalid token claims")
        if not isinstance(claims.get("exp"), int) or claims["exp"] <= int(time.time()):
            raise ValueError("Token has expired")
        if claims.get("iss") != "learnmate-ai":
            raise ValueError("Invalid token issuer")
        return claims
    except (ValueError, KeyError, TypeError, AttributeError, UnicodeError, RecursionError, binascii.Error) as exc:
        raise ValueError("Invalid or expired token") from exc
