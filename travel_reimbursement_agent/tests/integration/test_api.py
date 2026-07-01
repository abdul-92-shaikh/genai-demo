"""Integration tests for the FastAPI endpoints — no real LLM calls (mocked)."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent.parent
CLAIMS_DIR = ROOT / "data" / "claims"


def _load_claim(filename: str) -> dict:
    return json.loads((CLAIMS_DIR / filename).read_text())


def _mock_decision(claim_id: str = "CLM-001", decision: str = "APPROVE") -> dict:
    return {
        "claim_id": claim_id,
        "decision": decision,
        "approved_amount": 1290.0,
        "rejected_amount": 0.0,
        "deductions": [],
        "missing_documents": [],
        "policy_references": ["§4.1 Hotel Nightly Rate Limits"],
        "confidence": 0.95,
        "explanation": "All items within policy limits.",
        "requires_senior_approval": False,
        "audit_trail": [],
        "processed_at": "2026-07-01T10:00:00Z",
    }


@pytest.fixture
def client():
    from src.api.main import app
    return TestClient(app)


class TestHealthEndpoint:
    def test_health_returns_ok(self, client):
        resp = client.get("/health")
        assert resp.status_code == 200
        assert resp.json()["status"] == "ok"


class TestEvaluateEndpoint:
    def test_valid_claim_returns_decision(self, client):
        claim_data = _load_claim("claim_001_approve.json")

        from src.agent.models import ClaimDecision, AuditEntry
        mock_decision = ClaimDecision(**_mock_decision("CLM-001"))

        with patch("src.api.main.process_claim", MagicMock(return_value=mock_decision)):
            resp = client.post("/claims/evaluate", json=claim_data)

        assert resp.status_code == 200
        body = resp.json()
        assert body["claim_id"] == "CLM-001"
        assert body["decision"] in ("APPROVE", "PARTIALLY_APPROVE", "REJECT", "MANUAL_REVIEW")
        assert "approved_amount" in body
        assert "explanation" in body
        assert "audit_trail" in body

    def test_invalid_json_body_returns_422(self, client):
        resp = client.post("/claims/evaluate", json={"invalid": "data"})
        assert resp.status_code == 422

    def test_missing_required_field_returns_422(self, client):
        claim_data = _load_claim("claim_001_approve.json")
        del claim_data["employee_id"]
        resp = client.post("/claims/evaluate", json=claim_data)
        assert resp.status_code == 422

    def test_agent_error_returns_500(self, client):
        claim_data = _load_claim("claim_001_approve.json")
        with patch("src.api.main.process_claim", MagicMock(side_effect=RuntimeError("LLM failure"))):
            resp = client.post("/claims/evaluate", json=claim_data)
        assert resp.status_code == 500

    def test_response_schema_complete(self, client):
        claim_data = _load_claim("claim_002_partial.json")
        from src.agent.models import ClaimDecision
        mock_decision = ClaimDecision(**_mock_decision("CLM-002", "PARTIALLY_APPROVE"))

        with patch("src.api.main.process_claim", MagicMock(return_value=mock_decision)):
            resp = client.post("/claims/evaluate", json=claim_data)

        body = resp.json()
        required_keys = [
            "claim_id", "decision", "approved_amount", "rejected_amount",
            "deductions", "missing_documents", "policy_references",
            "confidence", "explanation", "requires_senior_approval", "audit_trail",
        ]
        for key in required_keys:
            assert key in body, f"Missing key: {key}"


class TestGetClaimEndpoint:
    def test_existing_claim_returns_record(self, client):
        from src.data_store.claim_store import get_claim_store
        store = get_claim_store()
        store.seed([{
            "employee_id": "E001",
            "claim_id": "CLM-001",
            "trip_start": "2026-06-15",
            "trip_end": "2026-06-17",
            "decision": "APPROVE",
            "approved_amount": 1290.0,
            "processed_at": "2026-07-01T10:00:00Z",
        }])
        resp = client.get("/claims/CLM-001", params={"employee_id": "E001"})
        assert resp.status_code == 200
        assert resp.json()["claim_id"] == "CLM-001"

    def test_nonexistent_claim_returns_404(self, client):
        resp = client.get("/claims/NONEXISTENT", params={"employee_id": "E999"})
        assert resp.status_code == 404


class TestListClaimsEndpoint:
    def test_list_returns_dict(self, client):
        resp = client.get("/claims")
        assert resp.status_code == 200
        body = resp.json()
        assert "claims" in body
        assert "count" in body
        assert isinstance(body["claims"], list)


class TestPolicyEndpoint:
    def test_policy_returns_text(self, client):
        resp = client.get("/policy")
        assert resp.status_code == 200
        body = resp.json()
        assert "policy" in body
        assert len(body["policy"]) > 100  # non-empty policy text
