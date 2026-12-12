"""Word documents: one unit per heading section."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

from docx import Document
from docx.table import Table
from docx.text.paragraph import Paragraph

from retenos.extract.base import SectionExtractor


def iter_blocks(doc) -> Iterator[Paragraph | Table]:
    """Paragraphs and tables in document order."""
    for child in doc.element.body.iterchildren():
        tag = child.tag.rsplit("}", 1)[-1]
        if tag == "p":
            yield Paragraph(child, doc)
        elif tag == "tbl":
            yield Table(child, doc)


def heading_level(paragraph: Paragraph) -> int:
    """1-9 for headings, 0 for the Title style, -1 for body text."""
    name = (paragraph.style.name if paragraph.style is not None else "") or ""
    if name == "Title":
        return 0
    if name.startswith("Heading"):
        digits = name.removeprefix("Heading").strip()
        return int(digits) if digits.isdigit() else 1
    return -1


def table_text(table: Table) -> str:
    rows = []
    for row in table.rows:
        rows.append(" | ".join(cell.text.strip() for cell in row.cells))
    return "\n".join(rows)


class DocxExtractor(SectionExtractor):
    kind = "docx"

    def sections(self, path: Path) -> list[tuple[str, str]]:
        doc = Document(str(path))
        sections: list[tuple[str, str]] = []
        title, parts = "", []
        for block in iter_blocks(doc):
            if isinstance(block, Table):
                parts.append(table_text(block))
                continue
            text = block.text.strip()
            level = heading_level(block)
            if 0 <= level <= 3 and text:
                if title or "".join(parts).strip():
                    sections.append((title, "\n\n".join(parts).strip()))
                title, parts = text, []
            elif text:
                parts.append(text)
        sections.append((title, "\n\n".join(parts).strip()))
        return sections

    def title(self, path: Path, sections: list[tuple[str, str]]) -> str:
        try:
            core = Document(str(path)).core_properties.title
        except Exception:
            core = ""
        return (core or "").strip() or path.stem
