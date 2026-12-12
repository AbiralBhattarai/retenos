"""A single self-contained HTML file a friend can open offline to study a deck."""

from __future__ import annotations

import html
import json
from importlib.resources import files
from pathlib import Path

DECK_SCRIPT_ID = "retenos-deck"
_PLACEHOLDER = "/*__RETENOS_DECK__*/"


def render_html(deck: dict) -> str:
    template = files("retenos.export").joinpath("templates/deck.html").read_text(encoding="utf-8")
    payload = json.dumps(deck, ensure_ascii=False)
    # Keep the JSON from closing the <script> tag early; both escapes are valid JSON.
    payload = payload.replace("</", r"<\/").replace("<!--", r"<\u0021--")
    return template.replace(_PLACEHOLDER, payload).replace(
        "__RETENOS_TITLE__", html.escape(deck["title"])
    )


def write_html(deck: dict, path: Path) -> None:
    path.write_text(render_html(deck), encoding="utf-8")
