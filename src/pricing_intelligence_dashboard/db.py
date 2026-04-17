"""SQLite storage for competitor pricing snapshots."""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Iterator, Optional

from .models import ExtractedPricing, Snapshot


SCHEMA = """
CREATE TABLE IF NOT EXISTS snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    competitor TEXT NOT NULL,
    captured_at TEXT NOT NULL,
    source_urls TEXT NOT NULL,
    pricing_json TEXT NOT NULL,
    raw_hash TEXT NOT NULL,
    UNIQUE(competitor, raw_hash)
);
CREATE INDEX IF NOT EXISTS idx_snapshots_competitor_time
    ON snapshots(competitor, captured_at DESC);

CREATE TABLE IF NOT EXISTS runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    competitors_attempted INTEGER DEFAULT 0,
    competitors_succeeded INTEGER DEFAULT 0,
    report_path TEXT
);
"""


class SnapshotStore:
    def __init__(self, db_path: Path):
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.executescript(SCHEMA)

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def save_snapshot(self, snap: Snapshot) -> bool:
        """Insert snapshot. Returns True if new, False if duplicate (same hash)."""
        with self._connect() as conn:
            try:
                conn.execute(
                    """
                    INSERT INTO snapshots
                        (competitor, captured_at, source_urls, pricing_json, raw_hash)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        snap.competitor,
                        snap.captured_at.isoformat(),
                        json.dumps(snap.source_urls),
                        snap.pricing.model_dump_json(),
                        snap.raw_hash,
                    ),
                )
                return True
            except sqlite3.IntegrityError:
                return False

    def latest_snapshot(self, competitor: str) -> Optional[Snapshot]:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT competitor, captured_at, source_urls, pricing_json, raw_hash
                FROM snapshots WHERE competitor = ?
                ORDER BY captured_at DESC LIMIT 1
                """,
                (competitor,),
            ).fetchone()
        return self._row_to_snapshot(row) if row else None

    def previous_snapshot(self, competitor: str, before: datetime) -> Optional[Snapshot]:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT competitor, captured_at, source_urls, pricing_json, raw_hash
                FROM snapshots WHERE competitor = ? AND captured_at < ?
                ORDER BY captured_at DESC LIMIT 1
                """,
                (competitor, before.isoformat()),
            ).fetchone()
        return self._row_to_snapshot(row) if row else None

    def start_run(self) -> int:
        with self._connect() as conn:
            cur = conn.execute(
                "INSERT INTO runs (started_at) VALUES (?)",
                (datetime.utcnow().isoformat(),),
            )
            return cur.lastrowid

    def finish_run(
        self,
        run_id: int,
        attempted: int,
        succeeded: int,
        report_path: str | None,
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE runs
                SET finished_at = ?, competitors_attempted = ?,
                    competitors_succeeded = ?, report_path = ?
                WHERE id = ?
                """,
                (
                    datetime.utcnow().isoformat(),
                    attempted,
                    succeeded,
                    report_path,
                    run_id,
                ),
            )

    @staticmethod
    def _row_to_snapshot(row: sqlite3.Row) -> Snapshot:
        return Snapshot(
            competitor=row["competitor"],
            captured_at=datetime.fromisoformat(row["captured_at"]),
            source_urls=json.loads(row["source_urls"]),
            pricing=ExtractedPricing.model_validate_json(row["pricing_json"]),
            raw_hash=row["raw_hash"],
        )
