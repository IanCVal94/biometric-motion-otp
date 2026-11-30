"""Export plaintext face-event metadata to a new CSV; templates are never exported."""
from __future__ import annotations

import argparse
import csv
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from biometric_otp.results_store import DEFAULT_DB_PATH  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=DEFAULT_DB_PATH, help="Local results.db path")
    parser.add_argument("--output", type=Path, required=True, help="New CSV path (must not already exist)")
    args = parser.parse_args(argv)
    if not args.db.is_file():
        parser.error(f"Database not found: {args.db}")
    try:
        with sqlite3.connect(args.db.resolve().as_uri() + "?mode=ro", uri=True) as conn:
            cursor = conn.execute(
                "SELECT id, participant_name, timestamp, mode, event, otp_match, "
                "motion_match, face_similarity, threshold, face_match, duration_seconds, "
                "model_id FROM face_events ORDER BY id"
            )
            with args.output.open("x", encoding="utf-8", newline="") as output:
                writer = csv.writer(output)
                writer.writerow([column[0] for column in cursor.description])
                writer.writerows(cursor)
    except (OSError, sqlite3.Error) as exc:
        print(f"Export failed: {exc}", file=sys.stderr)
        return 1
    print(f"Exported face events to {args.output}. This file contains participant identifiers.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
