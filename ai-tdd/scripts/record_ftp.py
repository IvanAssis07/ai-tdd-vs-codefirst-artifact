#!/usr/bin/env python3
"""
Record a Fail-to-Pass observation for a single acceptance criterion.

Usage:
    # Before implementation (test must FAIL):
    python scripts/record_ftp.py US-01 1 test_empty_cart_raises_validation_error pre

    # After implementation (test must PASS):
    python scripts/record_ftp.py US-01 1 test_empty_cart_raises_validation_error post

The log file log/US-01_criterion-1.json will be created/updated with both
observations. The fail_to_pass field is set to True when pre_phase failed
(exit_code=1) AND post_phase passed (exit_code=0).
"""

import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path


def run_test(test_name: str) -> dict:
    result = subprocess.run(
        ["python", "-m", "pytest", "tests/", "-k", test_name, "-v", "--tb=short"],
        capture_output=True,
        text=True,
    )
    return {
        "exit_code": result.returncode,
        "passed": result.returncode == 0,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "output": (result.stdout + result.stderr)[-3000:],
    }


def main() -> int:
    if len(sys.argv) != 5:
        print(__doc__)
        sys.exit(1)

    us_id = sys.argv[1].upper()
    criterion_id = sys.argv[2]
    test_name = sys.argv[3]
    phase = sys.argv[4].lower()

    if phase not in ("pre", "post"):
        print(f"Error: phase must be 'pre' or 'post', got '{phase}'")
        sys.exit(1)

    log_dir = Path("log")
    log_dir.mkdir(exist_ok=True)
    log_file = log_dir / f"{us_id}_criterion-{criterion_id}.json"

    if log_file.exists():
        with open(log_file) as f:
            record = json.load(f)
    else:
        record = {
            "user_story": us_id,
            "criterion": criterion_id,
            "test_name": test_name,
            "pre_phase": None,
            "post_phase": None,
            "fail_to_pass": None,
        }

    print(f"Running test: {test_name} [{phase}]...")
    observation = run_test(test_name)

    record[f"{phase}_phase"] = observation

    pre = record.get("pre_phase")
    post = record.get("post_phase")
    if pre is not None and post is not None:
        pre_failed = not pre["passed"]
        post_passed = post["passed"]
        record["fail_to_pass"] = pre_failed and post_passed

    with open(log_file, "w") as f:
        json.dump(record, f, indent=2)

    status = "PASS" if observation["passed"] else "FAIL"
    ftp_status = ""
    if record["fail_to_pass"] is not None:
        ftp_status = f"  |  Fail-to-Pass: {'✓' if record['fail_to_pass'] else '✗'}"

    print(f"[{status}] {us_id} criterion-{criterion_id} ({phase}){ftp_status}")
    print(f"Logged → {log_file}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
