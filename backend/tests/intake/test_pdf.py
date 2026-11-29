from pathlib import Path

import pytest

from app.intake.pdf import IntakeFileError, load_document, render_page_png
from tests.intake.pdf_factory import merge_pdfs, scanned_pdf, text_pdf

LIMITS = {"max_bytes": 10 * 1024 * 1024, "max_pages": 20}
ORDER_LINES = [
    "Prescription - Standard Written Order",
    "Patient Name: Ada Lovelace",
    "Patient Date of Birth: 03/14/1975",
    "Prescriber: Grace Hopper MD   NPI: 1234567893",
]
SAMPLE_FAX = Path(__file__).resolve().parents[3] / "samples" / "sample.pdf"


def error_code(data: bytes, **limits: int) -> str:
    with pytest.raises(IntakeFileError) as caught:
        load_document(data, **(LIMITS | limits))
    return caught.value.code


class TestFileValidation:
    def test_empty_file(self) -> None:
        assert error_code(b"") == "empty_file"

    def test_not_a_pdf(self) -> None:
        assert error_code(b"PK\x03\x04 this is a zip, not a pdf") == "not_a_pdf"

    def test_too_large_is_refused_before_parsing(self) -> None:
        assert error_code(b"%PDF-1.4" + b"0" * 2048, max_bytes=1024) == "file_too_large"

    def test_damaged_pdf(self) -> None:
        assert error_code(b"%PDF-1.4\nthis is not a real pdf body") == "unreadable_pdf"

    def test_too_many_pages(self) -> None:
        assert error_code(text_pdf([ORDER_LINES] * 3), max_pages=2) == "too_many_pages"


class TestPageText:
    def test_digital_pdf_has_reliable_text(self) -> None:
        document = load_document(text_pdf([ORDER_LINES]), **LIMITS)

        page = document.pages[0]
        assert document.page_count == 1
        assert page.has_reliable_text is True
        assert page.is_blank is False
        assert "Ada Lovelace" in page.text
        assert "1234567893" in page.text

    def test_scanned_pdf_has_no_reliable_text(self) -> None:
        document = load_document(scanned_pdf([ORDER_LINES]), **LIMITS)

        page = document.pages[0]
        assert page.has_reliable_text is False
        assert page.is_blank is False

    def test_blank_scanned_page_is_detected_and_skipped(self) -> None:
        document = load_document(scanned_pdf([ORDER_LINES, None]), **LIMITS)

        assert [page.is_blank for page in document.pages] == [False, True]
        assert [page.number for page in document.readable_pages] == [1]

    def test_mixed_pdf_is_checked_page_by_page(self) -> None:
        mixed = merge_pdfs(text_pdf([ORDER_LINES]), scanned_pdf([ORDER_LINES]))

        document = load_document(mixed, **LIMITS)

        assert [page.has_reliable_text for page in document.pages] == [True, False]

    def test_page_with_only_a_short_line_is_not_reliable(self) -> None:
        document = load_document(text_pdf([["FAX 1/3"]]), **LIMITS)

        assert document.pages[0].has_reliable_text is False

    def test_get_returns_page_by_number(self) -> None:
        document = load_document(text_pdf([ORDER_LINES, ORDER_LINES]), **LIMITS)

        assert document.get(2) is not None
        assert document.get(3) is None


class TestRendering:
    def test_render_returns_png(self) -> None:
        png = render_page_png(text_pdf([ORDER_LINES]), 1, dpi=50)

        assert png.startswith(b"\x89PNG")

    def test_render_rejects_missing_page(self) -> None:
        with pytest.raises(ValueError, match="Page 2"):
            render_page_png(text_pdf([ORDER_LINES]), 2)


@pytest.mark.skipif(not SAMPLE_FAX.exists(), reason="samples/sample.pdf is not in the project")
def test_sample_fax_is_four_scanned_pages_with_one_blank() -> None:
    document = load_document(SAMPLE_FAX.read_bytes(), **LIMITS)

    assert document.page_count == 4
    assert [page.has_reliable_text for page in document.pages] == [False] * 4
    assert [page.is_blank for page in document.pages] == [False, False, False, True]
