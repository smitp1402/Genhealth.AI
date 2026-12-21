"""Upload route: a PDF goes in, a saved order that awaits review comes out."""

import json
import logging
import queue
import threading
import uuid
from collections.abc import Iterator
from functools import lru_cache
from typing import Annotated, Any

from agents import set_default_openai_key
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from fastapi.responses import StreamingResponse

from app.api.envelope import ApiResponse, ok
from app.api.orders import Repository
from app.auth.deps import CurrentUser
from app.config import Settings, get_settings
from app.db import get_session_factory
from app.intake.agent import OpenAIExtractor
from app.intake.extractor import Extractor, FakeExtractor, IntakeAgentError
from app.intake.ocr import DocumentAiOcr
from app.intake.pdf import IntakeFileError
from app.intake.pipeline import run_intake
from app.orders.repository import OrderRepository
from app.orders.schemas import OrderOut

logger = logging.getLogger("intake.upload")

MAX_FILENAME_LENGTH = 255
FILE_ERROR_STATUS = {"file_too_large": 413}
AGENT_ERROR_STATUS = {"agent_timeout": 504}

router = APIRouter(prefix="/api/orders", tags=["intake"])


@lru_cache
def _build_extractor(settings: Settings) -> Extractor:
    if settings.intake_extractor == "fake":
        return FakeExtractor()
    set_default_openai_key(settings.openai_api_key, use_for_tracing=False)
    ocr = None
    if settings.documentai_processor_id and settings.gcp_project_id:
        ocr = DocumentAiOcr(
            project_id=settings.gcp_project_id,
            location=settings.gcp_location,
            processor_id=settings.documentai_processor_id,
            credentials_json=settings.gcp_credentials_json,
        )
    return OpenAIExtractor(
        model=settings.openai_model,
        max_turns=settings.agent_max_turns,
        timeout_seconds=settings.agent_timeout_seconds,
        ocr=ocr,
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


def _intake_and_save(
    data: bytes,
    filename: str | None,
    owner_id: uuid.UUID,
    settings: Settings,
    extractor: Extractor,
    events: "queue.Queue[dict[str, Any] | None]",
    slots: threading.BoundedSemaphore,
) -> None:
    """Run the pipeline in a worker thread and report each step, then the result, as events."""

    def step(message: str) -> None:
        events.put({"type": "step", "message": message})

    def error(code: int, message: str) -> None:
        events.put({"type": "error", "status": code, "message": message})

    try:
        order = run_intake(
            data,
            filename=filename,
            extractor=extractor,
            max_bytes=settings.max_upload_bytes,
            max_pages=settings.max_pages,
            on_progress=step,
        )
        step("Saving the order")
        # The request's own database session is closed once streaming starts.
        with get_session_factory()() as session:
            saved = OrderRepository(session, owner_id).save(order)
            payload = OrderOut.model_validate(saved).model_dump(mode="json")
            session.commit()
        events.put({"type": "done", "order": payload})
    except IntakeFileError as exc:
        error(FILE_ERROR_STATUS.get(exc.code, status.HTTP_400_BAD_REQUEST), exc.message)
    except IntakeAgentError as exc:
        error(AGENT_ERROR_STATUS.get(exc.code, status.HTTP_502_BAD_GATEWAY), exc.message)
    except Exception as exc:
        logger.error("streamed intake crashed type=%s", type(exc).__name__)
        error(500, "Internal server error.")
    finally:
        slots.release()
        events.put(None)


@router.post(
    "/upload/stream",
    response_class=StreamingResponse,
    responses={200: {"content": {"application/x-ndjson": {}}}},
)
def upload_order_stream(
    user: CurrentUser,
    settings: Annotated[Settings, Depends(get_settings)],
    extractor: Annotated[Extractor, Depends(get_extractor)],
    file: Annotated[UploadFile, File(description="The order PDF.")],
) -> StreamingResponse:
    """Read an order PDF and report progress while it happens.

    The reply is one JSON object per line. Each processing step is
    `{"type": "step", "message": "..."}`. The last line is either
    `{"type": "done", "order": {...}}` with the saved order, or
    `{"type": "error", "status": 400, "message": "..."}` when nothing was saved.
    Step messages never contain values from the document.
    """
    data = file.file.read(settings.max_upload_bytes + 1)
    filename = (file.filename or "")[:MAX_FILENAME_LENGTH] or None
    slots = _intake_slots(settings.max_concurrent_intakes)
    if not slots.acquire(blocking=False):
        raise HTTPException(
            status_code=503, detail="The service is busy reading other documents. Try again."
        )
    events: queue.Queue[dict[str, Any] | None] = queue.Queue()
    worker = threading.Thread(
        target=_intake_and_save,
        args=(data, filename, user.id, settings, extractor, events, slots),
        name="intake-stream",
        daemon=True,
    )
    worker.start()

    def lines() -> Iterator[str]:
        while (event := events.get()) is not None:
            yield json.dumps(event) + "\n"

    return StreamingResponse(
        lines(),
        media_type="application/x-ndjson",
        # Tell proxies not to hold the lines back until the end.
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
