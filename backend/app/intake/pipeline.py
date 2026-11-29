"""The intake pipeline: fixed steps in code around one agent call.

1. File validation and PDF preprocessing (`load_document`).
2. The agent reads the document and proposes values (`Extractor.extract`).
3. Evidence verification, consistency and the fixed rules (`evaluate_extraction`).
4. Scanned pages are read a second time, independently; a value counts only when both
   readings agree (`Extractor.second_reading`, `apply_second_reading`).
5. Code decides the order status and builds the order to save.
"""

import logging
import time

from app.intake.evaluation import (
    Evaluation,
    PageText,
    apply_second_reading,
    evaluate_extraction,
    evaluate_lines,
    pages_needing_second_reading,
)
from app.intake.extractor import Extractor, IntakeAgentError, Progress
from app.intake.pdf import DocumentPages, load_document
from app.orders.models import Order
from app.orders.service import order_columns

logger = logging.getLogger("intake.pipeline")

NO_READABLE_PAGE_ISSUE = "document: every page is blank"
MAX_SECOND_READING_PAGES = 4


def _order_columns(evaluation: Evaluation) -> dict[str, object]:
    """Values for the order's own columns. Only checked values and the NPI as read are kept."""
    return order_columns(evaluation.fields)


def _count(number: int, noun: str) -> str:
    return f"{number} {noun}" if number == 1 else f"{number} {noun}s"


def _describe_pages(document: DocumentPages) -> str:
    blank = sum(1 for page in document.pages if page.is_blank)
    text = sum(1 for page in document.pages if page.has_reliable_text)
    scanned = document.page_count - blank - text
    parts = [f"{scanned} scanned" if scanned else "", f"{text} with text" if text else ""]
    parts.append(f"{blank} blank" if blank else "")
    kinds = ", ".join(part for part in parts if part)
    return f"Read {_count(document.page_count, 'page')}: {kinds}"


def run_intake(
    data: bytes,
    *,
    filename: str | None,
    extractor: Extractor,
    max_bytes: int,
    max_pages: int,
    on_progress: Progress | None = None,
) -> Order:
    """Turn an uploaded PDF into an unsaved order that still needs a person's review.

    Raises IntakeFileError for a bad file and IntakeAgentError when the reader fails.
    """

    def tell(message: str) -> None:
        if on_progress is not None:
            on_progress(message)

    started = time.perf_counter()
    tell("Checking the file")
    document = load_document(data, max_bytes=max_bytes, max_pages=max_pages)
    tell(_describe_pages(document))
    tell("The agent is reading the document")
    extraction = extractor.extract(data, document, on_progress)
    tell("Checking each value against its evidence and the rules")
    pages = [
        PageText(number=page.number, text=page.text, has_reliable_text=page.has_reliable_text)
        for page in document.pages
    ]
    evaluation = evaluate_extraction(extraction, pages)

    confirmed_codes: list[str] | None = None
    recheck = pages_needing_second_reading(
        evaluation, extraction.items, extraction.diagnoses, pages
    )[:MAX_SECOND_READING_PAGES]
    if recheck:
        tell(f"Reading {_count(len(recheck), 'scanned page')} a second time, independently")
        try:
            second = extractor.second_reading(data, document, recheck, on_progress)
        except IntakeAgentError:
            # Fail safe: without a second reading, nothing from a scan is accepted.
            logger.warning("second reading failed; scanned values are flagged")
            second = None
        tell("Comparing the two readings")
        evaluation = apply_second_reading(evaluation, second, pages)
        confirmed_codes = [*second.item_codes, *second.diagnosis_codes] if second else []
    items, diagnoses = evaluate_lines(
        extraction.items, extraction.diagnoses, pages, confirmed_codes=confirmed_codes
    )
    issues = list(evaluation.issues)
    if not document.readable_pages:
        issues.append(NO_READABLE_PAGE_ISSUE)

    logger.info(
        "intake finished pages=%s status=%s issues=%s seconds=%.1f",
        document.page_count,
        evaluation.status,
        len(issues),
        time.perf_counter() - started,
    )
    return Order(
        status=evaluation.status,
        review_state="pending",
        reviewed_at=None,
        fields={name: field.model_dump(mode="json") for name, field in evaluation.fields.items()},
        issues=issues,
        items=items,
        diagnoses=diagnoses,
        source_filename=filename,
        page_count=document.page_count,
        **_order_columns(evaluation),
    )
