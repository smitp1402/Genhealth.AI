"""The interface between the pipeline and whatever reads the document."""

from typing import Protocol

from app.intake.pdf import DocumentPages
from app.intake.schemas import AgentExtraction, ExtractedField

EMPTY_FIELD = ExtractedField(
    value=None, raw_text=None, evidence=None, page=None, confidence=None, other_values=[]
)
EMPTY_EXTRACTION = AgentExtraction(
    patient_first_name=EMPTY_FIELD,
    patient_last_name=EMPTY_FIELD,
    patient_dob=EMPTY_FIELD,
    provider_name=EMPTY_FIELD,
    provider_npi=EMPTY_FIELD,
    items=[],
    diagnoses=[],
)


class IntakeAgentError(Exception):
    """The reader could not finish. `message` is safe to show to the user."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class Extractor(Protocol):
    def extract(self, data: bytes, document: DocumentPages) -> AgentExtraction:
        """Read the document and propose the five fields. Must not write anything."""
        ...


class FakeExtractor:
    """A stand-in reader for tests and for running without an API key.

    It returns a fixed proposal (every field empty by default), so no model is called.
    """

    def __init__(self, extraction: AgentExtraction = EMPTY_EXTRACTION) -> None:
        self._extraction = extraction

    def extract(self, data: bytes, document: DocumentPages) -> AgentExtraction:
        return self._extraction
