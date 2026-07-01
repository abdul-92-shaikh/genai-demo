#!/usr/bin/env python3
"""
Evaluation script — runs all 5 sample claims through the agent and scores decisions.

Usage:
    # Local mode (direct agent call, no server needed):
    python tests/evaluation/evaluate.py

    # Remote mode (against a running API):
    python tests/evaluation/evaluate.py --api http://localhost:8000

    # AWS mode:
    python tests/evaluation/evaluate.py --api https://xxxx.execute-api.us-east-1.amazonaws.com/prod
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path
from typing import Optional

# Ensure project root is in path
ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))

os.environ.setdefault("USE_LOCAL_DATA", "true")
os.environ.setdefault("USE_BEDROCK", "false")

EXPECTED_FILE = ROOT / "tests" / "evaluation" / "expected_outputs.json"
CLAIMS_DIR = ROOT / "data" / "claims"
RESULTS_FILE = ROOT / "tests" / "evaluation" / "eval_results.json"


def load_expected() -> dict:
    return json.loads(EXPECTED_FILE.read_text())


def evaluate_local(claim_data: dict) -> dict:
    """Run the agent directly (no HTTP)."""
    from src.agent.models import ClaimInput
    from src.agent.agent import process_claim
    claim = ClaimInput(**claim_data)
    decision = process_claim(claim)
    return decision.model_dump()


def evaluate_remote(claim_data: dict, api_url: str) -> dict:
    """POST claim to the API server."""
    import requests
    resp = requests.post(
        f"{api_url.rstrip('/')}/claims/evaluate",
        json=claim_data,
        timeout=180,
    )
    resp.raise_for_status()
    return resp.json()


def check_result(result: dict, expected: dict) -> dict[str, bool | str]:
    actual_decision = result.get("decision")
    actual_approved = result.get("approved_amount", 0.0)
    expected_decision = expected["expected_decision"]

    decision_match = actual_decision == expected_decision
    amount_ok = (
        expected.get("expected_approved_amount_min", 0) <= actual_approved <=
        expected.get("expected_approved_amount_max", float("inf"))
    )

    return {
        "decision_match": decision_match,
        "amount_ok": amount_ok,
        "actual_decision": actual_decision,
        "expected_decision": expected_decision,
        "actual_approved": actual_approved,
        "confidence": result.get("confidence", 0),
        "explanation": result.get("explanation", ""),
        "tools_called": [e["tool"] for e in result.get("audit_trail", [])],
    }


def print_separator(char: str = "─", width: int = 70) -> None:
    print(char * width)


def run_evaluation(api_url: Optional[str] = None) -> dict:
    expected_data = load_expected()
    expected_claims = {e["claim_id"]: e for e in expected_data["claims"]}

    # CLM-005 depends on CLM-001 being stored first — sort to honour dependency
    ordered = sorted(
        expected_data["claims"],
        key=lambda c: (1 if c.get("depends_on") else 0),
    )

    results = []
    passed = 0
    total = len(ordered)

    print_separator("═")
    print(f"  Travel Reimbursement Agent — Evaluation Suite")
    print(f"  Mode: {'API → ' + api_url if api_url else 'Local (direct agent call)'}")
    print_separator("═")

    for spec in ordered:
        claim_file = CLAIMS_DIR / spec["file"]
        claim_data = json.loads(claim_file.read_text())
        claim_id = spec["claim_id"]

        print(f"\n▶  {claim_id}  |  {spec['file']}")
        print(f"   Expected: {spec['expected_decision']}")
        print(f"   Note: {spec.get('notes', '')[:80]}")

        start = time.time()
        try:
            if api_url:
                result = evaluate_remote(claim_data, api_url)
            else:
                result = evaluate_local(claim_data)
            elapsed = time.time() - start

            check = check_result(result, spec)
            ok = check["decision_match"] and check["amount_ok"]
            if ok:
                passed += 1

            status = "✅ PASS" if ok else "❌ FAIL"
            print(f"   Actual:   {check['actual_decision']}  (confidence={check['confidence']:.2f}, ${check['actual_approved']:,.2f} approved)")
            print(f"   Status:   {status}  ({elapsed:.1f}s)")
            print(f"   Tools:    {', '.join(check['tools_called']) or 'none'}")
            print(f"   Reason:   {check['explanation'][:100]}")

            results.append({
                "claim_id": claim_id,
                "file": spec["file"],
                "expected": spec["expected_decision"],
                "actual": check["actual_decision"],
                "decision_match": check["decision_match"],
                "amount_ok": check["amount_ok"],
                "passed": ok,
                "confidence": check["confidence"],
                "approved_amount": check["actual_approved"],
                "tools_called": check["tools_called"],
                "elapsed_s": round(elapsed, 2),
                "explanation": check["explanation"],
            })

        except Exception as exc:
            elapsed = time.time() - start
            print(f"   Status:   ❌ ERROR — {exc}")
            results.append({
                "claim_id": claim_id,
                "file": spec["file"],
                "expected": spec["expected_decision"],
                "actual": "ERROR",
                "decision_match": False,
                "amount_ok": False,
                "passed": False,
                "error": str(exc),
                "elapsed_s": round(elapsed, 2),
            })

    print_separator()
    accuracy = passed / total * 100
    print(f"\n  RESULTS: {passed}/{total} passed  ({accuracy:.0f}% accuracy)")
    if passed == total:
        print("  🎉 All claims evaluated correctly!")
    elif passed >= total * 0.8:
        print("  ✅ Good — agent is working well.")
    else:
        print("  ⚠️  Some claims failed — check agent prompts and tool implementations.")
    print_separator("═")

    summary = {
        "total": total,
        "passed": passed,
        "accuracy_pct": round(accuracy, 1),
        "results": results,
    }

    RESULTS_FILE.write_text(json.dumps(summary, indent=2))
    print(f"\n  Results saved to: {RESULTS_FILE.relative_to(ROOT)}")

    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Evaluate the Travel Reimbursement Agent")
    parser.add_argument(
        "--api",
        metavar="URL",
        default=None,
        help="Base URL of the API server (e.g. http://localhost:8000). Omit for local mode.",
    )
    args = parser.parse_args()
    run_evaluation(api_url=args.api)
