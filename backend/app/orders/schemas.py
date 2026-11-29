"""Request and response models for the orders API."""

import uuid
from datetime import date, datetime
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, StringConstraints

from app.intake.schemas import FieldResult, OrderStatus, ReviewState

Name = Annotated[str, StringConstraints(strip_whitespace=True, max_length=100)]
ProviderName = Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)]
Npi = Annotated[str, StringConstraints(strip_whitespace=True, max_length=20)]


class OrderInput(BaseModel):
    """The five order values a person can enter or correct. Any of them may be empty."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    patient_first_name: Name | None = None
    patient_last_name: Name | None = None
    patient_dob: date | None = None
    provider_name: ProviderName | None = None
    provider_npi: Npi | None = None


class OrderCreate(OrderInput):
    pass


class OrderUpdate(OrderInput):
    """Only the fields present in the request body are changed."""


class OrderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    status: OrderStatus
    review_state: ReviewState
    reviewed_at: datetime | None
    patient_first_name: str | None
    patient_last_name: str | None
    patient_dob: date | None
    provider_name: str | None
    provider_npi: str | None
    fields: dict[str, FieldResult]
    issues: list[str]
    items: list[dict[str, Any]] | None
    diagnoses: list[dict[str, Any]] | None
    source_filename: str | None
    page_count: int | None
    created_at: datetime
    updated_at: datetime
