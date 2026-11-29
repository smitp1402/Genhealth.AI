"""Order business logic: every change runs the rules again and recomputes the status."""

from collections.abc import Mapping
from datetime import UTC, date, datetime
from typing import Any

from app.intake.rules import check_value, order_status
from app.intake.schemas import FIELD_NAMES, FieldName, FieldResult
from app.orders.models import Order
from app.orders.schemas import OrderCreate, OrderUpdate

NPI_COLUMN_LENGTH = 20
DOCUMENT_ISSUE_PREFIX = "document:"


def _as_text(value: Any) -> str | None:
    if value is None:
        return None
    return value.isoformat() if isinstance(value, date) else str(value)


def manual_field(name: FieldName, value: Any, previous: FieldResult | None = None) -> FieldResult:
    """A field typed by a person. It has no confidence level.

    When the field first came from a document, the text that was read and its page are kept,
    so the correction can still be compared with the source.
    """
    check = check_value(name, _as_text(value))
    return FieldResult(
        value=check.value,
        raw_text=previous.raw_text if previous else None,
        evidence=previous.evidence if previous else None,
        page=previous.page if previous else None,
        status=check.status,
        reasons=check.reasons,
        source="manual",
    )


def order_columns(fields: Mapping[str, FieldResult]) -> dict[str, Any]:
    """Values for the order's own columns.

    A name or a date is stored only when it passed its checks. The NPI is stored as read even
    when its check fails, because a person needs to see it; an over-long one is left out.
    """

    def checked(name: FieldName) -> str | None:
        field = fields[name]
        return field.value if field.status == "ok" else None

    dob = checked("patient_dob")
    npi = fields["provider_npi"].value
    return {
        "patient_first_name": checked("patient_first_name"),
        "patient_last_name": checked("patient_last_name"),
        "patient_dob": date.fromisoformat(dob) if dob else None,
        "provider_name": checked("provider_name"),
        "provider_npi": npi if npi and len(npi) <= NPI_COLUMN_LENGTH else None,
    }


def field_issues(fields: Mapping[str, FieldResult]) -> list[str]:
    return [f"{name}: {fields[name].status}" for name in FIELD_NAMES if fields[name].status != "ok"]


def _dump_fields(fields: Mapping[str, FieldResult]) -> dict[str, Any]:
    return {name: field.model_dump(mode="json") for name, field in fields.items()}


def build_order(payload: OrderCreate) -> Order:
    values = payload.model_dump()
    fields = {name: manual_field(name, values[name]) for name in FIELD_NAMES}
    return Order(
        status=order_status(fields),
        # A person typed this order, so it needs no separate review.
        review_state="confirmed",
        reviewed_at=datetime.now(UTC),
        fields=_dump_fields(fields),
        issues=field_issues(fields),
        **order_columns(fields),
    )


def apply_update(order: Order, payload: OrderUpdate) -> Order:
    """Apply only the fields present in the request, then recompute status and issues."""
    changes = payload.model_dump(include=payload.model_fields_set)
    stored = {name: FieldResult.model_validate(raw) for name, raw in order.fields.items()}
    fields = {
        name: manual_field(name, changes[name], stored.get(name))
        if name in changes
        else stored.get(name) or manual_field(name, getattr(order, name))
        for name in FIELD_NAMES
    }
    for column, value in order_columns(fields).items():
        setattr(order, column, value)

    document_issues = [issue for issue in order.issues if issue.startswith(DOCUMENT_ISSUE_PREFIX)]
    order.fields = _dump_fields(fields)
    order.status = order_status(fields)
    order.issues = field_issues(fields) + document_issues
    return order


def confirm_review(order: Order) -> Order:
    """Record that a person checked the order. The status from the rules does not change."""
    order.review_state = "confirmed"
    order.reviewed_at = datetime.now(UTC)
    return order
