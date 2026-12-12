"""Authenticated identity resolved from the database."""

from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models.enums import RoleCode
from app.db.models.lender import Lender
from app.db.models.user import Role, UserAccount, UserRole

ROLE_PRIORITY: tuple[RoleCode, ...] = (
    RoleCode.PLATFORM_ADMIN,
    RoleCode.LENDER_OWNER,
    RoleCode.LENDER_VIEWER,
    RoleCode.COLLECTOR,
    RoleCode.BORROWER,
)


@dataclass(frozen=True, slots=True)
class CurrentUser:
    """Identity and authorization context for one request."""

    account: UserAccount
    roles: frozenset[RoleCode]
    lender: Lender | None

    @property
    def user_id(self) -> UUID:
        return self.account.id

    @property
    def lender_id(self) -> UUID | None:
        return self.account.lender_id

    @property
    def email(self) -> str:
        return self.account.email

    @property
    def full_name(self) -> str | None:
        return self.account.full_name

    @property
    def lender_name(self) -> str | None:
        return self.lender.name if self.lender else None

    @property
    def primary_role(self) -> RoleCode | None:
        """Highest-privilege role held by the user."""
        for role in ROLE_PRIORITY:
            if role in self.roles:
                return role
        return None

    @property
    def is_platform_admin(self) -> bool:
        return RoleCode.PLATFORM_ADMIN in self.roles

    @property
    def is_lender_owner(self) -> bool:
        return RoleCode.LENDER_OWNER in self.roles

    @property
    def is_lender_viewer(self) -> bool:
        return RoleCode.LENDER_VIEWER in self.roles


def load_roles(db: Session, account: UserAccount) -> frozenset[RoleCode]:
    """Load roles valid for the account's lender context."""
    statement = (
        select(Role.code)
        .join(UserRole, UserRole.role_id == Role.id)
        .where(UserRole.user_id == account.id)
    )
    if account.lender_id is None:
        statement = statement.where(UserRole.lender_id.is_(None))
    else:
        statement = statement.where(UserRole.lender_id == account.lender_id)
    return frozenset(db.scalars(statement).all())


def load_current_user(db: Session, account: UserAccount) -> CurrentUser:
    """Build the authorization context for an account."""
    lender = db.get(Lender, account.lender_id) if account.lender_id else None
    return CurrentUser(account=account, roles=load_roles(db, account), lender=lender)
