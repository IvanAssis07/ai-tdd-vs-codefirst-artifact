#!/usr/bin/env python3
"""Summarize wall-clock time per user story and compute experiment totals.

Run after the experiment is complete:
    python metrics/summarize_time.py
"""

import json
import sys
from pathlib import Path


def main() -> int:
    log_dir = Path("log")
    log_files = sorted(log_dir.glob("US-*_time.json"))

    if not log_files:
        print("No time log files found in log/")
        return 1

    stories = []
    incomplete = []
    total_seconds = 0.0

    for f in log_files:
        with open(f) as fp:
            record = json.load(fp)

        if record.get("elapsed_seconds") is None:
            incomplete.append({
                "user_story": record["user_story"],
                "has_start": record.get("start") is not None,
                "has_end": record.get("end") is not None,
            })
            continue

        stories.append({
            "user_story": record["user_story"],
            "elapsed_minutes": record["elapsed_minutes"],
        })
        total_seconds += record["elapsed_seconds"]

    n = len(stories)
    result = {
        "total_minutes": round(total_seconds / 60, 2),
        "story_count": n,
        "avg_minutes_per_story": round(total_seconds / 60 / n, 2) if n > 0 else None,
        "stories": stories,
        "incomplete": incomplete,
    }

    print(json.dumps(result, indent=2))

    if incomplete:
        print(f"\nWarning: {len(incomplete)} story log(s) missing start or end — excluded from totals.")

    return 0


if __name__ == "__main__":
    sys.exit(main())
