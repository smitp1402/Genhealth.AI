"""Opt-in check against the real model. It costs money, so it never runs by default.

Run it from the backend folder, with OPENAI_API_KEY in ../.env and the sample fax in ../samples:

    RUN_REAL_AGENT=1 uv run pytest tests/intake/test_real_agent.py -q
"""

import os
from pathlib import Path

import pytest

from app.config import Settings
from app.intake.agent import OpenAIExtractor
from app.intake.pipeline import run_intake

SAMPLE_FAX = Path(__file__).resolve().parents[3] / "samples" / "sample.pdf"

pytestmark = pytest.mark.skipif(
    os.environ.get("RUN_REAL_AGENT") != "1" or not SAMPLE_FAX.exists(),
    reason="Set RUN_REAL_AGENT=1 and add samples/sample.pdf to run the real agent.",
)


def test_sample_fax_gives_the_expected_order() -> None:
    from agents import set_default_openai_key

    settings = Settings()
    assert settings.openai_api_key, "OPENAI_API_KEY is not set"
    set_default_openai_key(settings.openai_api_key, use_for_tracing=False)
    extractor = OpenAIExtractor(
        model=settings.openai_model,
        max_turns=settings.agent_max_turns,
        timeout_seconds=settings.agent_timeout_seconds,
    )

    order = run_intake(
        SAMPLE_FAX.read_bytes(),
        filename="sample.pdf",
        extractor=extractor,
        max_bytes=settings.max_upload_bytes,
        max_pages=settings.max_pages,
    )

    assert order.patient_first_name == "Marie"
    assert order.patient_last_name == "Curie"
    assert order.patient_dob.isoformat() == "1900-12-05"
    # The prescriber who signs the order, not the referring physician on page 2.
    assert order.provider_name == "Arjun Raj"
    # Kept exactly as written, although its check digit is wrong.
    assert order.provider_npi == "9182734556"
    assert order.fields["provider_npi"]["status"] == "invalid"
    assert order.status == "incomplete"
    assert order.review_state == "pending"
