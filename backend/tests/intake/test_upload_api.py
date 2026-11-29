from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.api.upload import get_extractor
from app.intake.extractor import EMPTY_FIELD, FakeExtractor, IntakeAgentError
from app.intake.pdf import DocumentPages
from app.intake.schemas import AgentExtraction, ExtractedField
from app.main import app
from tests.intake.pdf_factory import scanned_pdf, text_pdf

ORDER_LINES = [
    "Prescription - Standard Written Order",
    "Patient Name: Ada Lovelace",
    "Patient Date of Birth: 03/14/1975",
    "Prescriber Name: Grace Hopper MD",
    "Prescriber NPI: 1234567893",
]


def read(value: str, raw_text: str, page: int = 1) -> ExtractedField:
    return ExtractedField(
        value=value,
        raw_text=raw_text,
        evidence="Order header",
        page=page,
        confidence="high",
        other_values=[],
    )


GOOD_EXTRACTION = AgentExtraction(
    patient_first_name=read("Ada", "Patient Name: Ada Lovelace"),
    patient_last_name=read("Lovelace", "Patient Name: Ada Lovelace"),
    patient_dob=read("03/14/1975", "Patient Date of Birth: 03/14/1975"),
    provider_name=read("Grace Hopper", "Prescriber Name: Grace Hopper MD"),
    provider_npi=read("1234567893", "Prescriber NPI: 1234567893"),
    items=[],
    diagnoses=[],
)


class FailingExtractor:
    def __init__(self, code: str) -> None:
        self._code = code

    def extract(self, data: bytes, document: DocumentPages, on_progress=None) -> AgentExtraction:
        raise IntakeAgentError(self._code, "The reader failed.")


@pytest.fixture
def use_extractor() -> Iterator:
    def install(extractor) -> None:
        app.dependency_overrides[get_extractor] = lambda: extractor

    yield install
    app.dependency_overrides.pop(get_extractor, None)


def upload(client: TestClient, data: bytes, name: str = "order.pdf"):
    return client.post("/api/orders/upload", files={"file": (name, data, "application/pdf")})


def test_upload_saves_valid_order_that_awaits_review(client: TestClient, use_extractor) -> None:
    use_extractor(FakeExtractor(GOOD_EXTRACTION))

    response = upload(client, text_pdf([ORDER_LINES]))

    order = response.json()["data"]
    assert response.status_code == 201, response.text
    assert order["status"] == "valid"
    assert order["review_state"] == "pending"
    assert order["reviewed_at"] is None
    assert order["patient_first_name"] == "Ada"
    assert order["patient_dob"] == "1975-03-14"
    assert order["provider_npi"] == "1234567893"
    assert order["source_filename"] == "order.pdf"
    assert order["page_count"] == 1
    assert order["fields"]["provider_npi"]["source"] == "document"
    assert order["fields"]["provider_npi"]["raw_text"] == "Prescriber NPI: 1234567893"
    assert order["fields"]["provider_npi"]["confidence"] == "high"
    assert client.get(f"/api/orders/{order['id']}").status_code == 200


def test_missing_field_is_saved_as_null_and_incomplete(client: TestClient, use_extractor) -> None:
    use_extractor(FakeExtractor(GOOD_EXTRACTION.model_copy(update={"provider_npi": EMPTY_FIELD})))

    order = upload(client, text_pdf([ORDER_LINES])).json()["data"]

    assert order["status"] == "incomplete"
    assert order["provider_npi"] is None
    assert order["fields"]["provider_npi"]["value"] is None
    assert order["fields"]["provider_npi"]["status"] == "missing"
    assert order["issues"] == ["provider_npi: missing"]


def test_code_overrides_an_agent_that_reports_an_invalid_npi_as_fine(
    client: TestClient, use_extractor
) -> None:
    """NFR-8: the agent's opinion never decides the status."""
    lines = [*ORDER_LINES[:4], "Prescriber NPI: 9182734556"]
    confident = GOOD_EXTRACTION.model_copy(
        update={"provider_npi": read("9182734556", "Prescriber NPI: 9182734556")}
    )
    use_extractor(FakeExtractor(confident))

    order = upload(client, text_pdf([lines])).json()["data"]

    assert order["status"] == "incomplete"
    assert order["provider_npi"] == "9182734556"
    assert order["fields"]["provider_npi"]["status"] == "invalid"
    assert order["fields"]["provider_npi"]["confidence"] == "low"


def test_value_that_is_not_in_the_document_is_refused(client: TestClient, use_extractor) -> None:
    invented = GOOD_EXTRACTION.model_copy(
        update={"provider_name": read("John Smith", "Prescriber Name: John Smith MD")}
    )
    use_extractor(FakeExtractor(invented))

    order = upload(client, text_pdf([ORDER_LINES])).json()["data"]

    assert order["status"] == "incomplete"
    assert order["provider_name"] is None
    assert order["fields"]["provider_name"]["status"] == "unsupported"


def test_scanned_upload_caps_confidence_at_medium(client: TestClient, use_extractor) -> None:
    use_extractor(FakeExtractor(GOOD_EXTRACTION))

    order = upload(client, scanned_pdf([ORDER_LINES])).json()["data"]

    assert order["status"] == "valid"
    assert order["fields"]["patient_first_name"]["confidence"] == "medium"


def test_default_fake_reader_gives_all_null_fields(client: TestClient) -> None:
    order = upload(client, text_pdf([ORDER_LINES])).json()["data"]

    assert order["status"] == "incomplete"
    assert all(field["value"] is None for field in order["fields"].values())


def test_upload_rejects_non_pdf_and_saves_nothing(client: TestClient) -> None:
    response = upload(client, b"just some text", name="notes.txt")

    assert response.status_code == 400
    assert response.json() == {
        "success": False,
        "data": None,
        "error": "The uploaded file is not a PDF.",
        "meta": None,
    }
    assert client.get("/api/orders").json()["meta"]["total"] == 0


def test_upload_rejects_empty_file(client: TestClient) -> None:
    assert upload(client, b"").status_code == 400


def test_upload_without_file_is_422(client: TestClient) -> None:
    assert client.post("/api/orders/upload").status_code == 422


@pytest.mark.parametrize(
    ("code", "expected_status"),
    [("agent_timeout", 504), ("agent_turn_limit", 502), ("agent_failed", 502)],
)
def test_reader_failure_returns_error_and_saves_nothing(
    client: TestClient, use_extractor, code: str, expected_status: int
) -> None:
    use_extractor(FailingExtractor(code))

    response = upload(client, text_pdf([ORDER_LINES]))

    assert response.status_code == expected_status
    assert response.json()["success"] is False
    assert client.get("/api/orders").json()["meta"]["total"] == 0


def test_uploaded_order_can_be_corrected_then_confirmed(client: TestClient, use_extractor) -> None:
    use_extractor(FakeExtractor(GOOD_EXTRACTION.model_copy(update={"provider_npi": EMPTY_FIELD})))
    order = upload(client, text_pdf([ORDER_LINES])).json()["data"]

    patched = client.patch(f"/api/orders/{order['id']}", json={"provider_npi": "1234567893"})
    confirmed = client.post(f"/api/orders/{order['id']}/confirm").json()["data"]

    assert patched.json()["data"]["status"] == "valid"
    assert patched.json()["data"]["fields"]["provider_npi"]["source"] == "manual"
    assert patched.json()["data"]["fields"]["patient_first_name"]["source"] == "document"
    assert confirmed["review_state"] == "confirmed"
    assert confirmed["status"] == "valid"
