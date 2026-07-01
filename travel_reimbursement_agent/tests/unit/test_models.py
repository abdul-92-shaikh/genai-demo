from __future__ import annotations

import pytest
from pydantic import ValidationError

from src.agent.models import ClaimInput, ClaimDecision, ClaimItem, ReceiptMetadata, Deduction


class TestClaimInput:
    def test_valid_claim_parses(self, claim_approve):
        claim = ClaimInput(**claim_approve)
        assert claim.claim_id == "CLM-001"
        assert claim.employee_level == "senior"
        assert len(claim.items) > 0

    def test_invalid_employee_level_rejected(self, claim_approve):
        data = {**claim_approve, "employee_level": "intern"}
        with pytest.raises(ValidationError):
            ClaimInput(**data)

    def test_invalid_destination_tier_rejected(self, claim_approve):
        data = {**claim_approve, "destination_tier": "tier5"}
        with pytest.raises(ValidationError):
            ClaimInput(**data)

    def test_optional_notes_can_be_none(self, claim_approve):
        data = {**claim_approve, "notes": None}
        claim = ClaimInput(**data)
        assert claim.notes is None


class TestClaimDecision:
    def test_valid_decision_parses(self):
        decision = ClaimDecision(
            claim_id="CLM-001",
            decision="APPROVE",
            approved_amount=1290.0,
            rejected_amount=0.0,
            confidence=0.95,
            explanation="All items within policy limits.",
            requires_senior_approval=False,
            processed_at="2026-07-01T10:00:00Z",
        )
        assert decision.decision == "APPROVE"

    def test_invalid_decision_rejected(self):
        with pytest.raises(ValidationError):
            ClaimDecision(
                claim_id="CLM-001",
                decision="MAYBE",
                approved_amount=100.0,
                rejected_amount=0.0,
                confidence=0.5,
                explanation="test",
                requires_senior_approval=False,
                processed_at="2026-07-01T10:00:00Z",
            )

    def test_confidence_bounds_enforced(self):
        with pytest.raises(ValidationError):
            ClaimDecision(
                claim_id="CLM-001",
                decision="APPROVE",
                approved_amount=100.0,
                rejected_amount=0.0,
                confidence=1.5,  # > 1.0 — invalid
                explanation="test",
                requires_senior_approval=False,
                processed_at="2026-07-01T10:00:00Z",
            )

    def test_defaults_for_optional_lists(self):
        decision = ClaimDecision(
            claim_id="CLM-001",
            decision="REJECT",
            approved_amount=0.0,
            rejected_amount=500.0,
            confidence=0.99,
            explanation="Personal travel.",
            requires_senior_approval=False,
            processed_at="2026-07-01T10:00:00Z",
        )
        assert decision.deductions == []
        assert decision.missing_documents == []
        assert decision.policy_references == []
        assert decision.audit_trail == []

    def test_deduction_model(self):
        d = Deduction(category="meals", amount=35.0, reason="Exceeds $100/day Tier 1 limit")
        assert d.amount == 35.0


class TestReceiptMetadata:
    def test_minimal_receipt(self):
        r = ReceiptMetadata(receipt_id="R1", category="hotel", attachment_status="attached")
        assert r.receipt_id == "R1"

    def test_default_attachment_status(self):
        r = ReceiptMetadata(receipt_id="R1", category="hotel")
        assert r.attachment_status == "attached"


class TestClaimItem:
    def test_default_days(self):
        item = ClaimItem(category="flight", description="ORD-SEA", amount=720.0, date="2026-06-15", vendor="United")
        assert item.days == 1
