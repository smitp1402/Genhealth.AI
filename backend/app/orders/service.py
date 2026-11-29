"""Order business logic: every change runs the rules again and recomputes the status."""

from datetime import UTC, date, datetime
from typing import Any

from app.intake.rules import check_value, order_status
from app.intake.schemas import FIELD_NAMES, FieldName, FieldResult
from app.orders.models import Order
from app.orders.schemas import OrderCreate, OrderUpdate


def _as_text(value: Any) -> str | None:
    if value is None:
        return None
    return value.isoformat() if isinstance(value, date) else str(value)


def manual_field(name: FieldName, value: Any) -> FieldResult:
    """A field typed by a person: it has no document evidence and no confidence level."""
    text = _as_text(value)
    status, reasons = check_value(name, text)
    return FieldResult(
        value=text if status != "missing" else None,
        status=status,
        reasons=reasons,
        source="manual",
    )


def _dump_fields(fields: dict[str, FieldResult]) -> dict[str, Any]:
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
        issues=[],
        **{name: values[name] or None for name in FIELD_NAMES},
    )


def apply_update(order: Order, payload: OrderUpdate) -> Order:
    """Apply only the fields present in the request, then recompute the order status."""
    changes = payload.model_dump(include=payload.model_fields_set)
    fields = {name: FieldResult.model_validate(raw) for name, raw in order.fields.items()}
    for name in FIELD_NAMES:
        if name not in changes:
            fields.setdefault(name, manual_field(name, getattr(order, name)))
            continue
        fields[name] = manual_field(name, changes[name])
        setattr(order, name, changes[name] or None)

    order.fields = _dump_fields(fields)
    order.status = order_status(fields)
    if order.status == "valid":
        order.issues = []
    return order


def confirm_review(order: Order) -> Order:
    """Record that a person checked the order. The status from the rules does not change."""
    order.review_state = "confirmed"
    order.reviewed_at = datetime.now(UTC)
    return order
