#!/usr/bin/env python3
"""Compute the Fail-to-Pass Rate from all criterion log files in log/.

Run after the experiment is complete:
    python metrics/summarize_ftp.py
"""

import json
import sys
from pathlib import Path


def main() -> int:
    log_dir = Path("log")
    log_files = sorted(log_dir.glob("US-*_criterion-*.json"))

    if not log_files:
        print("No criterion log files found in log/")
        return 1

    total = 0
    passed = 0
    incomplete = []
    failed_criteria = []

    for f in log_files:
        with open(f) as fp:
            record = json.load(fp)

        ftp = record.get("fail_to_pass")

        if ftp is None:
            incomplete.append({
                "file": f.name,
                "has_pre": record.get("pre_phase") is not None,
                "has_post": record.get("post_phase") is not None,
            })
            continue

        total += 1
        if ftp:
            passed += 1
        else:
            pre = record.get("pre_phase") or {}
            post = record.get("post_phase") or {}
            failed_criteria.append({
                "file": f.name,
                "test": record.get("test_name"),
                "pre_passed": pre.get("passed"),
                "post_passed": post.get("passed"),
                "reason": (
                    "pre did not fail" if pre.get("passed") else
                    "post did not pass" if not post.get("passed") else
                    "unknown"
                ),
            })

    rate = round(passed / total * 100, 2) if total > 0 else None

    result = {
        "fail_to_pass_rate_pct": rate,
        "criteria_with_valid_ftp": passed,
        "criteria_total": total,
        "incomplete_logs": incomplete,
        "failed_criteria": failed_criteria,
    }

    print(json.dumps(result, indent=2))

    if incomplete:
        print(f"\nWarning: {len(incomplete)} log(s) missing pre or post phase — excluded from rate.")

    return 0


if __name__ == "__main__":
    sys.exit(main())
