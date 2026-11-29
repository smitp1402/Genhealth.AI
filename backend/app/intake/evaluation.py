"""Turn the agent's proposal into checked field results.

This runs in code after the agent: evidence verification, consistency, the fixed rules and the
confidence level. The agent's own opinion never decides a status.
"""

import re
import unicodedata
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any

from app.intake.rules import check_value, order_status, parse_date
from app.intake.schemas import (
    FIELD_NAMES,
    AgentExtraction,
    Confidence,
    ExtractedDiagnosis,
    ExtractedField,
    ExtractedItem,
    FieldName,
    FieldResult,
    OrderStatus,
    SecondReading,
)

SCANNED_PAGE_REASON = (
    "Read from a scanned page; the source text could not be checked independently."
)
SECOND_READING_AGREES = "Read from a scanned page; a second, independent reading agrees."
SECOND_READING_FAILED = "Read from a scanned page; a second reading could not be made."
SECOND_READING_EMPTY = "A second reading of the page did not find this value."
PAGE_DISPUTED = "Two readings of this page disagree on other values, so this page is not reliable."
# Words that are not part of who a person is. Two readings of a name agree when the remaining
# words match, so "Q. Lovelace", "Lovelace Jr." and "Lovelace" are one last name.
NAME_EXTRAS = frozenset(
    {"dr", "md", "do", "np", "pa", "dpm", "dds", "phd", "rn", "aprn", "fnp", "dnp", "pac"}
    | {"mr", "mrs", "ms", "miss", "jr", "sr", "ii", "iii", "iv"}
)
MAX_LINES = 50
MAX_TEXT_CHARS = 500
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


def _short(text: str | None) -> str | None:
    """Trimmed text, cut to a safe length for storage. None when empty."""
    return _clean(text)[:MAX_TEXT_CHARS] or None


def _tokens(text: str) -> list[str]:
    """Words and numbers in any alphabet, lower-cased; spacing and punctuation are ignored."""
    return re.findall(r"[^\W_]+", unicodedata.normalize("NFKC", text).casefold())


def _contains_tokens(needle: str, haystack: str) -> bool:
    """True when the words of `needle` appear in `haystack` as whole words, in order.

    Whole words matter: "Tom" is not in "customer", and "Smith" is not in "Smithson".
    """
    wanted, words = _tokens(needle), _tokens(haystack)
    if not wanted:
        return False
    size = len(wanted)
    return any(words[index : index + size] == wanted for index in range(len(words) - size + 1))


def _loose(text: str) -> str:
    """All words joined, so two spellings of the same value compare equal."""
    return "".join(_tokens(text))


def _npi_is_in_quote(value: str, quote: str) -> bool:
    compact = re.sub(r"[\s\-]", "", value)
    if not re.fullmatch(r"[0-9]+", compact):
        return _contains_tokens(value, quote)
    # Join digit groups such as "918-273-4556", then compare with each whole number in the quote.
    joined = re.sub(r"(?<=[0-9])[\s\-](?=[0-9])", "", quote)
    return compact in re.findall(r"[0-9]+", joined)


def _comparable(name: FieldName, value: str, today: date) -> str:
    """A form of the value that is equal for two spellings of the same thing."""
    if name == "patient_dob":
        parsed = parse_date(value, today=today)
        return parsed.isoformat() if parsed else _loose(value)
    if name == "provider_npi":
        return re.sub(r"[^0-9]", "", value) or _loose(value)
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
        return _npi_is_in_quote(value, quote)
    return _contains_tokens(value, quote)


def _cap(confidence: Confidence | None, limit: Confidence) -> Confidence:
    current = confidence or "low"
    return min(current, limit, key=CONFIDENCE_ORDER.index)


