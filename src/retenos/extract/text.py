"""Plain text and Markdown: one unit per heading section."""

from __future__ import annotations

import re
from pathlib import Path

from retenos.extract.base import SectionExtractor

_HEADING = re.compile(r"^(#{1,3})\s+(.+?)\s*#*\s*$")


def read_text(path: Path) -> str:
    for encoding in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return path.read_text(encoding=encoding)
        except UnicodeDecodeError:
            continue
    return path.read_text(encoding="utf-8", errors="replace")


class TextExtractor(SectionExtractor):
    kind = "text"

    def sections(self, path: Path) -> list[tuple[str, str]]:
        text = read_text(path).replace("\r\n", "\n")
        if path.suffix.lower() not in {".md", ".markdown"}:
            return [("", text.strip())]
        sections: list[tuple[str, str]] = []
        title, lines = "", []
        in_code = False
        for line in text.split("\n"):
            if line.lstrip().startswith("```"):
                in_code = not in_code
            match = None if in_code else _HEADING.match(line)
            if match:
                if title or "".join(lines).strip():
                    sections.append((title, "\n".join(lines).strip()))
                title, lines = match.group(2), [line]
            else:
                lines.append(line)
        sections.append((title, "\n".join(lines).strip()))
        return sections

    def title(self, path: Path, sections: list[tuple[str, str]]) -> str:
        return sections[0][0] if sections and sections[0][0] else path.stem
