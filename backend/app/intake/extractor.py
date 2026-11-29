"""The interface between the pipeline and whatever reads the document."""

from collections.abc import Callable, Sequence
from typing import Protocol

from app.intake.pdf import DocumentPages
from app.intake.schemas import AgentExtraction, ExtractedField, SecondReading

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


# Called with a short message for each processing step. It must never get patient data.
Progress = Callable[[str], None]


class IntakeAgentError(Exception):
    """The reader could not finish. `message` is safe to show to the user."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class Extractor(Protocol):
    def extract(
        self, data: bytes, document: DocumentPages, on_progress: Progress | None = None
    ) -> AgentExtraction:
        """Read the document and propose the five fields. Must not write anything."""
        ...

    def second_reading(
        self,
        data: bytes,
        document: DocumentPages,
        pages: Sequence[int],
        on_progress: Progress | None = None,
    ) -> SecondReading:
        """Read the given scanned pages again, without knowing the first result."""
        ...


class FakeExtractor:
    """A stand-in reader for tests and for running without an API key.

    It returns a fixed proposal (every field empty by default), so no model is called.
    """

    def __init__(
        self, extraction: AgentExtraction = EMPTY_EXTRACTION, second: SecondReading | None = None
    ) -> None:
        self._extraction = extraction
        self._second = second

    def extract(
        self, data: bytes, document: DocumentPages, on_progress: Progress | None = None
    ) -> AgentExtraction:
        return self._extraction

    def second_reading(
        self,
        data: bytes,
        document: DocumentPages,
        pages: Sequence[int],
        on_progress: Progress | None = None,
    ) -> SecondReading:
        """The configured second reading, or one that agrees with the first."""
        if self._second is not None:
            return self._second
        first = self._extraction
        return SecondReading(
            patient_first_name=first.patient_first_name.value,
            patient_last_name=first.patient_last_name.value,
            patient_dob=first.patient_dob.value,
            provider_name=first.provider_name.value,
            provider_npi=first.provider_npi.value,
            item_codes=[item.code for item in first.items if item.code],
            diagnosis_codes=[line.code for line in first.diagnoses if line.code],
        )
