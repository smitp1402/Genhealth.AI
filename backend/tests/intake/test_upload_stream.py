"""The streaming upload sends a line for each processing step, then the saved order."""

import json

from fastapi.testclient import TestClient

from app.api.upload import get_extractor
from app.intake.extractor import FakeExtractor, IntakeAgentError
from app.intake.schemas import AgentExtraction, ExtractedField
from app.main import app
from tests.intake.pdf_factory import scanned_pdf, text_pdf

LINES = [
    "Prescription - Standard Written Order",
    "Patient Name: Ada Lovelace",
    "Patient Date of Birth: 03/14/1975",
    "Prescriber Name: Grace Hopper MD",
    "Prescriber NPI: 1234567893",
]


def read(value: str, raw_text: str) -> ExtractedField:
    return ExtractedField(
        value=value, raw_text=raw_text, evidence=None, page=1, confidence="high", other_values=[]
    )


GOOD = AgentExtraction(
    patient_first_name=read("Ada", "Patient Name: Ada Lovelace"),
    patient_last_name=read("Lovelace", "Patient Name: Ada Lovelace"),
    patient_dob=read("03/14/1975", "Patient Date of Birth: 03/14/1975"),
    provider_name=read("Grace Hopper", "Prescriber Name: Grace Hopper MD"),
    provider_npi=read("1234567893", "Prescriber NPI: 1234567893"),
    items=[],
    diagnoses=[],
)


def stream(client: TestClient, extractor, data: bytes) -> tuple[int, list[dict]]:
    app.dependency_overrides[get_extractor] = lambda: extractor
    try:
        response = client.post(
            "/api/orders/upload/stream", files={"file": ("order.pdf", data, "application/pdf")}
        )
    finally:
        app.dependency_overrides.pop(get_extractor, None)
    events = [json.loads(line) for line in response.text.splitlines() if line.strip()]
    return response.status_code, events


def test_stream_sends_steps_then_the_saved_order(client: TestClient) -> None:
    status, events = stream(client, FakeExtractor(GOOD), text_pdf([LINES]))

    steps = [event["message"] for event in events if event["type"] == "step"]
    assert status == 200
    assert events[-1]["type"] == "done"
    assert [event["type"] for event in events[:-1]] == ["step"] * len(steps)
    assert steps[0] == "Checking the file"
    assert any("1 page" in step for step in steps)
    assert steps[-1] == "Saving the order"

    order = events[-1]["order"]
    assert order["status"] == "valid"
    assert order["review_state"] == "pending"
    assert client.get(f"/api/orders/{order['id']}").status_code == 200


def test_stream_mentions_the_second_reading_for_a_scan(client: TestClient) -> None:
    _, events = stream(client, FakeExtractor(GOOD), scanned_pdf([LINES]))

    steps = [event["message"] for event in events if event["type"] == "step"]
    assert any("second time" in step for step in steps)
    assert events[-1]["type"] == "done"


def test_steps_never_contain_patient_data(client: TestClient) -> None:
    _, events = stream(client, FakeExtractor(GOOD), text_pdf([LINES]))

    text = " ".join(event["message"] for event in events if event["type"] == "step")
    for secret in ("Ada", "Lovelace", "1975", "Hopper", "1234567893"):
        assert secret not in text


def test_stream_reports_a_bad_file_as_an_error_event_and_saves_nothing(
    client: TestClient,
) -> None:
    status, events = stream(client, FakeExtractor(GOOD), b"this is not a pdf")

    assert status == 200
    assert events[-1] == {
        "type": "error",
        "status": 400,
        "message": "The uploaded file is not a PDF.",
    }
    assert client.get("/api/orders").json()["meta"]["total"] == 0


def test_stream_reports_a_reader_failure_as_an_error_event(client: TestClient) -> None:
    class Failing(FakeExtractor):
        def extract(self, data, document, on_progress=None):
            raise IntakeAgentError("agent_timeout", "Reading the document took too long.")

    _, events = stream(client, Failing(), text_pdf([LINES]))

    assert events[-1]["type"] == "error"
    assert events[-1]["status"] == 504
    assert client.get("/api/orders").json()["meta"]["total"] == 0


def test_stream_needs_a_token(anon_client: TestClient) -> None:
    response = anon_client.post(
        "/api/orders/upload/stream", files={"file": ("o.pdf", b"x", "application/pdf")}
    )

    assert response.status_code == 401
