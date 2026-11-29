"""A value read from a scanned page counts only when a second, independent reading agrees."""

from datetime import date

import pytest
from fastapi.testclient import TestClient

from app.api.upload import get_extractor
from app.intake.evaluation import (
    PageText,
    apply_second_reading,
    evaluate_extraction,
    evaluate_lines,
)
from app.intake.extractor import EMPTY_FIELD, FakeExtractor, IntakeAgentError
from app.intake.pdf import load_document, render_page_png
from app.intake.schemas import (
    AgentExtraction,
    ExtractedDiagnosis,
    ExtractedField,
    ExtractedItem,
    SecondReading,
)
from app.main import app
from tests.intake.pdf_factory import scanned_pdf, text_pdf

TODAY = date(2026, 11, 29)
SCAN = (PageText(number=1, text="", has_reliable_text=False),)
TEXT = (
    PageText(
        number=1,
        text="Patient Name: Ada Lovelace DOB: 03/14/1975 Prescriber: Grace Hopper MD "
        "NPI: 1234567893",
        has_reliable_text=True,
    ),
)
LINES = ["Patient Name: Ada Lovelace", "DOB: 03/14/1975", "Prescriber: Grace Hopper MD"]


def read(value: str, raw_text: str) -> ExtractedField:
    return ExtractedField(
        value=value, raw_text=raw_text, evidence=None, page=1, confidence="high", other_values=[]
    )


FIRST = AgentExtraction(
    patient_first_name=read("Ada", "Patient Name: Ada Lovelace"),
    patient_last_name=read("Lovelace", "Patient Name: Ada Lovelace"),
    patient_dob=read("03/14/1975", "DOB: 03/14/1975"),
    provider_name=read("Grace Hopper", "Prescriber: Grace Hopper MD"),
    provider_npi=read("1234567893", "NPI: 1234567893"),
    items=[],
    diagnoses=[],
)


def second(**changes: str | None) -> SecondReading:
    values = {
        "patient_first_name": "Ada",
        "patient_last_name": "Lovelace",
        "patient_dob": "March 14, 1975",
        "provider_name": "Grace Hopper MD",
        "provider_npi": "1234567893",
        "item_codes": [],
        "diagnosis_codes": [],
    }
    return SecondReading(**(values | changes))


def checked(pages, reading: SecondReading | None):
    return apply_second_reading(
        evaluate_extraction(FIRST, pages, today=TODAY), reading, pages, today=TODAY
    )


def test_agreeing_second_reading_keeps_fields_ok() -> None:
    result = checked(SCAN, second())

    assert result.status == "valid"
    assert all(field.status == "ok" for field in result.fields.values())
    assert all(field.confidence == "medium" for field in result.fields.values())
    assert any("second" in reason for reason in result.fields["patient_dob"].reasons)


def test_same_value_in_another_format_agrees() -> None:
    """A date written differently, or a name with a title, is the same value."""
    result = checked(SCAN, second(patient_dob="1975-03-14", provider_name="Dr. Grace Hopper"))

    assert result.status == "valid"


@pytest.mark.parametrize(
    ("name", "other"),
    [
        ("patient_first_name", "George"),
        ("patient_last_name", "Lovelage"),
        ("patient_dob", "03/14/1976"),
        ("provider_name", "Grace Hooper"),
    ],
)
def test_different_second_reading_flags_the_field(name: str, other: str) -> None:
    result = checked(SCAN, second(**{name: other}))

    field = result.fields[name]
    assert field.status == "conflict"
    assert field.confidence == "low"
    assert field.value is not None
    assert any(other in reason for reason in field.reasons)
    assert result.status == "incomplete"
    assert f"{name}: conflict" in result.issues


def test_value_the_second_reading_cannot_find_is_flagged() -> None:
    result = checked(SCAN, second(patient_last_name=None))

    assert result.fields["patient_last_name"].status == "conflict"
    assert result.status == "incomplete"


def test_missing_second_reading_flags_every_scanned_value() -> None:
    """When the second reader fails, nothing from a scan is accepted on one reading alone."""
    result = checked(SCAN, None)

    assert {field.status for field in result.fields.values()} == {"conflict"}
    assert result.status == "incomplete"


def test_fields_from_text_pages_do_not_need_a_second_reading() -> None:
    result = checked(TEXT, None)

    assert result.status == "valid"
    assert all(field.confidence == "high" for field in result.fields.values())


def test_scanned_lines_are_kept_only_when_the_second_reading_confirms_the_code() -> None:
    items = [
        ExtractedItem(code="L3020", description="Arch support", side="LT", quantity=1, page=1),
        ExtractedItem(code="E0601", description="Invented", side=None, quantity=1, page=1),
    ]
    diagnoses = [
        ExtractedDiagnosis(code="M19.071", description="Osteoarthritis", page=1),
        ExtractedDiagnosis(code="J45.909", description="Invented", page=1),
    ]

    kept_items, kept_diagnoses = evaluate_lines(
        items, diagnoses, SCAN, confirmed_codes={"l3020", "M19.071"}
    )

    assert [line["code"] for line in kept_items] == ["L3020"]
    assert [line["code"] for line in kept_diagnoses] == ["M19.071"]


