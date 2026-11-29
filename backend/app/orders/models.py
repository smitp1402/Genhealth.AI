"""Database table for orders."""

import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import Date, DateTime, ForeignKey, Integer, String, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class Order(Base):
    __tablename__ = "orders"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    # The user who created or uploaded the order. Nobody else can see or change it.
    owner_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    # Decided by code from the field checks: "valid" or "incomplete".
    status: Mapped[str] = mapped_column(String(20), index=True)
    # Decided by a person: "pending" until someone has checked the order, then "confirmed".
    review_state: Mapped[str] = mapped_column(String(20), index=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    patient_first_name: Mapped[str | None] = mapped_column(String(100))
    patient_last_name: Mapped[str | None] = mapped_column(String(100))
    # Null when the date is missing or is not a real date; the text as read stays in `fields`.
    patient_dob: Mapped[date | None] = mapped_column(Date)
    provider_name: Mapped[str | None] = mapped_column(String(200))
    # Kept as read, even when the check digit fails.
    provider_npi: Mapped[str | None] = mapped_column(String(20))

    fields: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    issues: Mapped[list[str]] = mapped_column(JSONB, default=list)
    items: Mapped[list[dict[str, Any]] | None] = mapped_column(JSONB)
    diagnoses: Mapped[list[dict[str, Any]] | None] = mapped_column(JSONB)

    source_filename: Mapped[str | None] = mapped_column(String(255))
    page_count: Mapped[int | None] = mapped_column(Integer)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
