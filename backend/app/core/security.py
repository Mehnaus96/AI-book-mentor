from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

import bcrypt
import jwt

from app.core.config import settings


def hash_password(password: str) -> str:
    salt = bcrypt.gensalt(rounds=12)
    return bcrypt.hashpw(password.encode("utf-8"), salt).decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    try:
        return bcrypt.checkpw(plain_password.encode("utf-8"), hashed_password.encode("utf-8"))
    except Exception:
        return False


def create_access_token(subject: str, extra_claims: Optional[Dict[str, Any]] = None) -> str:
    now = datetime.now(timezone.utc)
    expire = now + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    payload: Dict[str, Any] = {
        "sub": subject,
        "iat": int(now.timestamp()),
        "exp": int(expire.timestamp()),
        "jti": secrets.token_hex(8),
    }
    if extra_claims:
        payload.update(extra_claims)
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def decode_access_token(token: str) -> Optional[Dict[str, Any]]:
    try:
        return jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
    except jwt.PyJWTError:
        return None


def _derive_key_bytes(length: int) -> bytes:
    """Derive deterministic encryption bytes from SECRET_KEY using SHA-256 counter mode."""
    out = b""
    counter = 0
    secret = settings.SECRET_KEY.encode("utf-8")
    while len(out) < length:
        out += hashlib.sha256(secret + counter.to_bytes(4, "big")).digest()
        counter += 1
    return out[:length]


def encrypt_secret(plaintext: str) -> str:
    """Encrypt API keys at rest in DB using keyed stream cipher + HMAC-SHA256 tag."""
    if not plaintext:
        return ""
    nonce = secrets.token_bytes(16)
    raw = plaintext.encode("utf-8")
    keystream = hashlib.sha256(settings.SECRET_KEY.encode("utf-8") + nonce).digest()
    while len(keystream) < len(raw):
        keystream += hashlib.sha256(keystream + nonce).digest()
    ciphertext = bytes(a ^ b for a, b in zip(raw, keystream[: len(raw)]))
    mac_key = _derive_key_bytes(32)
    tag = hmac.new(mac_key, nonce + ciphertext, hashlib.sha256).digest()
    return base64.urlsafe_b64encode(nonce + tag + ciphertext).decode("ascii")


def decrypt_secret(token: str) -> str:
    if not token:
        return ""
    try:
        blob = base64.urlsafe_b64decode(token.encode("ascii"))
        if len(blob) < 48:
            return ""
        nonce, tag, ciphertext = blob[:16], blob[16:48], blob[48:]
        mac_key = _derive_key_bytes(32)
        expected = hmac.new(mac_key, nonce + ciphertext, hashlib.sha256).digest()
        if not hmac.compare_digest(tag, expected):
            return ""
        keystream = hashlib.sha256(settings.SECRET_KEY.encode("utf-8") + nonce).digest()
        while len(keystream) < len(ciphertext):
            keystream += hashlib.sha256(keystream + nonce).digest()
        raw = bytes(a ^ b for a, b in zip(ciphertext, keystream[: len(ciphertext)]))
        return raw.decode("utf-8")
    except Exception:
        return ""


def sanitize_filename(filename: str) -> str:
    """Strip path traversal components and restrict characters."""
    import re
    from pathlib import Path

    name = Path(filename).name
    stem = re.sub(r"[^a-zA-Z0-9._-]", "_", Path(name).stem)[:80]
    suffix = Path(name).suffix.lower()
    return f"{stem or 'document'}{suffix}"
