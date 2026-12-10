"""Authentication request/response schemas."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.db.models.enums import RoleCode, UserStatus
from app.schemas.validators import MAX_PASSWORD_LENGTH, validate_new_password

LENDER_SLUG_PATTERN = r"^[a-z0-9]+(?:-[a-z0-9]+)*$"


class LoginRequest(BaseModel):
    """Credentials for a tenant user or a platform administrator."""

    email: EmailStr
    password: str = Field(min_length=1, max_length=MAX_PASSWORD_LENGTH)
    lender_slug: str | None = Field(
        default=None,
        min_length=3,
        max_length=80,
        pattern=LENDER_SLUG_PATTERN,
    )


class RefreshRequest(BaseModel):
    """Opaque refresh token issued at login."""

    refresh_token: str = Field(min_length=20, max_length=512)


class LogoutRequest(BaseModel):
    """Refresh token to revoke."""

    refresh_token: str = Field(min_length=20, max_length=512)


class ChangePasswordRequest(BaseModel):
    """Authenticated password change."""

    current_password: str = Field(min_length=1, max_length=MAX_PASSWORD_LENGTH)
    new_password: str = Field(min_length=1, max_length=MAX_PASSWORD_LENGTH)

    @field_validator("new_password")
    @classmethod
    def validate_password(cls, value: str) -> str:
        return validate_new_password(value)


class UserSummary(BaseModel):
    """Safe representation of an account; never exposes the password hash."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email: EmailStr
    full_name: str | None
    status: UserStatus
    lender_id: UUID | None
    lender_name: str | None = None
    roles: list[RoleCode]
    must_change_password: bool
    last_login_at: datetime | None = None
    platform_manageable: bool | None = None


class TokenResponse(BaseModel):
    """Access token plus rotating refresh token."""

    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserSummary
