"""
LangChain @tool wrappers around the pure-function tool implementations.

Each wrapper:
  - Uses the @tool decorator so LangChain can auto-generate the JSON schema
  - Serialises the dict result to a JSON string (LangChain tools must return str)
  - Delegates all real logic to tools.py (no duplication)
"""

from __future__ import annotations

import json
from typing import Any

from langchain_core.tools import tool

from . import tools as _impl


@tool
def policy_lookup(category: str, query: str) -> str:
    """Search the Acme Corporation travel policy for rules relevant to a specific
    expense category and query. Returns matching policy sections including limits,
    receipt requirements, and booking rules. Call this for each expense category
    present in the claim (flight, hotel, meals, transport, other).

    Args:
        category: Expense category — one of: flight, hotel, meals, transport, other, general
        query: Specific question to search for, e.g. 'nightly rate limits',
               'receipt requirements', 'per diem tier1', 'duplicate claim rule'
    """
    return json.dumps(_impl.policy_lookup(category, query))


@tool
def receipt_completeness_check(receipts: list[dict[str, Any]]) -> str:
    """Check whether all submitted receipts have the required fields and are
    marked as attached. Returns a per-receipt completeness report and the list
    of incomplete receipt IDs that should be flagged as missing documents.

    Args:
        receipts: List of receipt metadata dicts from the claim. Each dict should
                  contain receipt_id, category, date, amount, vendor, attachment_status.
    """
    return json.dumps(_impl.receipt_completeness_check(receipts))


@tool
def per_diem_limit_checker(items: list[dict[str, Any]], destination_tier: str) -> str:
    """Validate each expense item against the corporate per-diem daily limits for
    the given destination tier. Returns approved and excess amounts per item.
    The tool multiplies the daily limit by 'days' to compute the total allowance,
    so always include the 'days' field — pass the actual number of days the expense
    covers (e.g. days=3 for a 3-night hotel or 3-day transport bundle).

    Args:
        items: List of expense items. Each dict must include:
               - category: flight, hotel, meals, transport, or other
               - amount: total amount claimed for this item (not per-day)
               - date: expense date in YYYY-MM-DD format
               - days: number of days/nights this item covers (default 1)
               - description: short description (optional)
        destination_tier: One of 'tier1' (major cities e.g. NYC, London, Singapore),
                         'tier2' (regional cities e.g. Chicago, Austin), or
                         'tier3' (all other cities).
    """
    return json.dumps(_impl.per_diem_limit_checker(items, destination_tier))


@tool
def duplicate_detector(employee_id: str, trip_start: str, trip_end: str) -> str:
    """Check whether this employee has already submitted a claim covering the same
    travel dates. Always call this to prevent duplicate reimbursements. Returns
    whether a duplicate exists and the conflicting claim IDs.

    Args:
        employee_id: The employee's unique identifier from the claim.
        trip_start: Trip start date in YYYY-MM-DD format.
        trip_end: Trip end date in YYYY-MM-DD format.
    """
    return json.dumps(_impl.duplicate_detector(employee_id, trip_start, trip_end))


@tool
def approval_threshold_check(total_amount: float, employee_level: str) -> str:
    """Determine whether the claim total requires senior approval beyond the
    employee's self-approval limit. Returns the required approver level
    (self / manager / director / vp) based on the corporate approval matrix.

    Args:
        total_amount: Total approved claim amount in USD after any per-diem deductions.
        employee_level: Employee seniority — one of: junior, senior, manager, director, vp.
    """
    return json.dumps(_impl.approval_threshold_check(total_amount, employee_level))


LANGCHAIN_TOOLS = [
    policy_lookup,
    receipt_completeness_check,
    per_diem_limit_checker,
    duplicate_detector,
    approval_threshold_check,
]
