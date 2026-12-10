"""Lender (tenant) model."""

from sqlalchemy import Enum as SAEnum
from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDMixin
from app.db.models.enums import LenderStatus


class Lender(Base, UUIDMixin, TimestampMixin):
    """Tenant boundary: every business record belongs to one lender."""

    __tablename__ = "lenders"

    name: Mapped[str] = mapped_column(String(255), nullable=False)
    slug: Mapped[str] = mapped_column(String(80), nullable=False, unique=True, index=True)
    status: Mapped[LenderStatus] = mapped_column(
        SAEnum(LenderStatus, native_enum=False, length=50),
        nullable=False,
        default=LenderStatus.ACTIVE,
    )
