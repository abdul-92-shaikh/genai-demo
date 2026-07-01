"""
FastAPI application — runs locally via uvicorn or in AWS Lambda via Mangum.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from ..agent.models import ClaimInput, ClaimDecision
from ..agent.agent import process_claim
from ..data_store.claim_store import get_claim_store

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(
    title="Travel Reimbursement Approval Agent",
    description=(
        "Evaluates employee travel reimbursement claims against company policy "
        "and returns structured approval decisions."
    ),
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "travel-reimbursement-agent"}


@app.post("/claims/evaluate", response_model=ClaimDecision)
def evaluate_claim(claim: ClaimInput) -> ClaimDecision:
    """
    Submit a travel reimbursement claim for AI evaluation.

    The agent will:
    1. Look up relevant policy sections
    2. Check receipt completeness
    3. Validate per-diem limits
    4. Detect duplicate submissions
    5. Check approval thresholds

    Returns a structured decision with explanation and audit trail.
    """
    logger.info("Evaluating claim %s for employee %s", claim.claim_id, claim.employee_id)
    try:
        decision = process_claim(claim)
        logger.info(
            "Claim %s → %s (confidence=%.2f, approved=$%.2f)",
            claim.claim_id,
            decision.decision,
            decision.confidence,
            decision.approved_amount,
        )
        return decision
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        logger.exception("Unexpected error processing claim %s", claim.claim_id)
        raise HTTPException(status_code=500, detail=f"Internal error: {exc}")


@app.get("/claims/{claim_id}")
def get_claim(claim_id: str, employee_id: str) -> dict[str, Any]:
    """Retrieve a previously processed claim by ID and employee ID."""
    store = get_claim_store()
    record = store.get(employee_id, claim_id)
    if record is None:
        raise HTTPException(status_code=404, detail=f"Claim {claim_id} not found")
    return record


@app.get("/claims")
def list_claims() -> dict[str, Any]:
    """List all claims in the store (demo / admin endpoint)."""
    store = get_claim_store()
    return {"claims": store.all_claims(), "count": len(store.all_claims())}


@app.get("/policy")
def get_policy() -> dict[str, str]:
    """Return the current travel policy document."""
    from ..data_store.policy_store import load_policy
    return {"policy": load_policy()}
