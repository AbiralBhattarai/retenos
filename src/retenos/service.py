"""Application logic shared by the MCP server, the web UI and the CLI."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from retenos import scheduler
from retenos.config import Settings
from retenos.db import Database, normalize, utcnow
from retenos.errors import NotFoundError, RetenosError
from retenos.extract import get_extractor
from retenos.extract.image import image_png
from retenos.extract.pdf import render_page_png
from retenos.extract.video import fetch_transcript, link_at, parse_timestamp
from retenos.models import UnitContent
from retenos.structure import main_content_range

# About 8k tokens of text per read_section call.
READ_BUDGET_CHARS = 30_000
IMAGE_COST_CHARS = 6_000
MAX_IMAGES_PER_READ = 4
EXTRACT_BATCH = 25

UNIT_NAMES = {
    "pdf": "page",
    "epub": "chapter",
    "docx": "section",
    "text": "section",
    "image": "image",
    "video": "segment",
    "deck": "card",
}
_CLOZE = re.compile(r"\{\{c\d+::.+?\}\}", re.S)


@dataclass
class Section:
    """Result of read_section: text plus any page images, and where to continue."""

    header: str
    body: str
    images: list[tuple[str, bytes]] = field(default_factory=list)
    next_cursor: str | None = None


def _blank(ref: str | int | None) -> bool:
    return ref is None or str(ref).strip() == ""


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def label_runs(labels: list[str]) -> list[str]:
    """Compress labels like 1,2,3,7 into ['1-3', '7'] for a short overview."""
    runs: list[list[str]] = []
    for label in labels:
        prev = runs[-1][-1] if runs else None
        numeric_next = (
            prev is not None and label.isdigit() and prev.isdigit() and int(label) == int(prev) + 1
        )
        # Non-numeric labels (roman numerals, "12 (#40)") are grouped into one run.
        other_next = prev is not None and not label.isdigit() and not prev.isdigit()
        if numeric_next or other_next:
            runs[-1].append(label)
        else:
            runs.append([label])
    return [r[0] if len(r) == 1 else f"{r[0]}-{r[-1]}" for r in runs]


def humanize_due(due: str, now: datetime | None = None) -> str:
    delta = datetime.fromisoformat(due) - (now or datetime.now(UTC))
    seconds = delta.total_seconds()
    if seconds <= 60:
        return "now"
    for unit, size in (("day", 86400), ("hour", 3600), ("minute", 60)):
        if seconds >= size:
            n = round(seconds / size)
            return f"in {n} {unit}{'s' if n != 1 else ''}"
    return "now"  # pragma: no cover


class Retenos:
    def __init__(self, settings: Settings | None = None, db: Database | None = None) -> None:
        self.settings = settings or Settings.from_env()
        self.db = db or Database(self.settings.db_path)

    # --- documents -------------------------------------------------------

    def add_document(self, path: str) -> dict:
        file = Path(path).expanduser().resolve()
        if not file.is_file():
            raise NotFoundError(f"File not found: {file}")
        extractor = get_extractor(file)
        stat = file.stat()
        digest = sha256_file(file)
        status = "added"

        existing = self.db.find_document(path=str(file))
        if existing and existing["sha256"] == digest:
            self.db.update_location(
                existing["id"], path=str(file), size=stat.st_size, mtime=stat.st_mtime
            )
            return self.describe(existing["id"], status="already added")
        moved = None if existing else self.db.find_document(sha256=digest)
        if moved:
            self.db.update_location(
                moved["id"], path=str(file), size=stat.st_size, mtime=stat.st_mtime
            )
            return self.describe(moved["id"], status="already added (file moved, path updated)")

        index = extractor.index(file)
        doc_id = self.db.save_index(
            index,
            path=str(file),
            sha256=digest,
            size=stat.st_size,
            mtime=stat.st_mtime,
            doc_id=existing["id"] if existing else None,
        )
        if existing:
            status = "file changed, re-indexed (cards kept)"
        return self.describe(doc_id, status=status)

    def add_video(self, url: str, language: str = "en") -> dict:
        transcript = fetch_transcript(url, language)
        existing = self.db.find_document(path=transcript.url)
        doc_id = self.db.save_index(
            transcript.index,
            path=transcript.url,
            sha256=None,
            size=None,
            mtime=None,
            doc_id=existing["id"] if existing else None,
        )
        self.db.cache_units(doc_id, {i: UnitContent(t) for i, t in enumerate(transcript.texts)})
        return self.describe(doc_id, status="refreshed" if existing else "added")

    def describe(self, doc_id: int, status: str | None = None) -> dict:
        doc = self.db.get_document(doc_id)
        units = self.db.get_units(doc_id)
        toc = json.loads(doc["toc_json"] or "[]")
        name = UNIT_NAMES.get(doc["kind"], "unit")
        out: dict[str, Any] = {
            "id": doc["id"],
            "title": doc["title"],
            "kind": doc["kind"],
            "source": doc["path"],
            "unit": name,
            "unit_count": len(units),
            "labels": label_runs([u["label"] for u in units])
            if len(units) > 40
            else [u["label"] for u in units],
            "progress": self._progress(doc, units),
        }
        if status:
            out["status"] = status
        if toc:
            out["toc"] = [
                {"title": e["title"], name: units[e["unit_index"]]["label"], "level": e["level"]}
                for e in toc[:300]
                if e["unit_index"] < len(units)
            ]
        elif doc["kind"] != "pdf":
            titled = [{"title": u["title"], name: u["label"]} for u in units if u["title"]]
            if titled:
                out["toc"] = titled[:300]
        if units:
            body_s, body_e = self.main_content(doc, units)
            if (body_s, body_e) != (0, len(units) - 1):
                out["main_content"] = {
                    "start": units[body_s]["label"],
                    "end": units[body_e]["label"],
                    "note": (
                        "Reads and summaries default to the main content, skipping front matter "
                        "(preface, contents) and back matter (index, bibliography). Pass "
                        f"start='{units[0]['label']}' or end='{units[-1]['label']}' "
                        "to include them."
                    ),
                }
        if doc["kind"] == "pdf" and units and any(not u["label"].isdigit() for u in units):
            out["note"] = (
                "Pages use the printed page labels (e.g. roman numerals for front matter). "
                "Pass labels exactly as listed."
            )
        return out

    def list_documents(self) -> list[dict]:
        out = []
        for d in self.db.list_documents():
            units = self.db.get_units(d["id"])
            out.append(
                {
                    "id": d["id"],
                    "title": d["title"],
                    "kind": d["kind"],
                    "unit": UNIT_NAMES.get(d["kind"], "unit"),
                    "unit_count": d["unit_count"],
                    "progress": self._progress(d, units),
                    "cards": d["card_count"],
                    "due": d["due_count"],
                    "summaries": d["summary_count"],
                    "difficulty": self.document_difficulty(d["id"]),
                }
            )
        return out

    def remove_document(self, doc_id: int) -> dict:
        doc = self.db.get_document(doc_id)
        self.db.delete_document(doc_id)
        return {"removed": doc["title"]}

    def _progress(self, doc: dict, units: list[dict]) -> dict | None:
        idx = doc.get("progress_idx")
        if idx is None or not units:
            return None
        idx = min(idx, len(units) - 1)
        return {
            "up_to": units[idx]["label"],
            "done": idx + 1,
            "total": len(units),
            "percent": round(100 * (idx + 1) / len(units)),
            "updated_at": doc.get("progress_at"),
        }

    # --- unit addressing -------------------------------------------------

    def resolve(self, doc: dict, units: list[dict], ref: str | int | None, default: int) -> int:
        """Map a label ('17', 'xii', '12:30'), a title, or a position to a unit index."""
        if ref is None or str(ref).strip() == "":
            return default
        if not units:
            raise RetenosError("This document has no units.")
        raw = str(ref).strip()
        titles = [(u["title"].lower(), u["idx"]) for u in units if u["title"]]
        titles += [
            (e["title"].lower(), int(e["unit_index"])) for e in json.loads(doc["toc_json"] or "[]")
        ]
        # 1. Exact label or title, so "Chapter 2" finds the TOC entry, not page 2.
        for u in units:
            if u["label"].lower() == raw.lower():
                return u["idx"]
        for title, idx in titles:
            if title == raw.lower():
                return idx
        # 2. Label after dropping a leading word such as "page" or "ch.".
        text = raw
        for word in ("page", "chapter", "section", "segment", "p.", "ch."):
            if text.lower().startswith(word + " "):
                text = text[len(word) :].strip()
                break
        for u in units:
            if u["label"].lower() == text.lower():
                return u["idx"]
        if doc["kind"] == "video" and (seconds := parse_timestamp(text)) is not None:
            starts = [parse_timestamp(u["label"]) or 0 for u in units]
            return max(i for i, s in enumerate(starts) if s <= seconds)
        # 3. Position (1-based, -1 for the last unit).
        if text.lstrip("-").isdigit():
            position = int(text)
            if position == -1:
                return len(units) - 1
            if 1 <= position <= len(units):
                return position - 1
            raise RetenosError(
                f"{text} is out of range: this document has {len(units)} "
                f"{UNIT_NAMES.get(doc['kind'], 'unit')}s."
            )
        # 4. Title prefix, e.g. "Photosynthesis" for "Photosynthesis and light".
        for title, idx in titles:
            if title.startswith(raw.lower()):
                return idx
        sample = ", ".join(u["label"] for u in units[:5])
        raise RetenosError(f"Could not find '{ref}'. Use a label such as {sample}, or a TOC title.")

    def main_content(self, doc: dict, units: list[dict]) -> tuple[int, int]:
        """Indices of the main body, without front matter (preface, contents) or back matter."""
        return main_content_range(doc["kind"], units, json.loads(doc["toc_json"] or "[]"))

    def _range(self, doc: dict, units: list[dict], start, end) -> tuple[int, int]:
        """Resolve a range. Omitted ends default to the main content, not the first/last unit."""
        body_s, body_e = self.main_content(doc, units) if units else (0, 0)
        s = self.resolve(doc, units, start, body_s)
        e = self.resolve(doc, units, end, body_e)
        # An explicit end inside the front matter (or start inside the back matter) means the
        # caller wants that part, so the omitted side falls back to the document's edge.
        if _blank(start) and e < s:
            s = 0
        if _blank(end) and s > e:
            e = len(units) - 1
        if s > e:
            s, e = e, s
        return s, e

    # --- reading ---------------------------------------------------------

    def _ensure_fresh(self, doc: dict) -> dict:
        """Re-index a local file if it changed on disk since it was added."""
        if doc["kind"] in {"video", "deck"} or not doc["path"]:
            return doc
        file = Path(doc["path"])
        if not file.is_file():
            return doc  # cached text may still be enough; extraction will report if not
        stat = file.stat()
        if stat.st_size == doc["size"] and abs(stat.st_mtime - (doc["mtime"] or 0)) < 1e-6:
            return doc
        digest = sha256_file(file)
        if digest == doc["sha256"]:
            self.db.update_location(
                doc["id"], path=str(file), size=stat.st_size, mtime=stat.st_mtime
            )
        else:
            index = get_extractor(file).index(file)
            self.db.save_index(
                index,
                path=str(file),
                sha256=digest,
                size=stat.st_size,
                mtime=stat.st_mtime,
                doc_id=doc["id"],
            )
        return self.db.get_document(doc["id"])

    def _load_units(self, doc: dict, start: int, end: int) -> dict[int, dict]:
        rows = self.db.get_unit_texts(doc["id"], start, end)
        missing = [i for i, r in rows.items() if r["text"] is None]
        if missing:
            file = Path(doc["path"] or "")
            if not file.is_file():
                raise RetenosError(
                    f"The file is no longer at {doc['path']}. Call add_document with its new path."
                )
            extracted = get_extractor(file).extract(file, missing)
            self.db.cache_units(doc["id"], extracted)
            for i, content in extracted.items():
                rows[i]["text"] = content.text
                rows[i]["is_image"] = int(content.is_image)
        return rows

    def _unit_image(self, doc: dict, idx: int) -> bytes:
        path = Path(doc["path"])
        if doc["kind"] == "image":
            return image_png(path)
        return render_page_png(path, idx)

    def read_section(
        self,
        doc_id: int,
        start: str | int | None = None,
        end: str | int | None = None,
        cursor: str | None = None,
    ) -> Section:
        doc = self._ensure_fresh(self.db.get_document(doc_id))
        units = self.db.get_units(doc_id)
        s, e = self._range(doc, units, start, end)
        name = UNIT_NAMES.get(doc["kind"], "unit")
        idx, offset = s, 0
        if cursor:
            try:
                idx, offset = (int(x) for x in cursor.split(":"))
            except ValueError as exc:
                raise RetenosError("Invalid cursor. Pass next_cursor exactly as returned.") from exc
            if not s <= idx <= e:
                raise RetenosError("The cursor does not belong to this range.")

        parts: list[str] = []
        images: list[tuple[str, bytes]] = []
        used = 0
        next_cursor: str | None = None
        loaded: dict[int, dict] = {}
        while idx <= e:
            if idx not in loaded:
                loaded.update(self._load_units(doc, idx, min(e, idx + EXTRACT_BATCH - 1)))
            unit = loaded[idx]
            title = f" - {unit['title']}" if unit["title"] else ""
            label = unit["label"]
            if unit["is_image"]:
                if images and (
                    len(images) >= MAX_IMAGES_PER_READ
                    or used + IMAGE_COST_CHARS > READ_BUDGET_CHARS
                ):
                    next_cursor = f"{idx}:0"
                    break
                images.append((label, self._unit_image(doc, idx)))
                parts.append(
                    f"=== {name} {label}{title} (image {len(images)} below: no text "
                    f"layer, read it visually) ===\n{unit['text'] or ''}".rstrip()
                )
                used += IMAGE_COST_CHARS
                idx, offset = idx + 1, 0
                continue
            text = (unit["text"] or "")[offset:]
            header = f"=== {name} {label}{title}{' (continued)' if offset else ''} ==="
            room = READ_BUDGET_CHARS - used - len(header) - 2
            if len(text) <= room:
                parts.append(f"{header}\n{text}")
                used += len(header) + len(text) + 2
                idx, offset = idx + 1, 0
                continue
            if room < 2_000 and parts:
                next_cursor = f"{idx}:{offset}"
                break
            cut = text.rfind(" ", max(0, room - 500), room)
            cut = cut if cut > 0 else room
            parts.append(f"{header}\n{text[:cut]}")
            next_cursor = f"{idx}:{offset + cut}"
            break

        first, last = units[s]["label"], units[e]["label"]
        header = (
            f"{doc['title']} - {name}s {first} to {last}"
            if s != e
            else f"{doc['title']} - {name} {first}"
        )
        skipped = self._skipped_note(units, s, e, start, end, name) if not cursor else ""
        if skipped:
            header += f"\n{skipped}"
        if next_cursor:
            header += (
                f"\nMore text remains. Call read_section again with the same range and "
                f"cursor='{next_cursor}'."
            )
        else:
            header += "\nEnd of range."
        return Section(
            header=header, body="\n\n".join(parts), images=images, next_cursor=next_cursor
        )

    @staticmethod
    def _skipped_note(units: list[dict], s: int, e: int, start, end, name: str) -> str:
        """Say which front/back matter a default range left out, and how to include it."""
        notes = []
        if _blank(start) and s > 0:
            a, b = units[0]["label"], units[s - 1]["label"]
            notes.append(
                f"Skipped front matter ({name}s {a}-{b}); pass start='{a}' to include it."
                if a != b
                else f"Skipped front matter ({name} {a}); pass start='{a}' to include it."
            )
        if _blank(end) and e < len(units) - 1:
            a, b = units[e + 1]["label"], units[-1]["label"]
            notes.append(
                f"Skipped back matter ({name}s {a}-{b}); pass end='{b}' to include it."
                if a != b
                else f"Skipped back matter ({name} {a}); pass end='{b}' to include it."
            )
        return " ".join(notes)

    # --- progress --------------------------------------------------------

    def set_progress(self, doc_id: int, up_to: str | int) -> dict:
        doc = self.db.get_document(doc_id)
        units = self.db.get_units(doc_id)
        idx = self.resolve(doc, units, up_to, 0)
        self.db.set_progress(doc_id, idx)
        return self._progress(self.db.get_document(doc_id), units) or {}

    def get_progress(self, doc_id: int) -> dict:
        doc = self.db.get_document(doc_id)
        progress = self._progress(doc, self.db.get_units(doc_id))
        return progress or {"up_to": None, "note": "No progress recorded yet."}

    # --- cards -----------------------------------------------------------

    def save_flashcards(self, doc_id: int, cards: list[dict]) -> dict:
        doc = self.db.get_document(doc_id)
        units = self.db.get_units(doc_id)
        name = UNIT_NAMES.get(doc["kind"], "unit")
        rows, errors = [], []
        for n, card in enumerate(cards, 1):
            front = str(card.get("front") or "").strip()
            back = str(card.get("back") or "").strip()
            ctype = str(card.get("type") or ("cloze" if _CLOZE.search(front) else "basic")).lower()
            if not front:
                errors.append(f"card {n}: front is empty")
                continue
            if ctype == "cloze" and not _CLOZE.search(front):
                errors.append(f"card {n}: cloze cards need {{{{c1::answer}}}} in front")
                continue
            if ctype == "basic" and not back:
                errors.append(f"card {n}: basic cards need a back")
                continue
            if ctype not in {"basic", "cloze"}:
                errors.append(f"card {n}: type must be basic or cloze")
                continue
            unit_idx = None
            unit_ref = card.get("unit")
            if unit_ref is not None and units:
                try:
                    unit_idx = self.resolve(doc, units, unit_ref, 0)
                except RetenosError as exc:
                    errors.append(f"card {n}: {exc}")
                    continue
            source = doc["title"]
            if unit_idx is not None:
                label = units[unit_idx]["label"]
                source += f", {name} {label}"
                if doc["kind"] == "video":
                    source += f" ({link_at(doc['path'], parse_timestamp(label) or 0)})"
            fsrs_json, due = scheduler.new_card_state()
            rows.append(
                {
                    "type": ctype,
                    "front": front,
                    "back": back,
                    "quote": str(card.get("quote") or "").strip(),
                    "unit_idx": unit_idx,
                    "source": source,
                    "fsrs_json": fsrs_json,
                    "due": due,
                }
            )
        ids, skipped = self.db.insert_cards(doc_id, rows)
        out: dict[str, Any] = {"saved": len(ids), "skipped_duplicates": skipped, "card_ids": ids}
        if errors:
            out["rejected"] = errors
        return out

    def card_view(self, card: dict, *, include_answer: bool = True) -> dict:
        diff = scheduler.difficulty(card["fsrs_json"])
        out = {
            "id": card["id"],
            "doc_id": card["doc_id"],
            "type": card["type"],
            "front": card["front"],
            "source": card["source"],
            "quote": card["quote"],
            "due": card["due"],
            "difficulty": diff,
            "difficulty_label": scheduler.difficulty_label(diff),
        }
        if include_answer:
            out["back"] = card["back"]
        return out

    def list_cards(self, doc_id: int | None = None) -> list[dict]:
        return [self.card_view(c) for c in self.db.list_cards(doc_id)]

    def get_due_cards(self, doc_id: int | None = None, limit: int = 10) -> dict:
        if doc_id is not None:
            self.db.get_document(doc_id)
        now = utcnow()
        due = self.db.list_cards(doc_id, due_before=now)
        return {
            "due_total": len(due),
            "cards": [self.card_view(c) for c in due[: max(1, limit)]],
        }

    def record_review(self, card_id: int, grade: str | int) -> dict:
        card = self.db.get_card(card_id)
        result = scheduler.review(card["fsrs_json"], grade)
        self.db.record_review(
            card_id,
            rating=result.rating,
            fsrs_json=result.fsrs_json,
            due=result.due,
            log_json=result.log_json,
        )
        diff = scheduler.difficulty(result.fsrs_json)
        return {
            "card_id": card_id,
            "next_review": humanize_due(result.due),
            "due": result.due,
            "difficulty": diff,
            "difficulty_label": scheduler.difficulty_label(diff),
        }

    def update_card(self, card_id: int, **fields: Any) -> dict:
        allowed = {
            k: str(v).strip()
            for k, v in fields.items()
            if k in {"front", "back", "quote"} and v is not None
        }
        if not allowed:
            raise RetenosError("Nothing to update.")
        self.db.update_card(card_id, **allowed)
        return self.card_view(self.db.get_card(card_id))

    def delete_card(self, card_id: int) -> None:
        self.db.get_card(card_id)
        self.db.delete_card(card_id)

    def document_difficulty(self, doc_id: int) -> dict:
        """Average FSRS difficulty of reviewed cards, plus how many cards fall in each band."""
        bands = {"new": 0, "easy": 0, "medium": 0, "hard": 0}
        values = []
        for card in self.db.list_cards(doc_id):
            value = scheduler.difficulty(card["fsrs_json"])
            bands[scheduler.difficulty_label(value)] += 1
            if value is not None:
                values.append(value)
        average = round(sum(values) / len(values), 2) if values else None
        return {"average": average, "label": scheduler.difficulty_label(average), "cards": bands}

    # --- summaries -------------------------------------------------------

    def save_summary(
        self,
        doc_id: int,
        markdown: str,
        start: str | int | None = None,
        end: str | int | None = None,
        title: str | None = None,
        partial: bool = False,
    ) -> dict:
        doc = self.db.get_document(doc_id)
        units = self.db.get_units(doc_id)
        if not markdown.strip():
            raise RetenosError("The summary is empty.")
        s, e = self._range(doc, units, start, end)
        name = UNIT_NAMES.get(doc["kind"], "unit")
        default_title = (
            f"{name.title()}s {units[s]['label']}-{units[e]['label']}"
            if s != e
            else f"{name.title()} {units[s]['label']}"
        )
        summary_id = self.db.insert_summary(
            doc_id, s, e, (title or default_title).strip(), markdown.strip(), partial
        )
        return {
            "summary_id": summary_id,
            "range": [units[s]["label"], units[e]["label"]],
            "partial": partial,
        }

    def get_summaries(
        self,
        doc_id: int,
        start: str | int | None = None,
        end: str | int | None = None,
        include_text: bool = True,
    ) -> dict:
        doc = self.db.get_document(doc_id)
        units = self.db.get_units(doc_id)
        if not units:
            return {"summaries": [], "covered": [], "missing": []}
        s, e = self._range(doc, units, start, end)
        rows = self.db.list_summaries(doc_id, start=s, end=e)
        covered = [False] * (e - s + 1)
        for r in rows:
            if r["start_idx"] >= s and r["end_idx"] <= e:
                for i in range(r["start_idx"], r["end_idx"] + 1):
                    covered[i - s] = True

        def runs(flag: bool) -> list[str]:
            out, i = [], 0
            while i < len(covered):
                if covered[i] == flag:
                    j = i
                    while j + 1 < len(covered) and covered[j + 1] == flag:
                        j += 1
                    a, b = units[s + i]["label"], units[s + j]["label"]
                    out.append(a if a == b else f"{a}-{b}")
                    i = j + 1
                else:
                    i += 1
            return out

        return {
            "summaries": [self.summary_view(r, units, include_text) for r in rows],
            "covered": runs(True),
            "missing": runs(False),
        }

    def summary_view(self, row: dict, units: list[dict], include_text: bool = True) -> dict:
        out = {
            "id": row["id"],
            "doc_id": row["doc_id"],
            "title": row["title"],
            "range": [units[row["start_idx"]]["label"], units[row["end_idx"]]["label"]]
            if row["end_idx"] < len(units)
            else [str(row["start_idx"] + 1), str(row["end_idx"] + 1)],
            "partial": bool(row["partial"]),
            "created_at": row["created_at"],
        }
        if include_text:
            out["markdown"] = row["markdown"]
        return out

    def list_summaries(self, doc_id: int, include_partial: bool = False) -> list[dict]:
        units = self.db.get_units(doc_id)
        rows = self.db.list_summaries(doc_id, include_partial=include_partial)
        return [self.summary_view(r, units) for r in rows]

    def delete_summary(self, summary_id: int) -> None:
        self.db.delete_summary(summary_id)

    # --- decks -----------------------------------------------------------

    def deck(self, doc_id: int) -> dict:
        doc = self.db.get_document(doc_id)
        cards = self.db.list_cards(doc_id)
        if not cards:
            raise RetenosError("This document has no cards to export yet.")
        key = doc["sha256"] or normalize(doc["path"] or doc["title"])
        return {
            "format": "retenos-deck",
            "version": 1,
            "id": hashlib.sha1(key.encode()).hexdigest()[:16],
            "title": doc["title"],
            "exported_at": utcnow(),
            "cards": [
                {
                    "type": c["type"],
                    "front": c["front"],
                    "back": c["back"],
                    "quote": c["quote"],
                    "source": c["source"],
                }
                for c in cards
            ],
        }

    def export_deck(self, doc_id: int, fmt: str = "html", output_path: str | None = None) -> dict:
        from retenos.export import export_deck

        deck = self.deck(doc_id)
        path = export_deck(deck, fmt, output_path, self.settings.exports_dir)
        return {"path": str(path), "format": fmt, "cards": len(deck["cards"])}

    def import_deck(self, path: str) -> dict:
        from retenos.export import load_deck

        deck = load_deck(Path(path).expanduser())
        from retenos.models import DocumentIndex

        doc_id = self.db.save_index(
            DocumentIndex("deck", deck["title"], []), path=None, sha256=None, size=None, mtime=None
        )
        rows = []
        for c in deck["cards"]:
            fsrs_json, due = scheduler.new_card_state()
            rows.append({**c, "unit_idx": None, "fsrs_json": fsrs_json, "due": due})
        ids, skipped = self.db.insert_cards(doc_id, rows)
        return {
            "doc_id": doc_id,
            "title": deck["title"],
            "imported": len(ids),
            "skipped_duplicates": skipped,
        }

    # --- conversion ------------------------------------------------------

    def convert(
        self,
        input_path: str,
        output_format: str,
        output_path: str | None = None,
        text: str | None = None,
        overwrite: bool = False,
    ) -> dict:
        from retenos.convert import convert

        result = convert(
            Path(input_path).expanduser(),
            output_format,
            Path(output_path).expanduser() if output_path else None,
            text=text,
            overwrite=overwrite,
        )
        return (
            {"path": str(result.path), "note": result.note}
            if result.note
            else {"path": str(result.path)}
        )
