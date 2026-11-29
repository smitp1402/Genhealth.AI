"""PDF handling: file checks, page text, page images and per-page text reliability."""

import io
import math
import threading
from dataclasses import dataclass

import pypdfium2 as pdfium
import pypdfium2.raw as pdfium_raw

PDF_HEADER = b"%PDF-"
HEADER_SEARCH_BYTES = 1024
POINTS_PER_INCH = 72

# A page needs at least this many letters or digits before its text layer is used.
MIN_TEXT_CHARS = 40
# A page that is mostly one picture is a scan. Its text layer counts only when it is long enough
# to be a full text layer, not just a fax header line printed over the image.
SCAN_IMAGE_COVERAGE = 0.5
MIN_TEXT_CHARS_ON_SCAN = 400

BLANK_CHECK_DPI = 36
DARK_PIXEL_LEVEL = 128
BLANK_DARK_RATIO = 0.0005
DEFAULT_RENDER_DPI = 150
# A letter page at 150 DPI is about 2 million pixels. A PDF can declare a huge page, so every
# render is scaled down to stay under this size.
MAX_RENDER_PIXELS = 12_000_000

# PDFium is not thread-safe, and FastAPI runs sync routes in a thread pool.
_PDFIUM_LOCK = threading.Lock()


class IntakeFileError(Exception):
    """The uploaded file cannot be processed. `message` is safe to show to the user."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class PageInfo:
    number: int
    text: str
    has_reliable_text: bool
    is_blank: bool


@dataclass(frozen=True)
class DocumentPages:
    pages: tuple[PageInfo, ...]

    @property
    def page_count(self) -> int:
        return len(self.pages)

    @property
    def readable_pages(self) -> tuple[PageInfo, ...]:
        return tuple(page for page in self.pages if not page.is_blank)

    def get(self, number: int) -> PageInfo | None:
        return next((page for page in self.pages if page.number == number), None)


def _count_text_chars(text: str) -> int:
    return sum(1 for char in text if char.isalnum())


def _image_coverage(page: pdfium.PdfPage) -> float:
    width, height = page.get_size()
    page_area = width * height
    if page_area <= 0:
        return 0.0
    largest = 0.0
    for image in page.get_objects(filter=[pdfium_raw.FPDF_PAGEOBJ_IMAGE]):
        left, bottom, right, top = image.get_bounds()
        largest = max(largest, abs(right - left) * abs(top - bottom))
    return min(largest / page_area, 1.0)


def _render_scale(page: pdfium.PdfPage, dpi: int) -> float:
    """The scale for `dpi`, reduced when the page would be larger than MAX_RENDER_PIXELS."""
    scale = dpi / POINTS_PER_INCH
    width, height = page.get_size()
    pixels = width * height * scale * scale
    if pixels > MAX_RENDER_PIXELS:
        scale *= math.sqrt(MAX_RENDER_PIXELS / pixels)
    return scale


def _is_blank(page: pdfium.PdfPage) -> bool:
    image = page.render(scale=_render_scale(page, BLANK_CHECK_DPI)).to_pil().convert("L")
    histogram = image.histogram()
    dark = sum(histogram[:DARK_PIXEL_LEVEL])
    return dark / max(image.width * image.height, 1) < BLANK_DARK_RATIO


def _read_page(page: pdfium.PdfPage, number: int) -> PageInfo:
    text_page = page.get_textpage()
    try:
        text = text_page.get_text_bounded().strip()
    finally:
        text_page.close()
    chars = _count_text_chars(text)
    is_scan = _image_coverage(page) >= SCAN_IMAGE_COVERAGE
    needed = MIN_TEXT_CHARS_ON_SCAN if is_scan else MIN_TEXT_CHARS
    return PageInfo(
        number=number,
        text=text,
        has_reliable_text=chars >= needed,
        is_blank=chars == 0 and _is_blank(page),
    )


def _open(data: bytes) -> pdfium.PdfDocument:
    try:
        return pdfium.PdfDocument(data)
    except pdfium.PdfiumError as exc:
        raise IntakeFileError(
            "unreadable_pdf", "The PDF is damaged or password protected and cannot be read."
        ) from exc


def load_document(data: bytes, *, max_bytes: int, max_pages: int) -> DocumentPages:
    """Check the file, then read the text layer of every page.

    Raises IntakeFileError before any heavy work when the file is not acceptable.
    """
    if not data:
        raise IntakeFileError("empty_file", "The uploaded file is empty.")
    if len(data) > max_bytes:
        limit_mb = max_bytes // (1024 * 1024)
        raise IntakeFileError("file_too_large", f"The file is larger than {limit_mb} MB.")
    if PDF_HEADER not in data[:HEADER_SEARCH_BYTES]:
        raise IntakeFileError("not_a_pdf", "The uploaded file is not a PDF.")

    with _PDFIUM_LOCK:
        pdf = _open(data)
        try:
            page_count = len(pdf)
            if page_count == 0:
                raise IntakeFileError("no_pages", "The PDF has no pages.")
            if page_count > max_pages:
                raise IntakeFileError(
                    "too_many_pages",
                    f"The PDF has {page_count} pages; the limit is {max_pages}.",
                )
            pages = tuple(_read_page(pdf[index], index + 1) for index in range(page_count))
        finally:
            pdf.close()
    return DocumentPages(pages=pages)


ROTATIONS = (0, 90, 180, 270)


def render_page_png(
    data: bytes, page_number: int, *, dpi: int = DEFAULT_RENDER_DPI, rotate: int = 0
) -> bytes:
    """Render one page (numbered from 1) as a grayscale PNG.

    `rotate` turns the picture clockwise by 0, 90, 180 or 270 degrees, for pages that were
    scanned sideways or upside down.
    """
    if rotate not in ROTATIONS:
        raise ValueError("rotate must be 0, 90, 180 or 270.")
    with _PDFIUM_LOCK:
        pdf = _open(data)
        try:
            if not 1 <= page_number <= len(pdf):
                raise ValueError(f"Page {page_number} does not exist.")
            page = pdf[page_number - 1]
            image = page.render(scale=_render_scale(page, dpi)).to_pil().convert("L")
        finally:
            pdf.close()
    if rotate:
        # Pillow turns counter-clockwise, so the angle is negated.
        image = image.rotate(-rotate, expand=True, fillcolor=255)
    buffer = io.BytesIO()
    image.save(buffer, format="PNG", optimize=True)
    return buffer.getvalue()
