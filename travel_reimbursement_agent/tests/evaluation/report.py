#!/usr/bin/env python3
"""
Pretty-print the evaluation results from eval_results.json.

Usage:
    python tests/evaluation/report.py
    python tests/evaluation/report.py --file tests/evaluation/eval_results.json
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
DEFAULT_RESULTS = ROOT / "tests" / "evaluation" / "eval_results.json"


def print_report(results_file: Path) -> None:
    if not results_file.exists():
        print(f"Results file not found: {results_file}")
        print("Run: python tests/evaluation/evaluate.py")
        return

    data = json.loads(results_file.read_text())
    print("\n" + "═" * 72)
    print("  TRAVEL REIMBURSEMENT AGENT — EVALUATION REPORT")
    print("═" * 72)
    print(f"  Accuracy : {data['passed']}/{data['total']} claims correct  ({data['accuracy_pct']}%)")
    print("─" * 72)

    header = f"  {'Claim ID':<12} {'Expected':<20} {'Actual':<20} {'Conf':>6}  {'Result':>6}"
    print(header)
    print("─" * 72)

    for r in data["results"]:
        status = "PASS ✅" if r.get("passed") else "FAIL ❌"
        conf = f"{r.get('confidence', 0):.0%}" if "confidence" in r else "N/A"
        print(f"  {r['claim_id']:<12} {r['expected']:<20} {r.get('actual','ERROR'):<20} {conf:>6}  {status:>7}")

    print("─" * 72)

    failed = [r for r in data["results"] if not r.get("passed")]
    if failed:
        print("\n  FAILURES")
        print("─" * 72)
        for r in failed:
            print(f"  {r['claim_id']}: expected {r['expected']}, got {r.get('actual','ERROR')}")
            if "explanation" in r:
                print(f"  Agent said: {r['explanation'][:100]}")
            if "error" in r:
                print(f"  Error: {r['error']}")
        print()

    avg_time = sum(r.get("elapsed_s", 0) for r in data["results"]) / max(len(data["results"]), 1)
    print(f"  Avg processing time : {avg_time:.1f}s per claim")

    all_tools: list[str] = []
    for r in data["results"]:
        all_tools.extend(r.get("tools_called", []))
    if all_tools:
        from collections import Counter
        counts = Counter(all_tools)
        print(f"\n  Most-used tools:")
        for tool, count in counts.most_common():
            print(f"    {tool:<35} {count:>3}x")

    print("═" * 72 + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--file", default=str(DEFAULT_RESULTS), help="Path to eval_results.json")
    args = parser.parse_args()
    print_report(Path(args.file))
