import sqlite3

import pytest

from biometric_otp.motion_store import MotionStore, StoredMotionTemplate
from biometric_otp.security import hash_otp


def test_encrypted_template_round_trip_and_wrong_passphrase(tmp_path):
    path = tmp_path / "results.db"
    store = MotionStore(path)
    template = StoredMotionTemplate([0.1234, 0.5678], hash_otp("202512"), 0.12, 3)
    store.save("P01", "computer", "a long passphrase", template)
    assert store.exists("P01", "computer")
    assert store.load("P01", "computer", "a long passphrase") == template
    with pytest.raises(ValueError, match="Incorrect passphrase"):
        store.load("P01", "computer", "wrong passphrase")
    with sqlite3.connect(path) as conn:
        ciphertext = conn.execute("SELECT ciphertext FROM motion_templates").fetchone()[0]
        assert b"0.1234" not in ciphertext
        assert b"202512" not in ciphertext
    store.close()


def test_template_cannot_be_moved_to_another_identity(tmp_path):
    store = MotionStore(tmp_path / "results.db")
    store.save("P01", "mobile", "a long passphrase",
               StoredMotionTemplate([0.1], hash_otp("123450"), 0.1, 3))
    store._conn.execute("UPDATE motion_templates SET participant_name = 'P02'")
    store._conn.commit()
    with pytest.raises(ValueError, match="damaged"):
        store.load("P02", "mobile", "a long passphrase")
    store.close()


def test_event_metadata_and_missing_template(tmp_path):
    store = MotionStore(tmp_path / "results.db")
    with pytest.raises(ValueError, match="No motion enrollment"):
        store.load("P01", "computer", "a long passphrase")
    store.record_event("P01", "computer", "verify", True, 0.12, 0.2, True, 12.5)
    row = store._conn.execute(
        "SELECT event, otp_match, motion_distance, threshold, motion_match, duration_seconds "
        "FROM motion_events"
    ).fetchone()
    assert row == ("verify", 1, 0.12, 0.2, 1, 12.5)
    store.close()
