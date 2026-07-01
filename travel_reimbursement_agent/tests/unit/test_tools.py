"""Unit tests for all 5 agent tools — no LLM calls required."""

from __future__ import annotations

import pytest
from src.agent.tools import (
    policy_lookup,
    receipt_completeness_check,
    per_diem_limit_checker,
    duplicate_detector,
    approval_threshold_check,
    dispatch_tool,
)
from src.data_store.claim_store import get_claim_store


# ---------------------------------------------------------------------------
# Tool 1: policy_lookup
# ---------------------------------------------------------------------------

class TestPolicyLookup:
    def test_returns_dict_with_required_keys(self):
        result = policy_lookup("hotel", "nightly rate limits")
        assert "found" in result
        assert "matching_sections" in result
        assert isinstance(result["matching_sections"], list)

    def test_finds_hotel_policy(self):
        result = policy_lookup("hotel", "nightly rate")
        assert result["found"] is True
        assert len(result["matching_sections"]) > 0

    def test_finds_meal_policy(self):
        result = policy_lookup("meals", "per diem allowance")
        assert result["found"] is True

    def test_finds_receipt_policy(self):
        result = policy_lookup("general", "receipt requirements")
        assert result["found"] is True

    def test_unknown_category_returns_empty(self):
        result = policy_lookup("nonexistent_category_xyz", "some obscure query xyz123")
        assert result["found"] is False
        assert result["matching_sections"] == []

    def test_matching_sections_truncated(self):
        result = policy_lookup("flight", "booking limits")
        for section in result["matching_sections"]:
            assert len(section["content"]) <= 600


# ---------------------------------------------------------------------------
# Tool 2: receipt_completeness_check
# ---------------------------------------------------------------------------

class TestReceiptCompletenessCheck:
    def test_all_complete_receipts(self, sample_receipts_complete):
        result = receipt_completeness_check(sample_receipts_complete)
        assert result["all_complete"] is True
        assert result["incomplete_receipts"] == []
        assert result["receipt_count"] == 2

    def test_incomplete_receipts_detected(self, sample_receipts_incomplete):
        result = receipt_completeness_check(sample_receipts_incomplete)
        assert result["all_complete"] is False
        assert "R3" in result["incomplete_receipts"]

    def test_empty_receipts_returns_warning(self):
        result = receipt_completeness_check([])
        assert result["all_complete"] is False
        assert "warning" in result

    def test_missing_attachment_flagged(self):
        receipts = [
            {"receipt_id": "R1", "category": "hotel", "date": "2026-06-15",
             "amount": 200.0, "vendor": "Marriott", "attachment_status": "missing"},
        ]
        result = receipt_completeness_check(receipts)
        assert result["all_complete"] is False
        assert "R1" in result["incomplete_receipts"]

    def test_results_per_receipt(self, sample_receipts_complete):
        result = receipt_completeness_check(sample_receipts_complete)
        assert len(result["results"]) == 2
        for r in result["results"]:
            assert "receipt_id" in r
            assert "complete" in r


# ---------------------------------------------------------------------------
# Tool 3: per_diem_limit_checker
# ---------------------------------------------------------------------------

class TestPerDiemLimitChecker:
    def test_within_limits_no_deductions(self):
        items = [
            {"category": "hotel", "amount": 150.0, "date": "2026-06-15"},
            {"category": "meals", "amount": 60.0, "date": "2026-06-15"},
        ]
        result = per_diem_limit_checker(items, "tier2")
        assert result["any_exceeded"] is False
        assert result["total_deducted"] == 0.0

    def test_over_limit_creates_deduction(self):
        items = [
            {"category": "hotel", "amount": 380.0, "date": "2026-06-20"},
        ]
        result = per_diem_limit_checker(items, "tier1")
        assert result["any_exceeded"] is True
        assert result["total_deducted"] == 80.0  # 380 - 300

    def test_meals_over_tier1_limit(self):
        items = [{"category": "meals", "amount": 135.0, "date": "2026-06-20"}]
        result = per_diem_limit_checker(items, "tier1")
        assert result["total_deducted"] == 35.0  # 135 - 100

    def test_tier3_stricter_limits(self):
        items = [{"category": "hotel", "amount": 150.0, "date": "2026-07-01"}]
        result_t3 = per_diem_limit_checker(items, "tier3")
        result_t1 = per_diem_limit_checker(items, "tier1")
        assert result_t3["total_deducted"] > result_t1["total_deducted"]

    def test_unknown_tier_returns_error(self):
        result = per_diem_limit_checker([{"category": "hotel", "amount": 100.0, "date": "2026-06-15"}], "tier99")
        assert "error" in result

    def test_returns_per_item_breakdown(self):
        items = [
            {"category": "hotel", "amount": 200.0, "date": "2026-06-15"},
            {"category": "meals", "amount": 80.0, "date": "2026-06-15"},
        ]
        result = per_diem_limit_checker(items, "tier2")
        assert len(result["items"]) == 2
        for item in result["items"]:
            assert "claimed_amount" in item
            assert "approved_amount" in item
            assert "exceeded" in item


