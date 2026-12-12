"""Conversions that produce Word documents."""

from __future__ import annotations

import io
from pathlib import Path

from docx import Document
from docx.shared import Inches, Pt
from pypdf import PdfReader

from retenos.convert.markdown import Block, parse_markdown
from retenos.extract.pdf import MIN_TEXT_CHARS, render_page_png
from retenos.extract.text import read_text


def _add_runs(paragraph, block: Block) -> None:
    for text, bold, italic, code in block.runs:
        run = paragraph.add_run(text)
        run.bold = bold or None
        run.italic = italic or None
        if code:
            run.font.name = "Consolas"


def write_blocks(doc, blocks: list[Block]) -> None:
    for block in blocks:
        if block.kind == "heading":
            _add_runs(doc.add_heading("", level=min(block.level, 9)), block)
        elif block.kind == "bullet":
            style = "List Bullet" if block.level <= 1 else f"List Bullet {min(block.level, 3)}"
            _add_runs(doc.add_paragraph(style=style), block)
        elif block.kind == "number":
            style = "List Number" if block.level <= 1 else f"List Number {min(block.level, 3)}"
            _add_runs(doc.add_paragraph(style=style), block)
        elif block.kind == "quote":
            _add_runs(doc.add_paragraph(style="Quote"), block)
        elif block.kind == "code":
            run = doc.add_paragraph().add_run(block.text)
            run.font.name = "Consolas"
            run.font.size = Pt(9.5)
        elif block.kind == "rule":
            doc.add_paragraph("―" * 20)
        else:
            _add_runs(doc.add_paragraph(), block)


def markdown_to_docx(src: Path, dst: Path, **_) -> None:
    doc = Document()
    write_blocks(doc, parse_markdown(read_text(src)))
    doc.save(str(dst))


def text_to_docx(src: Path, dst: Path, **_) -> None:
    doc = Document()
    for para in read_text(src).replace("\r\n", "\n").split("\n\n"):
        if para.strip():
            doc.add_paragraph(para.strip("\n"))
    doc.save(str(dst))


def pdf_to_docx(src: Path, dst: Path, **_) -> str:
    reader = PdfReader(src)
    doc = Document()
    scanned = 0
    for i, page in enumerate(reader.pages):
        if i:
            doc.add_page_break()
        try:
            text = (page.extract_text() or "").strip()
        except Exception:
            text = ""
        if len(text) < MIN_TEXT_CHARS:
            scanned += 1
            doc.add_picture(io.BytesIO(render_page_png(src, i, scale=1.4)), width=Inches(6))
            continue
        for para in text.split("\n\n"):
            doc.add_paragraph(para.replace("\n", " ").strip())
        try:
            images = list(page.images)
        except Exception:
            images = []
        for img in images:
            try:
                doc.add_picture(io.BytesIO(img.data), width=Inches(5))
            except Exception:
                continue  # formats Word cannot embed are skipped
    doc.save(str(dst))
    note = "Text and images were kept; the original page layout was not."
    if scanned:
        note += f" {scanned} scanned page(s) were added as images."
    return note
