"""Extractor interface and shared helpers."""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path
from typing import Protocol

from retenos.models import DocumentIndex, TocEntry, UnitContent, UnitInfo

# Sections longer than this are split into parts so one unit stays readable.
MAX_SECTION_CHARS = 20_000


class Extractor(Protocol):
    def index(self, path: Path) -> DocumentIndex:
        """Describe the document's units. Must be cheap for large files."""
        ...

    def extract(self, path: Path, indices: Iterable[int]) -> dict[int, UnitContent]:
        """Return the content of the requested units."""
        ...


def split_long(title: str, text: str, limit: int = MAX_SECTION_CHARS) -> list[tuple[str, str]]:
    """Split a long section at paragraph breaks into numbered parts."""
    if len(text) <= limit:
        return [(title, text)]
    parts: list[str] = []
    current = ""
    for para in text.split("\n\n"):
        if current and len(current) + len(para) > limit:
            parts.append(current)
            current = ""
        current += ("\n\n" if current else "") + para
    if current:
        parts.append(current)
    return [(f"{title} (part {i})", p) for i, p in enumerate(parts, 1)]


class SectionExtractor:
    """Base for formats that are parsed whole and split into titled sections."""

    kind: str = "text"

    def sections(self, path: Path) -> list[tuple[str, str]]:  # pragma: no cover - abstract
        raise NotImplementedError

    def title(self, path: Path, sections: list[tuple[str, str]]) -> str:
        return path.stem

    def _split(self, path: Path) -> list[tuple[str, str]]:
        out: list[tuple[str, str]] = []
        for title, text in self.sections(path):
            out.extend(split_long(title, text))
        return out or [(path.stem, "")]

    def index(self, path: Path) -> DocumentIndex:
        secs = self._split(path)
        units = [UnitInfo(i, str(i + 1), t) for i, (t, _) in enumerate(secs)]
        toc = [TocEntry(t, i) for i, (t, _) in enumerate(secs) if t]
        return DocumentIndex(self.kind, self.title(path, secs), units, toc)  # type: ignore[arg-type]

    def extract(self, path: Path, indices: Iterable[int]) -> dict[int, UnitContent]:
        secs = self._split(path)
        return {i: UnitContent(secs[i][1]) for i in indices if 0 <= i < len(secs)}
