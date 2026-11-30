import csv
import subprocess
import sys
from pathlib import Path

from biometric_otp.motion_store import MotionStore


def test_export_writes_event_metadata_and_refuses_overwrite(tmp_path):
    database = tmp_path / "results.db"
    output = tmp_path / "events.csv"
    store = MotionStore(database)
    store.record_event("P01", "mobile", "verify", True, 0.1, 0.2, True, 12.5)
    store.close()
    script = Path(__file__).resolve().parents[1] / "examples" / "export_motion_results.py"
    command = [sys.executable, str(script), "--db", str(database), "--output", str(output)]
    result = subprocess.run(command, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    with output.open(encoding="utf-8", newline="") as file:
        rows = list(csv.DictReader(file))
    assert len(rows) == 1
    assert rows[0]["participant_name"] == "P01"
    assert rows[0]["motion_distance"] == "0.1"
    second = subprocess.run(command, capture_output=True, text=True)
    assert second.returncode == 1
    assert output.exists()
