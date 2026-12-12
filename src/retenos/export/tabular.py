"""CSV and JSON deck exports."""

from __future__ import annotations

import csv
import json
from pathlib import Path


def write_json(deck: dict, path: Path) -> None:
    path.write_text(json.dumps(deck, ensure_ascii=False, indent=2), encoding="utf-8")


def write_csv(deck: dict, path: Path) -> None:
    with path.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow(["type", "front", "back", "source", "quote"])
        for c in deck["cards"]:
            writer.writerow([c["type"], c["front"], c["back"], c["source"], c["quote"]])
