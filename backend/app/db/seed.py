"""Idempotent seed data for reference tables and the first platform admin."""

from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import hash_password
from app.db.models import Role, UserAccount, UserRole
from app.db.models.enums import RoleCode, UserStatus
from app.services.accounts import normalize_email

ROLE_NAMES: dict[RoleCode, str] = {
    RoleCode.PLATFORM_ADMIN: "Administrador de plataforma",
    RoleCode.LENDER_OWNER: "Prestamista",
    RoleCode.LENDER_VIEWER: "Solo consulta",
    RoleCode.COLLECTOR: "Cobrador",
    RoleCode.BORROWER: "Prestatario",
}


def seed_roles(session: Session) -> None:
    """Insert the global role catalog if missing. Safe to run repeatedly."""
    existing = {role.code for role in session.scalars(select(Role)).all()}
    for code, name in ROLE_NAMES.items():
        if code not in existing:
            session.add(Role(code=code, name=name))
    session.commit()


def seed_platform_admin(
    session: Session,
    email: str,
    password: str,
    full_name: str = "Administrador de plataforma",
) -> UserAccount:
    """Create the first platform admin if missing. Existing accounts are untouched."""
    if len(password) < settings.password_min_length:
        raise ValueError(
            f"PLATFORM_ADMIN_PASSWORD must have at least {settings.password_min_length} characters."
        )

    role = session.scalar(
        select(Role).where(Role.code == RoleCode.PLATFORM_ADMIN).with_for_update()
    )
    if role is None:
        raise RuntimeError("The platform administrator role has not been seeded.")

    normalized_email = normalize_email(email)
    other_admin = session.scalar(
        select(UserRole.id)
        .join(UserAccount, UserAccount.id == UserRole.user_id)
        .where(
            UserRole.role_id == role.id,
            UserRole.lender_id.is_(None),
            UserAccount.lender_id.is_(None),
            func.lower(UserAccount.email) != normalized_email,
        )
        .limit(1)
    )
    if other_admin is not None:
        raise RuntimeError("A different platform administrator already exists.")

    account = session.scalar(
        select(UserAccount).where(
            UserAccount.lender_id.is_(None),
            func.lower(UserAccount.email) == normalized_email,
        )
    )
    if account is not None:
        assignment = session.scalar(
            select(UserRole.id).where(
                UserRole.user_id == account.id,
                UserRole.role_id == role.id,
                UserRole.lender_id.is_(None),
            )
        )
        if assignment is None:
            raise RuntimeError("Cannot promote an existing account to platform administrator.")
        session.commit()
        session.refresh(account)
        return account

    account = UserAccount(
        lender_id=None,
        email=normalized_email,
        full_name=full_name.strip(),
        password_hash=hash_password(password),
        must_change_password=True,
        status=UserStatus.ACTIVE,
    )
    session.add(account)
    session.flush()
    session.add(UserRole(user_id=account.id, role_id=role.id, lender_id=None))
    session.commit()
    session.refresh(account)
    return account


def main() -> None:
    """CLI entrypoint: python -m app.db.seed (runs as the owner role)."""
    if bool(settings.platform_admin_email) != bool(settings.platform_admin_password):
        raise ValueError("Both PLATFORM_ADMIN_EMAIL and PLATFORM_ADMIN_PASSWORD are required.")

    engine = create_engine(settings.owner_database_url)
    with Session(engine) as session:
        seed_roles(session)
        if settings.platform_admin_email and settings.platform_admin_password:
            seed_platform_admin(
                session,
                email=settings.platform_admin_email,
                password=settings.platform_admin_password,
                full_name=settings.platform_admin_full_name,
            )


if __name__ == "__main__":
    main()
