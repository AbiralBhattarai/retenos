import os
import time
from pathlib import Path

import pytest

from retenos import service as service_mod
from retenos.errors import NotFoundError, RetenosError
from retenos.extract.video import VideoTranscript
from retenos.models import DocumentIndex, UnitInfo


def test_add_document_is_idempotent_and_tracks_moves(app, pdf_file, tmp_path):
    first = app.add_document(str(pdf_file))
    assert first["status"] == "added"
    assert first["unit"] == "page" and first["unit_count"] == 8
    assert first["toc"][0] == {"title": "Introduction", "page": "1", "level": 1}
    again = app.add_document(str(pdf_file))
    assert again["id"] == first["id"] and again["status"] == "already added"

    moved = tmp_path / "moved.pdf"
    pdf_file.rename(moved)
    result = app.add_document(str(moved))
    assert result["id"] == first["id"] and "moved" in result["status"]


def test_add_document_reindexes_changed_file_and_keeps_cards(app, pdf_factory):
    path = pdf_factory("book.pdf", pages=3)
    doc = app.add_document(str(path))
    app.save_flashcards(doc["id"], [{"front": "Q?", "back": "A", "unit": "1"}])
    pdf_factory("book.pdf", pages=5)
    later = time.time() + 5
    os.utime(path, (later, later))
    result = app.add_document(str(path))
    assert result["id"] == doc["id"] and result["unit_count"] == 5
    assert "re-indexed" in result["status"]
    assert len(app.list_cards(doc["id"])) == 1


def test_missing_file_and_bad_ids(app, tmp_path):
    with pytest.raises(NotFoundError):
        app.add_document(str(tmp_path / "nope.pdf"))
    with pytest.raises(NotFoundError):
        app.describe(999)


def test_resolve_prefers_printed_labels(app, pdf_file):
    doc_id = app.add_document(str(pdf_file))["id"]
    doc, units = app.db.get_document(doc_id), app.db.get_units(doc_id)
    assert app.resolve(doc, units, "1", 0) == 2  # printed page 1 is the third PDF page
    assert app.resolve(doc, units, "page 3", 0) == 4
    assert app.resolve(doc, units, "ii", 0) == 1
    assert app.resolve(doc, units, "Chapter 2", 0) == 4  # TOC title
    assert app.resolve(doc, units, "-1", 0) == 7
    with pytest.raises(RetenosError):
        app.resolve(doc, units, "99", 0)
    with pytest.raises(RetenosError):
        app.resolve(doc, units, "Nonexistent chapter", 0)


def test_read_section_is_lazy_and_bounded(app, pdf_file):
    doc_id = app.add_document(str(pdf_file))["id"]
    section = app.read_section(doc_id, "1", "2")
    assert "=== page 1 ===" in section.body and "=== page 2 ===" in section.body
    assert "page 3" not in section.body
    assert section.next_cursor is None and "End of range" in section.header
    extracted = [u["label"] for u in app.db.get_units(doc_id) if u["extracted"]]
    assert extracted == ["1", "2"]


def test_default_range_skips_front_matter(app, pdf_file):
    doc_id = app.add_document(str(pdf_file))["id"]
    described = app.describe(doc_id)
    assert described["main_content"]["start"] == "1"
    section = app.read_section(doc_id)
    assert "=== page 1 ===" in section.body and "page i " not in section.body
    assert "Skipped front matter (pages i-ii)" in section.header
    assert "=== page i ===" in app.read_section(doc_id, "i", "1").body
    assert app.read_section(doc_id, end="ii").body.startswith("=== page i ===")
    assert app.save_summary(doc_id, "# All")["range"] == ["1", "6"]


