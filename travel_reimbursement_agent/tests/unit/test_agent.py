"""Unit tests for the LangChain 1.x agent loop — LLM and graph are mocked."""

from __future__ import annotations

import json
from unittest.mock import MagicMock, patch

import pytest
from langchain_core.messages import AIMessage, ToolMessage

from src.agent.models import ClaimInput
from src.agent.agent import process_claim


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_graph(final_text: str, tool_steps: list[tuple] | None = None) -> MagicMock:
    """
    Return a mock CompiledStateGraph whose invoke() returns a realistic
    message list.

    tool_steps: list of (tool_name, tool_input_dict, tool_output_str_or_dict)
    """
    messages: list = []
    for (name, inp, out) in (tool_steps or []):
        call_id = f"call_{name}"
        messages.append(AIMessage(content="", tool_calls=[{
            "id": call_id, "name": name, "args": inp, "type": "tool_call",
        }]))
        content = json.dumps(out) if isinstance(out, (dict, list)) else str(out)
        messages.append(ToolMessage(content=content, tool_call_id=call_id))
    messages.append(AIMessage(content=final_text))

    graph = MagicMock()
    graph.invoke = MagicMock(return_value={"messages": messages})
    return graph


APPROVE_JSON = json.dumps({
    "claim_id": "CLM-001",
    "decision": "APPROVE",
    "approved_amount": 1290.0,
    "rejected_amount": 0.0,
    "deductions": [],
    "missing_documents": [],
    "policy_references": ["§4.1 Hotel Nightly Rate Limits", "§5.1 Daily Meal Limits"],
    "confidence": 0.95,
    "explanation": "All items within policy limits. Receipts complete.",
    "requires_senior_approval": False,
})

PARTIAL_JSON = json.dumps({
    "claim_id": "CLM-002",
    "decision": "PARTIALLY_APPROVE",
    "approved_amount": 2055.0,
    "rejected_amount": 235.0,
    "deductions": [
        {"category": "hotel", "amount": 160.0, "reason": "Exceeds $300/night Tier 1 limit"},
        {"category": "meals", "amount": 55.0,  "reason": "Exceeds $100/day Tier 1 limit"},
    ],
    "missing_documents": [],
    "policy_references": ["§4.1 Hotel Nightly Rate Limits"],
    "confidence": 0.91,
    "explanation": "Hotel and meals reduced to Tier 1 per-diem limits.",
    "requires_senior_approval": False,
})

REJECT_JSON = json.dumps({
    "claim_id": "CLM-003",
    "decision": "REJECT",
    "approved_amount": 0.0,
    "rejected_amount": 890.0,
    "deductions": [],
    "missing_documents": [],
    "policy_references": ["§1 Purpose — personal travel not reimbursable"],
    "confidence": 0.99,
    "explanation": "Personal vacation is not a reimbursable business expense.",
    "requires_senior_approval": False,
})


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

