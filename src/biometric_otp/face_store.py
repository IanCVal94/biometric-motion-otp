"""Encrypted face templates and locally stored face experiment outcomes."""
from __future__ import annotations

import json
import math
import os
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from .motion_store import _associated_data, _key
from .results_store import DEFAULT_DB_PATH, utc_now_iso


@dataclass(frozen=True)
class StoredFaceTemplate:
    embedding: list[float]
    model_id: str
    threshold: float
    samples: int


def _validate(template: StoredFaceTemplate) -> None:
    if (not template.embedding or not all(isinstance(x, (int, float)) and math.isfinite(x)
                                          for x in template.embedding)
            or not any(template.embedding) or not template.model_id
            or not math.isfinite(template.threshold) or not -1 <= template.threshold <= 1
            or not isinstance(template.samples, int) or template.samples < 3):
        raise ValueError("Invalid face template.")


class FaceStore:
    def __init__(self, db_path: Path | str = DEFAULT_DB_PATH) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self.db_path)
        self._conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS face_templates (
                participant_name TEXT NOT NULL,
                mode TEXT NOT NULL,
                salt BLOB NOT NULL,
                nonce BLOB NOT NULL,
                ciphertext BLOB NOT NULL,
                created_at TEXT NOT NULL,
                PRIMARY KEY (participant_name, mode)
            );
            CREATE TABLE IF NOT EXISTS face_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                participant_name TEXT NOT NULL,
                timestamp TEXT NOT NULL,
                mode TEXT NOT NULL,
                event TEXT NOT NULL,
                otp_match INTEGER NOT NULL,
                motion_match INTEGER,
                face_similarity REAL,
                threshold REAL,
                face_match INTEGER,
                duration_seconds REAL NOT NULL,
                model_id TEXT NOT NULL
            );
            """
        )
        self._conn.commit()

    def exists(self, participant: str, mode: str) -> bool:
        return self._conn.execute(
            "SELECT 1 FROM face_templates WHERE participant_name = ? AND mode = ?",
            (participant, mode),
        ).fetchone() is not None

    def save(self, participant: str, mode: str, passphrase: str,
             template: StoredFaceTemplate) -> None:
        if not participant or not mode:
            raise ValueError("Participant and mode are required.")
        _validate(template)
        payload = json.dumps({
            "version": 1, "embedding": template.embedding, "model_id": template.model_id,
            "threshold": template.threshold, "samples": template.samples,
        }, allow_nan=False).encode("utf-8")
        salt, nonce = os.urandom(16), os.urandom(12)
        encrypted = AESGCM(_key(passphrase, salt)).encrypt(
            nonce, payload, _associated_data(participant, "face:" + mode)
        )
        with self._conn:
            self._conn.execute(
                "INSERT OR REPLACE INTO face_templates "
                "(participant_name, mode, salt, nonce, ciphertext, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (participant, mode, salt, nonce, encrypted, utc_now_iso()),
            )

    def load(self, participant: str, mode: str, passphrase: str) -> StoredFaceTemplate:
        row = self._conn.execute(
            "SELECT salt, nonce, ciphertext FROM face_templates "
            "WHERE participant_name = ? AND mode = ?", (participant, mode)
        ).fetchone()
        if row is None:
            raise ValueError("No face enrollment exists for this participant and mode.")
        salt, nonce, ciphertext = row
        try:
            payload = json.loads(AESGCM(_key(passphrase, salt)).decrypt(
                nonce, ciphertext, _associated_data(participant, "face:" + mode)
            ))
        except InvalidTag as exc:
            raise ValueError("Incorrect passphrase or damaged face template.") from exc
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError("Invalid face template data.") from exc
        try:
            if payload["version"] != 1:
                raise ValueError("Unsupported face template version.")
            template = StoredFaceTemplate(payload["embedding"], payload["model_id"],
                                          payload["threshold"], payload["samples"])
            _validate(template)
            return template
        except (KeyError, TypeError) as exc:
            raise ValueError("Invalid face template data.") from exc

    def record_event(self, participant: str, mode: str, event: str,
                     motion_match: Optional[bool], face_similarity: Optional[float],
                     threshold: Optional[float], face_match: Optional[bool],
                     duration_seconds: float, model_id: str) -> None:
        with self._conn:
            self._conn.execute(
                "INSERT INTO face_events (participant_name, timestamp, mode, event, "
                "otp_match, motion_match, face_similarity, threshold, face_match, "
                "duration_seconds, model_id) VALUES (?, ?, ?, ?, 1, ?, ?, ?, ?, ?, ?)",
                (participant, utc_now_iso(), mode, event, motion_match, face_similarity,
                 threshold, face_match, duration_seconds, model_id),
            )

    def recent_events(self, limit: int = 100) -> list[tuple]:
        return self._conn.execute(
            "SELECT timestamp, participant_name, mode, event, motion_match, "
            "face_similarity, threshold, face_match FROM face_events ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()

    def close(self) -> None:
        self._conn.close()
