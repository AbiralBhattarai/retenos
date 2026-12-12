"""Conversions that produce PDF, written with fpdf2."""

from __future__ import annotations

from pathlib import Path

from fpdf import FPDF

from retenos.convert.markdown import Block, parse_markdown
from retenos.extract.text import read_text

# (regular, bold, italic, bold-italic, monospace) system fonts with wide Unicode coverage.
_FONT_SETS = [
    (
        "C:/Windows/Fonts/arial.ttf",
        "C:/Windows/Fonts/arialbd.ttf",
        "C:/Windows/Fonts/ariali.ttf",
        "C:/Windows/Fonts/arialbi.ttf",
        "C:/Windows/Fonts/consola.ttf",
    ),
    (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Oblique.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-BoldOblique.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
    ),
    (
        "/System/Library/Fonts/Supplemental/Arial.ttf",
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
        "/System/Library/Fonts/Supplemental/Arial Italic.ttf",
        "/System/Library/Fonts/Supplemental/Arial Bold Italic.ttf",
        "/System/Library/Fonts/Supplemental/Courier New.ttf",
    ),
]

BODY_SIZE = 11
LINE = 6


class _Writer:
    def __init__(self) -> None:
        self.pdf = FPDF(format="A4")
        self.pdf.set_margins(20, 20, 20)
        self.pdf.set_auto_page_break(True, margin=20)
        self.pdf.add_page()
        self.unicode = self._load_fonts()
        self.body, self.mono = ("body", "mono") if self.unicode else ("helvetica", "courier")
        self.lossy = False

    def _load_fonts(self) -> bool:
        for regular, bold, italic, bold_italic, mono in _FONT_SETS:
            paths = [regular, bold, italic, bold_italic, mono]
            if all(Path(p).is_file() for p in paths):
                self.pdf.add_font("body", "", regular)
                self.pdf.add_font("body", "B", bold)
                self.pdf.add_font("body", "I", italic)
                self.pdf.add_font("body", "BI", bold_italic)
                self.pdf.add_font("mono", "", mono)
                return True
        return False

    def clean(self, text: str) -> str:
        if self.unicode:
            return text
        safe = text.encode("latin-1", "replace").decode("latin-1")
        self.lossy = self.lossy or safe != text
        return safe

    def runs(self, block: Block, size: float, base_style: str = "") -> None:
        for text, bold, italic, code in block.runs:
            if code:
                self.pdf.set_font(self.mono, "", size - 1)
            else:
                style = (
                    base_style
                    + ("B" if bold and "B" not in base_style else "")
                    + ("I" if italic and "I" not in base_style else "")
                )
                self.pdf.set_font(self.body, "".join(sorted(set(style), key="BI".index)), size)
            self.pdf.write(size * 0.5, self.clean(text))

    def block(self, block: Block, number: int) -> None:
        pdf = self.pdf
        left = pdf.l_margin
        if block.kind == "heading":
            size = {1: 20, 2: 16, 3: 13.5}.get(block.level, 12)
            pdf.ln(4 if pdf.get_y() > pdf.t_margin + 1 else 0)
            self.runs(block, size, "B")
            pdf.ln(size * 0.5 + 3)
        elif block.kind in {"bullet", "number"}:
            indent = 6 * block.level
            pdf.set_x(left + indent - 5)
            pdf.set_font(self.body, "", BODY_SIZE)
            pdf.write(
                LINE,
                "\u2022 "
                if block.kind == "bullet" and self.unicode
                else ("- " if block.kind == "bullet" else f"{number}. "),
            )
            pdf.set_left_margin(left + indent)
            self.runs(block, BODY_SIZE)
            pdf.set_left_margin(left)
            pdf.ln(LINE + 1)
        elif block.kind == "code":
            pdf.set_font(self.mono, "", BODY_SIZE - 1.5)
            pdf.set_fill_color(240, 240, 236)
            pdf.multi_cell(0, LINE - 1, self.clean(block.text), fill=True, padding=3)
            pdf.ln(3)
        elif block.kind == "quote":
            pdf.set_left_margin(left + 8)
            pdf.set_x(left + 8)
            pdf.set_text_color(90, 90, 90)
            self.runs(block, BODY_SIZE, "I")
            pdf.set_text_color(0, 0, 0)
            pdf.set_left_margin(left)
            pdf.ln(LINE + 3)
        elif block.kind == "rule":
            y = pdf.get_y() + 2
            pdf.line(left, y, pdf.w - pdf.r_margin, y)
            pdf.ln(6)
        else:
            self.runs(block, BODY_SIZE)
            pdf.ln(LINE + 3)

    def write(self, blocks: list[Block], dst: Path) -> str | None:
        number = 0
        for block in blocks:
            number = number + 1 if block.kind == "number" else 0
            self.block(block, number)
        self.pdf.output(str(dst))
        if self.lossy:
            return "No Unicode font was found, so some characters were replaced with '?'."
        return None


def markdown_to_pdf(src: Path, dst: Path, **_) -> str | None:
    return _Writer().write(parse_markdown(read_text(src)), dst)


def blocks_from_plain_text(text: str) -> list[Block]:
    paragraphs = [p.strip("\n") for p in text.replace("\r\n", "\n").split("\n\n")]
    return [Block("paragraph", [(p, False, False, False)]) for p in paragraphs if p.strip()]


def text_to_pdf(src: Path, dst: Path, **_) -> str | None:
    return _Writer().write(blocks_from_plain_text(read_text(src)), dst)


def markdown_text_to_pdf(markdown: str, dst: Path) -> str | None:
    return _Writer().write(parse_markdown(markdown), dst)
