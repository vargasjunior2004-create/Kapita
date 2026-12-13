"""Lender (tenant) request/response schemas."""

from datetime import date, datetime
from typing import Self
from uuid import UUID
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

from app.db.models.enums import LenderStatus
from app.schemas.auth import LENDER_SLUG_PATTERN
from app.schemas.borrowers import normalize_document_number, normalize_full_name
from app.schemas.validators import (
    MAX_PASSWORD_LENGTH,
    normalize_bolivian_mobile,
    validate_new_password,
)


class LenderCreate(BaseModel):
    """Create a tenant together with its first owner account."""

    name: str = Field(min_length=2, max_length=255)
    slug: str | None = Field(
        default=None,
        min_length=3,
        max_length=80,
        pattern=LENDER_SLUG_PATTERN,
        description=(
            "Identificador estable usado en el login de usuarios del tenant. "
            "Si se omite, se genera automáticamente a partir del nombre."
        ),
    )
    owner_email: EmailStr
    owner_full_name: str = Field(min_length=2, max_length=255)
    owner_password: str = Field(min_length=1, max_length=MAX_PASSWORD_LENGTH)
    owner_document_number: str | None = Field(default=None, min_length=1, max_length=50)
    owner_birth_date: date | None = None
    owner_address: str | None = Field(default=None, min_length=1, max_length=500)
    owner_phone: str | None = Field(default=None, max_length=30)

    @field_validator("name", "owner_full_name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        return normalize_full_name(value)

    @field_validator("owner_document_number")
    @classmethod
    def validate_document(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = normalize_document_number(value)
        if cleaned is None:
            raise ValueError("El número de CI es obligatorio.")
        return cleaned

    @field_validator("owner_address")
    @classmethod
    def validate_address(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("La dirección es obligatoria.")
        return cleaned

    @field_validator("owner_birth_date")
    @classmethod
    def validate_birth_date(cls, value: date | None) -> date | None:
        if value is not None and value > datetime.now(ZoneInfo("America/La_Paz")).date():
            raise ValueError("La fecha de nacimiento no puede ser futura.")
        return value

    @field_validator("owner_phone")
    @classmethod
    def validate_phone(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return normalize_bolivian_mobile(value)

    @model_validator(mode="after")
    def validate_owner_profile(self) -> Self:
        values = (
            self.owner_document_number,
            self.owner_birth_date,
            self.owner_address,
            self.owner_phone,
        )
        if any(value is not None for value in values) and any(value is None for value in values):
            raise ValueError(
                "Debe proporcionar CI, fecha de nacimiento, dirección y número de celular juntos."
            )
        return self

    @field_validator("owner_password")
    @classmethod
    def validate_password(cls, value: str) -> str:
        return validate_new_password(value)


class LenderSummary(BaseModel):
    """Public tenant metadata."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    slug: str
    status: LenderStatus
    created_at: datetime


class LenderStatusUpdate(BaseModel):
    """Activate, deactivate or suspend a tenant."""

    status: LenderStatus


class LenderNameUpdate(BaseModel):
    """Rename the organization of the authenticated lender owner."""

    name: str = Field(min_length=2, max_length=255)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        return normalize_full_name(value)


class OwnerSummary(BaseModel):
    """Owner account created with a tenant."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email: EmailStr
    full_name: str | None


class OwnerProfileSummary(BaseModel):
    """Contact details of a tenant owner, for administrative follow-up."""

    model_config = ConfigDict(from_attributes=True)

    user_account_id: UUID
    email: EmailStr
    full_name: str | None
    document_number: str
    birth_date: date
    address: str
    phone: str | None


class LenderCreated(BaseModel):
    """Result of creating a tenant and its owner."""

    lender: LenderSummary
    owner: OwnerSummary