# ---------------------------------------------------------------------------
# Tool 4: duplicate_detector
# ---------------------------------------------------------------------------

class TestDuplicateDetector:
    def test_no_duplicate_on_empty_store(self):
        result = duplicate_detector("E001", "2026-06-15", "2026-06-17")
        assert result["is_duplicate"] is False
        assert result["conflicting_claims"] == []

    def test_detects_exact_duplicate(self):
        store = get_claim_store()
        store.seed([{
            "employee_id": "E001",
            "claim_id": "CLM-001",
            "trip_start": "2026-06-15",
            "trip_end": "2026-06-17",
            "decision": "APPROVE",
        }])
        result = duplicate_detector("E001", "2026-06-15", "2026-06-17")
        assert result["is_duplicate"] is True
        assert any(c["claim_id"] == "CLM-001" for c in result["conflicting_claims"])

    def test_detects_overlapping_dates(self):
        store = get_claim_store()
        store.seed([{
            "employee_id": "E002",
            "claim_id": "CLM-010",
            "trip_start": "2026-07-10",
            "trip_end": "2026-07-15",
            "decision": "APPROVE",
        }])
        # New claim overlaps (July 13-18 overlaps July 10-15)
        result = duplicate_detector("E002", "2026-07-13", "2026-07-18")
        assert result["is_duplicate"] is True

    def test_no_duplicate_different_employee(self):
        store = get_claim_store()
        store.seed([{
            "employee_id": "E001",
            "claim_id": "CLM-001",
            "trip_start": "2026-06-15",
            "trip_end": "2026-06-17",
            "decision": "APPROVE",
        }])
        result = duplicate_detector("E002", "2026-06-15", "2026-06-17")
        assert result["is_duplicate"] is False

    def test_no_duplicate_non_overlapping_dates(self):
        store = get_claim_store()
        store.seed([{
            "employee_id": "E001",
            "claim_id": "CLM-001",
            "trip_start": "2026-06-15",
            "trip_end": "2026-06-17",
            "decision": "APPROVE",
        }])
        result = duplicate_detector("E001", "2026-06-20", "2026-06-22")
        assert result["is_duplicate"] is False


# ---------------------------------------------------------------------------
# Tool 5: approval_threshold_check
# ---------------------------------------------------------------------------

class TestApprovalThresholdCheck:
    def test_junior_within_self_approve(self):
        result = approval_threshold_check(400.0, "junior")
        assert result["can_self_approve"] is True
        assert result["required_approver"] == "self"

    def test_junior_requires_manager(self):
        result = approval_threshold_check(1000.0, "junior")
        assert result["can_self_approve"] is False
        assert result["required_approver"] == "manager"

    def test_senior_within_self_approve(self):
        result = approval_threshold_check(1800.0, "senior")
        assert result["can_self_approve"] is True

    def test_senior_requires_director(self):
        result = approval_threshold_check(6000.0, "senior")
        assert result["required_approver"] == "director"

    def test_manager_requires_director(self):
        result = approval_threshold_check(8000.0, "manager")
        assert result["required_approver"] == "director"

    def test_returns_threshold_info(self):
        result = approval_threshold_check(500.0, "junior")
        assert "self_approve_limit" in result
        assert "required_approver" in result
        assert "requires_approval" in result


# ---------------------------------------------------------------------------
# Dispatcher
# ---------------------------------------------------------------------------

class TestDispatchTool:
    def test_dispatches_known_tool(self):
        result = dispatch_tool("approval_threshold_check", {"total_amount": 500.0, "employee_level": "junior"})
        assert "required_approver" in result

    def test_unknown_tool_returns_error(self):
        result = dispatch_tool("nonexistent_tool", {})
        assert "error" in result

    def test_bad_args_returns_error(self):
        result = dispatch_tool("per_diem_limit_checker", {"items": "not_a_list", "destination_tier": "tier1"})
        assert "error" in result
