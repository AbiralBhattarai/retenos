"""EPUB: one unit per chapter in reading order. Parsed with the standard library."""

from __future__ import annotations

import posixpath
import xml.etree.ElementTree as ET
import zipfile
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote

from retenos.errors import RetenosError
from retenos.extract.base import SectionExtractor

_BLOCK_TAGS = {
    "p",
    "div",
    "br",
    "li",
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "h6",
    "tr",
    "section",
    "blockquote",
    "pre",
    "figcaption",
}
_SKIP_TAGS = {"script", "style", "head"}


class _TextParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.chunks: list[str] = []
        self.heading = ""
        self._skip = 0
        self._in_heading = False

    def handle_starttag(self, tag, attrs):
        if tag in _SKIP_TAGS:
            self._skip += 1
        elif tag in _BLOCK_TAGS:
            self.chunks.append("\n")
        if tag in {"h1", "h2", "h3"} and not self.heading:
            self._in_heading = True

    def handle_endtag(self, tag):
        if tag in _SKIP_TAGS and self._skip:
            self._skip -= 1
        elif tag in _BLOCK_TAGS:
            self.chunks.append("\n")
        if tag in {"h1", "h2", "h3"}:
            self._in_heading = False

    def handle_data(self, data):
        if self._skip:
            return
        self.chunks.append(data)
        if self._in_heading:
            self.heading += data

    def text(self) -> str:
        lines = [" ".join(line.split()) for line in "".join(self.chunks).split("\n")]
        out, blank = [], False
        for line in lines:
            if line:
                out.append(line)
                blank = False
            elif not blank and out:
                out.append("")
                blank = True
        return "\n".join(out).strip()


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


class EpubExtractor(SectionExtractor):
    kind = "epub"

    def _package(self, zf: zipfile.ZipFile) -> tuple[str, ET.Element]:
        try:
            container = ET.fromstring(zf.read("META-INF/container.xml"))
        except KeyError as exc:
            raise RetenosError("Not a valid EPUB: META-INF/container.xml is missing.") from exc
        rootfile = next(e for e in container.iter() if _local(e.tag) == "rootfile")
        opf_path = rootfile.attrib["full-path"]
        return opf_path, ET.fromstring(zf.read(opf_path))

    def sections(self, path: Path) -> list[tuple[str, str]]:
        with zipfile.ZipFile(path) as zf:
            opf_path, opf = self._package(zf)
            base = posixpath.dirname(opf_path)
            manifest = {
                e.attrib["id"]: e.attrib["href"]
                for e in opf.iter()
                if _local(e.tag) == "item" and "id" in e.attrib
            }
            spine = [e.attrib.get("idref") for e in opf.iter() if _local(e.tag) == "itemref"]
            sections = []
            for idref in spine:
                href = manifest.get(idref or "")
                if not href:
                    continue
                name = posixpath.normpath(posixpath.join(base, unquote(href)))
                try:
                    raw = zf.read(name).decode("utf-8", errors="replace")
                except KeyError:
                    continue
                parser = _TextParser()
                parser.feed(raw)
                text = parser.text()
                if not text:
                    continue
                title = " ".join(parser.heading.split()) or f"Chapter {len(sections) + 1}"
                sections.append((title, text))
        return sections

    def title(self, path: Path, sections: list[tuple[str, str]]) -> str:
        with zipfile.ZipFile(path) as zf:
            _, opf = self._package(zf)
        for e in opf.iter():
            if _local(e.tag) == "title" and (e.text or "").strip():
                return e.text.strip()
        return path.stem
