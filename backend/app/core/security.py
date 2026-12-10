"""Password hashing, access tokens and refresh-token helpers."""

import secrets
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from typing import Any
from uuid import UUID

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerificationError

from app.core.config import settings

# Argon2id is the default variant in argon2-cffi.
_password_hasher = PasswordHasher()

# Used to keep failed-login timing closer to successful verification.
_DUMMY_PASSWORD_HASH = _password_hasher.hash("not-a-real-password")


class TokenError(Exception):
    """Raised when an access token cannot be trusted."""


def hash_password(password: str) -> str:
    """Hash a plaintext password with Argon2id."""
    return _password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    """Verify a plaintext password against an Argon2 hash."""
    try:
        return _password_hasher.verify(password_hash, password)
    except VerificationError:
        return False


def verify_dummy_password(password: str) -> None:
    """Spend the same work as a real verification for unknown accounts."""
    try:
        _password_hasher.verify(_DUMMY_PASSWORD_HASH, password)
    except VerificationError:
        pass


def password_needs_rehash(password_hash: str) -> bool:
    """Whether an existing hash should be upgraded to current parameters."""
    return _password_hasher.check_needs_rehash(password_hash)


def create_access_token(user_id: UUID, token_version: int) -> tuple[str, int]:
    """Create a short-lived signed access token and return it with its TTL."""
    expires_in = settings.access_token_expire_minutes * 60
    now = datetime.now(UTC)
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "ver": token_version,
        "type": "access",
        "iat": now,
        "exp": now + timedelta(seconds=expires_in),
    }
    token = jwt.encode(
        payload,
        settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
    )
    return token, expires_in


def decode_access_token(token: str) -> dict[str, Any]:
    """Decode and validate an access token."""
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
        )
    except jwt.PyJWTError as exc:
        raise TokenError("invalid access token") from exc

    if payload.get("type") != "access" or not payload.get("sub"):
        raise TokenError("invalid access token payload")
    return payload


def generate_refresh_token() -> str:
    """Create an opaque refresh token. Only its hash is persisted."""
    return secrets.token_urlsafe(48)


def hash_refresh_token(token: str) -> str:
    """Return the SHA-256 hex digest stored for a refresh token."""
    return sha256(token.encode("utf-8")).hexdigest()
