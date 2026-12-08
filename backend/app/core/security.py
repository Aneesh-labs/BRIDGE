"""Password hashing (bcrypt) and JWT token utilities."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import bcrypt
from jose import JWTError, jwt

from .exceptions import AppException

ALGORITHM = "HS256"


def hash_password(password: str) -> str:
    if len(password) < 8:
        raise AppException(
            "Password must be at least 8 characters.",
            error_code="WEAK_PASSWORD",
            status_code=400,
        )
    hashed = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt())
    return hashed.decode("utf-8")


def verify_password(plain_password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(plain_password.encode("utf-8"), password_hash.encode("utf-8"))
    except Exception:
        return False


def create_access_token(
    *,
    user_id: uuid.UUID,
    email: str,
    secret_key: str,
    expires_minutes: int = 60,
) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "email": email,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=expires_minutes)).timestamp()),
    }
    return jwt.encode(payload, secret_key, algorithm=ALGORITHM)


def decode_access_token(token: str, *, secret_key: str) -> uuid.UUID:
    try:
        payload = jwt.decode(token, secret_key, algorithms=[ALGORITHM])
        sub = payload.get("sub")
        if not sub:
            raise ValueError("Missing subject")
        return uuid.UUID(str(sub))
    except (JWTError, ValueError) as exc:
        raise AppException(
            "Invalid or expired authentication token.",
            error_code="INVALID_TOKEN",
            status_code=401,
        ) from exc
