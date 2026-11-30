"""Local encrypted motion templates and plaintext research event metadata."""
from __future__ import annotations

import hashlib
import json
import math
import os
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from .results_store import DEFAULT_DB_PATH, utc_now_iso
from .security import HashedOtp


@dataclass(frozen=True)
class StoredMotionTemplate:
    embedding: list[float]
    otp: HashedOtp
    threshold: float
    samples: int


def _key(passphrase: str, salt: bytes) -> bytes:
    if len(passphrase) < 8:
        raise ValueError("The template passphrase must be at least 8 characters.")
    return hashlib.scrypt(passphrase.encode("utf-8"), salt=salt, n=2**14, r=8, p=1, dklen=32)


def _associated_data(participant: str, mode: str) -> bytes:
    return json.dumps([participant, mode], ensure_ascii=True).encode("ascii")


class MotionStore:
    """Keep encrypted templates separate from unencrypted result metadata."""

    def __init__(self, db_path: Path | str = DEFAULT_DB_PATH) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self.db_path)
        self._conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS motion_templates (
                participant_name TEXT NOT NULL,
                mode TEXT NOT NULL,
                salt BLOB NOT NULL,
                nonce BLOB NOT NULL,
                ciphertext BLOB NOT NULL,
                created_at TEXT NOT NULL,
                PRIMARY KEY (participant_name, mode)
            );
            CREATE TABLE IF NOT EXISTS motion_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                participant_name TEXT NOT NULL,
                timestamp TEXT NOT NULL,
                mode TEXT NOT NULL,
                event TEXT NOT NULL,
                otp_match INTEGER,
                motion_distance REAL,
                threshold REAL,
                motion_match INTEGER,
                duration_seconds REAL NOT NULL
            );
            """
        )
        self._conn.commit()

    def exists(self, participant: str, mode: str) -> bool:
        return self._conn.execute(
            "SELECT 1 FROM motion_templates WHERE participant_name = ? AND mode = ?",
            (participant, mode),
        ).fetchone() is not None

    def save(self, participant: str, mode: str, passphrase: str,
             template: StoredMotionTemplate) -> None:
        if not participant or not mode:
            raise ValueError("Participant and mode are required.")
        if (not template.embedding or not all(math.isfinite(x) for x in template.embedding)
                or not math.isfinite(template.threshold) or template.threshold <= 0
                or template.samples < 3):
            raise ValueError("Invalid motion template.")
        payload = json.dumps({
            "version": 1,
            "embedding": template.embedding,
            "otp": template.otp.to_hex(),
            "threshold": template.threshold,
            "samples": template.samples,
        }, allow_nan=False).encode("utf-8")
        salt, nonce = os.urandom(16), os.urandom(12)
        ciphertext = AESGCM(_key(passphrase, salt)).encrypt(
            nonce, payload, _associated_data(participant, mode)
        )
        with self._conn:
            self._conn.execute(
                "INSERT OR REPLACE INTO motion_templates "
                "(participant_name, mode, salt, nonce, ciphertext, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (participant, mode, salt, nonce, ciphertext, utc_now_iso()),
            )

    def load(self, participant: str, mode: str, passphrase: str) -> StoredMotionTemplate:
        row = self._conn.execute(
            "SELECT salt, nonce, ciphertext FROM motion_templates "
            "WHERE participant_name = ? AND mode = ?", (participant, mode)
        ).fetchone()
        if row is None:
            raise ValueError("No motion enrollment exists for this participant and mode.")
        salt, nonce, ciphertext = row
        try:
            plaintext = AESGCM(_key(passphrase, salt)).decrypt(
                nonce, ciphertext, _associated_data(participant, mode)
            )
        except InvalidTag as exc:
            raise ValueError("Incorrect passphrase or damaged motion template.") from exc
        try:
            payload = json.loads(plaintext)
            if payload["version"] != 1:
                raise ValueError("Unsupported motion template version.")
            embedding = payload["embedding"]
            threshold = payload["threshold"]
            samples = payload["samples"]
            if (not isinstance(embedding, list) or not embedding
                    or not all(isinstance(x, (int, float)) and math.isfinite(x) for x in embedding)
                    or not isinstance(threshold, (int, float)) or not math.isfinite(threshold)
                    or threshold <= 0 or not isinstance(samples, int) or samples < 3):
                raise ValueError("Invalid motion template.")
            otp = HashedOtp.from_hex(payload["otp"])
            if len(otp.salt) != 16 or len(otp.digest) != 32:
                raise ValueError("Invalid motion template OTP hash.")
            return StoredMotionTemplate(embedding, otp, threshold, samples)
        except (KeyError, TypeError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError("Invalid motion template data.") from exc

    def record_event(self, participant: str, mode: str, event: str,
                     otp_match: Optional[bool], motion_distance: Optional[float],
                     threshold: Optional[float], motion_match: Optional[bool],
                     duration_seconds: float) -> None:
        with self._conn:
            self._conn.execute(
                "INSERT INTO motion_events (participant_name, timestamp, mode, event, "
                "otp_match, motion_distance, threshold, motion_match, duration_seconds) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (participant, utc_now_iso(), mode, event, otp_match, motion_distance,
                 threshold, motion_match, duration_seconds),
            )

    def close(self) -> None:
        self._conn.close()
