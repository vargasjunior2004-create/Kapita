"""Tenant and user-account management with RBAC enforcement."""

import re
import unicodedata
from datetime import UTC, datetime
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import and_, func, select, update
from sqlalchemy.orm import Session
from sqlalchemy.sql.elements import ColumnElement

from app.core.identity import CurrentUser, load_current_user, load_roles
from app.core.security import hash_password
from app.db.models.enums import LenderStatus, RoleCode, UserStatus
from app.db.models.lender import Lender
from app.db.models.lender_owner_profile import LenderOwnerProfile
from app.db.models.user import AuthSession, Role, UserAccount, UserRole
from app.schemas.auth import UserSummary
from app.schemas.lenders import (
    LenderCreate,
    LenderNameUpdate,
    LenderStatusUpdate,
    OwnerProfileSummary,
)
from app.schemas.users import UserCreate, UserStatusUpdate
from app.services.audit import record_event
from app.services.search import apply_text_search


def normalize_email(email: str) -> str:
    """Store e-mails in a canonical lower-case form."""
    return email.strip().lower()


def get_role(db: Session, code: RoleCode) -> Role:
    """Fetch a role from the global catalog or fail loudly."""
    role = db.scalar(select(Role).where(Role.code == code))
    if role is None:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Catálogo de roles incompleto.",
        )
    return role


def user_summary(db: Session, account: UserAccount) -> UserSummary:
    """Serialize an account without exposing sensitive fields."""
    identity = load_current_user(db, account)
    return UserSummary(
        id=account.id,
        email=account.email,
        full_name=account.full_name,
        status=account.status,
        lender_id=account.lender_id,
        lender_name=identity.lender_name,
        roles=sorted(identity.roles, key=lambda role: role.value),
        must_change_password=account.must_change_password,
        last_login_at=account.last_login_at,
    )


def _user_summaries(
    db: Session, accounts: list[UserAccount], *, platform_view: bool = False
) -> list[UserSummary]:
    if not accounts:
        return []

    account_ids = [account.id for account in accounts]
    role_rows = db.execute(
        select(UserRole.user_id, Role.code)
        .join(Role, Role.id == UserRole.role_id)
        .join(UserAccount, UserAccount.id == UserRole.user_id)
        .where(
            UserRole.user_id.in_(account_ids),
            UserRole.lender_id.is_not_distinct_from(UserAccount.lender_id),
        )
    ).all()
    roles_by_user: dict[UUID, set[RoleCode]] = {account.id: set() for account in accounts}
    for user_id, role_code in role_rows:
        roles_by_user.setdefault(user_id, set()).add(role_code)

    lender_ids = {account.lender_id for account in accounts if account.lender_id}
    lenders = {
        lender.id: lender
        for lender in db.scalars(select(Lender).where(Lender.id.in_(lender_ids))).all()
    } if lender_ids else {}

    summaries: list[UserSummary] = []
    for account in accounts:
        lender = lenders.get(account.lender_id) if account.lender_id else None
        account_roles = roles_by_user.get(account.id, set())
        summaries.append(
            UserSummary(
                id=account.id,
                email=account.email,
                full_name=account.full_name,
                status=account.status,
                lender_id=account.lender_id,
                lender_name=lender.name if lender else None,
                roles=(
                    [RoleCode.LENDER_OWNER]
                    if platform_view
                    else sorted(account_roles, key=lambda role: role.value)
                ),
                must_change_password=account.must_change_password,
                last_login_at=account.last_login_at,
                platform_manageable=(
                    account_roles == {RoleCode.LENDER_OWNER} if platform_view else None
                ),
            )
        )
    return summaries


MAX_LENDER_SLUG_LENGTH = 80
FALLBACK_LENDER_SLUG = "organizacion"


def _slug_base(name: str) -> str:
    """Build a login-safe slug base from a free-form organization name."""
    decomposed = unicodedata.normalize("NFKD", name)
    ascii_name = decomposed.encode("ascii", "ignore").decode("ascii").lower()
    base = re.sub(r"[^a-z0-9]+", "-", ascii_name).strip("-")
    base = base[:MAX_LENDER_SLUG_LENGTH].rstrip("-")
    return base if len(base) >= 3 else FALLBACK_LENDER_SLUG


