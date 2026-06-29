#!/usr/bin/env python3
"""
Record wall-clock time for a single user story implementation cycle.

Usage:
    python scripts/record_time.py US-01 start   # when beginning the story
    python scripts/record_time.py US-01 end     # when the story is complete

Log file: log/US-01_time.json
Elapsed time is computed automatically when both events are present.
"""

import json
import sys
from datetime import datetime, timezone
from pathlib import Path


def main() -> int:
    if len(sys.argv) != 3:
        print(__doc__)
        sys.exit(1)

    us_id = sys.argv[1].upper()
    event = sys.argv[2].lower()

    if event not in ("start", "end"):
        print(f"Error: event must be 'start' or 'end', got '{event}'")
        sys.exit(1)

    log_dir = Path("log")
    log_dir.mkdir(exist_ok=True)
    log_file = log_dir / f"{us_id}_time.json"

    now = datetime.now(timezone.utc).isoformat()

    if log_file.exists():
        with open(log_file) as f:
            record = json.load(f)
    else:
        record = {
            "user_story": us_id,
            "start": None,
            "end": None,
            "elapsed_seconds": None,
            "elapsed_minutes": None,
        }

    record[event] = now

    if record["start"] and record["end"]:
        start_dt = datetime.fromisoformat(record["start"])
        end_dt = datetime.fromisoformat(record["end"])
        elapsed = (end_dt - start_dt).total_seconds()
        record["elapsed_seconds"] = round(elapsed, 1)
        record["elapsed_minutes"] = round(elapsed / 60, 2)

    with open(log_file, "w") as f:
        json.dump(record, f, indent=2)

    print(f"[{event.upper()}] {us_id} — {now}")
    if record["elapsed_seconds"] is not None:
        print(f"Elapsed: {record['elapsed_minutes']} min ({record['elapsed_seconds']} s)")
    print(f"Logged → {log_file}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
