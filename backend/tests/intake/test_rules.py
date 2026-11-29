from datetime import date

import pytest

from app.intake.rules import check_value, npi_check_digit_ok, order_status, parse_date
from app.intake.schemas import FIELD_NAMES, FieldResult

TODAY = date(2026, 11, 29)


class TestNpi:
    def test_known_valid_npi_passes(self) -> None:
        assert npi_check_digit_ok("1234567893") is True

    def test_sample_fax_npi_fails_check_digit(self) -> None:
        assert npi_check_digit_ok("9182734556") is False

    def test_sample_fax_npi_with_expected_digit_passes(self) -> None:
        assert npi_check_digit_ok("9182734555") is True

    def test_invalid_npi_is_kept_as_read(self) -> None:
        check = check_value("provider_npi", "9182734556")

        assert check.status == "invalid"
        assert check.value == "9182734556"
        assert "check digit" in check.reasons[0]

    @pytest.mark.parametrize("text", ["123456789", "12345678901", "12345A7893", "NPI"])
    def test_npi_must_be_ten_digits(self, text: str) -> None:
        check = check_value("provider_npi", text)

        assert check.status == "invalid"
        assert "10 digits" in check.reasons[0]

    def test_valid_npi_is_ok(self) -> None:
        assert check_value("provider_npi", " 1234567893 ").status == "ok"


class TestDates:
    @pytest.mark.parametrize(
        ("text", "expected"),
        [
            ("12/05/1900", date(1900, 12, 5)),
            ("1975-03-14", date(1975, 3, 14)),
            ("3/4/1980", date(1980, 3, 4)),
            ("03-14-1975", date(1975, 3, 14)),
            ("March 14, 1975", date(1975, 3, 14)),
            ("Mar 14 1975", date(1975, 3, 14)),
        ],
    )
    def test_parse_date_formats(self, text: str, expected: date) -> None:
        assert parse_date(text, today=TODAY) == expected

    @pytest.mark.parametrize("text", ["2/30/24", "13/01/1990", "1990-02-30", "soon", "", "12/05"])
    def test_parse_date_rejects_impossible_or_unclear_dates(self, text: str) -> None:
        assert parse_date(text, today=TODAY) is None

    def test_two_digit_year_is_never_in_the_future(self) -> None:
        assert parse_date("12/05/75", today=TODAY) == date(1975, 12, 5)
        assert parse_date("01/02/20", today=TODAY) == date(2020, 1, 2)

    def test_valid_dob_is_normalised_to_iso(self) -> None:
        check = check_value("patient_dob", "12/05/1900", today=TODAY)

        assert check.status == "ok"
        assert check.value == "1900-12-05"

    def test_impossible_dob_is_invalid_and_kept_as_read(self) -> None:
        check = check_value("patient_dob", "2/30/1980", today=TODAY)

        assert check.status == "invalid"
        assert check.value == "2/30/1980"

    def test_future_dob_is_invalid(self) -> None:
        check = check_value("patient_dob", "2027-01-01", today=TODAY)

        assert check.status == "invalid"
        assert "future" in check.reasons[0]

    def test_dob_older_than_130_years_is_invalid(self) -> None:
        assert check_value("patient_dob", "01/01/1890", today=TODAY).status == "invalid"


class TestNames:
    @pytest.mark.parametrize("name", ["patient_first_name", "patient_last_name", "provider_name"])
    def test_blank_or_none_is_missing_with_null_value(self, name: str) -> None:
        for text in (None, "", "   "):
            check = check_value(name, text)
            assert check.status == "missing"
            assert check.value is None

    def test_name_is_trimmed(self) -> None:
        assert check_value("patient_first_name", "  Marie ").value == "Marie"

    @pytest.mark.parametrize("text", ["12345", "---", "Marie2"])
    def test_name_without_letters_or_with_digits_is_invalid(self, text: str) -> None:
        assert check_value("patient_last_name", text).status == "invalid"

    @pytest.mark.parametrize("text", ["O'Brien", "Anne-Marie", "Arjun Raj D.P.M", "José"])
    def test_real_world_names_are_ok(self, text: str) -> None:
        assert check_value("provider_name", text).status == "ok"


class TestOrderStatus:
    @staticmethod
    def _fields(**overrides: str) -> dict[str, FieldResult]:
        statuses = {name: "ok" for name in FIELD_NAMES} | overrides
        return {
            name: FieldResult(value="x", status=status, source="document")
            for name, status in statuses.items()
        }

    def test_all_ok_is_valid(self) -> None:
        assert order_status(self._fields()) == "valid"

    @pytest.mark.parametrize("bad", ["missing", "invalid", "conflict", "unsupported"])
    def test_any_problem_is_incomplete(self, bad: str) -> None:
        assert order_status(self._fields(provider_npi=bad)) == "incomplete"

    def test_absent_field_is_incomplete(self) -> None:
        fields = self._fields()
        del fields["patient_dob"]

        assert order_status(fields) == "incomplete"
