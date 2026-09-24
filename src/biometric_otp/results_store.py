"""Local SQLite storage for demo/test results, keyed by participant name.

Lets a facilitator running a live demo tell whether someone is a brand-new
tester or has run the test before, and keep simple aggregate stats
(sessions, success rate) to show the group. Data stays local to the
machine running the demo (see .gitignore for `data/`) and no raw OTP
values are ever stored, only outcomes and timings.
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional

DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent.parent / "data" / "results.db"


@dataclass(frozen=True)
class ParticipantStats:
    name: str
    first_seen: str
    last_seen: str
    total_sessions: int
    successful_sessions: int


@dataclass(frozen=True)
class SessionRecord:
    participant_name: str
    timestamp: str
    mode: str
    success: bool
    duration_seconds: float
    digits_entered: int
    attempt_number: int


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


class ResultsStore:
    """Thin, parameterized-query wrapper around a local SQLite file.

    All queries use `?` placeholders (never string-formatted SQL), including
    the free-text participant name, to avoid SQL injection.
    """

    def __init__(self, db_path: Path | str = DEFAULT_DB_PATH) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self.db_path)
        self._conn.execute("PRAGMA foreign_keys = ON")
        self._init_schema()

    def _init_schema(self) -> None:
        self._conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS participants (
                name TEXT PRIMARY KEY,
                first_seen TEXT NOT NULL,
                last_seen TEXT NOT NULL,
                total_sessions INTEGER NOT NULL DEFAULT 0,
                successful_sessions INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                participant_name TEXT NOT NULL REFERENCES participants(name),
                timestamp TEXT NOT NULL,
                mode TEXT NOT NULL,
                success INTEGER NOT NULL,
                duration_seconds REAL NOT NULL,
                digits_entered INTEGER NOT NULL,
                attempt_number INTEGER NOT NULL
            );
            """
        )
        self._conn.commit()

    def lookup_participant(self, name: str) -> Optional[ParticipantStats]:
        row = self._conn.execute(
            "SELECT name, first_seen, last_seen, total_sessions, successful_sessions "
            "FROM participants WHERE name = ?",
            (name,),
        ).fetchone()
        return ParticipantStats(*row) if row else None

    def record_session(self, record: SessionRecord) -> ParticipantStats:
        if self.lookup_participant(record.participant_name) is None:
            self._conn.execute(
                "INSERT INTO participants (name, first_seen, last_seen, total_sessions, "
                "successful_sessions) VALUES (?, ?, ?, 0, 0)",
                (record.participant_name, record.timestamp, record.timestamp),
            )

        self._conn.execute(
            "UPDATE participants SET last_seen = ?, total_sessions = total_sessions + 1, "
            "successful_sessions = successful_sessions + ? WHERE name = ?",
            (record.timestamp, 1 if record.success else 0, record.participant_name),
        )
        self._conn.execute(
            "INSERT INTO sessions (participant_name, timestamp, mode, success, "
            "duration_seconds, digits_entered, attempt_number) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                record.participant_name,
                record.timestamp,
                record.mode,
                int(record.success),
                record.duration_seconds,
                record.digits_entered,
                record.attempt_number,
            ),
        )
        self._conn.commit()

        stats = self.lookup_participant(record.participant_name)
        assert stats is not None
        return stats

    def recent_sessions(self, name: str, limit: int = 10) -> List[SessionRecord]:
        rows = self._conn.execute(
            "SELECT participant_name, timestamp, mode, success, duration_seconds, "
            "digits_entered, attempt_number FROM sessions WHERE participant_name = ? "
            "ORDER BY id DESC LIMIT ?",
            (name, limit),
        ).fetchall()
        return [SessionRecord(r[0], r[1], r[2], bool(r[3]), r[4], r[5], r[6]) for r in rows]

    def all_participants(self) -> List[ParticipantStats]:
        rows = self._conn.execute(
            "SELECT name, first_seen, last_seen, total_sessions, successful_sessions "
            "FROM participants ORDER BY last_seen DESC"
        ).fetchall()
        return [ParticipantStats(*r) for r in rows]

    def close(self) -> None:
        self._conn.close()

    def __enter__(self) -> "ResultsStore":
        return self

    def __exit__(self, *exc_info) -> None:
        self.close()
