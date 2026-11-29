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


class OtherValue(BaseModel):
    """A different value for the same field, seen somewhere else in the document."""

    model_config = ConfigDict(frozen=True)

    value: str
    page: int | None


class ExtractedField(BaseModel):
    """What the agent reports for one field. Every key is required; unknown ones are null."""

    model_config = ConfigDict(frozen=True)

    value: str | None
    # The exact text the value was read from, copied from the document.
    raw_text: str | None
    # The label or nearby text that shows which field this is.
    evidence: str | None
    page: int | None
    confidence: Confidence | None
    other_values: list[OtherValue]


class ExtractedItem(BaseModel):
    """One row of the ordered-items table, exactly as written."""

    model_config = ConfigDict(frozen=True)

    # The product code, for example an HCPCS code such as "L3020".
    code: str | None
    description: str | None
    side: str | None
    quantity: int | None
    page: int | None


class ExtractedDiagnosis(BaseModel):
    """One diagnosis line, exactly as written."""

    model_config = ConfigDict(frozen=True)

    # The diagnosis code, for example an ICD-10 code such as "M19.071".
    code: str | None
    description: str | None
    page: int | None


class AgentExtraction(BaseModel):
    """The agent's output contract. It is a proposal: code checks it before anything is saved."""

    model_config = ConfigDict(frozen=True)

    patient_first_name: ExtractedField
    patient_last_name: ExtractedField
    patient_dob: ExtractedField
    provider_name: ExtractedField
    provider_npi: ExtractedField
    items: list[ExtractedItem]
    diagnoses: list[ExtractedDiagnosis]


class SecondReading(BaseModel):
    """A second, independent reading of scanned pages, made without seeing the first one.

    A value read from a scanned page is accepted only when this reading agrees with it.
    """

    model_config = ConfigDict(frozen=True)

    patient_first_name: str | None
    patient_last_name: str | None
    patient_dob: str | None
    provider_name: str | None
    provider_npi: str | None
    item_codes: list[str]
    diagnosis_codes: list[str]
