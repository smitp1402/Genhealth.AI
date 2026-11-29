"""Regression tests: the second upload failed in production with 'Event loop is closed'."""

import asyncio

import pytest
from fastapi.testclient import TestClient

from app.api.upload import get_extractor
from app.intake import agent as agent_module
from app.intake.agent import OpenAIExtractor
from app.intake.extractor import EMPTY_EXTRACTION, IntakeAgentError
from app.intake.pdf import DocumentPages, load_document
from app.main import app
from tests.intake.pdf_factory import text_pdf

LIMITS = {"max_bytes": 10 * 1024 * 1024, "max_pages": 20}
PDF = text_pdf([["Prescription - Standard Written Order", "Patient Name: Ada Lovelace here"]])


class _Result:
    class context_wrapper:  # noqa: N801
        class usage:  # noqa: N801
            requests = 1
            input_tokens = 1
            output_tokens = 1

    def final_output_as(self, _):
        return EMPTY_EXTRACTION


def test_every_run_uses_the_same_open_event_loop(monkeypatch: pytest.MonkeyPatch) -> None:
    """The model client keeps connections tied to its loop, so the loop must stay alive."""
    loops: list[asyncio.AbstractEventLoop] = []

    async def record_loop(*args, **kwargs):
        loops.append(asyncio.get_running_loop())
        return _Result()

    monkeypatch.setattr(agent_module.Runner, "run", record_loop)
    extractor = OpenAIExtractor(model=None, max_turns=3, timeout_seconds=5)
    document = load_document(PDF, **LIMITS)

    for _ in range(3):
        extractor.extract(PDF, document)

    assert len(loops) == 3
    assert loops[0] is loops[1] is loops[2]
    assert not loops[0].is_closed()


def test_unexpected_agent_error_becomes_a_clear_error(monkeypatch: pytest.MonkeyPatch) -> None:
    async def explode(*args, **kwargs):
        raise RuntimeError("Event loop is closed")

    monkeypatch.setattr(agent_module.Runner, "run", explode)
    extractor = OpenAIExtractor(model=None, max_turns=3, timeout_seconds=5)

    with pytest.raises(IntakeAgentError) as caught:
        extractor.extract(PDF, load_document(PDF, **LIMITS))
    assert caught.value.code == "agent_failed"


class _CrashingExtractor:
    def extract(self, data: bytes, document: DocumentPages, on_progress=None):
        raise ValueError("something nobody expected")


def test_server_error_keeps_cors_headers_and_the_error_envelope() -> None:
    """Without CORS headers the browser hides a 500 and reports 'cannot reach the server'."""
    app.dependency_overrides[get_extractor] = lambda: _CrashingExtractor()
    try:
        with TestClient(app, raise_server_exceptions=False) as client:
            signed_up = client.post(
                "/api/auth/register",
                json={"email": "loop@example.com", "password": "test-password-123"},
            )
            token = signed_up.json()["data"]["access_token"]
            response = client.post(
                "/api/orders/upload",
                files={"file": ("order.pdf", PDF, "application/pdf")},
                headers={"Origin": "http://localhost:3010", "Authorization": f"Bearer {token}"},
            )
    finally:
        app.dependency_overrides.pop(get_extractor, None)

    assert response.status_code == 500
    assert response.headers.get("access-control-allow-origin") == "http://localhost:3010"
    assert response.json() == {
        "success": False,
        "data": None,
        "error": "Internal server error.",
        "meta": None,
    }
