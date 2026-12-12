"""SQLite storage. One connection per operation, so it is safe across threads."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from retenos.errors import NotFoundError
from retenos.models import DocumentIndex, TocEntry, UnitContent, UnitInfo

SCHEMA_VERSION = 1

SCHEMA = """
CREATE TABLE IF NOT EXISTS documents (
    id            INTEGER PRIMARY KEY,
    title         TEXT NOT NULL,
    kind          TEXT NOT NULL,
    path          TEXT,
    sha256        TEXT,
    size          INTEGER,
    mtime         REAL,
    unit_count    INTEGER NOT NULL DEFAULT 0,
    toc_json      TEXT NOT NULL DEFAULT '[]',
    progress_idx  INTEGER,
    progress_at   TEXT,
    created_at    TEXT NOT NULL,
    updated_at    TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS documents_sha ON documents(sha256);

CREATE TABLE IF NOT EXISTS units (
    doc_id     INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    idx        INTEGER NOT NULL,
    label      TEXT NOT NULL,
    title      TEXT NOT NULL DEFAULT '',
    text       TEXT,
    is_image   INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (doc_id, idx)
);

CREATE TABLE IF NOT EXISTS cards (
    id          INTEGER PRIMARY KEY,
    doc_id      INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    type        TEXT NOT NULL DEFAULT 'basic',
    front       TEXT NOT NULL,
    front_norm  TEXT NOT NULL,
    back        TEXT NOT NULL DEFAULT '',
    quote       TEXT NOT NULL DEFAULT '',
    unit_idx    INTEGER,
    source      TEXT NOT NULL DEFAULT '',
    fsrs_json   TEXT NOT NULL,
    due         TEXT NOT NULL,
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL,
    UNIQUE (doc_id, front_norm)
);
CREATE INDEX IF NOT EXISTS cards_due ON cards(doc_id, due);

CREATE TABLE IF NOT EXISTS reviews (
    id           INTEGER PRIMARY KEY,
    card_id      INTEGER NOT NULL REFERENCES cards(id) ON DELETE CASCADE,
    rating       INTEGER NOT NULL,
    reviewed_at  TEXT NOT NULL,
    log_json     TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS summaries (
    id          INTEGER PRIMARY KEY,
    doc_id      INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    start_idx   INTEGER NOT NULL,
    end_idx     INTEGER NOT NULL,
    title       TEXT NOT NULL,
    markdown    TEXT NOT NULL,
    partial     INTEGER NOT NULL DEFAULT 0,
    created_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS summaries_doc ON summaries(doc_id, start_idx, end_idx);
"""


def iso(dt: datetime) -> str:
    """Fixed-width UTC timestamp, so string comparison matches time order."""
    return dt.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.%f+00:00")


def utcnow() -> str:
    return iso(datetime.now(UTC))


def normalize(text: str) -> str:
    return " ".join(text.lower().split())


class Database:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as conn:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.executescript(SCHEMA)
            conn.execute(f"PRAGMA user_version={SCHEMA_VERSION}")

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.path, timeout=15)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    # --- documents -------------------------------------------------------

    def find_document(self, *, path: str | None = None, sha256: str | None = None) -> dict | None:
        with self.connect() as conn:
            if path is not None:
                row = conn.execute("SELECT * FROM documents WHERE path = ?", (path,)).fetchone()
                if row:
                    return dict(row)
            if sha256 is not None:
                row = conn.execute("SELECT * FROM documents WHERE sha256 = ?", (sha256,)).fetchone()
                if row:
                    return dict(row)
        return None

    def get_document(self, doc_id: int) -> dict:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM documents WHERE id = ?", (doc_id,)).fetchone()
        if row is None:
            raise NotFoundError(f"No document with id {doc_id}. Call list_documents to see ids.")
        return dict(row)

    def list_documents(self) -> list[dict]:
        now = utcnow()
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT d.*,
                  (SELECT COUNT(*) FROM cards c WHERE c.doc_id = d.id) AS card_count,
                  (SELECT COUNT(*) FROM cards c WHERE c.doc_id = d.id AND c.due <= ?) AS due_count,
                  (SELECT COUNT(*) FROM summaries s WHERE s.doc_id = d.id AND s.partial = 0)
                    AS summary_count
                FROM documents d ORDER BY d.updated_at DESC
                """,
                (now,),
            ).fetchall()
        return [dict(r) for r in rows]

    def save_index(
        self,
        index: DocumentIndex,
        *,
        path: str | None,
        sha256: str | None,
        size: int | None,
        mtime: float | None,
        doc_id: int | None = None,
    ) -> int:
        """Insert a document, or replace the units of an existing one."""
        now = utcnow()
        toc = json.dumps([e.__dict__ for e in index.toc])
        with self.connect() as conn:
            if doc_id is None:
                cur = conn.execute(
                    """INSERT INTO documents
                       (title, kind, path, sha256, size, mtime, unit_count, toc_json,
                        created_at, updated_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        index.title,
                        index.kind,
                        path,
                        sha256,
                        size,
                        mtime,
                        len(index.units),
                        toc,
                        now,
                        now,
                    ),
                )
                doc_id = int(cur.lastrowid)
            else:
                conn.execute(
                    """UPDATE documents SET title=?, kind=?, path=?, sha256=?, size=?, mtime=?,
                       unit_count=?, toc_json=?, updated_at=? WHERE id=?""",
                    (
                        index.title,
                        index.kind,
                        path,
                        sha256,
                        size,
                        mtime,
                        len(index.units),
                        toc,
                        now,
                        doc_id,
                    ),
                )
                conn.execute("DELETE FROM units WHERE doc_id = ?", (doc_id,))
            conn.executemany(
                "INSERT INTO units (doc_id, idx, label, title) VALUES (?, ?, ?, ?)",
                [(doc_id, u.index, u.label, u.title) for u in index.units],
            )
        return doc_id

    def update_location(self, doc_id: int, *, path: str, size: int, mtime: float) -> None:
        with self.connect() as conn:
            conn.execute(
                "UPDATE documents SET path=?, size=?, mtime=?, updated_at=? WHERE id=?",
                (path, size, mtime, utcnow(), doc_id),
            )

    def set_progress(self, doc_id: int, idx: int) -> None:
        now = utcnow()
        with self.connect() as conn:
            conn.execute(
                "UPDATE documents SET progress_idx=?, progress_at=?, updated_at=? WHERE id=?",
                (idx, now, now, doc_id),
            )

    def delete_document(self, doc_id: int) -> None:
        with self.connect() as conn:
            conn.execute("DELETE FROM documents WHERE id = ?", (doc_id,))

    # --- units -----------------------------------------------------------

    def get_units(self, doc_id: int) -> list[dict]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT idx, label, title, text IS NOT NULL AS extracted, is_image "
                "FROM units WHERE doc_id = ? ORDER BY idx",
                (doc_id,),
            ).fetchall()
        return [dict(r) for r in rows]

    def get_unit_texts(self, doc_id: int, start: int, end: int) -> dict[int, dict]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT idx, label, title, text, is_image FROM units "
                "WHERE doc_id = ? AND idx BETWEEN ? AND ? ORDER BY idx",
                (doc_id, start, end),
            ).fetchall()
        return {r["idx"]: dict(r) for r in rows}

    def cache_units(self, doc_id: int, contents: dict[int, UnitContent]) -> None:
        with self.connect() as conn:
            conn.executemany(
                "UPDATE units SET text=?, is_image=? WHERE doc_id=? AND idx=?",
                [(c.text, int(c.is_image), doc_id, i) for i, c in contents.items()],
            )

    # --- cards -----------------------------------------------------------

    def insert_cards(self, doc_id: int, cards: Sequence[dict[str, Any]]) -> tuple[list[int], int]:
        """Insert cards, skipping ones whose front already exists. Returns (ids, skipped)."""
        now = utcnow()
        ids: list[int] = []
        skipped = 0
        with self.connect() as conn:
            for c in cards:
                cur = conn.execute(
                    """INSERT OR IGNORE INTO cards
                       (doc_id, type, front, front_norm, back, quote, unit_idx, source,
                        fsrs_json, due, created_at, updated_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        doc_id,
                        c["type"],
                        c["front"],
                        normalize(c["front"]),
                        c.get("back", ""),
                        c.get("quote", ""),
                        c.get("unit_idx"),
                        c.get("source", ""),
                        c["fsrs_json"],
                        c["due"],
                        now,
                        now,
                    ),
                )
                if cur.rowcount:
                    ids.append(int(cur.lastrowid))
                else:
                    skipped += 1
        return ids, skipped

    def get_card(self, card_id: int) -> dict:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM cards WHERE id = ?", (card_id,)).fetchone()
        if row is None:
            raise NotFoundError(f"No card with id {card_id}.")
        return dict(row)

    def list_cards(
        self, doc_id: int | None = None, *, due_before: str | None = None, limit: int | None = None
    ) -> list[dict]:
        sql = "SELECT * FROM cards WHERE 1=1"
        args: list[Any] = []
        if doc_id is not None:
            sql += " AND doc_id = ?"
            args.append(doc_id)
        if due_before is not None:
            sql += " AND due <= ?"
            args.append(due_before)
            sql += " ORDER BY due"
        else:
            sql += " ORDER BY id"
        if limit is not None:
            sql += " LIMIT ?"
            args.append(limit)
        with self.connect() as conn:
            return [dict(r) for r in conn.execute(sql, args).fetchall()]

    def update_card(self, card_id: int, **fields: Any) -> None:
        if "front" in fields:
            fields["front_norm"] = normalize(fields["front"])
        fields["updated_at"] = utcnow()
        cols = ", ".join(f"{k} = ?" for k in fields)
        with self.connect() as conn:
            cur = conn.execute(f"UPDATE cards SET {cols} WHERE id = ?", [*fields.values(), card_id])
        if cur.rowcount == 0:
            raise NotFoundError(f"No card with id {card_id}.")

    def delete_card(self, card_id: int) -> None:
        with self.connect() as conn:
            conn.execute("DELETE FROM cards WHERE id = ?", (card_id,))

    def record_review(
        self, card_id: int, *, rating: int, fsrs_json: str, due: str, log_json: str
    ) -> None:
        now = utcnow()
        with self.connect() as conn:
            conn.execute(
                "UPDATE cards SET fsrs_json=?, due=?, updated_at=? WHERE id=?",
                (fsrs_json, due, now, card_id),
            )
            conn.execute(
                "INSERT INTO reviews (card_id, rating, reviewed_at, log_json) VALUES (?, ?, ?, ?)",
                (card_id, rating, now, log_json),
            )

    # --- summaries -------------------------------------------------------

    def insert_summary(
        self, doc_id: int, start: int, end: int, title: str, markdown: str, partial: bool
    ) -> int:
        with self.connect() as conn:
            cur = conn.execute(
                """INSERT INTO summaries (doc_id, start_idx, end_idx, title, markdown, partial,
                   created_at) VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (doc_id, start, end, title, markdown, int(partial), utcnow()),
            )
        return int(cur.lastrowid)

    def list_summaries(
        self,
        doc_id: int | None = None,
        *,
        start: int | None = None,
        end: int | None = None,
        include_partial: bool = True,
    ) -> list[dict]:
        sql = "SELECT * FROM summaries WHERE 1=1"
        args: list[Any] = []
        if doc_id is not None:
            sql += " AND doc_id = ?"
            args.append(doc_id)
        if start is not None and end is not None:
            sql += " AND start_idx <= ? AND end_idx >= ?"
            args += [end, start]
        if not include_partial:
            sql += " AND partial = 0"
        sql += " ORDER BY start_idx, end_idx DESC, id DESC"
        with self.connect() as conn:
            return [dict(r) for r in conn.execute(sql, args).fetchall()]

    def delete_summary(self, summary_id: int) -> None:
        with self.connect() as conn:
            conn.execute("DELETE FROM summaries WHERE id = ?", (summary_id,))


def toc_from_json(raw: str) -> list[TocEntry]:
    return [TocEntry(**e) for e in json.loads(raw or "[]")]


def units_from_rows(rows: list[dict]) -> list[UnitInfo]:
    return [UnitInfo(index=r["idx"], label=r["label"], title=r["title"]) for r in rows]
