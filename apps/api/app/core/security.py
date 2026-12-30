"""Auth primitives (ADR-0005): Argon2id passwords, JWT access tokens,
rotating refresh tokens, and envelope encryption for stored secrets.

Downstream code consumes only a verified Principal — an external IdP can
replace issuance later without touching authorization logic.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from hashlib import sha256

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from cryptography.fernet import Fernet, InvalidToken

from app.core.config import get_settings

_ph = PasswordHasher()


def hash_password(password: str) -> str:
    return _ph.hash(password)


def verify_password(password: str, hashed: str) -> bool:
    try:
        return _ph.verify(hashed, password)
    except (VerifyMismatchError, Exception):
        return False


def _now() -> datetime:
    return datetime.now(timezone.utc)


def create_access_token(*, user_id: str, organization_id: str, roles: list[str],
                        assurance: str = "password") -> str:
    s = get_settings()
    now = _now()
    payload = {
        "sub": user_id,
        "org": organization_id,
        "roles": roles,
        "assurance": assurance,
        "type": "access",
        "iat": now,
        "exp": now + timedelta(minutes=s.jwt_access_ttl_minutes),
        "jti": uuid.uuid4().hex,
    }
    return jwt.encode(payload, s.jwt_secret, algorithm=s.jwt_algorithm)


def decode_access_token(token: str) -> dict:
    s = get_settings()
    return jwt.decode(token, s.jwt_secret, algorithms=[s.jwt_algorithm])


def new_refresh_token() -> tuple[str, str]:
    """Returns (raw_token, stored_hash). Only the hash is persisted."""
    raw = secrets.token_urlsafe(48)
    return raw, sha256(raw.encode()).hexdigest()


def hash_refresh_token(raw: str) -> str:
    return sha256(raw.encode()).hexdigest()


def _fernet() -> Fernet:
    s = get_settings()
    key = s.secrets_encryption_key
    if not key:
        # Dev fallback only: derive a stable key from JWT_SECRET. Production must
        # set SECRETS_ENCRYPTION_KEY (KMS-backed in target architecture).
        key = base64.urlsafe_b64encode(sha256(s.jwt_secret.encode()).digest()).decode()
    return Fernet(key.encode())


def encrypt_secret(plaintext: str) -> str:
    return _fernet().encrypt(plaintext.encode()).decode()


def decrypt_secret(ciphertext: str) -> str:
    try:
        return _fernet().decrypt(ciphertext.encode()).decode()
    except InvalidToken:
        return ""


def hmac_sha256_hex(secret: str, body: bytes) -> str:
    return hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


def constant_time_eq(a: str, b: str) -> bool:
    return hmac.compare_digest(a, b)


def redact(text: str) -> str:
    """PII/secret redaction for logs and model-visible errors."""
    import re

    text = re.sub(r"[\w.+-]+@[\w-]+\.[\w.]+", "[email]", text)
    text = re.sub(r"\+?\d[\d\s\-]{7,}\d", "[phone]", text)
    text = re.sub(r"(sk-[A-Za-z0-9\-_]{10,}|Bearer\s+\S+|token[=:]\s*\S+)", "[secret]", text, flags=re.I)
    text = re.sub(r"\b\d{13,19}\b", "[card]", text)
    return text
