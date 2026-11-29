"""Shared data contracts for extracted fields."""

from typing import Literal

from pydantic import BaseModel, ConfigDict

FieldName = Literal[
    "patient_first_name",
    "patient_last_name",
    "patient_dob",
    "provider_name",
    "provider_npi",
]

FIELD_NAMES: tuple[FieldName, ...] = (
    "patient_first_name",
    "patient_last_name",
    "patient_dob",
    "provider_name",
    "provider_npi",
)

Confidence = Literal["high", "medium", "low"]
FieldStatus = Literal["ok", "missing", "invalid", "conflict", "unsupported"]
FieldSource = Literal["document", "manual"]
OrderStatus = Literal["valid", "incomplete"]
ReviewState = Literal["pending", "confirmed"]


class FieldResult(BaseModel):
    """One field of an order: its value, where it came from and whether it passed the checks."""

    model_config = ConfigDict(frozen=True)

    value: str | None = None
    raw_text: str | None = None
    evidence: str | None = None
    page: int | None = None
    confidence: Confidence | None = None
    status: FieldStatus
    reasons: tuple[str, ...] = ()
    source: FieldSource
