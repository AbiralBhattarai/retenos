"""Deck export and import in shareable formats."""

from __future__ import annotations

import json
import re
from pathlib import Path

from retenos.errors import RetenosError, UnsupportedFormatError
from retenos.export.anki import write_apkg
from retenos.export.html_deck import DECK_SCRIPT_ID, write_html
from retenos.export.tabular import write_csv, write_json

FORMATS = {"html": write_html, "apkg": write_apkg, "csv": write_csv, "json": write_json}


def slugify(text: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9]+", "-", text).strip("-").lower()
    return slug[:60] or "deck"


def export_deck(deck: dict, fmt: str, output_path: str | None, exports_dir: Path) -> Path:
    fmt = fmt.lower().lstrip(".")
    if fmt not in FORMATS:
        raise UnsupportedFormatError(f"Format must be one of: {', '.join(FORMATS)}.")
    if output_path:
        path = Path(output_path).expanduser()
        if path.suffix.lower() != f".{fmt}":
            path = path.with_suffix(f".{fmt}")
    else:
        path = exports_dir / f"{slugify(deck['title'])}.{fmt}"
    path.parent.mkdir(parents=True, exist_ok=True)
    FORMATS[fmt](deck, path)
    return path


_EMBEDDED = re.compile(rf'<script[^>]*id="{DECK_SCRIPT_ID}"[^>]*>(.*?)</script>', re.S | re.I)


def load_deck(path: Path) -> dict:
    """Read a deck from a Retenos .json export or a shared .html deck."""
    if not path.is_file():
        raise RetenosError(f"File not found: {path}")
    raw = path.read_text(encoding="utf-8")
    if path.suffix.lower() in {".html", ".htm"}:
        match = _EMBEDDED.search(raw)
        if not match:
            raise RetenosError("This HTML file is not a Retenos deck.")
        raw = match.group(1)
    try:
        deck = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise RetenosError(f"Invalid deck file: {exc}") from exc
    if not isinstance(deck, dict) or deck.get("format") != "retenos-deck":
        raise RetenosError("Not a Retenos deck (missing format: retenos-deck).")
    cards = []
    for c in deck.get("cards") or []:
        front = str(c.get("front") or "").strip()
        if not front:
            continue
        ctype = "cloze" if c.get("type") == "cloze" else "basic"
        cards.append(
            {
                "type": ctype,
                "front": front,
                "back": str(c.get("back") or ""),
                "quote": str(c.get("quote") or ""),
                "source": str(c.get("source") or ""),
            }
        )
    return {"title": str(deck.get("title") or path.stem), "cards": cards}


__all__ = ["FORMATS", "export_deck", "load_deck"]
