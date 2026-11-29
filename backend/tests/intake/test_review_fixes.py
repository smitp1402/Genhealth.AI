"""Regression tests for defects found in code review."""

from datetime import date

import pytest
from fastapi.testclient import TestClient

from app.intake.evaluation import PageText, evaluate_field
from app.intake.pdf import load_document, render_page_png
from app.intake.rules import check_value
from app.intake.schemas import ExtractedField

TODAY = date(2026, 11, 29)
LIMITS = {"max_bytes": 10 * 1024 * 1024, "max_pages": 20}


def read(value: str, raw_text: str, page: int = 1) -> ExtractedField:
    return ExtractedField(
        value=value, raw_text=raw_text, evidence=None, page=page, confidence="high", other_values=[]
    )


def text_page(text: str) -> tuple[PageText, ...]:
    return (PageText(number=1, text=text, has_reliable_text=True),)


@pytest.mark.parametrize(
    ("value", "quote", "page_text"),
    [
        ("Tom", "Tom", "Dear customer, your order is ready"),
        ("Jane Smith", "Jane Smithson", "Patient: Jane Smithson"),
        ("Les", "Paul Estes", "Patient: Paul Estes"),
        ("Ann", "Joanne", "Patient: Joanne Doe"),
    ],
)
def test_name_must_match_whole_words(value: str, quote: str, page_text: str) -> None:
    result = evaluate_field("patient_first_name", read(value, quote), text_page(page_text))

    assert result.status == "unsupported"
    assert result.value is None


def test_non_ascii_name_is_checked_not_waved_through() -> None:
    pages = text_page("Patient Name: José Núñez")

    assert evaluate_field("patient_last_name", read("Núñez", "José Núñez"), pages).status == "ok"
    assert evaluate_field("patient_last_name", read("李明", "José Núñez"), pages).status == (
        "unsupported"
    )


def test_npi_that_is_part_of_a_longer_number_is_unsupported() -> None:
    pages = text_page("Account 11234567893 on file")

    result = evaluate_field("provider_npi", read("1234567893", "Account 11234567893"), pages)

    assert result.status == "unsupported"


def test_npi_text_without_digits_is_unsupported() -> None:
    pages = text_page("Prescriber NPI: 1234567893")

    result = evaluate_field("provider_npi", read("N/A", "Prescriber NPI: 1234567893"), pages)

    assert result.status == "unsupported"
    assert result.value is None


@pytest.mark.parametrize("npi", ["²²²²²²²²²²", "١٢٣٤٥٦٧٨٩٣"])
def test_non_ascii_digits_are_an_invalid_npi_not_a_crash(npi: str) -> None:
    check = check_value("provider_npi", npi)

    assert check.status == "invalid"
    assert "10 digits" in check.reasons[0]


def test_dob_with_two_digit_year_is_not_guessed() -> None:
    check = check_value("patient_dob", "03/04/25", today=TODAY)

    assert check.status == "invalid"
    assert "four-digit year" in check.reasons[0]
    assert check.value == "03/04/25"


def test_overlong_name_is_invalid() -> None:
    assert check_value("patient_first_name", "A" * 101).status == "invalid"
    assert check_value("provider_name", "A" * 200).status == "ok"


def _huge_page_pdf(points: int) -> bytes:
    body = (
        b"%%PDF-1.4\n1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n"
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n"
        b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 %d %d] >>\nendobj\n"
        b"trailer\n<< /Root 1 0 R >>\n%%%%EOF\n"
    )
    return body % (points, points)


def test_huge_page_is_rendered_at_a_capped_size() -> None:
    from io import BytesIO

    from PIL import Image

    data = _huge_page_pdf(14400)

    document = load_document(data, **LIMITS)
    image = Image.open(BytesIO(render_page_png(data, 1)))

    assert document.page_count == 1
    assert image.width * image.height <= 13_000_000


def test_upload_with_overlong_values_does_not_crash(client: TestClient) -> None:
    from app.api.upload import get_extractor
    from app.intake.extractor import EMPTY_EXTRACTION, FakeExtractor
    from app.main import app
    from tests.intake.pdf_factory import scanned_pdf

    long_name = "A" * 300
    long_npi = "1" * 40
    extraction = EMPTY_EXTRACTION.model_copy(
        update={
            "provider_name": read(long_name, long_name),
            "provider_npi": read(long_npi, f"NPI {long_npi}"),
        }
    )
    app.dependency_overrides[get_extractor] = lambda: FakeExtractor(extraction)
    try:
        response = client.post(
            "/api/orders/upload",
            files={"file": ("order.pdf", scanned_pdf([["x"]]), "application/pdf")},
        )
    finally:
        app.dependency_overrides.pop(get_extractor, None)

    order = response.json()["data"]
    assert response.status_code == 201, response.text
    assert order["status"] == "incomplete"
    assert order["provider_name"] is None
    assert order["provider_npi"] is None
    assert order["fields"]["provider_npi"]["status"] == "invalid"


def test_patch_recomputes_issues(client: TestClient) -> None:
    created = client.post(
        "/api/orders",
        json={"patient_first_name": "Ada", "patient_last_name": "Lovelace"},
    ).json()["data"]

    patched = client.patch(
        f"/api/orders/{created['id']}", json={"patient_dob": "1975-03-14"}
    ).json()["data"]

    assert patched["issues"] == ["provider_name: missing", "provider_npi: missing"]


def test_order_is_readable_right_after_it_is_created(client: TestClient) -> None:
    created = client.post("/api/orders", json={"patient_first_name": "Ada"}).json()["data"]

    assert created["issues"][0] == "patient_last_name: missing"
    assert client.get(f"/api/orders/{created['id']}").status_code == 200


def test_unknown_route_uses_the_error_envelope(client: TestClient) -> None:
    response = client.get("/api/nothing-here")

    assert response.status_code == 404
    assert response.json()["success"] is False
    assert response.json()["error"]


def test_manual_edit_keeps_the_document_evidence(client: TestClient) -> None:
    from app.api.upload import get_extractor
    from app.intake.extractor import EMPTY_EXTRACTION, FakeExtractor
    from app.main import app
    from tests.intake.pdf_factory import text_pdf

    lines = ["Prescription - Standard Written Order", "Prescriber NPI: 9182734556 on this order"]
    extraction = EMPTY_EXTRACTION.model_copy(
        update={"provider_npi": read("9182734556", "Prescriber NPI: 9182734556")}
    )
    app.dependency_overrides[get_extractor] = lambda: FakeExtractor(extraction)
    try:
        created = client.post(
            "/api/orders/upload",
            files={"file": ("order.pdf", text_pdf([lines]), "application/pdf")},
        ).json()["data"]
    finally:
        app.dependency_overrides.pop(get_extractor, None)

    patched = client.patch(
        f"/api/orders/{created['id']}", json={"provider_npi": "1234567893"}
    ).json()["data"]

    field = patched["fields"]["provider_npi"]
    assert field["source"] == "manual"
    assert field["status"] == "ok"
    assert field["raw_text"] == "Prescriber NPI: 9182734556"
    assert field["page"] == 1
    assert field["confidence"] is None
