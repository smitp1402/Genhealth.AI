"""The intake pipeline: fixed steps in code around one agent call.

1. File validation and PDF preprocessing (`load_document`).
2. The agent reads the document and proposes values (`Extractor.extract`).
3. Evidence verification, consistency and the fixed rules (`evaluate_extraction`).
4. Code decides the order status and builds the order to save.
"""

import logging
import time
from datetime import date

from app.intake.evaluation import Evaluation, PageText, evaluate_extraction
from app.intake.extractor import Extractor
from app.intake.pdf import load_document
from app.orders.models import Order

logger = logging.getLogger("intake.pipeline")

NO_READABLE_PAGE_ISSUE = "document: every page is blank"


def _order_columns(evaluation: Evaluation) -> dict[str, object]:
    """Values for the order's own columns. Only checked values and the NPI as read are kept."""
    fields = evaluation.fields
    dob = fields["patient_dob"]
    return {
        "patient_first_name": fields["patient_first_name"].value,
        "patient_last_name": fields["patient_last_name"].value,
        "patient_dob": date.fromisoformat(dob.value) if dob.status == "ok" else None,
        "provider_name": fields["provider_name"].value,
        "provider_npi": fields["provider_npi"].value,
    }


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
        source_filename=filename,
        page_count=document.page_count,
        **_order_columns(evaluation),
    )
