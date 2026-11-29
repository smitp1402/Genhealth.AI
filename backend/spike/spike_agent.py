"""Phase 1 spike: can an agent tool return a page image, and does nullable output work?

Run from the backend folder, with OPENAI_API_KEY set in ../.env or the environment:

    uv run python spike/spike_agent.py "C:/path/to/sample.pdf"

It prints the structured result and the token usage. It never prints the key.
"""

import asyncio
import base64
import io
import os
import sys
from pathlib import Path

import pypdfium2 as pdfium
from agents import Agent, Runner, ToolOutputImage, function_tool, set_tracing_disabled
from pydantic import BaseModel
from pydantic_settings import BaseSettings, SettingsConfigDict

RENDER_SCALE = 150 / 72  # 150 DPI


class SpikeSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=("../.env", ".env"), extra="ignore")

    openai_api_key: str | None = None
    openai_model: str | None = None


class SpikeResult(BaseModel):
    patient_first_name: str | None
    patient_last_name: str | None
    middle_name: str | None
    pages_viewed: list[int]


def render_page_data_url(pdf_path: Path, page_number: int) -> str:
    pdf = pdfium.PdfDocument(str(pdf_path))
    try:
        image = pdf[page_number - 1].render(scale=RENDER_SCALE).to_pil().convert("L")
    finally:
        pdf.close()
    buffer = io.BytesIO()
    image.save(buffer, format="PNG", optimize=True)
    return "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode("ascii")


async def main(pdf_path: Path) -> None:
    settings = SpikeSettings()
    if not settings.openai_api_key:
        sys.exit("OPENAI_API_KEY is not set. Put it in .env at the project root.")
    os.environ["OPENAI_API_KEY"] = settings.openai_api_key
    set_tracing_disabled(True)

    @function_tool
    def view_page(page: int) -> ToolOutputImage:
        """Return the image of one page of the document. Pages start at 1."""
        return ToolOutputImage(image_url=render_page_data_url(pdf_path, page), detail="high")

    agent = Agent(
        name="Spike intake agent",
        instructions=(
            "Read page 1 of the document with the view_page tool. Return the patient's first "
            "and last name. Return null for any field that is not written in the document. "
            "Do not guess."
        ),
        tools=[view_page],
        output_type=SpikeResult,
        **({"model": settings.openai_model} if settings.openai_model else {}),
    )
    result = await Runner.run(agent, "Extract the patient name from the document.", max_turns=6)

    print("model:", settings.openai_model or "(SDK default)")
    print("output:", result.final_output.model_dump())
    usage = result.context_wrapper.usage
    print(
        "requests:",
        usage.requests,
        "input tokens:",
        usage.input_tokens,
        "output tokens:",
        usage.output_tokens,
    )


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    asyncio.run(main(Path(sys.argv[1])))