def test_render_can_turn_a_page() -> None:
    from io import BytesIO

    from PIL import Image

    data = text_pdf([LINES])

    upright = Image.open(BytesIO(render_page_png(data, 1, dpi=50)))
    turned = Image.open(BytesIO(render_page_png(data, 1, dpi=50, rotate=90)))

    assert (turned.width, turned.height) == (upright.height, upright.width)
    with pytest.raises(ValueError, match="rotate"):
        render_page_png(data, 1, rotate=45)


class _SecondReaderFails(FakeExtractor):
    def second_reading(self, data, document, pages, on_progress=None):
        raise IntakeAgentError("agent_failed", "The reader failed.")


def _upload(client: TestClient, extractor, pdf: bytes) -> dict:
    app.dependency_overrides[get_extractor] = lambda: extractor
    try:
        response = client.post(
            "/api/orders/upload", files={"file": ("order.pdf", pdf, "application/pdf")}
        )
    finally:
        app.dependency_overrides.pop(get_extractor, None)
    assert response.status_code == 201, response.text
    return response.json()["data"]


def test_upload_of_a_scan_with_a_disagreeing_second_reading_is_incomplete(
    client: TestClient,
) -> None:
    extractor = FakeExtractor(FIRST, second=second(patient_dob="03/14/1976"))

    order = _upload(client, extractor, scanned_pdf([LINES]))

    assert order["status"] == "incomplete"
    assert order["fields"]["patient_dob"]["status"] == "conflict"
    assert order["patient_dob"] is None
    # The page is disputed, so no value from it is stored as checked.
    assert order["patient_first_name"] is None
    assert order["fields"]["patient_first_name"]["value"] == "Ada"


def test_upload_of_a_scan_is_saved_flagged_when_the_second_reader_fails(
    client: TestClient,
) -> None:
    order = _upload(client, _SecondReaderFails(FIRST), scanned_pdf([LINES]))

    assert order["status"] == "incomplete"
    assert order["fields"]["patient_first_name"]["status"] == "conflict"


def test_upload_of_a_text_pdf_does_not_ask_for_a_second_reading(client: TestClient) -> None:
    text_first = FIRST.model_copy(
        update={"provider_npi": EMPTY_FIELD, "provider_name": EMPTY_FIELD}
    )
    lines = ["Prescription - Standard Written Order", *LINES]

    order = _upload(client, _SecondReaderFails(text_first), text_pdf([lines]))

    assert order["fields"]["patient_first_name"]["status"] == "ok"
    assert order["fields"]["patient_first_name"]["confidence"] == "high"


def test_second_reading_is_asked_only_for_the_scanned_pages_that_hold_values() -> None:
    asked: list[list[int]] = []

    class Recording(FakeExtractor):
        def second_reading(self, data, document, pages, on_progress=None):
            asked.append(list(pages))
            return super().second_reading(data, document, pages, on_progress)

    from app.intake.pipeline import run_intake

    pdf = scanned_pdf([LINES, None])
    load_document(pdf, max_bytes=10_000_000, max_pages=20)
    run_intake(
        pdf, filename="x.pdf", extractor=Recording(FIRST), max_bytes=10_000_000, max_pages=20
    )

    assert asked == [[1]]


def test_one_disagreement_makes_the_whole_scanned_page_untrusted() -> None:
    """Seen on a degraded fax: both readings invented the same wrong date, while they
    disagreed on the names. A page the readers cannot agree on is not reliable at all."""
    result = checked(SCAN, second(patient_first_name="George"))

    assert result.fields["patient_first_name"].status == "conflict"
    for name in ("patient_last_name", "patient_dob", "provider_name", "provider_npi"):
        field = result.fields[name]
        assert field.status == "conflict", name
        assert field.confidence == "low"
        assert field.value is not None
        assert any("this page" in reason for reason in field.reasons)
    assert result.status == "incomplete"


def test_disagreement_on_one_page_does_not_affect_another_page() -> None:
    pages = (
        PageText(number=1, text="", has_reliable_text=False),
        PageText(number=2, text="", has_reliable_text=False),
    )
    first = FIRST.model_copy(
        update={
            "provider_name": read("Grace Hopper", "Prescriber: Grace Hopper MD").model_copy(
                update={"page": 2}
            )
        }
    )
    evaluation = evaluate_extraction(first, pages, today=TODAY)

    result = apply_second_reading(
        evaluation, second(provider_name="Grace Hooper"), pages, today=TODAY
    )

    assert result.fields["provider_name"].status == "conflict"
    assert result.fields["patient_first_name"].status == "ok"
    assert result.fields["patient_dob"].status == "ok"


@pytest.mark.parametrize(
    ("name", "other"),
    [
        ("patient_last_name", "Q. Lovelace"),
        ("patient_last_name", "Lovelace Jr."),
        ("patient_first_name", "Ada Q."),
        ("provider_name", "Grace B. Hopper, NP"),
        ("provider_name", "HOPPER, GRACE MD"),
    ],
)
def test_initials_titles_and_suffixes_do_not_count_as_a_different_name(
    name: str, other: str
) -> None:
    result = checked(SCAN, second(**{name: other}))

    assert result.fields[name].status == "ok", result.fields[name].reasons
    assert result.status == "valid"


@pytest.mark.parametrize(
    ("name", "other"),
    [
        ("patient_last_name", "Lovelady"),
        ("provider_name", "Grace Hooper MD"),
        ("provider_name", "Hopper"),
    ],
)
def test_a_really_different_name_is_still_flagged(name: str, other: str) -> None:
    assert checked(SCAN, second(**{name: other})).fields[name].status == "conflict"
