"""Small PDF builders for tests. No real patient data."""

import io

import pypdfium2 as pdfium
from PIL import Image, ImageDraw

PAGE_SIZE = (612, 792)


def _escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def text_pdf(pages: list[list[str]]) -> bytes:
    """A digital PDF: every page has a real text layer, one line per string."""
    objects: list[bytes] = []
    kids = " ".join(f"{3 + 2 * index} 0 R" for index in range(len(pages)))
    font_number = 3 + 2 * len(pages)
    objects.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    objects.append(f"<< /Type /Pages /Kids [{kids}] /Count {len(pages)} >>".encode())
    for index, lines in enumerate(pages):
        content_number = 4 + 2 * index
        objects.append(
            (
                f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {PAGE_SIZE[0]} {PAGE_SIZE[1]}] "
                f"/Contents {content_number} 0 R "
                f"/Resources << /Font << /F1 {font_number} 0 R >> >> >>"
            ).encode()
        )
        body = "BT /F1 12 Tf 72 720 Td 16 TL " + " ".join(
            f"({_escape(line)}) Tj T*" for line in lines
        )
        stream = (body + " ET").encode("latin-1")
        objects.append(
            b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream"
        )
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")

    output = io.BytesIO()
    output.write(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(output.tell())
        output.write(f"{number} 0 obj\n".encode() + body + b"\nendobj\n")
    xref_at = output.tell()
    output.write(f"xref\n0 {len(objects) + 1}\n".encode())
    output.write(b"0000000000 65535 f \n")
    for offset in offsets:
        output.write(f"{offset:010d} 00000 n \n".encode())
    trailer = f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
    output.write(f"{trailer}startxref\n{xref_at}\n%%EOF\n".encode())
    return output.getvalue()


def _page_image(lines: list[str] | None) -> Image.Image:
    image = Image.new("L", (PAGE_SIZE[0] * 2, PAGE_SIZE[1] * 2), color=255)
    if lines:
        draw = ImageDraw.Draw(image)
        for row, line in enumerate(lines):
            draw.text((140, 140 + row * 40), line, fill=0, font_size=28)
    return image


def scanned_pdf(pages: list[list[str] | None]) -> bytes:
    """A scanned PDF: every page is one picture with no text layer. `None` is a blank page."""
    images = [_page_image(lines) for lines in pages]
    output = io.BytesIO()
    images[0].save(output, format="PDF", save_all=True, append_images=images[1:], resolution=144)
    return output.getvalue()


def merge_pdfs(*documents: bytes) -> bytes:
    """Join PDFs, for example a digital page followed by a scanned page."""
    merged = pdfium.PdfDocument.new()
    for data in documents:
        source = pdfium.PdfDocument(data)
        merged.import_pages(source)
        source.close()
    output = io.BytesIO()
    merged.save(output)
    merged.close()
    return output.getvalue()
