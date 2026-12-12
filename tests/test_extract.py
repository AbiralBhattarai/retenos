from retenos.extract import get_extractor
from retenos.extract.video import (
    format_timestamp,
    group_cues,
    parse_json3,
    parse_timestamp,
    parse_vtt,
)


def test_pdf_index_uses_printed_labels_and_outline(pdf_file):
    index = get_extractor(pdf_file).index(pdf_file)
    assert index.kind == "pdf"
    assert index.title == "Biology Basics"
    assert [u.label for u in index.units] == ["i", "ii", "1", "2", "3", "4", "5", "6"]
    assert [(e.title, e.unit_index) for e in index.toc] == [("Introduction", 2), ("Chapter 2", 4)]


def test_pdf_extract_marks_scanned_pages_as_images(pdf_factory):
    path = pdf_factory("scan.pdf", pages=3, scanned=(1,))
    contents = get_extractor(path).extract(path, [0, 1, 2])
    assert "Mitochondria" in contents[0].text and not contents[0].is_image
    assert contents[1].is_image


def test_epub_chapters_in_spine_order(epub_file):
    ex = get_extractor(epub_file)
    index = ex.index(epub_file)
    assert index.title == "Genetics Book"
    assert [u.title for u in index.units] == ["Genes", "Alleles"]
    text = ex.extract(epub_file, [0])[0].text
    assert "DNA holds genes & more." in text
    assert "bad()" not in text


def test_docx_sections_split_on_headings(docx_file):
    ex = get_extractor(docx_file)
    index = ex.index(docx_file)
    assert index.title == "Cell Notes"
    assert [u.title for u in index.units] == ["", "Cells", "Energy"]
    energy = ex.extract(docx_file, [2])[2].text
    assert "ATP stores energy." in energy and "ATP | Energy currency" in energy


def test_markdown_sections_ignore_code_fences(md_file):
    index = get_extractor(md_file).index(md_file)
    assert index.title == "Photosynthesis"
    assert [u.title for u in index.units] == ["Photosynthesis", "Light reactions", "Calvin cycle"]


def test_long_text_is_split_into_parts(tmp_path):
    path = tmp_path / "long.txt"
    path.write_text("\n\n".join("x" * 1000 for _ in range(50)))
    index = get_extractor(path).index(path)
    assert len(index.units) == 3
    assert index.units[1].title.endswith("(part 2)")


def test_unsupported_extension(tmp_path):
    import pytest

    from retenos.errors import UnsupportedFormatError

    with pytest.raises(UnsupportedFormatError):
        get_extractor(tmp_path / "file.xyz")


def test_timestamps():
    assert parse_timestamp("12:30") == 750
    assert parse_timestamp("1:02:03") == 3723
    assert parse_timestamp("17") is None
    assert format_timestamp(3723) == "1:02:03"
    assert format_timestamp(75) == "1:15"


def test_vtt_parsing_drops_rolling_duplicates():
    vtt = (
        "WEBVTT\n\n00:00:01.000 --> 00:00:03.000\nhello <c>world</c>\n\n"
        "00:00:03.000 --> 00:00:05.000\nhello world again\n\n"
        "00:02:10.000 --> 00:02:12.000\nlater part\n"
    )
    cues = parse_vtt(vtt)
    assert [c.text for c in cues] == ["hello world", "again", "later part"]
    units, texts, toc = group_cues(cues, duration=200, chapters=None)
    assert [u.label for u in units] == ["0:00", "2:00"]
    assert texts == ["hello world again", "later part"]
    assert toc == []


def test_json3_and_chapters():
    raw = (
        '{"events": [{"tStartMs": 0, "segs": [{"utf8": "intro"}]}, '
        '{"tStartMs": 61000, "segs": [{"utf8": "main "}, {"utf8": "idea"}]}]}'
    )
    cues = parse_json3(raw)
    chapters = [{"start_time": 0, "title": "Intro"}, {"start_time": 60, "title": "Main"}]
    units, texts, toc = group_cues(cues, 120, chapters)
    assert [u.title for u in units] == ["Intro", "Main"]
    assert texts == ["intro", "main idea"]
    assert [t.title for t in toc] == ["Intro", "Main"]