def _resolve_lender_slug(db: Session, payload: LenderCreate) -> str:
    """Use the requested slug or derive a unique one from the organization name."""
    if payload.slug is not None:
        slug = payload.slug.strip().lower()
        existing = db.scalar(select(Lender.id).where(func.lower(Lender.slug) == slug))
        if existing is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Ya existe una organización con ese identificador.",
            )
        return slug

    base = _slug_base(payload.name)
    slug = base
    suffix = 2
    while db.scalar(select(Lender.id).where(func.lower(Lender.slug) == slug)) is not None:
        tail = f"-{suffix}"
        prefix = base[: MAX_LENDER_SLUG_LENGTH - len(tail)].rstrip("-")
        slug = f"{prefix}{tail}"
        suffix += 1
    return slug


def create_lender_with_owner(
    db: Session,
    actor: CurrentUser,
    payload: LenderCreate,
) -> tuple[Lender, UserAccount]:
    """Create a tenant and its first owner (platform admin only)."""
    if not actor.is_platform_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Solo el administrador de plataforma puede crear organizaciones.",
        )

    slug = _resolve_lender_slug(db, payload)

    lender = Lender(name=payload.name.strip(), slug=slug, status=LenderStatus.ACTIVE)
    db.add(lender)
    db.flush()

    owner = UserAccount(
        lender_id=lender.id,
        email=normalize_email(payload.owner_email),
        full_name=payload.owner_full_name.strip(),
        password_hash=hash_password(payload.owner_password),
        status=UserStatus.ACTIVE,
    )
    db.add(owner)
    db.flush()

    if (
        payload.owner_document_number is not None
        and payload.owner_birth_date is not None
        and payload.owner_address is not None
        and payload.owner_phone is not None
    ):
        db.add(
            LenderOwnerProfile(
                owner_user_id=owner.id,
                document_number=payload.owner_document_number,
                birth_date=payload.owner_birth_date,
                address=payload.owner_address,
                phone=payload.owner_phone,
            )
        )

    owner_role = get_role(db, RoleCode.LENDER_OWNER)
    db.add(UserRole(user_id=owner.id, role_id=owner_role.id, lender_id=lender.id))

    record_event(
        db,
        action="LENDER_CREATED",
        entity_type="lender",
        actor=actor,
        lender_id=lender.id,
        entity_id=lender.id,
        after={
            "name": lender.name,
            "slug": lender.slug,
            "owner_id": str(owner.id),
            "owner_email": owner.email,
        },
    )
    db.commit()
    db.refresh(lender)
    db.refresh(owner)
    return lender, owner


def get_lender_owner_profile(
    db: Session,
    actor: CurrentUser,
    lender_id: UUID,
) -> OwnerProfileSummary:
    """Return the registered contact details of a tenant owner (platform admin)."""
    if not actor.is_platform_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Solo el administrador de plataforma puede consultar los datos del prestamista.",
        )

    row = db.execute(
        select(UserAccount, LenderOwnerProfile)
        .join(LenderOwnerProfile, LenderOwnerProfile.owner_user_id == UserAccount.id)
        .where(UserAccount.lender_id == lender_id)
        .order_by(LenderOwnerProfile.owner_user_id)
    ).first()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="El prestamista no tiene datos de contacto registrados.",
        )
    account, profile = row
    return OwnerProfileSummary(
        user_account_id=account.id,
        email=account.email,
        full_name=account.full_name,
        document_number=profile.document_number,
        birth_date=profile.birth_date,
        address=profile.address,
        phone=profile.phone,
    )


def list_lenders(db: Session, actor: CurrentUser) -> list[Lender]:
    """List all tenants (platform admin only)."""
    if not actor.is_platform_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Solo el administrador de plataforma puede listar organizaciones.",
        )
    return list(db.scalars(select(Lender).order_by(Lender.name)).all())


def get_own_lender(db: Session, actor: CurrentUser) -> Lender:
    """Return the organization of the authenticated lender owner."""
    if not actor.is_lender_owner or actor.lender_id is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Solo el prestamista puede administrar su organización.",
        )

    lender = db.get(Lender, actor.lender_id)
    if lender is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Organización no encontrada.",
        )
    return lender


