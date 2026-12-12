"""Conversions that produce plain text or Markdown."""

from __future__ import annotations

import shutil
from pathlib import Path

from docx import Document
from docx.table import Table
from pypdf import PdfReader

from retenos.convert.markdown import parse_markdown, plain_text
from retenos.extract.docx import heading_level, iter_blocks
from retenos.extract.pdf import PdfExtractor
from retenos.extract.text import read_text


def _pdf_pages(src: Path) -> list[tuple[str, str]]:
    index = PdfExtractor().index(src)
    reader = PdfReader(src)
    pages = []
    for unit in index.units:
        try:
            text = reader.pages[unit.index].extract_text() or ""
        except Exception:
            text = ""
        pages.append((unit.label, text.strip()))
    return pages


def _scanned_note(pages: list[tuple[str, str]]) -> str | None:
    empty = [label for label, text in pages if not text]
    if not empty:
        return None
    return (
        f"{len(empty)} page(s) have no text layer (scanned) and are empty in the output. "
        "Read them with read_section to get their text."
    )


def pdf_to_text(src: Path, dst: Path, **_) -> str | None:
    pages = _pdf_pages(src)
    dst.write_text("\n\n\f".join(text for _, text in pages) + "\n", encoding="utf-8")
    return _scanned_note(pages)


def pdf_to_markdown(src: Path, dst: Path, **_) -> str | None:
    pages = _pdf_pages(src)
    body = "\n\n".join(f"## Page {label}\n\n{text}" for label, text in pages)
    dst.write_text(f"# {src.stem}\n\n{body}\n", encoding="utf-8")
    return _scanned_note(pages)


def copy_text(src: Path, dst: Path, **_) -> None:
    shutil.copyfile(src, dst)


def markdown_to_text(src: Path, dst: Path, **_) -> None:
    dst.write_text(plain_text(parse_markdown(read_text(src))), encoding="utf-8")


def docx_lines(src: Path, markdown: bool) -> list[str]:
    doc = Document(str(src))
    lines: list[str] = []
    for block in iter_blocks(doc):
        if isinstance(block, Table):
            rows = [[c.text.strip().replace("\n", " ") for c in r.cells] for r in block.rows]
            if not rows:
                continue
            if markdown:
                lines.append("| " + " | ".join(rows[0]) + " |")
                lines.append("|" + "---|" * len(rows[0]))
                lines.extend("| " + " | ".join(r) + " |" for r in rows[1:])
            else:
                lines.extend("\t".join(r) for r in rows)
            lines.append("")
            continue
        text = block.text.strip()
        if not text:
            continue
        level = heading_level(block)
        style = (block.style.name if block.style is not None else "") or ""
        if markdown and level >= 0:
            text = "#" * max(1, level) + " " + text
        elif markdown and style.startswith("List Bullet"):
            text = "- " + text
        elif markdown and style.startswith("List Number"):
            text = "1. " + text
        lines.append(text)
        lines.append("")
    return lines


def docx_to_text(src: Path, dst: Path, **_) -> None:
    dst.write_text("\n".join(docx_lines(src, markdown=False)).strip() + "\n", encoding="utf-8")


def docx_to_markdown(src: Path, dst: Path, **_) -> None:
    dst.write_text("\n".join(docx_lines(src, markdown=True)).strip() + "\n", encoding="utf-8")