def test_read_section_chunks_large_ranges(app, pdf_factory, monkeypatch):
    monkeypatch.setattr(service_mod, "READ_BUDGET_CHARS", 4_000)
    path = pdf_factory("big.pdf", pages=12, words_per_page=300)
    doc_id = app.add_document(str(path))["id"]
    seen, cursor, calls = "", None, 0
    while True:
        section = app.read_section(doc_id, "1", "12", cursor)
        seen += section.body
        calls += 1
        assert len(section.body) <= 4_000
        cursor = section.next_cursor
        if not cursor:
            break
        assert cursor in section.header
    assert calls > 3
    for n in range(12):
        assert f"Page body {n}." in seen
    with pytest.raises(RetenosError):
        app.read_section(doc_id, "1", "2", cursor="11:0")


def test_read_section_returns_images_for_scanned_pages(app, pdf_factory):
    path = pdf_factory("scan.pdf", pages=3, scanned=(1,))
    doc_id = app.add_document(str(path))["id"]
    section = app.read_section(doc_id)
    assert len(section.images) == 1
    assert section.images[0][1].startswith(b"\x89PNG")
    assert "read it visually" in section.body


def test_image_document(app, image_file):
    doc = app.add_document(str(image_file))
    section = app.read_section(doc["id"])
    assert doc["kind"] == "image" and len(section.images) == 1


def test_progress(app, pdf_file):
    doc_id = app.add_document(str(pdf_file))["id"]
    assert app.get_progress(doc_id)["up_to"] is None
    progress = app.set_progress(doc_id, "3")
    assert progress["up_to"] == "3" and progress["done"] == 5 and progress["percent"] == 62
    assert app.list_documents()[0]["progress"]["up_to"] == "3"


def test_flashcards_validation_and_dedupe(app, pdf_file):
    doc_id = app.add_document(str(pdf_file))["id"]
    result = app.save_flashcards(
        doc_id,
        [
            {
                "front": "What makes ATP?",
                "back": "Mitochondria",
                "unit": "2",
                "quote": "Mitochondria",
            },
            {"front": "The {{c1::mitochondria}} make ATP."},
            {"front": "what  makes ATP?", "back": "dup"},
            {"front": "No back"},
            {"front": "Bad cloze", "type": "cloze"},
            {"front": "Q", "back": "A", "unit": "999"},
        ],
    )
    assert result["saved"] == 2 and result["skipped_duplicates"] == 1
    assert len(result["rejected"]) == 3
    cards = app.list_cards(doc_id)
    assert cards[0]["source"] == "Biology Basics, page 2"
    assert {c["type"] for c in cards} == {"basic", "cloze"}
    assert all(c["difficulty_label"] == "new" for c in cards)


def test_review_updates_schedule_and_difficulty(app, pdf_file):
    doc_id = app.add_document(str(pdf_file))["id"]
    card_id = app.save_flashcards(doc_id, [{"front": "Q?", "back": "A"}])["card_ids"][0]
    due = app.get_due_cards(doc_id)
    assert due["due_total"] == 1 and due["cards"][0]["back"] == "A"
    result = app.record_review(card_id, "good")
    assert result["difficulty_label"] in {"easy", "medium", "hard"}
    assert result["next_review"].startswith("in ")
    assert app.get_due_cards(doc_id)["due_total"] == 0
    hard = app.record_review(card_id, "again")
    assert hard["difficulty"] > result["difficulty"]
    summary = app.document_difficulty(doc_id)
    assert summary["average"] == hard["difficulty"]
    assert sum(summary["cards"].values()) == 1
    with pytest.raises(RetenosError):
        app.record_review(card_id, "meh")


def test_update_and_delete_card(app, pdf_file):
    doc_id = app.add_document(str(pdf_file))["id"]
    card_id = app.save_flashcards(doc_id, [{"front": "Q?", "back": "A"}])["card_ids"][0]
    assert app.update_card(card_id, back="B", ignored="x")["back"] == "B"
    app.delete_card(card_id)
    with pytest.raises(NotFoundError):
        app.delete_card(card_id)