class TestAgentLoop:
    def test_approve_decision_parsed(self, claim_approve):
        claim = ClaimInput(**claim_approve)
        with patch("src.agent.agent._get_llm", return_value=MagicMock()), \
             patch("src.agent.agent.create_agent", return_value=_make_graph(APPROVE_JSON)):
            decision = process_claim(claim)

        assert decision.decision == "APPROVE"
        assert decision.claim_id == "CLM-001"
        assert decision.approved_amount == 1290.0
        assert decision.confidence == 0.95
        assert decision.requires_senior_approval is False

    def test_partial_approve_with_deductions(self, claim_partial):
        claim = ClaimInput(**claim_partial)
        with patch("src.agent.agent._get_llm", return_value=MagicMock()), \
             patch("src.agent.agent.create_agent", return_value=_make_graph(PARTIAL_JSON)):
            decision = process_claim(claim)

        assert decision.decision == "PARTIALLY_APPROVE"
        assert len(decision.deductions) == 2
        assert decision.rejected_amount == 235.0

    def test_reject_decision_parsed(self, claim_reject):
        claim = ClaimInput(**claim_reject)
        with patch("src.agent.agent._get_llm", return_value=MagicMock()), \
             patch("src.agent.agent.create_agent", return_value=_make_graph(REJECT_JSON)):
            decision = process_claim(claim)

        assert decision.decision == "REJECT"
        assert decision.approved_amount == 0.0

    def test_tool_calls_build_audit_trail(self, claim_approve):
        """AIMessage tool_calls + ToolMessages in result["messages"] → AuditEntry list."""
        claim = ClaimInput(**claim_approve)
        steps = [
            ("policy_lookup",
             {"category": "hotel", "query": "nightly rate"},
             {"found": True, "matching_sections": []}),
            ("approval_threshold_check",
             {"total_amount": 1290.0, "employee_level": "senior"},
             {"required_approver": "self", "can_self_approve": True}),
        ]
        with patch("src.agent.agent._get_llm", return_value=MagicMock()), \
             patch("src.agent.agent.create_agent", return_value=_make_graph(APPROVE_JSON, steps)):
            decision = process_claim(claim)

        assert len(decision.audit_trail) == 2
        assert decision.audit_trail[0].tool == "policy_lookup"
        assert decision.audit_trail[1].tool == "approval_threshold_check"
        assert decision.audit_trail[1].input["employee_level"] == "senior"

    def test_fallback_on_agent_exception(self, claim_approve):
        claim = ClaimInput(**claim_approve)
        failing_graph = MagicMock()
        failing_graph.invoke = MagicMock(side_effect=Exception("LLM service unavailable"))

        with patch("src.agent.agent._get_llm", return_value=MagicMock()), \
             patch("src.agent.agent.create_agent", return_value=failing_graph):
            decision = process_claim(claim)

        assert decision.decision == "MANUAL_REVIEW"
        assert "Agent error" in decision.explanation

    def test_fallback_on_unparseable_output(self, claim_approve):
        claim = ClaimInput(**claim_approve)
        with patch("src.agent.agent._get_llm", return_value=MagicMock()), \
             patch("src.agent.agent.create_agent",
                   return_value=_make_graph("Sorry, I cannot determine a decision.")):
            decision = process_claim(claim)

        assert decision.decision == "MANUAL_REVIEW"

    def test_json_embedded_in_text_extracted(self, claim_approve):
        """Agent sometimes wraps JSON in prose — _extract_json should handle it."""
        claim = ClaimInput(**claim_approve)
        wrapped = f"Here is my decision:\n\n{APPROVE_JSON}\n\nHope that helps."
        with patch("src.agent.agent._get_llm", return_value=MagicMock()), \
             patch("src.agent.agent.create_agent", return_value=_make_graph(wrapped)):
            decision = process_claim(claim)

        assert decision.decision == "APPROVE"

    def test_non_json_tool_observation_handled(self, claim_approve):
        """ToolMessage with plain text (not JSON) must not crash the agent."""
        claim = ClaimInput(**claim_approve)
        steps = [
            ("policy_lookup",
             {"category": "meals", "query": "limits"},
             "Policy text result — not JSON"),
        ]
        with patch("src.agent.agent._get_llm", return_value=MagicMock()), \
             patch("src.agent.agent.create_agent",
                   return_value=_make_graph(APPROVE_JSON, steps)):
            decision = process_claim(claim)

        assert len(decision.audit_trail) == 1
        assert "raw" in decision.audit_trail[0].output

    def test_empty_messages_returns_fallback(self, claim_approve):
        """If agent returns no messages at all, fallback to MANUAL_REVIEW."""
        claim = ClaimInput(**claim_approve)
        empty_graph = MagicMock()
        empty_graph.invoke = MagicMock(return_value={"messages": []})

        with patch("src.agent.agent._get_llm", return_value=MagicMock()), \
             patch("src.agent.agent.create_agent", return_value=empty_graph):
            decision = process_claim(claim)

        assert decision.decision == "MANUAL_REVIEW"
