"""Borrower management and portal provisioning schemas."""

from datetime import datetime
from typing import Self
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    field_validator,
    model_validator,
)

from app.db.models.enums import BorrowerStatus, UserStatus
from app.schemas.validators import MAX_PASSWORD_LENGTH, validate_new_password


def normalize_full_name(value: str) -> str:
    """Trim a borrower name and reject whitespace-only values."""
    cleaned = value.strip()
    if len(cleaned) < 2:
        raise ValueError("El nombre debe tener al menos 2 caracteres.")
    return cleaned


def normalize_optional_text(value: str | None) -> str | None:
    """Trim optional text and convert empty strings to NULL."""
    if value is None:
        return None
    cleaned = value.strip()
    return cleaned or None


def normalize_document_number(value: str | None) -> str | None:
    """Canonicalize identity document numbers for per-lender uniqueness."""
    if value is None:
        return None
    cleaned = value.strip().upper()
    return cleaned or None


class BorrowerCreate(BaseModel):
    """Create a borrower inside the caller's tenant."""

    full_name: str = Field(min_length=2, max_length=255)
    document_number: str | None = Field(default=None, max_length=50)
    phone: str | None = Field(default=None, max_length=30)
    email: EmailStr | None = None
    address: str | None = Field(default=None, max_length=500)

    @field_validator("full_name")
    @classmethod
    def validate_full_name(cls, value: str) -> str:
        return normalize_full_name(value)

    @field_validator("document_number")
    @classmethod
    def validate_document_number(cls, value: str | None) -> str | None:
        return normalize_document_number(value)

    @field_validator("phone", "address")
    @classmethod
    def validate_optional_text(cls, value: str | None) -> str | None:
        return normalize_optional_text(value)


class BorrowerUpdate(BaseModel):
    """Patch a borrower. Omitted fields are left unchanged."""

    full_name: str | None = Field(default=None, min_length=2, max_length=255)
    document_number: str | None = Field(default=None, max_length=50)
    phone: str | None = Field(default=None, max_length=30)
    email: EmailStr | None = None
    address: str | None = Field(default=None, max_length=500)
    status: BorrowerStatus | None = None

    @field_validator("full_name")
    @classmethod
    def validate_full_name(cls, value: str | None) -> str | None:
        return normalize_full_name(value) if value is not None else None

    @field_validator("document_number")
    @classmethod
    def validate_document_number(cls, value: str | None) -> str | None:
        return normalize_document_number(value)

    @field_validator("phone", "address")
    @classmethod
    def validate_optional_text(cls, value: str | None) -> str | None:
        return normalize_optional_text(value)

    @model_validator(mode="after")
    def validate_update(self) -> Self:
        if not self.model_fields_set:
            raise ValueError("Debe enviar al menos un campo para actualizar.")
        if "full_name" in self.model_fields_set and self.full_name is None:
            raise ValueError("El nombre no puede estar vacío.")
        if "status" in self.model_fields_set and self.status is None:
            raise ValueError("El estado no puede estar vacío.")
        return self


class BorrowerPortalSummary(BaseModel):
    """Portal login linked to a borrower. Only exposed to lender staff."""

    user_account_id: UUID
    email: EmailStr
    status: UserStatus
    created_at: datetime


class BorrowerSummary(BaseModel):
    """Safe borrower representation for the API."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    lender_id: UUID
    full_name: str
    document_number: str | None
    phone: str | None
    email: EmailStr | None
    address: str | None
    status: BorrowerStatus
    created_at: datetime
    updated_at: datetime
    portal_account: BorrowerPortalSummary | None = None


class BorrowerSearchPage(BaseModel):
    items: list[BorrowerSummary]
    total: int
    page: int
    page_size: int


class BorrowerPortalAccountCreate(BaseModel):
    """Provision a borrower portal login."""

    email: EmailStr
    password: str = Field(min_length=1, max_length=MAX_PASSWORD_LENGTH)

    @field_validator("password")
    @classmethod
    def validate_password(cls, value: str) -> str:
        return validate_new_password(value)


class BorrowerPortalAccountCreated(BaseModel):
    """Result of provisioning a borrower portal login."""

    borrower_id: UUID
    user_account_id: UUID
    email: EmailStr
    status: UserStatus
    created_at: datetime
