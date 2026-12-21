"""Read-only tools for the intake agent.

None of these tools can write data or reach the network. Each one only looks at the uploaded
document or runs a fixed rule. What is saved is decided later, in code.
"""

import base64
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field

from agents import RunContextWrapper, ToolOutputImage, function_tool

from app.intake.pdf import ROTATIONS, DocumentPages, render_page_png
from app.intake.rules import check_value, parse_date

MAX_SEARCH_MATCHES = 10
SNIPPET_RADIUS = 60


@dataclass(frozen=True)
class IntakeContext:
    """The uploaded document, passed to every tool call. Never sent to the model as a whole."""

    data: bytes
    document: DocumentPages
    # Called with a short message when a tool starts. Messages never contain document content.
    on_progress: Callable[[str], None] | None = None
    # Put in front of each message, for example "Second reading: ".
    progress_prefix: str = ""
    # OCR text of scanned pages, by page number. Not a text layer: it can contain misreads.
    ocr_text: Mapping[int, str] = field(default_factory=dict)

    def tell(self, message: str) -> None:
        if self.on_progress is not None:
            self.on_progress(f"{self.progress_prefix}{message}")


Context = RunContextWrapper[IntakeContext]


def _page_error(document: DocumentPages, page: int) -> str | None:
    if document.get(page) is None:
        return f"Page {page} does not exist. The document has pages 1 to {document.page_count}."
    return None


def page_text(context: IntakeContext, page: int) -> str:
    if error := _page_error(context.document, page):
        return error
    info = context.document.get(page)
    if info.is_blank:
        return f"Page {page} is blank."
    if not info.has_reliable_text:
        ocr = context.ocr_text.get(page)
        if ocr is not None:
            return f"OCR text of scanned page {page} (may contain misreads):\n{ocr}"
        return f"Page {page} is a scan with no reliable text layer. Use view_page({page})."
    return info.text


def page_image(context: IntakeContext, page: int, rotate: int = 0) -> ToolOutputImage | str:
    if error := _page_error(context.document, page):
        return error
    if rotate not in ROTATIONS:
        return "rotate must be 0, 90, 180 or 270."
    png = render_page_png(context.data, page, rotate=rotate)
    encoded = base64.b64encode(png).decode("ascii")
    return ToolOutputImage(image_url=f"data:image/png;base64,{encoded}", detail="high")


def search_document(context: IntakeContext, text: str) -> str:
    needle = re.sub(r"\s+", " ", text).strip().casefold()
    if not needle:
        return "Give some text to search for."
    matches: list[str] = []
    scanned: list[int] = []
    for info in context.document.readable_pages:
        text = info.text if info.has_reliable_text else context.ocr_text.get(info.number)
        if text is None:
            scanned.append(info.number)
            continue
        haystack = re.sub(r"\s+", " ", text)
        for found in re.finditer(re.escape(needle), haystack.casefold()):
            if len(matches) >= MAX_SEARCH_MATCHES:
                break
            start = max(found.start() - SNIPPET_RADIUS, 0)
            snippet = haystack[start : found.end() + SNIPPET_RADIUS]
            matches.append(f'page {info.number}: "...{snippet}..."')
    lines = matches or ["No match in the pages that have a text layer."]
    if scanned:
        pages = ", ".join(str(number) for number in scanned)
        lines.append(f"Scanned pages cannot be searched; look at them with view_page: {pages}.")
    return "\n".join(lines)


def npi_report(npi: str) -> str:
    check = check_value("provider_npi", npi)
    if check.status == "ok":
        return "This NPI passes the format and check-digit rules."
    reason = " ".join(check.reasons)
    return (
        f"This NPI fails: {reason} Report the NPI exactly as it is written in the document. "
        "Do not change any digit."
    )


def date_report(text: str) -> str:
    parsed = parse_date(text)
    if parsed is None:
        return "This is not a real calendar date. Report the text exactly as written."
    return f"This is a real date: {parsed.isoformat()}."


@function_tool
def get_page_text(context: Context, page: int) -> str:
    """Return the text layer of one page. Pages start at 1. Scanned pages have no text layer."""
    context.context.tell(f"Reading the text of page {page}")
    return page_text(context.context, page)


@function_tool
def view_page(context: Context, page: int, rotate: int) -> ToolOutputImage | str:
    """Return the image of one page, for scanned pages and handwriting. Pages start at 1.

    Use rotate=0 first. If the text is sideways or upside down, call again with rotate set to
    90, 180 or 270 (degrees clockwise) until the text is upright, and read that version.
    """
    turned = f", turned {rotate} degrees" if rotate in (90, 180, 270) else ""
    context.context.tell(f"Looking at page {page}{turned}")
    return page_image(context.context, page, rotate)


@function_tool
def find_in_document(context: Context, text: str) -> str:
    """Search every page that has a text layer for the given text and return where it appears."""
    context.context.tell("Searching the document")
    return search_document(context.context, text)


@function_tool
def check_npi(context: Context, npi: str) -> str:
    """Check a 10-digit NPI with the official check-digit rule. Never use it to fix an NPI."""
    context.context.tell("Checking the NPI check digit")
    return npi_report(npi)


@function_tool
def check_date(context: Context, text: str) -> str:
    """Check whether a piece of text is one real calendar date."""
    context.context.tell("Checking a date")
    return date_report(text)


INTAKE_TOOLS = [get_page_text, view_page, find_in_document, check_npi, check_date]
