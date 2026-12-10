"""User accounts, roles and role assignments."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy import Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDMixin
from app.db.models.enums import RoleCode, UserStatus


class UserAccount(Base, UUIDMixin, TimestampMixin):
    """Authenticated account. Platform admins have lender_id = NULL."""

    __tablename__ = "user_accounts"

    lender_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("lenders.id"),
        nullable=True,
        index=True,
    )
    email: Mapped[str] = mapped_column(String(320), nullable=False)
    full_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    must_change_password: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    # Incremented on password change/reset to invalidate outstanding access tokens.
    token_version: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=text("0"),
    )
    status: Mapped[UserStatus] = mapped_column(
        SAEnum(UserStatus, native_enum=False, length=50),
        nullable=False,
        default=UserStatus.ACTIVE,
    )
    last_login_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    __table_args__ = (
        UniqueConstraint("lender_id", "email", name="uq_user_accounts_lender_email"),
        Index(
            "ix_user_accounts_platform_email",
            "email",
            unique=True,
            postgresql_where=text("lender_id IS NULL"),
        ),
        Index(
            "ix_user_accounts_lender_email_ci",
            func.lower(email),
            lender_id,
            unique=True,
        ),
        Index(
            "ix_user_accounts_platform_email_ci",
            func.lower(email),
            unique=True,
            postgresql_where=text("lender_id IS NULL"),
        ),
    )


class Role(Base, UUIDMixin):
    """Global role catalog."""

    __tablename__ = "roles"

    code: Mapped[RoleCode] = mapped_column(
        SAEnum(RoleCode, native_enum=False, length=50),
        nullable=False,
        unique=True,
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)


class UserRole(Base, UUIDMixin):
    """Role assignment for a user, optionally scoped to a lender."""

    __tablename__ = "user_roles"

    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("user_accounts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    role_id: Mapped[UUID] = mapped_column(
        ForeignKey("roles.id"),
        nullable=False,
        index=True,
    )
    lender_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("lenders.id"),
        nullable=True,
        index=True,
    )

    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "role_id",
            "lender_id",
            name="uq_user_roles_user_role_lender",
        ),
        Index(
            "ix_user_roles_platform_unique",
            "user_id",
            "role_id",
            unique=True,
            postgresql_where=text("lender_id IS NULL"),
        ),
    )


class AuthSession(Base, UUIDMixin):
    """Server-side refresh session. Tokens are stored only as hashes."""

    __tablename__ = "auth_sessions"

    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("user_accounts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    refresh_token_hash: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        unique=True,
    )
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    revoked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    last_used_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    user_agent: Mapped[str | None] = mapped_column(String(255), nullable=True)
    ip_address: Mapped[str | None] = mapped_column(String(45), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    __table_args__ = (
        Index("ix_auth_sessions_user_revoked", "user_id", "revoked_at"),
    )
