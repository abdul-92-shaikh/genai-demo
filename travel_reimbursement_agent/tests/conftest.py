from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

# Force local data mode for all tests — no AWS credentials needed
os.environ.setdefault("USE_LOCAL_DATA", "true")
os.environ.setdefault("USE_BEDROCK", "false")
os.environ.setdefault("ANTHROPIC_API_KEY", "test-key-not-used-in-unit-tests")

ROOT = Path(__file__).resolve().parent.parent
CLAIMS_DIR = ROOT / "data" / "claims"


def _load_claim(filename: str) -> dict:
    return json.loads((CLAIMS_DIR / filename).read_text())


@pytest.fixture
def claim_approve():
    return _load_claim("claim_001_approve.json")


@pytest.fixture
def claim_partial():
    return _load_claim("claim_002_partial.json")


@pytest.fixture
def claim_reject():
    return _load_claim("claim_003_reject.json")


@pytest.fixture
def claim_manual_review():
    return _load_claim("claim_004_manual_review.json")


@pytest.fixture
def claim_duplicate():
    return _load_claim("claim_005_duplicate.json")


@pytest.fixture(autouse=True)
def reset_claim_store():
    """Reset the in-memory claim store between tests to avoid cross-test contamination."""
    from src.data_store.claim_store import reset_store
    reset_store()
    yield
    reset_store()


@pytest.fixture
def sample_receipts_complete():
    return [
        {"receipt_id": "R1", "category": "flight", "date": "2026-06-15", "amount": 500.0, "vendor": "United", "attachment_status": "attached"},
        {"receipt_id": "R2", "category": "hotel", "date": "2026-06-15", "amount": 150.0, "vendor": "Marriott", "attachment_status": "attached"},
    ]


@pytest.fixture
def sample_receipts_incomplete():
    return [
        {"receipt_id": "R3", "category": "meals", "date": None, "amount": None, "vendor": None, "attachment_status": "missing"},
        {"receipt_id": "R4", "category": "transport", "date": "2026-06-15", "amount": 40.0, "vendor": "Uber", "attachment_status": "attached"},
    ]
