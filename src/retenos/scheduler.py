"""Spaced-repetition scheduling with FSRS."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime

from fsrs import Card, Rating, Scheduler

from retenos.db import iso
from retenos.errors import RetenosError

GRADES: dict[str, Rating] = {
    "again": Rating.Again,
    "hard": Rating.Hard,
    "good": Rating.Good,
    "easy": Rating.Easy,
}

_scheduler = Scheduler()


@dataclass(frozen=True)
class Review:
    rating: int
    fsrs_json: str
    due: str
    log_json: str


def parse_grade(grade: str | int) -> Rating:
    if isinstance(grade, int) or str(grade).isdigit():
        value = int(grade)
        if 1 <= value <= 4:
            return Rating(value)
    elif (key := str(grade).strip().lower()) in GRADES:
        return GRADES[key]
    raise RetenosError("Grade must be one of: again, hard, good, easy (or 1-4).")


def new_card_state() -> tuple[str, str]:
    """Return (fsrs_json, due) for a card that has never been reviewed."""
    card = Card()
    return json.dumps(card.to_dict()), iso(card.due)


def review(fsrs_json: str, grade: str | int, now: datetime | None = None) -> Review:
    rating = parse_grade(grade)
    card = Card.from_dict(json.loads(fsrs_json))
    card, log = _scheduler.review_card(card, rating, now or datetime.now(UTC))
    return Review(
        rating=int(rating),
        fsrs_json=json.dumps(card.to_dict()),
        due=iso(card.due),
        log_json=json.dumps(log.to_dict()),
    )


def difficulty(fsrs_json: str) -> float | None:
    """FSRS difficulty from 1 (easiest) to 10 (hardest); None before the first review."""
    value = json.loads(fsrs_json).get("difficulty")
    return round(float(value), 2) if value is not None else None


def difficulty_label(value: float | None) -> str:
    if value is None:
        return "new"
    if value < 4:
        return "easy"
    if value < 7:
        return "medium"
    return "hard"
