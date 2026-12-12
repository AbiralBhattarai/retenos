import pytest
from docx import Document
from pypdf import PdfReader

from retenos.convert import SUPPORTED, convert, office
from retenos.errors import ConversionError, UnsupportedFormatError


def pdf_text(path):
    return "".join(p.extract_text() or "" for p in PdfReader(path).pages)


def docx_text(path):
    return "\n".join(p.text for p in Document(str(path)).paragraphs)


def test_pdf_to_text_markdown_and_word(pdf_file, tmp_path):
    txt = convert(pdf_file, "txt").path
    assert "Mitochondria" in txt.read_text(encoding="utf-8")
    md = convert(pdf_file, "md").path.read_text(encoding="utf-8")
    assert "## Page ii" in md and "## Page 1" in md
    result = convert(pdf_file, "word", tmp_path / "out" / "book.docx")
    assert result.path.name == "book.docx" and "layout" in result.note
    assert "Mitochondria" in docx_text(result.path)


def test_scanned_pdf_to_word_embeds_images(pdf_factory):
    path = pdf_factory("scan.pdf", pages=2, scanned=(0,))
    result = convert(path, "docx")
    assert "1 scanned page" in result.note
    assert len(Document(str(result.path)).inline_shapes) == 1
    assert "no text layer" in convert(path, "txt").note


def test_markdown_to_pdf_and_word(md_file):
    pdf = convert(md_file, "pdf")
    text = pdf_text(pdf.path)
    assert "Photosynthesis" in text and "glucose" in text and "Calvin cycle" in text
    docx = convert(md_file, "docx").path
    doc = Document(str(docx))
    styles = [p.style.name for p in doc.paragraphs]
    assert "Heading 1" in styles and "List Bullet" in styles and "List Number" in styles
    assert any(r.bold and r.text == "glucose" for p in doc.paragraphs for r in p.runs)
    plain = convert(md_file, "txt").path.read_text(encoding="utf-8")
    assert "**" not in plain and "glucose" in plain


def test_text_to_pdf_and_word(tmp_path):
    src = tmp_path / "plain.txt"
    src.write_text("First paragraph.\n\nSecond paragraph with ünïcode.", encoding="utf-8")
    assert "Second paragraph" in pdf_text(convert(src, "pdf").path)
    assert "First paragraph." in docx_text(convert(src, "docx").path)
    assert convert(src, "md").path.read_text(encoding="utf-8").startswith("First")


def test_docx_to_text_markdown_and_pdf(docx_file, monkeypatch):
    md = convert(docx_file, "md").path.read_text(encoding="utf-8")
    assert "# Cells" in md and "## Energy" in md and "- Point one" in md and "| ATP |" in md
    assert "Cells are the basic unit" in convert(docx_file, "txt").path.read_text(encoding="utf-8")
    monkeypatch.setattr(office, "find_soffice", lambda: None)
    result = convert(docx_file, "pdf")
    assert "LibreOffice was not found" in result.note
    assert "Cells are the basic unit" in pdf_text(result.path)


def test_image_conversions(image_file):
    assert len(PdfReader(convert(image_file, "pdf").path).pages) == 1
    result = convert(image_file, "docx")
    assert "Pass `text`" in result.note
    with_text = convert(image_file, "docx", text="Krebs cycle\n\nMakes NADH")
    assert with_text.note is None and "Makes NADH" in docx_text(with_text.path)
    with pytest.raises(ConversionError):
        convert(image_file, "txt")
    assert convert(image_file, "md", text="# Krebs").path.read_text(encoding="utf-8") == "# Krebs\n"


def test_never_overwrites_without_permission(md_file):
    first = convert(md_file, "txt").path
    second = convert(md_file, "txt").path
    assert second.name == "notes (1).txt" and first.exists()
    assert convert(md_file, "txt", overwrite=True).path == first


def test_unsupported_pairs(md_file, tmp_path):
    with pytest.raises(UnsupportedFormatError) as err:
        convert(md_file, "epub")
    assert "md -> pdf" in str(err.value)
    assert "pdf -> docx" in SUPPORTED
