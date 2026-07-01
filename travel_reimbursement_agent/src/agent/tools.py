"""
Tool implementations for the Travel Reimbursement Agent.
All tools are pure functions — no LLM calls, no side effects beyond reading shared stores.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Lazy-loaded data (loaded once, cached in module globals)
# ---------------------------------------------------------------------------

_policy_text: str | None = None
_limits: dict | None = None
_approval_matrix: dict | None = None


def _load_policy() -> str:
    global _policy_text
    if _policy_text is None:
        from ..config import get_config
        cfg = get_config()
        if cfg.USE_LOCAL_DATA:
            _policy_text = Path(cfg.POLICY_FILE).read_text(encoding="utf-8")
        else:
            import boto3
            s3 = boto3.client("s3", region_name=cfg.AWS_REGION)
            obj = s3.get_object(Bucket=cfg.S3_POLICY_BUCKET, Key="travel_policy.md")
            _policy_text = obj["Body"].read().decode("utf-8")
    return _policy_text


def _load_limits() -> dict:
    global _limits
    if _limits is None:
        from ..config import get_config
        cfg = get_config()
        _limits = json.loads(Path(cfg.LIMITS_FILE).read_text(encoding="utf-8"))
    return _limits


def _load_approval_matrix() -> dict:
    global _approval_matrix
    if _approval_matrix is None:
        from ..config import get_config
        cfg = get_config()
        _approval_matrix = json.loads(
            Path(cfg.APPROVAL_MATRIX_FILE).read_text(encoding="utf-8")
        )
    return _approval_matrix


def policy_lookup(category: str, query: str) -> dict:
    """Return policy sections relevant to the given category and query."""
    policy_text = _load_policy()
    query_lower = query.lower()
    cat_lower = category.lower()

    # Split policy into sections by markdown headings
    lines = policy_text.splitlines()
    sections: list[dict] = []
    current: dict | None = None

    for line in lines:
        if line.startswith("## ") or line.startswith("### "):
            if current:
                sections.append(current)
            current = {"title": line.lstrip("#").strip(), "content": ""}
        elif current is not None:
            current["content"] += line + "\n"

    if current:
        sections.append(current)

    # Score sections by keyword match
    matches = []
    for sec in sections:
        title_l = sec["title"].lower()
        content_l = sec["content"].lower()
        score = 0
        if cat_lower in title_l or cat_lower in content_l:
            score += 2
        for word in query_lower.split():
            if word in title_l:
                score += 2
            if word in content_l:
                score += 1
        if score > 0:
            matches.append((score, sec))

    matches.sort(key=lambda x: x[0], reverse=True)
    top = [m[1] for m in matches[:3]]

    # Truncate content to keep response lean
    results = [
        {"section": s["title"], "content": s["content"].strip()[:600]}
        for s in top
    ]

    return {
        "category": category,
        "query": query,
        "found": len(results) > 0,
        "matching_sections": results,
    }


REQUIRED_FIELDS = ["receipt_id", "category", "date", "amount", "vendor", "attachment_status"]


def receipt_completeness_check(receipts: list) -> dict:
    """Check receipt completeness; flag missing fields and non-attached receipts."""
    if not receipts:
        return {
            "all_complete": False,
            "receipt_count": 0,
            "results": [],
            "incomplete_receipts": [],
            "warning": "No receipts submitted with this claim.",
        }

    results = []
    for r in receipts:
        missing_fields = [f for f in REQUIRED_FIELDS if not r.get(f)]
        not_attached = r.get("attachment_status") not in ("attached",)
        complete = len(missing_fields) == 0 and not not_attached
        results.append({
            "receipt_id": r.get("receipt_id", "unknown"),
            "category": r.get("category", "unknown"),
            "complete": complete,
            "missing_fields": missing_fields,
            "attachment_status": r.get("attachment_status", "unknown"),
        })

    incomplete = [r["receipt_id"] for r in results if not r["complete"]]
    return {
        "all_complete": len(incomplete) == 0,
        "receipt_count": len(receipts),
        "results": results,
        "incomplete_receipts": incomplete,
    }


def per_diem_limit_checker(items: list, destination_tier: str) -> dict:
    """Check each expense item against per-diem daily limits for the destination tier."""
    limits_data = _load_limits()
    tier_data = limits_data["tiers"].get(destination_tier)

    if not tier_data:
        return {"error": f"Unknown destination tier: {destination_tier}"}

    daily_limits = tier_data["daily_limits"]
    results = []
    total_claimed = 0.0
    total_approved = 0.0

    for item in items:
        category = item.get("category", "other")
        amount = float(item.get("amount", 0))
        days = max(1, int(item.get("days", 1)))
        limit = daily_limits.get(category, daily_limits.get("other", 20))

        # Flights are per-trip; all other categories are per-day × number of days
        limit_total = limit if category == "flight" else limit * days
        approved = min(amount, limit_total)
        exceeded = amount > limit_total

        results.append({
            "category": category,
            "date": item.get("date"),
            "description": item.get("description", ""),
            "claimed_amount": amount,
            "days": days,
            "daily_limit": limit,
            "limit_total": limit_total,
            "approved_amount": approved,
            "exceeded": exceeded,
            "excess_amount": round(max(0.0, amount - limit_total), 2),
        })
        total_claimed += amount
        total_approved += approved

    return {
        "destination_tier": destination_tier,
        "limits_applied": daily_limits,
        "total_claimed": round(total_claimed, 2),
        "total_approved": round(total_approved, 2),
        "total_deducted": round(total_claimed - total_approved, 2),
        "any_exceeded": total_claimed > total_approved,
        "items": results,
    }


def duplicate_detector(employee_id: str, trip_start: str, trip_end: str) -> dict:
    """Check submitted-claims store for overlapping trips from the same employee."""
    from ..data_store.claim_store import get_claim_store
    store = get_claim_store()
    existing = store.find_overlapping(employee_id, trip_start, trip_end)

    return {
        "is_duplicate": len(existing) > 0,
        "employee_id": employee_id,
        "trip_start": trip_start,
        "trip_end": trip_end,
        "conflicting_claims": existing,
    }


def approval_threshold_check(total_amount: float, employee_level: str) -> dict:
    """Determine the required approver level for the given amount and employee level."""
    matrix = _load_approval_matrix()
    thresholds = matrix["thresholds"].get(employee_level)

    if not thresholds:
        return {"error": f"Unknown employee level: {employee_level}"}

    self_limit = thresholds.get("self_approve_limit", 0)
    director_above = thresholds.get("director_required_above", float("inf"))
    vp_above = thresholds.get("vp_required_above", float("inf"))
    manager_above = thresholds.get("manager_required_above", float("inf"))

    if total_amount > vp_above:
        approver = "vp"
    elif total_amount > director_above:
        approver = "director"
    elif total_amount > manager_above:
        approver = "manager"
    else:
        approver = "self"

    return {
        "total_amount": total_amount,
        "employee_level": employee_level,
        "self_approve_limit": self_limit,
        "can_self_approve": approver == "self",
        "requires_approval": approver != "self",
        "required_approver": approver,
        "thresholds": thresholds,
    }


TOOL_REGISTRY: dict[str, callable] = {
    "policy_lookup": policy_lookup,
    "receipt_completeness_check": receipt_completeness_check,
    "per_diem_limit_checker": per_diem_limit_checker,
    "duplicate_detector": duplicate_detector,
    "approval_threshold_check": approval_threshold_check,
}


def dispatch_tool(name: str, inputs: dict) -> dict:
    fn = TOOL_REGISTRY.get(name)
    if fn is None:
        return {"error": f"Unknown tool: {name}"}
    try:
        return fn(**inputs)
    except Exception as exc:
        logger.exception("Tool %s failed: %s", name, exc)
        return {"error": str(exc)}
