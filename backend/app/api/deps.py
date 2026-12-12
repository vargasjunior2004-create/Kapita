"""FastAPI dependencies for authentication and authorization."""

from collections.abc import Callable
from typing import Annotated
from uuid import UUID

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.identity import CurrentUser, load_current_user
from app.core.security import TokenError, decode_access_token
from app.db.models.enums import LenderStatus, RoleCode, UserStatus
from app.db.models.user import UserAccount
from app.db.session import RlsContext, get_db, set_rls_context

DbSession = Annotated[Session, Depends(get_db)]

bearer_scheme = HTTPBearer(auto_error=False)


def _unauthorized() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Autenticación requerida.",
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_current_user(
    request: Request,
    credentials: Annotated[
        HTTPAuthorizationCredentials | None,
        Depends(bearer_scheme),
    ],
    db: DbSession,
) -> CurrentUser:
    """Resolve the authenticated identity from a Bearer access token."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise _unauthorized()

    try:
        payload = decode_access_token(credentials.credentials)
        user_id = UUID(str(payload["sub"]))
        token_version = int(payload.get("ver", -1))
    except (TokenError, KeyError, TypeError, ValueError):
        raise _unauthorized() from None

    account = db.get(UserAccount, user_id)
    if account is None or account.status != UserStatus.ACTIVE:
        raise _unauthorized()
    if token_version != account.token_version:
        raise _unauthorized()

    identity = load_current_user(db, account)
    if not identity.roles:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="La cuenta no tiene roles asignados.",
        )
    if identity.lender is not None and identity.lender.status != LenderStatus.ACTIVE:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="La organización está inactiva.",
        )
    if identity.is_lender_viewer and request.method.upper() not in {"GET", "HEAD", "OPTIONS"}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="La cuenta de demostración es de solo lectura.",
        )
    if (
        identity.is_platform_admin
        and identity.lender_id is None
        and not identity.is_lender_viewer
    ):
        context = RlsContext(mode="platform", user_id=identity.user_id)
    else:
        role = identity.primary_role.value if identity.primary_role else None
        if identity.is_lender_viewer:
            role = RoleCode.LENDER_OWNER.value
        context = RlsContext(
            mode="tenant",
            user_id=identity.user_id,
            lender_id=identity.lender_id,
            role=role,
            read_only=identity.is_lender_viewer,
        )
    set_rls_context(db, context)
    return identity


def require_password_changed(
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
) -> CurrentUser:
    """Block application access until the initial password has been changed."""
    if current_user.account.must_change_password:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Debes cambiar tu contraseña antes de continuar.",
        )
    return current_user


def require_roles(*required: RoleCode) -> Callable[..., CurrentUser]:
    """Build a dependency that requires at least one of the given roles."""

    def dependency(
        current_user: Annotated[CurrentUser, Depends(require_password_changed)],
    ) -> CurrentUser:
        viewer_read_access = (
            current_user.is_lender_viewer and RoleCode.LENDER_OWNER in required
        )
        if (current_user.roles.isdisjoint(required) and not viewer_read_access) or (
            current_user.is_platform_admin
            and (RoleCode.PLATFORM_ADMIN not in required or current_user.lender_id is not None)
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="No autorizado para esta operación.",
            )
        return current_user

    return dependency


Authenticated = Annotated[CurrentUser, Depends(require_password_changed)]
PasswordChangeUser = Annotated[CurrentUser, Depends(get_current_user)]
PlatformAdmin = Annotated[CurrentUser, Depends(require_roles(RoleCode.PLATFORM_ADMIN))]
LenderOwner = Annotated[CurrentUser, Depends(require_roles(RoleCode.LENDER_OWNER))]
AccountManager = Annotated[
    CurrentUser,
    Depends(require_roles(RoleCode.PLATFORM_ADMIN, RoleCode.LENDER_OWNER)),
]
LenderStaff = Annotated[
    CurrentUser,
    Depends(require_roles(RoleCode.LENDER_OWNER, RoleCode.COLLECTOR)),
]
BorrowerReader = Annotated[
    CurrentUser,
    Depends(
        require_roles(
            RoleCode.LENDER_OWNER,
            RoleCode.COLLECTOR,
            RoleCode.BORROWER,
        )
    ),
]
BorrowerPortalUser = Annotated[
    CurrentUser,
    Depends(require_roles(RoleCode.BORROWER)),
]
LoanReader = Annotated[
    CurrentUser,
    Depends(
        require_roles(
            RoleCode.LENDER_OWNER,
            RoleCode.COLLECTOR,
            RoleCode.BORROWER,
        )
    ),
]


def require_tenant_lender(identity: CurrentUser) -> UUID:
    """Return the caller's lender or reject platform-level access."""
    if identity.lender_id is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Esta operación requiere una organización.",
        )
    return identity.lender_id