def test_summaries_report_coverage_for_reuse(app, pdf_file):
    doc_id = app.add_document(str(pdf_file))["id"]
    app.save_summary(doc_id, "pages 1-2", "1", "2", partial=True)
    app.save_summary(doc_id, "page 4", "4", "4", partial=True)
    result = app.get_summaries(doc_id, "1", "5")
    assert result["covered"] == ["1-2", "4"]
    assert result["missing"] == ["3", "5"]
    full = app.save_summary(doc_id, "# Whole", "1", "5", title="Up to page 5")
    assert full["range"] == ["1", "5"]
    listed = app.list_summaries(doc_id)
    assert [s["title"] for s in listed] == ["Up to page 5"]
    assert app.get_summaries(doc_id, "1", "6")["missing"] == ["6"]
    with pytest.raises(RetenosError):
        app.save_summary(doc_id, "   ")


def test_video_document(app, monkeypatch):
    units = [UnitInfo(0, "0:00", "Intro"), UnitInfo(1, "2:00", ""), UnitInfo(2, "4:00", "")]
    transcript = VideoTranscript(
        url="https://www.youtube.com/watch?v=abc",
        title="Cell Biology Lecture",
        duration=300,
        index=DocumentIndex("video", "Cell Biology Lecture", units),
        texts=["welcome", "the cell membrane", "proteins"],
    )
    monkeypatch.setattr(service_mod, "fetch_transcript", lambda url, lang: transcript)
    doc = app.add_video("https://youtu.be/abc")
    assert doc["kind"] == "video" and doc["unit"] == "segment"
    app.set_progress(doc["id"], "3:15")
    assert app.get_progress(doc["id"])["up_to"] == "2:00"
    section = app.read_section(doc["id"], "0:00", "3:59")
    assert "the cell membrane" in section.body and "proteins" not in section.body
    card = app.save_flashcards(doc["id"], [{"front": "Q?", "back": "A", "unit": "2:30"}])
    assert card["saved"] == 1
    assert "watch?v=abc&t=120s" in app.list_cards(doc["id"])[0]["source"]
    assert app.add_video("https://youtu.be/abc")["status"] == "refreshed"


def test_export_and_import_round_trip(app, pdf_file, tmp_path):
    doc_id = app.add_document(str(pdf_file))["id"]
    with pytest.raises(RetenosError):
        app.export_deck(doc_id)
    app.save_flashcards(
        doc_id,
        [
            {"front": "Q</script>?", "back": "A", "quote": "q"},
            {"front": "The {{c1::cell}} is small."},
        ],
    )
    for fmt in ("html", "apkg", "csv", "json"):
        out = app.export_deck(doc_id, fmt)
        assert out["path"].endswith(f".{fmt}") and out["cards"] == 2
    html_path = app.export_deck(doc_id, "html", str(tmp_path / "share" / "deck"))["path"]
    imported = app.import_deck(html_path)
    assert imported["imported"] == 2 and imported["title"] == "Biology Basics"
    fronts = {c["front"] for c in app.list_cards(imported["doc_id"])}
    assert "Q</script>?" in fronts
    assert app.describe(imported["doc_id"])["kind"] == "deck"


def test_remove_document_cascades(app, pdf_file):
    doc_id = app.add_document(str(pdf_file))["id"]
    app.save_flashcards(doc_id, [{"front": "Q?", "back": "A"}])
    app.remove_document(doc_id)
    assert app.list_documents() == [] and app.list_cards() == []


def test_html_deck_cannot_break_out_of_its_script_tag(app, pdf_file):
    doc_id = app.add_document(str(pdf_file))["id"]
    app.save_flashcards(doc_id, [{"front": "</script><script>alert(1)</script>", "back": "<!--"}])
    html = Path(app.export_deck(doc_id, "html")["path"]).read_text(encoding="utf-8")
    assert "</script><script>alert(1)" not in html
    assert html.count("</script>") == 2  # the deck data tag and the app script
