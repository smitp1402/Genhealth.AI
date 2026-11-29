"""Fixed business rules. Code, not the agent, decides field and order status."""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date

from app.intake.schemas import FIELD_NAMES, FieldName, FieldResult, FieldStatus, OrderStatus

MISSING_REASON = "No value was found for this field."

NPI_LENGTH = 10
# The NPI check digit uses the Luhn formula on the digits "80840" + NPI.
# The prefix "80840" always adds 24 to the Luhn sum.
NPI_PREFIX_LUHN_SUM = 24
MAX_AGE_YEARS = 130
NPI_PATTERN = re.compile(r"[0-9]{10}")
NAME_MAX_LENGTH = {"patient_first_name": 100, "patient_last_name": 100, "provider_name": 200}

MONTHS = {
    name: number
    for number, names in enumerate(
        [
            ("jan", "january"),
            ("feb", "february"),
            ("mar", "march"),
            ("apr", "april"),
            ("may",),
            ("jun", "june"),
            ("jul", "july"),
            ("aug", "august"),
            ("sep", "sept", "september"),
            ("oct", "october"),
            ("nov", "november"),
            ("dec", "december"),
        ],
        start=1,
    )
    for name in names
}

ISO_DATE = re.compile(r"^(\d{4})-(\d{1,2})-(\d{1,2})$")
US_DATE = re.compile(r"^(\d{1,2})[/\-.](\d{1,2})[/\-.](\d{2}|\d{4})$")
WORD_DATE = re.compile(r"^([A-Za-z]{3,9})\.?\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})$")


@dataclass(frozen=True)
class ValueCheck:
    status: FieldStatus
    reasons: tuple[str, ...]
    # Cleaned value when it passed; the value as read when it failed; None when missing.
    value: str | None


def _build_date(year: int, month: int, day: int) -> date | None:
    try:
        return date(year, month, day)
    except ValueError:
        return None


def parse_date(text: str, *, today: date | None = None) -> date | None:
    """Read a date in common US formats. Returns None when the text is not one real date."""
    today = today or date.today()
    text = text.strip()

    if match := ISO_DATE.match(text):
        year, month, day = (int(part) for part in match.groups())
        return _build_date(year, month, day)

    if match := US_DATE.match(text):
        month, day = int(match.group(1)), int(match.group(2))
        year_text = match.group(3)
        if len(year_text) == 4:
            return _build_date(int(year_text), month, day)
        # A two-digit year is read as the most recent year that is not in the future.
        century = today.year - today.year % 100
        parsed = _build_date(century + int(year_text), month, day)
        if parsed and parsed > today:
            parsed = _build_date(century - 100 + int(year_text), month, day)
        return parsed

    if match := WORD_DATE.match(text):
        month = MONTHS.get(match.group(1).lower())
        if month is None:
            return None
        return _build_date(int(match.group(3)), month, int(match.group(2)))

    return None


def npi_check_digit_ok(npi: str) -> bool:
    """True when `npi` is 10 digits and its last digit matches the Luhn check digit."""
    if not NPI_PATTERN.fullmatch(npi):
        return False
    total = NPI_PREFIX_LUHN_SUM
    for position, char in enumerate(reversed(npi[:-1])):
        digit = int(char)
        if position % 2 == 0:
            digit *= 2
            if digit > 9:
                digit -= 9
        total += digit
    return (10 - total % 10) % 10 == int(npi[-1])


def _check_name(value: str, max_length: int) -> ValueCheck:
    if len(value) > max_length:
        reason = f"A name longer than {max_length} characters is not accepted."
        return ValueCheck("invalid", (reason,), value)
    if not any(char.isalpha() for char in value):
        return ValueCheck("invalid", ("A name must contain letters.",), value)
    if any(char.isdigit() for char in value):
        return ValueCheck("invalid", ("A name must not contain digits.",), value)
    return ValueCheck("ok", (), value)


def _check_dob(value: str, today: date) -> ValueCheck:
    two_digit_year = US_DATE.match(value)
    if two_digit_year and len(two_digit_year.group(3)) == 2:
        # The century would be a guess, and a guess is never saved.
        reason = "A date of birth needs a four-digit year."
        return ValueCheck("invalid", (reason,), value)
    parsed = parse_date(value, today=today)
    if parsed is None:
        return ValueCheck("invalid", ("This is not a real calendar date.",), value)
    if parsed > today:
        return ValueCheck("invalid", ("A date of birth cannot be in the future.",), value)
    if parsed.year < today.year - MAX_AGE_YEARS:
        reason = f"A date of birth more than {MAX_AGE_YEARS} years ago is not accepted."
        return ValueCheck("invalid", (reason,), value)
    return ValueCheck("ok", (), parsed.isoformat())


def _check_npi(value: str) -> ValueCheck:
    if not NPI_PATTERN.fullmatch(value):
        return ValueCheck("invalid", (f"An NPI has exactly {NPI_LENGTH} digits.",), value)
    if not npi_check_digit_ok(value):
        return ValueCheck("invalid", ("The NPI check digit does not match.",), value)
    return ValueCheck("ok", (), value)


def check_value(name: FieldName, value: str | None, *, today: date | None = None) -> ValueCheck:
    """Check one value against the rules for its field. Never changes a failing value."""
    text = (value or "").strip()
    if not text:
        return ValueCheck("missing", (MISSING_REASON,), None)
    if name == "patient_dob":
        return _check_dob(text, today or date.today())
    if name == "provider_npi":
        return _check_npi(text)
    return _check_name(text, NAME_MAX_LENGTH[name])


def order_status(fields: Mapping[str, FieldResult]) -> OrderStatus:
    """An order is valid only when every required field passed its checks."""
    all_ok = all(name in fields and fields[name].status == "ok" for name in FIELD_NAMES)
    return "valid" if all_ok else "incomplete"
