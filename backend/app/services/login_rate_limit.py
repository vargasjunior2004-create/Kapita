"""PostgreSQL-backed login failure limit."""

import hashlib
import hmac
import json
import math
from datetime import datetime, timedelta

from fastapi import HTTPException, status
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models.login_attempt import LoginAttempt

MAX_FAILURES = 5
WINDOW = timedelta(minutes=15)


def begin_login_attempt(
    db: Session, email: str, slug: str | None, ip_address: str | None
) -> LoginAttempt | str:
    """Lock and inspect one credential/organization/client combination."""
    if not ip_address:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="No se pudo verificar el origen de la conexión.",
        )
    message = b"kapita:login-rate-limit:v1:" + json.dumps(
        [email, slug, ip_address], ensure_ascii=True
    ).encode()
    digest = hmac.new(settings.jwt_secret_key.encode(), message, hashlib.sha256).hexdigest()
    lock_id = int.from_bytes(bytes.fromhex(digest[:16]), "big", signed=True)
    db.execute(select(func.pg_advisory_xact_lock(lock_id)))
    now: datetime = db.execute(select(func.clock_timestamp())).scalar_one()

    attempt = db.scalar(
        select(LoginAttempt)
        .where(LoginAttempt.key_hash == digest)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if attempt is not None and attempt.expires_at <= now:
        db.delete(attempt)
        db.flush()
        attempt = None

    expired_keys = (
        select(LoginAttempt.key_hash)
        .where(LoginAttempt.expires_at <= now)
        .order_by(LoginAttempt.expires_at)
        .limit(100)
        .with_for_update(skip_locked=True)
    )
    db.execute(
        delete(LoginAttempt)
        .where(LoginAttempt.key_hash.in_(expired_keys))
        .execution_options(synchronize_session=False)
    )
    if attempt is not None and attempt.failures >= MAX_FAILURES:
        retry_after = max(1, math.ceil((attempt.expires_at - now).total_seconds()))
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=(
                f"Demasiados intentos. Intenta de nuevo en {math.ceil(retry_after / 60)} "
                "minuto(s)."
            ),
            headers={"Retry-After": str(retry_after)},
        )
    return attempt if attempt is not None else digest


def record_login_failure(db: Session, attempt: LoginAttempt | str) -> None:
    """Record a failure in the locked transaction; the caller commits."""
    now: datetime = db.execute(select(func.clock_timestamp())).scalar_one()
    if isinstance(attempt, str):
        db.add(LoginAttempt(key_hash=attempt, failures=1, expires_at=now + WINDOW))
    else:
        attempt.failures += 1
        if attempt.failures == MAX_FAILURES:
            attempt.expires_at = now + WINDOW


def clear_login_failures(db: Session, attempt: LoginAttempt | str) -> None:
    """Clear failures after the password is successfully verified."""
    if isinstance(attempt, LoginAttempt):
        db.delete(attempt)
