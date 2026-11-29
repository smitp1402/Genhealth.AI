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
from app.intake.extractor import Extractor, IntakeAgentError
from app.intake.pdf import load_document
from app.orders.models import Order
from app.orders.service import order_columns

logger = logging.getLogger("intake.pipeline")

NO_READABLE_PAGE_ISSUE = "document: every page is blank"
MAX_SECOND_READING_PAGES = 4


def _order_columns(evaluation: Evaluation) -> dict[str, object]:
    """Values for the order's own columns. Only checked values and the NPI as read are kept."""
    return order_columns(evaluation.fields)


def run_intake(
    data: bytes,
    *,
    filename: str | None,
    extractor: Extractor,
    max_bytes: int,
    max_pages: int,
) -> Order:
    """Turn an uploaded PDF into an unsaved order that still needs a person's review.

    Raises IntakeFileError for a bad file and IntakeAgentError when the reader fails.
    """
    started = time.perf_counter()
    document = load_document(data, max_bytes=max_bytes, max_pages=max_pages)
    extraction = extractor.extract(data, document)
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
        try:
            second = extractor.second_reading(data, document, recheck)
        except IntakeAgentError:
            # Fail safe: without a second reading, nothing from a scan is accepted.
            logger.warning("second reading failed; scanned values are flagged")
            second = None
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
