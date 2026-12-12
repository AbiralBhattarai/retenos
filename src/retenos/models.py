"""Plain data types shared across modules."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

DocumentKind = Literal["pdf", "epub", "docx", "text", "image", "video", "deck"]
CardType = Literal["basic", "cloze"]


@dataclass(frozen=True)
class UnitInfo:
    """One addressable piece of a document: a page, chapter or section."""

    index: int
    label: str
    title: str = ""


@dataclass(frozen=True)
class TocEntry:
    title: str
    unit_index: int
    level: int = 1


@dataclass
class DocumentIndex:
    """What an extractor knows about a file without reading all of its text."""

    kind: DocumentKind
    title: str
    units: list[UnitInfo]
    toc: list[TocEntry] = field(default_factory=list)


@dataclass(frozen=True)
class UnitContent:
    """Extracted content of one unit. `is_image` means it must be read visually."""

    text: str
    is_image: bool = False
