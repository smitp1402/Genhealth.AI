"""Fixed business rules. Code, not the agent, decides field and order status."""

from collections.abc import Mapping

from app.intake.schemas import FIELD_NAMES, FieldName, FieldResult, FieldStatus, OrderStatus

MISSING_REASON = "No value was found for this field."


def check_value(name: FieldName, value: str | None) -> tuple[FieldStatus, tuple[str, ...]]:
    """Check one value against the rules for its field."""
    if value is None or not value.strip():
        return "missing", (MISSING_REASON,)
    return "ok", ()


def order_status(fields: Mapping[str, FieldResult]) -> OrderStatus:
    """An order is valid only when every required field passed its checks."""
    all_ok = all(name in fields and fields[name].status == "ok" for name in FIELD_NAMES)
    return "valid" if all_ok else "incomplete"
