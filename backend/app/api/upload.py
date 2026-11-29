"""Upload route: a PDF goes in, a saved order that awaits review comes out."""

import threading
from functools import lru_cache
from typing import Annotated

from agents import set_default_openai_key
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status

from app.api.envelope import ApiResponse, ok
from app.api.orders import Repository
from app.config import Settings, get_settings
from app.intake.agent import OpenAIExtractor
from app.intake.extractor import Extractor, FakeExtractor, IntakeAgentError
from app.intake.pdf import IntakeFileError
from app.intake.pipeline import run_intake
from app.orders.schemas import OrderOut

MAX_FILENAME_LENGTH = 255
FILE_ERROR_STATUS = {"file_too_large": 413}
AGENT_ERROR_STATUS = {"agent_timeout": 504}

router = APIRouter(prefix="/api/orders", tags=["intake"])


@lru_cache
def _build_extractor(settings: Settings) -> Extractor:
    if settings.intake_extractor == "fake":
        return FakeExtractor()
    set_default_openai_key(settings.openai_api_key, use_for_tracing=False)
    return OpenAIExtractor(
        model=settings.openai_model,
        max_turns=settings.agent_max_turns,
        timeout_seconds=settings.agent_timeout_seconds,
    )


@lru_cache
def _intake_slots(limit: int) -> threading.BoundedSemaphore:
    """Each upload holds a worker thread and paid model calls, so only a few run at once."""
    return threading.BoundedSemaphore(limit)


def get_extractor(settings: Annotated[Settings, Depends(get_settings)]) -> Extractor:
    return _build_extractor(settings)


@router.post("/upload", response_model=ApiResponse[OrderOut], status_code=status.HTTP_201_CREATED)
def upload_order(
    repository: Repository,
    settings: Annotated[Settings, Depends(get_settings)],
    extractor: Annotated[Extractor, Depends(get_extractor)],
    file: Annotated[UploadFile, File(description="The order PDF.")],
) -> ApiResponse[OrderOut]:
    """Read an order PDF and save the result.

    The order is saved with review state `pending`. Its status is `valid` only when all five
    fields were found with source evidence and passed the checks; otherwise it is `incomplete`.
    A field that is not in the document is `null`.
    """
    # Read one byte more than the limit, so an oversized file is refused without loading it all.
    data = file.file.read(settings.max_upload_bytes + 1)
    filename = (file.filename or "")[:MAX_FILENAME_LENGTH] or None
    slots = _intake_slots(settings.max_concurrent_intakes)
    if not slots.acquire(blocking=False):
        raise HTTPException(
            status_code=503, detail="The service is busy reading other documents. Try again."
        )
    try:
        order = run_intake(
            data,
            filename=filename,
            extractor=extractor,
            max_bytes=settings.max_upload_bytes,
            max_pages=settings.max_pages,
        )
    except IntakeFileError as exc:
        code = FILE_ERROR_STATUS.get(exc.code, status.HTTP_400_BAD_REQUEST)
        raise HTTPException(status_code=code, detail=exc.message) from exc
    except IntakeAgentError as exc:
        code = AGENT_ERROR_STATUS.get(exc.code, status.HTTP_502_BAD_GATEWAY)
        raise HTTPException(status_code=code, detail=exc.message) from exc
    finally:
        slots.release()
    return ok(OrderOut.model_validate(repository.save(order)))
