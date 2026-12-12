"""PDF: one unit per page, labelled with the printed page number."""

from __future__ import annotations

import io
from collections.abc import Iterable
from pathlib import Path

from pypdf import PdfReader

from retenos.models import DocumentIndex, TocEntry, UnitContent, UnitInfo

# Pages with less text than this are treated as scanned and read as images.
MIN_TEXT_CHARS = 25


def _toc(reader: PdfReader) -> list[TocEntry]:
    entries: list[TocEntry] = []

    def walk(items: list, level: int) -> None:
        for item in items:
            if isinstance(item, list):
                walk(item, level + 1)
                continue
            try:
                page = reader.get_destination_page_number(item)
            except Exception:  # broken outline entries are common
                continue
            if page is not None and page >= 0:
                entries.append(TocEntry(str(item.title), page, level))

    try:
        walk(reader.outline, 1)
    except Exception:
        return []
    return entries


def _labels(reader: PdfReader, count: int) -> list[str]:
    try:
        labels = list(reader.page_labels)
    except Exception:
        labels = []
    if len(labels) != count:
        return [str(i + 1) for i in range(count)]
    # Keep labels unique so they can be used as addresses.
    seen: dict[str, int] = {}
    out = []
    for i, label in enumerate(labels):
        label = label or str(i + 1)
        if label in seen:
            label = f"{label} (#{i + 1})"
        seen[label] = i
        out.append(label)
    return out


def render_page_png(path: Path, index: int, scale: float = 1.6) -> bytes:
    import pypdfium2 as pdfium

    pdf = pdfium.PdfDocument(str(path))
    try:
        image = pdf[index].render(scale=scale).to_pil()
    finally:
        pdf.close()
    buf = io.BytesIO()
    image.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


class PdfExtractor:
    def index(self, path: Path) -> DocumentIndex:
        reader = PdfReader(path)
        count = len(reader.pages)
        labels = _labels(reader, count)
        title = ""
        try:
            title = (reader.metadata.title or "") if reader.metadata else ""
        except Exception:
            title = ""
        units = [UnitInfo(i, labels[i]) for i in range(count)]
        return DocumentIndex("pdf", title.strip() or path.stem, units, _toc(reader))

    def extract(self, path: Path, indices: Iterable[int]) -> dict[int, UnitContent]:
        reader = PdfReader(path)
        out: dict[int, UnitContent] = {}
        for i in indices:
            if not 0 <= i < len(reader.pages):
                continue
            try:
                text = reader.pages[i].extract_text() or ""
            except Exception:
                text = ""
            text = text.strip()
            out[i] = UnitContent(text, is_image=len(text) < MIN_TEXT_CHARS)
        return out
