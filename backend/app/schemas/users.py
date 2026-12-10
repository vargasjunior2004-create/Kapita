"""User account management schemas."""

from pydantic import BaseModel, EmailStr, Field, field_validator

from app.db.models.enums import RoleCode, UserStatus
from app.schemas.validators import MAX_PASSWORD_LENGTH, validate_new_password


class UserCreate(BaseModel):
    """Create a tenant-scoped user. Owners may only create collectors."""

    email: EmailStr
    full_name: str = Field(min_length=2, max_length=255)
    password: str = Field(min_length=1, max_length=MAX_PASSWORD_LENGTH)
    role_code: RoleCode = RoleCode.COLLECTOR

    @field_validator("password")
    @classmethod
    def validate_password(cls, value: str) -> str:
        return validate_new_password(value)


class UserStatusUpdate(BaseModel):
    """Change an account status."""

    status: UserStatus


class PasswordResetRequest(BaseModel):
    """Administrative password reset."""

    new_password: str = Field(min_length=1, max_length=MAX_PASSWORD_LENGTH)

    @field_validator("new_password")
    @classmethod
    def validate_password(cls, value: str) -> str:
        return validate_new_password(value)