def rename_own_lender(
    db: Session,
    actor: CurrentUser,
    payload: LenderNameUpdate,
) -> Lender:
    """Rename only the organization owned by the authenticated lender owner."""
    lender = get_own_lender(db, actor)
    if lender.name == payload.name:
        return lender

    previous_name = lender.name
    lender.name = payload.name
    record_event(
        db,
        action="LENDER_RENAMED",
        entity_type="lender",
        actor=actor,
        lender_id=lender.id,
        entity_id=lender.id,
        before={"name": previous_name},
        after={"name": lender.name},
    )
    db.commit()
    db.refresh(lender)
    return lender


def update_lender_status(
    db: Session,
    actor: CurrentUser,
    lender_id: UUID,
    payload: LenderStatusUpdate,
) -> Lender:
    """Change a tenant status and revoke its sessions when disabling it."""
    if not actor.is_platform_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Solo el administrador de plataforma puede cambiar organizaciones.",
        )

    lender = db.get(Lender, lender_id)
    if lender is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Organización no encontrada.",
        )
    if lender.status == payload.status:
        return lender

    previous = lender.status
    lender.status = payload.status
    if payload.status != LenderStatus.ACTIVE:
        # Definer function: platform admins cannot read or update tenant accounts directly.
        db.execute(select(func.kapita_revoke_lender_access(lender.id)))

    record_event(
        db,
        action="LENDER_STATUS_CHANGED",
        entity_type="lender",
        actor=actor,
        lender_id=lender.id,
        entity_id=lender.id,
        before={"status": previous.value},
        after={"status": lender.status.value},
    )
    db.commit()
    db.refresh(lender)
    return lender


def create_collector(
    db: Session,
    actor: CurrentUser,
    payload: UserCreate,
) -> UserAccount:
    """Create a collector inside the owner's tenant."""
    if not actor.is_lender_owner or actor.lender_id is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Solo el prestamista puede crear usuarios de su organización.",
        )
    if payload.role_code != RoleCode.COLLECTOR:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="El prestamista solo puede crear usuarios cobradores.",
        )

    email = normalize_email(payload.email)
    duplicate = db.scalar(
        select(UserAccount.id).where(
            UserAccount.lender_id == actor.lender_id,
            func.lower(UserAccount.email) == email,
        )
    )
    if duplicate is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Ya existe un usuario con ese correo en la organización.",
        )

    collector = UserAccount(
        lender_id=actor.lender_id,
        email=email,
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        status=UserStatus.ACTIVE,
    )
    db.add(collector)
    db.flush()

    role = get_role(db, RoleCode.COLLECTOR)
    db.add(UserRole(user_id=collector.id, role_id=role.id, lender_id=actor.lender_id))

    record_event(
        db,
        action="USER_CREATED",
        entity_type="user_account",
        actor=actor,
        lender_id=actor.lender_id,
        entity_id=collector.id,
        after={"email": collector.email, "role": RoleCode.COLLECTOR.value},
    )
    db.commit()
    db.refresh(collector)
    return collector


def lender_owner_account_filter(*, exclusive: bool = False) -> ColumnElement[bool]:
    """Match tenant owner accounts, optionally excluding accounts with other roles."""
    role_scope = (
        UserRole.user_id == UserAccount.id,
        UserRole.lender_id == UserAccount.lender_id,
    )
    owner_role = (
        select(UserRole.id)
        .join(Role, Role.id == UserRole.role_id)
        .where(*role_scope, Role.code == RoleCode.LENDER_OWNER)
        .exists()
    )
    other_role = (
        select(UserRole.id)
        .join(Role, Role.id == UserRole.role_id)
        .where(*role_scope, Role.code != RoleCode.LENDER_OWNER)
        .exists()
    )
    if exclusive:
        return and_(UserAccount.lender_id.is_not(None), owner_role, ~other_role)
    return and_(UserAccount.lender_id.is_not(None), owner_role)


def list_users(
    db: Session,
    actor: CurrentUser,
    lender_id: UUID | None = None,
    role_code: RoleCode | None = None,
    query: str | None = None,
    status_filter: UserStatus | None = None,
) -> list[UserSummary]:
    """List accounts visible to the actor."""
    statement = select(UserAccount).order_by(UserAccount.created_at)
    if actor.is_platform_admin:
        if role_code is not None and role_code != RoleCode.LENDER_OWNER:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Solo puede consultar cuentas de prestamistas.",
            )
        statement = statement.where(lender_owner_account_filter())
        if lender_id is not None:
            statement = statement.where(UserAccount.lender_id == lender_id)
    elif actor.is_lender_owner and actor.lender_id is not None:
        statement = statement.where(UserAccount.lender_id == actor.lender_id)
    else:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No autorizado para listar usuarios.",
        )
    if role_code is not None and not actor.is_platform_admin:
        statement = statement.where(
            select(UserRole.id)
            .join(Role, Role.id == UserRole.role_id)
            .where(
                UserRole.user_id == UserAccount.id,
                UserRole.lender_id.is_not_distinct_from(UserAccount.lender_id),
                Role.code == role_code,
            )
            .exists()
        )
    statement = apply_text_search(
        statement,
        (UserAccount.full_name, UserAccount.email),
        query,
    )
    if status_filter is not None:
        statement = statement.where(UserAccount.status == status_filter)
    return _user_summaries(
        db, list(db.scalars(statement).all()), platform_view=actor.is_platform_admin
    )


def get_manageable_user(
    db: Session,
    actor: CurrentUser,
    user_id: UUID,
) -> UserAccount:
    """Resolve a target account and enforce tenant/role boundaries."""
    target = db.get(UserAccount, user_id)
    if target is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Usuario no encontrado.",
        )

    if actor.is_platform_admin:
        if target.lender_id is None and target.id != actor.user_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="No puede administrar a otro administrador de plataforma.",
            )
        if target.id == actor.user_id:
            return target
        if target.lender_id is None or load_roles(db, target) != {RoleCode.LENDER_OWNER}:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Usuario no encontrado.",
            )
        return target

    if not actor.is_lender_owner or actor.lender_id is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No autorizado para administrar usuarios.",
        )

    # Cross-tenant targets are reported as not found to avoid leaking existence.
    if target.lender_id != actor.lender_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Usuario no encontrado.",
        )
    if target.id != actor.user_id and RoleCode.LENDER_OWNER in load_roles(db, target):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No puede administrar a otro propietario.",
        )
    return target


def update_user_status(
    db: Session,
    actor: CurrentUser,
    user_id: UUID,
    payload: UserStatusUpdate,
) -> UserAccount:
    """Activate or deactivate an account and revoke sessions when needed."""
    target = get_manageable_user(db, actor, user_id)
    if target.id == actor.user_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No puede cambiar su propio estado.",
        )
    if target.status == payload.status:
        return target

    previous = target.status
    target.status = payload.status
    if payload.status != UserStatus.ACTIVE:
        target.token_version += 1
        now = datetime.now(UTC)
        db.execute(
            update(AuthSession)
            .where(
                AuthSession.user_id == target.id,
                AuthSession.revoked_at.is_(None),
            )
            .values(revoked_at=now)
        )

    record_event(
        db,
        action="USER_STATUS_CHANGED",
        entity_type="user_account",
        actor=actor,
        lender_id=target.lender_id,
        entity_id=target.id,
        before={"status": previous.value},
        after={"status": target.status.value},
    )
    db.commit()
    db.refresh(target)
    return target


def reset_user_password(
    db: Session,
    actor: CurrentUser,
    user_id: UUID,
    new_password: str,
) -> None:
    """Administratively reset a password and invalidate every session."""
    target = get_manageable_user(db, actor, user_id)
    if target.id == actor.user_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Use el cambio de contraseña para su propia cuenta.",
        )

    target.password_hash = hash_password(new_password)
    target.token_version += 1
    now = datetime.now(UTC)
    db.execute(
        update(AuthSession)
        .where(
            AuthSession.user_id == target.id,
            AuthSession.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )

    record_event(
        db,
        action="AUTH_PASSWORD_RESET",
        entity_type="user_account",
        actor=actor,
        lender_id=target.lender_id,
        entity_id=target.id,
    )
    db.commit()
