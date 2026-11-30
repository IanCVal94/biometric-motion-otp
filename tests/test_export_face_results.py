import csv
import subprocess
import sys
from pathlib import Path

from biometric_otp.face_store import FaceStore


def test_face_csv_export_and_no_overwrite(tmp_path):
    database = tmp_path / "results.db"
    output = tmp_path / "face.csv"
    store = FaceStore(database)
    store.record_event("P01", "mobile", "verify", None, 0.6, 0.363, True, 5.0, "test-model")
    store.close()
    script = Path(__file__).resolve().parents[1] / "examples" / "export_face_results.py"
    command = [sys.executable, str(script), "--db", str(database), "--output", str(output)]
    result = subprocess.run(command, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    with output.open(encoding="utf-8", newline="") as file:
        rows = list(csv.DictReader(file))
    assert len(rows) == 1
    assert rows[0]["participant_name"] == "P01"
    assert rows[0]["face_similarity"] == "0.6"
    assert rows[0]["face_match"] == "1"
    assert rows[0]["motion_match"] == ""
    second = subprocess.run(command, capture_output=True, text=True)
    assert second.returncode == 1
