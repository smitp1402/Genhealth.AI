"""Turn the agent's proposal into checked field results.

This runs in code after the agent: evidence verification, consistency, the fixed rules and the
confidence level. The agent's own opinion never decides a status.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

from app.intake.rules import check_value, order_status, parse_date
from app.intake.schemas import (
    FIELD_NAMES,
    AgentExtraction,
    Confidence,
    ExtractedField,
    FieldName,
    FieldResult,
    OrderStatus,
)

SCANNED_PAGE_REASON = (
    "Read from a scanned page; the source text could not be checked independently."
)
CONFIDENCE_ORDER: tuple[Confidence, ...] = ("low", "medium", "high")


@dataclass(frozen=True)
class PageText:
    """The text layer of one page and whether it can be trusted for checking quotes."""

    number: int
    text: str
    has_reliable_text: bool


@dataclass(frozen=True)
class Evaluation:
    fields: dict[str, FieldResult]
    status: OrderStatus
    issues: tuple[str, ...]


def _clean(text: str | None) -> str:
    return (text or "").strip()


def _loose(text: str) -> str:
    """Lower-case letters and digits only, so case, spacing and punctuation do not matter."""
    return re.sub(r"[^a-z0-9]", "", text.casefold())


def _comparable(name: FieldName, value: str, today: date) -> str:
    """A form of the value that is equal for two spellings of the same thing."""
    if name == "patient_dob":
        parsed = parse_date(value, today=today)
        return parsed.isoformat() if parsed else _loose(value)
    if name == "provider_npi":
        return re.sub(r"\D", "", value)
    return _loose(value)


def _value_is_in_quote(name: FieldName, value: str, quote: str, today: date) -> bool:
    """The value must come from its own source text, not be 'improved' by the agent."""
    if name == "patient_dob":
        wanted = parse_date(value, today=today)
        if wanted is not None:
            candidates = re.findall(
                r"\d{4}-\d{1,2}-\d{1,2}|\d{1,2}[/\-.]\d{1,2}[/\-.]\d{2,4}"
                r"|[A-Za-z]{3,9}\.?\s+\d{1,2}(?:st|nd|rd|th)?,?\s+\d{4}",
                quote,
            )
            return any(parse_date(candidate, today=today) == wanted for candidate in candidates)
    if name == "provider_npi":
        return re.sub(r"\D", "", value) in re.sub(r"[\s\-]", "", quote)
    return _loose(value) in _loose(quote)


def _cap(confidence: Confidence | None, limit: Confidence) -> Confidence:
    current = confidence or "low"
    return min(current, limit, key=CONFIDENCE_ORDER.index)


def _unsupported(extracted: ExtractedField, reason: str) -> FieldResult:
    return FieldResult(
        value=None,
        raw_text=_clean(extracted.raw_text) or None,
        evidence=_clean(extracted.evidence) or None,
        page=extracted.page,
        confidence=None,
        status="unsupported",
        reasons=(reason,),
        source="document",
    )


def evaluate_field(
    name: FieldName,
    extracted: ExtractedField,
    pages: Sequence[PageText],
    *,
    today: date | None = None,
) -> FieldResult:
    today = today or date.today()
    value = _clean(extracted.value)
    if not value:
        check = check_value(name, None, today=today)
        return FieldResult(status=check.status, reasons=check.reasons, source="document")

    quote = _clean(extracted.raw_text)
    if not quote:
        return _unsupported(extracted, "The agent gave no source text for this value.")
    if extracted.page is None:
        return _unsupported(extracted, "The agent gave no page for this value.")
    page = next((item for item in pages if item.number == extracted.page), None)
    if page is None:
        return _unsupported(extracted, f"Page {extracted.page} does not exist in the document.")
    if not _value_is_in_quote(name, value, quote, today):
        return _unsupported(extracted, "The value does not match the text it was read from.")
    if page.has_reliable_text and _loose(quote) not in _loose(page.text):
        return _unsupported(extracted, f"The source text was not found on page {page.number}.")

    check = check_value(name, value, today=today)
    reasons = list(check.reasons)

    mine = _comparable(name, value, today)
    conflicts = [
        other
        for other in extracted.other_values
        if _clean(other.value) and _comparable(name, other.value, today) != mine
    ]
    for other in conflicts:
        where = f"page {other.page}" if other.page is not None else "another place"
        reasons.append(f'A different value "{_clean(other.value)}" appears on {where}.')

    status = check.status if check.status != "ok" else ("conflict" if conflicts else "ok")
    if status != "ok":
        confidence: Confidence = "low"
    elif page.has_reliable_text:
        confidence = _cap(extracted.confidence, "high")
    else:
        confidence = _cap(extracted.confidence, "medium")
        reasons.append(SCANNED_PAGE_REASON)

    return FieldResult(
        value=check.value,
        raw_text=quote,
        evidence=_clean(extracted.evidence) or None,
        page=page.number,
        confidence=confidence,
        status=status,
        reasons=tuple(reasons),
        source="document",
    )


def evaluate_extraction(
    extraction: AgentExtraction,
    pages: Sequence[PageText],
    *,
    today: date | None = None,
) -> Evaluation:
    """Check all five fields and compute the order status. Always returns every field."""
    fields = {
        name: evaluate_field(name, getattr(extraction, name), pages, today=today)
        for name in FIELD_NAMES
    }
    issues = tuple(
        f"{name}: {result.status}" for name, result in fields.items() if result.status != "ok"
    )
    return Evaluation(fields=fields, status=order_status(fields), issues=issues)
