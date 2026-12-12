"""Shared fixtures. Test documents are generated on the fly, so no binaries live in git."""

from __future__ import annotations

import io
import zipfile
from pathlib import Path

import pytest
from docx import Document
from PIL import Image, ImageDraw
from pypdf import PdfReader, PdfWriter
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from retenos.config import Settings
from retenos.service import Retenos


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    home = tmp_path / "home"
    home.mkdir()
    return Settings(home=home, port=18765)


@pytest.fixture
def app(settings: Settings) -> Retenos:
    return Retenos(settings)


def page_text(n: int) -> str:
    return f"Page body {n}. Mitochondria produce ATP through cellular respiration, topic {n}."


def make_pdf(
    path: Path,
    pages: int = 5,
    *,
    roman_front: int = 0,
    scanned: tuple[int, ...] = (),
    words_per_page: int = 0,
    outline: bool = False,
) -> Path:
    """A PDF whose first `roman_front` pages are labelled i, ii, ... and the rest 1, 2, ..."""
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    for i in range(pages):
        if i in scanned:
            img = Image.new("RGB", (600, 200), "white")
            ImageDraw.Draw(img).text((20, 80), f"Scanned page {i}", fill="black")
            ib = io.BytesIO()
            img.save(ib, format="PNG")
            ib.seek(0)
            from reportlab.lib.utils import ImageReader

            c.drawImage(ImageReader(ib), 50, 500, width=500, height=160)
        else:
            text = c.beginText(50, 800)
            text.textLine(page_text(i))
            filler = " ".join(f"word{j}" for j in range(words_per_page))
            for k in range(0, len(filler), 90):
                text.textLine(filler[k : k + 90])
            c.drawText(text)
        c.showPage()
    c.save()
    buf.seek(0)
    writer = PdfWriter(clone_from=PdfReader(buf))
    if roman_front:
        writer.set_page_label(0, roman_front - 1, style="/r")
        writer.set_page_label(roman_front, pages - 1, style="/D", start=1)
    if outline:
        writer.add_outline_item(title="Introduction", page_number=roman_front)
        writer.add_outline_item(title="Chapter 2", page_number=min(pages - 1, roman_front + 2))
    writer.add_metadata({"/Title": "Biology Basics"})
    with path.open("wb") as f:
        writer.write(f)
    return path


@pytest.fixture
def pdf_file(tmp_path: Path) -> Path:
    return make_pdf(tmp_path / "book.pdf", pages=8, roman_front=2, outline=True)


@pytest.fixture
def docx_file(tmp_path: Path) -> Path:
    doc = Document()
    doc.core_properties.title = "Cell Notes"
    doc.add_paragraph("Intro paragraph before any heading.")
    doc.add_heading("Cells", level=1)
    doc.add_paragraph("Cells are the basic unit of life.")
    doc.add_paragraph("Point one", style="List Bullet")
    doc.add_heading("Energy", level=2)
    doc.add_paragraph("ATP stores energy.")
    table = doc.add_table(rows=2, cols=2)
    table.cell(0, 0).text, table.cell(0, 1).text = "Term", "Meaning"
    table.cell(1, 0).text, table.cell(1, 1).text = "ATP", "Energy currency"
    path = tmp_path / "notes.docx"
    doc.save(str(path))
    return path


@pytest.fixture
def md_file(tmp_path: Path) -> Path:
    path = tmp_path / "notes.md"
    path.write_text(
        "# Photosynthesis\n\nPlants make **glucose** from light.\n\n"
        "## Light reactions\n\n- Happen in thylakoids\n- Make ATP and `NADPH`\n\n"
        "```\n# not a heading\ncode\n```\n\n## Calvin cycle\n\n1. Fix carbon\n2. Make sugar\n\n"
        "> Remember: ünïcödé is fine.\n",
        encoding="utf-8",
    )
    return path


@pytest.fixture
def image_file(tmp_path: Path) -> Path:
    path = tmp_path / "diagram.png"
    img = Image.new("RGB", (400, 300), "white")
    ImageDraw.Draw(img).text((20, 20), "Krebs cycle", fill="black")
    img.save(path)
    return path


@pytest.fixture
def epub_file(tmp_path: Path) -> Path:
    path = tmp_path / "book.epub"
    container = (
        '<?xml version="1.0"?><container version="1.0" '
        'xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles>'
        '<rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/>'
        "</rootfiles></container>"
    )
    opf = (
        '<?xml version="1.0"?><package xmlns="http://www.idpf.org/2007/opf" version="3.0">'
        '<metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:title>Genetics Book</dc:title>'
        "</metadata><manifest>"
        '<item id="c1" href="ch1.xhtml" media-type="application/xhtml+xml"/>'
        '<item id="c2" href="text/ch2.xhtml" media-type="application/xhtml+xml"/>'
        '</manifest><spine><itemref idref="c1"/><itemref idref="c2"/></spine></package>'
    )
    ch = (
        "<html><head><title>x</title><style>p{{}}</style></head><body>"
        "<h1>{title}</h1><p>{body}</p><script>bad()</script></body></html>"
    )
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("mimetype", "application/epub+zip")
        zf.writestr("META-INF/container.xml", container)
        zf.writestr("OEBPS/content.opf", opf)
        zf.writestr("OEBPS/ch1.xhtml", ch.format(title="Genes", body="DNA holds genes &amp; more."))
        zf.writestr("OEBPS/text/ch2.xhtml", ch.format(title="Alleles", body="Alleles vary."))
    return path


@pytest.fixture
def pdf_factory(tmp_path: Path):
    """Build PDFs with custom options: pdf_factory("name.pdf", pages=3, scanned=(1,))."""

    def build(name: str = "doc.pdf", **kwargs) -> Path:
        return make_pdf(tmp_path / name, **kwargs)

    return build
