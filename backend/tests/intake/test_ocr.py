"""The Document AI reader: page text comes back in page order, and every failure is an OcrError."""

import pytest
from google.api_core.exceptions import GoogleAPIError
from google.cloud import documentai

from app.intake.ocr import DocumentAiOcr, OcrError


def _page(text: str, start: int) -> documentai.Document.Page:
    segment = documentai.Document.TextAnchor.TextSegment(
        start_index=start, end_index=start + len(text)
    )
    layout = documentai.Document.Page.Layout(
        text_anchor=documentai.Document.TextAnchor(text_segments=[segment])
    )
    return documentai.Document.Page(layout=layout)


class FakeClient:
    def __init__(self, texts: list[str] | None = None, error: Exception | None = None) -> None:
        self.requests: list[documentai.ProcessRequest] = []
        self._texts = texts or []
        self._error = error

    def processor_path(self, project: str, location: str, processor: str) -> str:
        return f"projects/{project}/locations/{location}/processors/{processor}"

    def process_document(self, request: documentai.ProcessRequest, timeout: float):
        self.requests.append(request)
        if self._error:
            raise self._error
        full, pages = "", []
        for text in self._texts:
            pages.append(_page(text, len(full)))
            full += text
        return documentai.ProcessResponse(document=documentai.Document(text=full, pages=pages))


def _ocr(client: FakeClient) -> DocumentAiOcr:
    return DocumentAiOcr(project_id="p", location="us", processor_id="abc", client=client)


def test_returns_text_for_each_requested_page_in_order() -> None:
    client = FakeClient(texts=["NPI 1234567893\n", "Patient: Ada Lovelace\n"])

    result = _ocr(client).read_pages(b"%PDF-", [4, 2])

    assert result == {2: "NPI 1234567893\n", 4: "Patient: Ada Lovelace\n"}
    request = client.requests[0]
    assert request.name == "projects/p/locations/us/processors/abc"
    assert list(request.process_options.individual_page_selector.pages) == [2, 4]


def test_fewer_pages_than_requested_is_an_error() -> None:
    with pytest.raises(OcrError):
        _ocr(FakeClient(texts=["only one page"])).read_pages(b"%PDF-", [1, 2])


def test_service_failure_becomes_ocr_error() -> None:
    with pytest.raises(OcrError):
        _ocr(FakeClient(error=GoogleAPIError("boom"))).read_pages(b"%PDF-", [1])


def _context(ocr: dict[int, str]):
    from app.intake.pdf import DocumentPages, PageInfo
    from app.intake.tools import IntakeContext

    page = PageInfo(number=1, text="", has_reliable_text=False, is_blank=False)
    return IntakeContext(data=b"", document=DocumentPages(pages=(page,)), ocr_text=ocr)


def test_scanned_page_text_comes_from_ocr_and_is_labelled() -> None:
    from app.intake.tools import page_text, search_document

    context = _context({1: "NPI: 1234567893"})

    assert "OCR text" in page_text(context, 1)
    assert "1234567893" in page_text(context, 1)
    assert "page 1" in search_document(context, "npi")


def test_scanned_page_without_ocr_still_points_to_view_page() -> None:
    from app.intake.tools import page_text

    assert "view_page(1)" in page_text(_context({}), 1)


def test_settings_reject_a_key_that_is_not_json() -> None:
    from app.config import Settings

    settings = Settings(
        _env_file=None,
        jwt_secret="x" * 40,
        gcp_credentials_json="not json",
    )
    with pytest.raises(RuntimeError, match="not valid JSON"):
        settings.check_ready()
