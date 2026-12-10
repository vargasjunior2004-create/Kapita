"""Calendar exception schemas."""

from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.db.models.enums import (
    CalendarExceptionAction,
    CalendarExceptionScope,
    CalendarExceptionType,
)


class CalendarExceptionCreate(BaseModel):
    """Create a lender-scoped calendar exception."""

    date: date
    description: str = Field(min_length=2, max_length=255)
    type: CalendarExceptionType
    action: CalendarExceptionAction

    @field_validator("description")
    @classmethod
    def validate_description(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("La descripción es obligatoria.")
        return cleaned


class CalendarExceptionSummary(BaseModel):
    """Calendar exception representation for lender owners."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    lender_id: UUID | None
    date: date
    description: str
    type: CalendarExceptionType
    scope: CalendarExceptionScope
    action: CalendarExceptionAction
    created_by_user_id: UUID | None
    created_at: datetime
    updated_at: datetime
