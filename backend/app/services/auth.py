"""Authentication flows: login, refresh rotation, logout and password change."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.identity import CurrentUser, load_current_user
from app.core.security import (
    create_access_token,
    generate_refresh_token,
    hash_password,
    hash_refresh_token,
    password_needs_rehash,
    verify_dummy_password,
    verify_password,
)
from app.db.models.enums import LenderStatus, UserStatus
from app.db.models.lender import Lender
from app.db.models.user import AuthSession, UserAccount
from app.schemas.auth import LoginRequest
from app.services.accounts import normalize_email
from app.services.audit import record_event
from app.services.login_rate_limit import (
    begin_login_attempt,
    clear_login_failures,
    record_login_failure,
)

INVALID_CREDENTIALS = "Credenciales inválidas."


@dataclass(frozen=True, slots=True)
class TokenBundle:
    """Issued token pair and the identity it belongs to."""

    access_token: str
    refresh_token: str
    expires_in: int
    identity: CurrentUser


def _unauthorized(detail: str = INVALID_CREDENTIALS) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


def _record_login_failure(
    db: Session,
    *,
    email: str,
    lender_slug: str | None,
    lender_id: UUID | None,
    reason: str,
) -> None:
    record_event(
        db,
        action="AUTH_LOGIN_FAILED",
        entity_type="user_account",
        lender_id=lender_id,
        after={"email": email, "lender_slug": lender_slug},
        reason=reason,
    )
    db.commit()


def _issue_tokens(
    db: Session,
    account: UserAccount,
    *,
    user_agent: str | None,
    ip_address: str | None,
) -> TokenBundle:
    access_token, expires_in = create_access_token(account.id, account.token_version)
    raw_refresh = generate_refresh_token()
    db.add(
        AuthSession(
            user_id=account.id,
            refresh_token_hash=hash_refresh_token(raw_refresh),
            expires_at=datetime.now(UTC)
            + timedelta(days=settings.refresh_token_expire_days),
            user_agent=user_agent,
            ip_address=ip_address,
        )
    )
    return TokenBundle(
        access_token=access_token,
        refresh_token=raw_refresh,
        expires_in=expires_in,
        identity=load_current_user(db, account),
    )


def login(
    db: Session,
    payload: LoginRequest,
    *,
    user_agent: str | None = None,
    ip_address: str | None = None,
) -> TokenBundle:
    """Authenticate a platform admin or a tenant-scoped user."""
    email = normalize_email(payload.email)
    slug = payload.lender_slug.strip().lower() if payload.lender_slug else None
    attempt = (
        begin_login_attempt(db, email, slug, ip_address)
        if settings.is_production or settings.login_rate_limit_enabled
        else None
    )

    lender: Lender | None = None
    if slug is not None:
        lender = db.scalar(select(Lender).where(func.lower(Lender.slug) == slug))

    statement = select(UserAccount).where(func.lower(UserAccount.email) == email)
    if lender is not None:
        statement = statement.where(UserAccount.lender_id == lender.id)
    elif slug is None:
        statement = statement.where(UserAccount.lender_id.is_(None))
    else:
        statement = statement.where(UserAccount.id.is_(None))

    account = db.scalar(statement)
    if account is None:
        verify_dummy_password(payload.password)
        if attempt is not None:
            record_login_failure(db, attempt)
        _record_login_failure(
            db,
            email=email,
            lender_slug=slug,
            lender_id=lender.id if lender else None,
            reason="unknown_account",
        )
        raise _unauthorized()

    if not verify_password(payload.password, account.password_hash):
        if attempt is not None:
            record_login_failure(db, attempt)
        _record_login_failure(
            db,
            email=email,
            lender_slug=slug,
            lender_id=account.lender_id,
            reason="invalid_password",
        )
        raise _unauthorized()

    if attempt is not None:
        clear_login_failures(db, attempt)

    if account.status != UserStatus.ACTIVE:
        _record_login_failure(
            db,
            email=email,
            lender_slug=slug,
            lender_id=account.lender_id,
            reason="inactive_account",
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="La cuenta está inactiva.",
        )

    if lender is not None and lender.status != LenderStatus.ACTIVE:
        _record_login_failure(
            db,
            email=email,
            lender_slug=slug,
            lender_id=lender.id,
            reason="inactive_lender",
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="La organización está inactiva.",
        )

    if password_needs_rehash(account.password_hash):
        account.password_hash = hash_password(payload.password)
    account.last_login_at = datetime.now(UTC)

    bundle = _issue_tokens(
        db,
        account,
        user_agent=user_agent,
        ip_address=ip_address,
    )
    record_event(
        db,
        action="AUTH_LOGIN",
        entity_type="user_account",
        actor=bundle.identity,
        lender_id=account.lender_id,
        entity_id=account.id,
        after={"email": account.email, "lender_slug": slug},
    )
    db.commit()
    return bundle


def rotate_refresh_token(
    db: Session,
    raw_refresh_token: str,
    *,
    user_agent: str | None = None,
    ip_address: str | None = None,
) -> TokenBundle:
    """Rotate a refresh token, detecting reuse of revoked tokens."""
    token_hash = hash_refresh_token(raw_refresh_token)
    auth_session = db.scalar(
        select(AuthSession).where(AuthSession.refresh_token_hash == token_hash)
    )
    if auth_session is None:
        raise _unauthorized("Token de refresco inválido.")

    account = db.get(UserAccount, auth_session.user_id)
    now = datetime.now(UTC)
    if auth_session.revoked_at is not None:
        # A revoked token was replayed: revoke the whole family defensively.
        db.execute(
            update(AuthSession)
            .where(
                AuthSession.user_id == auth_session.user_id,
                AuthSession.revoked_at.is_(None),
            )
            .values(revoked_at=now)
        )
        record_event(
            db,
            action="AUTH_REFRESH_REUSE_DETECTED",
            entity_type="auth_session",
            lender_id=account.lender_id if account else None,
            entity_id=auth_session.id,
            reason="revoked_token_reused",
        )
        db.commit()
        raise _unauthorized("Token de refresco inválido.")

    if auth_session.expires_at <= now:
        auth_session.revoked_at = now
        db.commit()
        raise _unauthorized("Token de refresco expirado.")

    if account is None or account.status != UserStatus.ACTIVE:
        auth_session.revoked_at = now
        db.commit()
        raise _unauthorized("Token de refresco inválido.")

    if account.lender_id is not None:
        lender = db.get(Lender, account.lender_id)
        if lender is None or lender.status != LenderStatus.ACTIVE:
            auth_session.revoked_at = now
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="La organización está inactiva.",
            )

    auth_session.revoked_at = now
    auth_session.last_used_at = now
    bundle = _issue_tokens(
        db,
        account,
        user_agent=user_agent,
        ip_address=ip_address,
    )
    db.commit()
    return bundle


def logout(db: Session, raw_refresh_token: str) -> None:
    """Revoke a refresh session. Idempotent and non-enumerating."""
    auth_session = db.scalar(
        select(AuthSession).where(
            AuthSession.refresh_token_hash == hash_refresh_token(raw_refresh_token)
        )
    )
    if auth_session is None or auth_session.revoked_at is not None:
        return

    now = datetime.now(UTC)
    auth_session.revoked_at = now
    account = db.get(UserAccount, auth_session.user_id)
    record_event(
        db,
        action="AUTH_LOGOUT",
        entity_type="auth_session",
        lender_id=account.lender_id if account else None,
        entity_id=auth_session.id,
    )
    db.commit()


def change_password(
    db: Session,
    identity: CurrentUser,
    current_password: str,
    new_password: str,
) -> None:
    """Change the caller's password and invalidate every existing session."""
    account = identity.account
    if not verify_password(current_password, account.password_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="La contraseña actual es incorrecta.",
        )
    if verify_password(new_password, account.password_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="La nueva contraseña debe ser diferente a la actual.",
        )

    account.password_hash = hash_password(new_password)
    account.must_change_password = False
    account.token_version += 1
    now = datetime.now(UTC)
    db.execute(
        update(AuthSession)
        .where(
            AuthSession.user_id == account.id,
            AuthSession.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )
    record_event(
        db,
        action="AUTH_PASSWORD_CHANGED",
        entity_type="user_account",
        actor=identity,
        lender_id=account.lender_id,
        entity_id=account.id,
    )
    db.commit()
