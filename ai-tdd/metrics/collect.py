#!/usr/bin/env python3
"""Collect experiment metrics: line coverage, cyclomatic complexity, mutation score."""

import json
import sqlite3
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path


def run(cmd: list[str]) -> tuple[int, str]:
    result = subprocess.run(cmd, capture_output=True, text=True)
    return result.returncode, result.stdout + result.stderr


def collect_coverage() -> dict:
    start = time.monotonic()
    code, out = run([
        sys.executable, "-m", "pytest", "tests/",
        "--cov=src", "--cov-report=json:log/coverage.json",
        "-q", "--tb=no",
    ])
    elapsed = round(time.monotonic() - start, 1)
    try:
        with open("log/coverage.json") as f:
            data = json.load(f)
        totals = data["totals"]
        return {
            "line_coverage_pct": round(totals["percent_covered"], 2),
            "lines_covered": totals["covered_lines"],
            "lines_total": totals["num_statements"],
            "all_tests_passed": code == 0,
            "run_time_seconds": elapsed,
        }
    except Exception as e:
        return {"error": str(e), "raw_output": out[:2000]}


def collect_complexity() -> dict:
    _code, out = run([sys.executable, "-m", "radon", "cc", "src/", "-j"])
    try:
        data = json.loads(out)
        complexities = [
            fn["complexity"]
            for functions in data.values()
            for fn in functions
        ]
        if not complexities:
            return {"avg_complexity": None, "max_complexity": None, "function_count": 0}
        return {
            "avg_complexity": round(sum(complexities) / len(complexities), 2),
            "max_complexity": max(complexities),
            "function_count": len(complexities),
        }
    except Exception as e:
        return {"error": str(e), "raw_output": out[:2000]}


def collect_mutation_score() -> dict:
    """Run mutmut and read results directly from its SQLite cache.

    mutmut 2.x status values in the database (verified against the
    installed package's mutmut/__init__.py constants, mutmut 2.5.1):
      'ok_killed'     → killed   (tests caught the mutation)
      'bad_survived'  → survived (tests did not catch it)
      'ok_suspicious' → suspicious
      'bad_timeout'   → timeout
      'skipped'       → skipped

    Mutation score formula (Jia & Harman 2011):
      MS = killed / (killed + survived)
    Timeouts are excluded from the denominator — they depend on hardware,
    not on test quality.
    """
    start = time.monotonic()
    _code, out = run([sys.executable, "-m", "mutmut", "run"])
    elapsed = round(time.monotonic() - start, 1)

    cache = Path(".mutmut-cache")
    if not cache.exists():
        return {"error": "mutmut cache not found after run", "raw_output": out[:2000]}

    try:
        conn = sqlite3.connect(str(cache))
        rows = conn.execute(
            "SELECT status, COUNT(*) FROM mutant GROUP BY status"
        ).fetchall()
        conn.close()

        counts = {status: n for status, n in rows}
        killed     = counts.get("ok_killed", 0)
        survived   = counts.get("bad_survived", 0)
        suspicious = counts.get("ok_suspicious", 0)
        timeout    = counts.get("bad_timeout", 0)
        skipped    = counts.get("skipped", 0)

        denominator = killed + survived
        score = round(killed / denominator * 100, 2) if denominator > 0 else None

        return {
            "mutation_score_pct": score,
            "killed": killed,
            "survived": survived,
            "suspicious": suspicious,
            "timeout": timeout,
            "skipped": skipped,
            "denominator_used": denominator,
            "run_time_seconds": elapsed,
        }
    except Exception as e:
        return {"error": str(e), "raw_output": out[:2000]}


def main() -> int:
    timestamp = datetime.now(timezone.utc).isoformat()
    print(f"Collecting metrics — {timestamp}\n")

    print("  [1/3] Coverage + test suite timing...")
    coverage = collect_coverage()

    print("  [2/3] Cyclomatic complexity...")
    complexity = collect_complexity()

    print("  [3/3] Mutation score (may take several minutes)...")
    mutation = collect_mutation_score()

    metrics = {
        "timestamp": timestamp,
        "coverage": coverage,
        "cyclomatic_complexity": complexity,
        "mutation": mutation,
    }

    output = Path("log/metrics.json")
    output.parent.mkdir(exist_ok=True)
    with open(output, "w") as f:
        json.dump(metrics, f, indent=2)

    print("\nResults:")
    print(json.dumps(metrics, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