def _unsupported(extracted: ExtractedField, reason: str) -> FieldResult:
    return FieldResult(
        value=None,
        raw_text=_short(extracted.raw_text),
        evidence=_short(extracted.evidence),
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
    if page.has_reliable_text and not _contains_tokens(quote, page.text):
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
        value=_short(check.value),
        raw_text=_short(quote),
        evidence=_short(extracted.evidence),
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


def _checked_line(
    code: str | None, page_number: int | None, pages: Sequence[PageText]
) -> tuple[str, int, bool] | None:
    """Return (code, page, verified), or None when the line has no usable evidence.

    On a page with a text layer the code must be in that text, otherwise the line is dropped.
    On a scanned page the line is kept but marked as not verified.
    """
    text = _clean(code)
    page = next((item for item in pages if item.number == page_number), None)
    if not text or page is None:
        return None
    if not page.has_reliable_text:
        return text[:MAX_TEXT_CHARS], page.number, False
    if not _contains_tokens(text, page.text):
        return None
    return text[:MAX_TEXT_CHARS], page.number, True


def evaluate_lines(
    items: Sequence[ExtractedItem],
    diagnoses: Sequence[ExtractedDiagnosis],
    pages: Sequence[PageText],
    *,
    confirmed_codes: Collection[str] | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Check the ordered items and the diagnosis codes. A line without evidence is not saved.

    `confirmed_codes` are the codes a second reading found. When it is given, a line from a
    scanned page is kept only if its code is among them.
    """
    confirmed = None if confirmed_codes is None else {_loose(code) for code in confirmed_codes}

    def is_confirmed(code: str, verified: bool) -> bool:
        return verified or confirmed is None or _loose(code) in confirmed

    checked_items: list[dict[str, Any]] = []
    seen_items: set[tuple[str, str, str]] = set()
    for item in items[:MAX_LINES]:
        checked = _checked_line(item.code, item.page, pages)
        if checked is None:
            continue
        code, page, verified = checked
        key = (_loose(code), _loose(_clean(item.side)), _loose(_clean(item.description)))
        if key in seen_items or not is_confirmed(code, verified):
            continue
        seen_items.add(key)
        quantity = item.quantity if item.quantity is not None and item.quantity > 0 else None
        checked_items.append(
            {
                "code": code,
                "description": _short(item.description),
                "side": _short(item.side),
                "quantity": quantity,
                "page": page,
                "verified": verified,
            }
        )

    checked_diagnoses: list[dict[str, Any]] = []
    seen_codes: set[str] = set()
    for diagnosis in diagnoses[:MAX_LINES]:
        checked = _checked_line(diagnosis.code, diagnosis.page, pages)
        if checked is None or _loose(checked[0]) in seen_codes:
            continue
        code, page, verified = checked
        if not is_confirmed(code, verified):
            continue
        seen_codes.add(_loose(code))
        checked_diagnoses.append(
            {
                "code": code,
                "description": _short(diagnosis.description),
                "page": page,
                "verified": verified,
            }
        )
    return checked_items, checked_diagnoses


def _name_words(text: str) -> list[str]:
    """The words of a name that identify the person: no initials, titles or suffixes."""
    return [word for word in _tokens(text) if len(word) > 1 and word not in NAME_EXTRAS]


def _readings_agree(name: FieldName, first: str, second: str | None, today: date) -> bool:
    other = _clean(second)
    if not other:
        return False
    if name in ("patient_dob", "provider_npi"):
        return _comparable(name, first, today) == _comparable(name, other, today)
    a, b = _name_words(first), _name_words(other)
    if not a or not b:
        return False
    if name == "provider_name":
        # A full name can be written "Grace Hopper" or "Hopper, Grace": same words, any order.
        return sorted(a) == sorted(b)
    return a == b


def _with_second_reading(
    name: FieldName, field: FieldResult, second: SecondReading | None, today: date
) -> FieldResult:
    other_reasons = tuple(reason for reason in field.reasons if reason != SCANNED_PAGE_REASON)
    if second is None:
        problem = SECOND_READING_FAILED
    elif _readings_agree(name, field.value or "", getattr(second, name), today):
        return field.model_copy(update={"reasons": (*other_reasons, SECOND_READING_AGREES)})
    else:
        other = _clean(getattr(second, name))
        problem = (
            f'A second reading of the page gave "{other[:MAX_TEXT_CHARS]}".'
            if other
            else SECOND_READING_EMPTY
        )
    return field.model_copy(
        update={"status": "conflict", "confidence": "low", "reasons": (*other_reasons, problem)}
    )


def apply_second_reading(
    evaluation: Evaluation,
    second: SecondReading | None,
    pages: Sequence[PageText],
    *,
    today: date | None = None,
) -> Evaluation:
    """Accept a value from a scanned page only when a second, independent reading agrees.

    On a scan the first reader supplies both the value and its quote, so a misread agrees with
    itself. `second` is None when the second reading could not be made; then every value from
    a scanned page is flagged. Fields from pages with a text layer are left as they are.
    """
    today = today or date.today()
    scanned = {page.number for page in pages if not page.has_reliable_text}
    fields = {
        name: _with_second_reading(name, field, second, today)
        if field.status == "ok" and field.page in scanned
        else field
        for name, field in evaluation.fields.items()
    }
    # A page the two readers disagree on is not reliable at all: on a badly degraded fax both
    # can make the same mistake on one value while they differ on the others.
    disputed_pages = {
        fields[name].page
        for name, before in evaluation.fields.items()
        if before.status == "ok" and fields[name].status == "conflict"
    }
    fields = {
        name: field.model_copy(
            update={
                "status": "conflict",
                "confidence": "low",
                "reasons": (
                    *(reason for reason in field.reasons if reason != SECOND_READING_AGREES),
                    PAGE_DISPUTED,
                ),
            }
        )
        if field.status == "ok" and field.page in disputed_pages
        else field
        for name, field in fields.items()
    }
    issues = tuple(
        f"{name}: {result.status}" for name, result in fields.items() if result.status != "ok"
    )
    return Evaluation(fields=fields, status=order_status(fields), issues=issues)


def pages_needing_second_reading(
    evaluation: Evaluation,
    items: Sequence[ExtractedItem],
    diagnoses: Sequence[ExtractedDiagnosis],
    pages: Sequence[PageText],
) -> list[int]:
    """Scanned pages that hold a value, an item or a diagnosis from the first reading."""
    scanned = {page.number for page in pages if not page.has_reliable_text}
    used = {field.page for field in evaluation.fields.values() if field.value is not None}
    used |= {line.page for line in (*items, *diagnoses) if _clean(line.code)}
    return sorted(page for page in used if page in scanned)
