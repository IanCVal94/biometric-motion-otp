import tempfile
from pathlib import Path

from biometric_otp.results_store import ResultsStore, SessionRecord


def _record(name: str, success: bool, timestamp: str, attempt: int = 1) -> SessionRecord:
    return SessionRecord(
        participant_name=name,
        timestamp=timestamp,
        mode="computer",
        success=success,
        duration_seconds=12.3,
        digits_entered=6,
        attempt_number=attempt,
    )


def _temp_store() -> ResultsStore:
    tmp_dir = Path(tempfile.mkdtemp())
    return ResultsStore(db_path=tmp_dir / "results.db")


def test_new_participant_lookup_returns_none():
    store = _temp_store()
    assert store.lookup_participant("Alex") is None
    store.close()


def test_record_session_creates_participant_and_updates_stats():
    store = _temp_store()
    stats = store.record_session(_record("Alex", True, "2026-01-01 00:00:00 UTC"))
    assert stats.total_sessions == 1
    assert stats.successful_sessions == 1
    assert stats.first_seen == stats.last_seen == "2026-01-01 00:00:00 UTC"
    store.close()


def test_returning_participant_accumulates_sessions():
    store = _temp_store()
    store.record_session(_record("Alex", False, "2026-01-01 00:00:00 UTC", attempt=1))
    stats = store.record_session(_record("Alex", True, "2026-01-02 00:00:00 UTC", attempt=2))

    assert stats.total_sessions == 2
    assert stats.successful_sessions == 1
    assert stats.first_seen == "2026-01-01 00:00:00 UTC"
    assert stats.last_seen == "2026-01-02 00:00:00 UTC"

    existing = store.lookup_participant("Alex")
    assert existing is not None and existing.total_sessions == 2
    store.close()


def test_recent_sessions_ordered_most_recent_first():
    store = _temp_store()
    store.record_session(_record("Sam", False, "2026-01-01 00:00:00 UTC", attempt=1))
    store.record_session(_record("Sam", True, "2026-01-02 00:00:00 UTC", attempt=2))

    recent = store.recent_sessions("Sam")
    assert [r.attempt_number for r in recent] == [2, 1]
    store.close()


def test_all_participants_lists_everyone():
    store = _temp_store()
    store.record_session(_record("Alex", True, "2026-01-01 00:00:00 UTC"))
    store.record_session(_record("Sam", True, "2026-01-02 00:00:00 UTC"))

    names = {p.name for p in store.all_participants()}
    assert names == {"Alex", "Sam"}
    store.close()
