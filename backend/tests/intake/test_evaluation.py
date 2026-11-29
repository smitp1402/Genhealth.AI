from datetime import date

from app.intake.evaluation import PageText, evaluate_extraction, evaluate_field
from app.intake.schemas import AgentExtraction, ExtractedField, OtherValue

TODAY = date(2026, 11, 29)

TEXT_PAGE = PageText(
    number=1,
    text="Patient Name: Marie Curie\nDOB: 12/05/1900\nPrescriber NPI: 1234567893\nDr. Arjun Raj",
    has_reliable_text=True,
)
SCANNED_PAGE = PageText(number=2, text="", has_reliable_text=False)
PAGES = (TEXT_PAGE, SCANNED_PAGE)

MISSING = ExtractedField(
    value=None, raw_text=None, evidence=None, page=None, confidence=None, other_values=[]
)


def field(value: str, raw_text: str | None, page: int | None, **extra) -> ExtractedField:
    defaults = {"evidence": None, "confidence": "high", "other_values": []}
    return ExtractedField(value=value, raw_text=raw_text, page=page, **(defaults | extra))


def test_value_found_on_text_page_is_ok_and_keeps_high_confidence() -> None:
    result = evaluate_field(
        "patient_first_name", field("Marie", "Marie Curie", 1), PAGES, today=TODAY
    )

    assert result.status == "ok"
    assert result.value == "Marie"
    assert result.confidence == "high"
    assert result.page == 1
    assert result.source == "document"


def test_missing_value_gives_null_value_and_null_confidence() -> None:
    result = evaluate_field("provider_npi", MISSING, PAGES, today=TODAY)

    assert result.status == "missing"
    assert result.value is None
    assert result.confidence is None


def test_value_without_source_text_is_unsupported_and_null() -> None:
    result = evaluate_field("provider_name", field("Arjun Raj", None, 1), PAGES, today=TODAY)

    assert result.status == "unsupported"
    assert result.value is None


def test_value_without_page_is_unsupported() -> None:
    result = evaluate_field("provider_name", field("Arjun Raj", "Arjun Raj", None), PAGES)

    assert result.status == "unsupported"


def test_page_that_does_not_exist_is_unsupported() -> None:
    result = evaluate_field("provider_name", field("Arjun Raj", "Arjun Raj", 9), PAGES)

    assert result.status == "unsupported"
    assert "page 9" in result.reasons[0].lower()


def test_quote_not_on_text_page_is_unsupported() -> None:
    result = evaluate_field(
        "patient_last_name", field("Smith", "Patient: John Smith", 1), PAGES, today=TODAY
    )

    assert result.status == "unsupported"
    assert result.value is None
    assert result.raw_text == "Patient: John Smith"


def test_quote_match_ignores_case_and_spacing() -> None:
    result = evaluate_field(
        "patient_last_name", field("Curie", "patient name:  MARIE   curie", 1), PAGES
    )

    assert result.status == "ok"


def test_value_that_differs_from_its_own_source_text_is_unsupported() -> None:
    """Catches an agent that 'corrects' a number: the quote says one thing, the value another."""
    corrected = field("1234567893", "Prescriber NPI: 9182734556", 2)

    result = evaluate_field("provider_npi", corrected, PAGES, today=TODAY)

    assert result.status == "unsupported"
    assert result.value is None


def test_scanned_page_caps_confidence_at_medium() -> None:
    result = evaluate_field(
        "patient_first_name", field("Marie", "Marie Curie", 2), PAGES, today=TODAY
    )

    assert result.status == "ok"
    assert result.confidence == "medium"
    assert any("scanned" in reason for reason in result.reasons)


def test_failed_rule_keeps_value_and_lowers_confidence() -> None:
    result = evaluate_field(
        "provider_npi", field("9182734556", "Prescriber NPI: 9182734556", 2), PAGES, today=TODAY
    )

    assert result.status == "invalid"
    assert result.value == "9182734556"
    assert result.confidence == "low"


def test_dob_is_normalised_and_matched_against_quote() -> None:
    result = evaluate_field(
        "patient_dob", field("1900-12-05", "DOB: 12/05/1900", 1), PAGES, today=TODAY
    )

    assert result.status == "ok"
    assert result.value == "1900-12-05"


def test_different_value_elsewhere_is_a_conflict_with_both_values_kept() -> None:
    conflicting = field(
        "1900-12-05",
        "DOB: 12/05/1900",
        1,
        other_values=[OtherValue(value="12/06/1900", page=2)],
    )

    result = evaluate_field("patient_dob", conflicting, PAGES, today=TODAY)

    assert result.status == "conflict"
    assert result.value == "1900-12-05"
    assert result.confidence == "low"
    assert any("12/06/1900" in reason and "page 2" in reason for reason in result.reasons)


def test_same_value_in_another_format_is_not_a_conflict() -> None:
    same = field(
        "1900-12-05",
        "DOB: 12/05/1900",
        1,
        other_values=[OtherValue(value="December 5, 1900", page=2)],
    )

    assert evaluate_field("patient_dob", same, PAGES, today=TODAY).status == "ok"


def test_evaluate_extraction_returns_all_five_fields_and_incomplete_status() -> None:
    extraction = AgentExtraction(
        patient_first_name=field("Marie", "Marie Curie", 1),
        patient_last_name=field("Curie", "Marie Curie", 1),
        patient_dob=field("12/05/1900", "DOB: 12/05/1900", 1),
        provider_name=field("Arjun Raj", "Dr. Arjun Raj", 1),
        provider_npi=MISSING,
        items=[],
        diagnoses=[],
    )

    evaluation = evaluate_extraction(extraction, PAGES, today=TODAY)

    assert set(evaluation.fields) == {
        "patient_first_name",
        "patient_last_name",
        "patient_dob",
        "provider_name",
        "provider_npi",
    }
    assert evaluation.status == "incomplete"
    assert evaluation.fields["provider_npi"].value is None
    assert evaluation.issues == ("provider_npi: missing",)


def test_evaluate_extraction_is_valid_when_every_field_passes() -> None:
    extraction = AgentExtraction(
        patient_first_name=field("Marie", "Marie Curie", 1),
        patient_last_name=field("Curie", "Marie Curie", 1),
        patient_dob=field("12/05/1900", "DOB: 12/05/1900", 1),
        provider_name=field("Arjun Raj", "Dr. Arjun Raj", 1),
        provider_npi=field("1234567893", "Prescriber NPI: 1234567893", 1),
        items=[],
        diagnoses=[],
    )

    evaluation = evaluate_extraction(extraction, PAGES, today=TODAY)

    assert evaluation.status == "valid"
    assert evaluation.issues == ()
