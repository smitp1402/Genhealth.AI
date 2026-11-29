import asyncio

import pytest
from agents import ToolOutputImage
from agents.exceptions import MaxTurnsExceeded

from app.intake import agent as agent_module
from app.intake.agent import OpenAIExtractor, describe_document
from app.intake.extractor import IntakeAgentError
from app.intake.pdf import load_document
from app.intake.tools import (
    INTAKE_TOOLS,
    IntakeContext,
    date_report,
    npi_report,
    page_image,
    page_text,
    search_document,
)
from tests.intake.pdf_factory import merge_pdfs, scanned_pdf, text_pdf

LIMITS = {"max_bytes": 10 * 1024 * 1024, "max_pages": 20}
LINES = ["Patient Name: Ada Lovelace", "Prescriber NPI: 1234567893", "Order date 01/02/2024"]


@pytest.fixture(scope="module")
def context() -> IntakeContext:
    data = merge_pdfs(text_pdf([LINES]), scanned_pdf([LINES, None]))
    return IntakeContext(data=data, document=load_document(data, **LIMITS))


def test_agent_has_exactly_the_five_read_only_tools() -> None:
    """NFR-8: no tool can create, change or delete an order."""
    assert [tool.name for tool in INTAKE_TOOLS] == [
        "get_page_text",
        "view_page",
        "find_in_document",
        "check_npi",
        "check_date",
    ]


def test_page_text_returns_text_layer(context: IntakeContext) -> None:
    assert "Ada Lovelace" in page_text(context, 1)


def test_page_text_points_scanned_page_to_view_page(context: IntakeContext) -> None:
    assert "view_page(2)" in page_text(context, 2)


def test_page_text_reports_blank_and_missing_pages(context: IntakeContext) -> None:
    assert "blank" in page_text(context, 3)
    assert "does not exist" in page_text(context, 9)


def test_page_image_returns_png_data_url(context: IntakeContext) -> None:
    output = page_image(context, 2)

    assert isinstance(output, ToolOutputImage)
    assert output.image_url.startswith("data:image/png;base64,")


def test_page_image_reports_missing_page(context: IntakeContext) -> None:
    assert "does not exist" in page_image(context, 9)


def test_search_finds_text_and_names_unsearchable_scans(context: IntakeContext) -> None:
    report = search_document(context, "ada   LOVELACE")

    assert "page 1" in report
    assert "Scanned pages cannot be searched" in report
    assert "2" in report.splitlines()[-1]


def test_search_reports_no_match(context: IntakeContext) -> None:
    assert "No match" in search_document(context, "Marie Curie")
    assert "Give some text" in search_document(context, "   ")


def test_npi_report_never_suggests_a_corrected_number() -> None:
    report = npi_report("9182734556")

    assert "fails" in report
    assert "Do not change any digit" in report
    assert "9182734555" not in report
    assert "passes" in npi_report("1234567893")


def test_date_report() -> None:
    assert "2024-01-02" in date_report("01/02/2024")
    assert "not a real calendar date" in date_report("2/30/24")


def test_describe_document_lists_each_page_kind(context: IntakeContext) -> None:
    description = describe_document(context.document)

    assert "3 page(s)" in description
    assert "Page 1: has a text layer" in description
    assert "Page 2: scanned image" in description
    assert "Page 3: blank" in description


class TestAgentFailures:
    @staticmethod
    def _extractor(timeout_seconds: int = 5) -> OpenAIExtractor:
        return OpenAIExtractor(model=None, max_turns=3, timeout_seconds=timeout_seconds)

    def test_turn_limit_becomes_a_clear_error(
        self, context: IntakeContext, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        async def too_many_turns(*args, **kwargs):
            raise MaxTurnsExceeded("Max turns (3) exceeded")

        monkeypatch.setattr(agent_module.Runner, "run", too_many_turns)

        with pytest.raises(IntakeAgentError) as caught:
            self._extractor().extract(context.data, context.document)
        assert caught.value.code == "agent_turn_limit"

    def test_slow_run_becomes_a_timeout_error(
        self, context: IntakeContext, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        async def never_finishes(*args, **kwargs):
            await asyncio.sleep(30)

        monkeypatch.setattr(agent_module.Runner, "run", never_finishes)
        monkeypatch.setattr(agent_module.asyncio, "wait_for", _short_wait_for)

        with pytest.raises(IntakeAgentError) as caught:
            self._extractor().extract(context.data, context.document)
        assert caught.value.code == "agent_timeout"

    def test_turn_limit_is_passed_to_the_runner(
        self, context: IntakeContext, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        seen: dict = {}

        async def record(*args, **kwargs):
            seen.update(kwargs)
            raise MaxTurnsExceeded("stop")

        monkeypatch.setattr(agent_module.Runner, "run", record)

        with pytest.raises(IntakeAgentError):
            self._extractor().extract(context.data, context.document)
        assert seen["max_turns"] == 3
        assert seen["context"].data == context.data


_real_wait_for = asyncio.wait_for


async def _short_wait_for(awaitable, timeout):
    return await _real_wait_for(awaitable, timeout=0.05)
