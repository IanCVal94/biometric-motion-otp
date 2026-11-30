import sqlite3

import pytest

from biometric_otp.face_store import FaceStore, StoredFaceTemplate


def test_face_template_is_encrypted_and_identity_bound(tmp_path):
    database = tmp_path / "results.db"
    store = FaceStore(database)
    template = StoredFaceTemplate([0.1234, 0.5678], "test-model", 0.363, 3)
    store.save("P01", "computer", "a long passphrase", template)
    assert store.load("P01", "computer", "a long passphrase") == template
    with pytest.raises(ValueError, match="Incorrect passphrase"):
        store.load("P01", "computer", "wrong passphrase")
    with sqlite3.connect(database) as conn:
        ciphertext = conn.execute("SELECT ciphertext FROM face_templates").fetchone()[0]
        assert b"0.1234" not in ciphertext
        conn.execute("UPDATE face_templates SET participant_name='P02'")
    with pytest.raises(ValueError, match="damaged"):
        store.load("P02", "computer", "a long passphrase")
    store.close()


def test_face_events_do_not_expose_templates(tmp_path):
    store = FaceStore(tmp_path / "results.db")
    with pytest.raises(ValueError, match="No face enrollment"):
        store.load("P01", "mobile", "a long passphrase")
    store.record_event("P01", "mobile", "verify", None, 0.5, 0.363, True, 4.0, "test-model")
    assert store.recent_events()[0][1:] == ("P01", "mobile", "verify", None, 0.5, 0.363, 1)
    store.close()
