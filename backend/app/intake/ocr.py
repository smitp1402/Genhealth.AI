"""Google Document AI OCR: reads the text of scanned pages, as an independent second reader."""

import json
import logging
from collections.abc import Sequence
from typing import Any

from google.api_core.client_options import ClientOptions
from google.api_core.exceptions import GoogleAPIError
from google.auth.exceptions import GoogleAuthError
from google.cloud import documentai
from google.oauth2 import service_account

logger = logging.getLogger("intake.ocr")

OCR_TIMEOUT_SECONDS = 60.0
# Synchronous Document AI accepts at most this many pages in one request.
MAX_OCR_PAGES = 15


class OcrError(Exception):
    """OCR could not read the pages. The caller falls back to another reader."""


class DocumentAiOcr:
    def __init__(
        self,
        *,
        project_id: str,
        location: str,
        processor_id: str,
        credentials_json: str | None = None,
        client: Any | None = None,
    ) -> None:
        self._client = client or _make_client(location, credentials_json)
        self._processor = self._client.processor_path(project_id, location, processor_id)

    def read_pages(self, data: bytes, pages: Sequence[int]) -> dict[int, str]:
        """The text of each requested page (numbered from 1), keyed by page number."""
        wanted = sorted(set(pages))
        if not wanted or len(wanted) > MAX_OCR_PAGES:
            raise OcrError("No pages, or too many pages, for one OCR request.")
        selector = documentai.ProcessOptions.IndividualPageSelector(pages=wanted)
        request = documentai.ProcessRequest(
            name=self._processor,
            raw_document=documentai.RawDocument(content=data, mime_type="application/pdf"),
            process_options=documentai.ProcessOptions(individual_page_selector=selector),
        )
        try:
            document = self._client.process_document(
                request=request, timeout=OCR_TIMEOUT_SECONDS
            ).document
        except (GoogleAPIError, GoogleAuthError) as exc:
            logger.error("document ai failed type=%s", type(exc).__name__)
            raise OcrError("Document AI could not read the pages.") from exc
        if len(document.pages) != len(wanted):
            raise OcrError("Document AI returned a different number of pages than requested.")
        # Pages come back in the order requested, so they are matched by position.
        return {
            number: _page_text(document.text, page)
            for number, page in zip(wanted, document.pages, strict=True)
        }


def _make_client(
    location: str, credentials_json: str | None
) -> documentai.DocumentProcessorServiceClient:
    """A client using the given service-account key, or Application Default Credentials."""
    credentials = None
    if credentials_json:
        credentials = service_account.Credentials.from_service_account_info(
            json.loads(credentials_json)
        )
    return documentai.DocumentProcessorServiceClient(
        credentials=credentials,
        client_options=ClientOptions(api_endpoint=f"{location}-documentai.googleapis.com"),
    )


def _page_text(full_text: str, page: documentai.Document.Page) -> str:
    segments = page.layout.text_anchor.text_segments
    return "".join(full_text[int(s.start_index) : int(s.end_index)] for s in segments)
