"""Find a document's main content, so default reads skip front and back matter.

Works only from what is already indexed (labels, unit titles and the TOC), so it needs no
re-extraction and applies to documents added before it existed.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Any

_FRONT = re.compile(
    r"^(?:cover|front cover|title page|title|half[- ]title|copyright|imprint|dedication|"
    r"epigraph|(?:table of )?contents|toc|brief contents|detailed contents|"
    r"list of (?:figures|tables|illustrations|abbreviations|maps|contributors)|"
    r"foreword|preface|acknowledge?ments?|praise for|also by|other books by|"
    r"about (?:this|the) book|abbreviations|(?:a )?note (?:to|for|on) the reader|"
    r"how to use this book)\b"
)
_BACK = re.compile(
    r"^(?:index|subject index|author index|bibliography|references|works cited|"
    r"(?:end ?)?notes|further reading|suggested reading|about the authors?|"
    r"acknowledge?ments?|colophon|also by|other books by|back cover|credits|permissions)\b"
)
_NUMBERING = re.compile(
    r"^(?:(?:chapter|part|section|book)\s+)?(?:\d+[.:)\-–—]?|[ivxlcdm]+[.:)\-–—])\s*",
    re.I,
)
_PART = re.compile(r"\s*\(part \d+\)$")
_ROMAN = re.compile(r"^[ivxlcdm]+$", re.I)

# Kinds where every unit is content.
_NO_MATTER = {"video", "image", "deck"}


def _norm(title: str) -> str:
    t = " ".join(title.lower().split())
    t = _PART.sub("", t)
    return _NUMBERING.sub("", t, count=1).strip()


def is_front_matter(title: str) -> bool:
    return bool(title) and bool(_FRONT.match(_norm(title)))


def is_back_matter(title: str) -> bool:
    return bool(title) and bool(_BACK.match(_norm(title)))


def _headings(units: Sequence[dict], toc: Sequence[dict]) -> list[tuple[int, str]]:
    """Top-level headings as (unit index, title), in reading order."""
    entries = [e for e in toc if 0 <= int(e["unit_index"]) < len(units) and e.get("title")]
    if entries:
        top = min(int(e.get("level", 1)) for e in entries)
        pairs = [
            (int(e["unit_index"]), str(e["title"])) for e in entries if e.get("level", 1) == top
        ]
    else:
        pairs = [(int(u["idx"]), str(u["title"])) for u in units if u.get("title")]
    return sorted(pairs, key=lambda p: p[0])


def _roman_start(units: Sequence[dict]) -> int:
    """First page labelled 1 after a run of roman-numeral labels, or 0."""
    for i, u in enumerate(units):
        if u["label"] == "1":
            return i if i > 0 and all(_ROMAN.match(p["label"]) for p in units[:i]) else 0
    return 0


def main_content_range(kind: str, units: Sequence[dict], toc: Sequence[Any]) -> tuple[int, int]:
    """Indices (start, end) of the main body; the full range when nothing is detected."""
    full = (0, max(len(units) - 1, 0))
    if kind in _NO_MATTER or len(units) < 2:
        return full
    headings = _headings(units, toc)

    start = 0
    if headings:
        body = [
            idx
            for idx, title in headings
            if not is_front_matter(title) and not is_back_matter(title)
        ]
        if not body:
            return full
        start = body[0]
    elif kind == "pdf":
        start = _roman_start(units)
    if kind == "pdf" and headings and start == 0:
        start = _roman_start(units)

    end = full[1]
    back_from = None
    for idx, title in reversed(headings):
        if idx <= start or not is_back_matter(title):
            break
        back_from = idx
    if back_from is not None:
        end = back_from - 1

    return (start, end) if start <= end else full
