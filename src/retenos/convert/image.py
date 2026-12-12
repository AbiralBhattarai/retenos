"""Conversions from images."""

from __future__ import annotations

import io
from pathlib import Path

from docx import Document
from docx.shared import Inches
from PIL import Image

from retenos.errors import ConversionError
from retenos.extract.image import image_png


def image_to_pdf(src: Path, dst: Path, **_) -> None:
    with Image.open(src) as img:
        frames = []
        for frame_index in range(getattr(img, "n_frames", 1)):
            img.seek(frame_index)
            frames.append(img.convert("RGB"))
    frames[0].save(dst, "PDF", resolution=150, save_all=True, append_images=frames[1:])


def image_to_docx(src: Path, dst: Path, text: str | None = None, **_) -> str | None:
    doc = Document()
    doc.add_picture(io.BytesIO(image_png(src, max_side=2400)), width=Inches(6))
    if text and text.strip():
        doc.add_heading("Text", level=2)
        for para in text.strip().split("\n\n"):
            doc.add_paragraph(para.strip())
    doc.save(str(dst))
    if not text:
        return "Only the image was added. Pass `text` (read from the image) to add editable text."
    return None


def image_to_text(src: Path, dst: Path, text: str | None = None, **_) -> None:
    if not text or not text.strip():
        raise ConversionError(
            "Retenos does not run OCR itself. Read the image (add_document + read_section) and "
            "pass its text in `text`."
        )
    dst.write_text(text.strip() + "\n", encoding="utf-8")
