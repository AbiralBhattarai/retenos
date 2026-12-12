"""Anki .apkg export with basic and cloze note types."""

from __future__ import annotations

import html
import zlib
from pathlib import Path

import genanki


def _stable_id(text: str) -> int:
    # Anki ids must be stable across exports so re-importing updates the same deck.
    return 1_000_000_000 + zlib.crc32(text.encode()) % 1_000_000_000


def _html(text: str) -> str:
    return html.escape(text).replace("\n", "<br>")


_CSS = (
    ".card { font-family: system-ui, sans-serif; font-size: 20px; line-height: 1.5; } "
    ".source { font-size: 13px; opacity: .6; margin-top: 1em; }"
)

BASIC = genanki.Model(
    _stable_id("retenos-basic"),
    "Retenos Basic",
    fields=[{"name": "Front"}, {"name": "Back"}, {"name": "Source"}],
    templates=[
        {
            "name": "Card 1",
            "qfmt": "{{Front}}",
            "afmt": '{{FrontSide}}<hr id="answer">{{Back}}<div class="source">{{Source}}</div>',
        }
    ],
    css=_CSS,
)

CLOZE = genanki.Model(
    _stable_id("retenos-cloze"),
    "Retenos Cloze",
    fields=[{"name": "Text"}, {"name": "Back Extra"}, {"name": "Source"}],
    templates=[
        {
            "name": "Cloze",
            "qfmt": "{{cloze:Text}}",
            "afmt": '{{cloze:Text}}<br>{{Back Extra}}<div class="source">{{Source}}</div>',
        }
    ],
    css=_CSS,
    model_type=genanki.Model.CLOZE,
)


def write_apkg(deck: dict, path: Path) -> None:
    anki_deck = genanki.Deck(_stable_id(f"retenos-deck-{deck['id']}"), deck["title"])
    for c in deck["cards"]:
        source = _html(c["source"] + (f' — "{c["quote"]}"' if c["quote"] else ""))
        if c["type"] == "cloze":
            note = genanki.Note(model=CLOZE, fields=[_html(c["front"]), _html(c["back"]), source])
        else:
            note = genanki.Note(model=BASIC, fields=[_html(c["front"]), _html(c["back"]), source])
        anki_deck.add_note(note)
    genanki.Package(anki_deck).write_to_file(str(path))
