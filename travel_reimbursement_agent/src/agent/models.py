from __future__ import annotations

from typing import Literal, Optional
from pydantic import BaseModel, Field


class ReceiptMetadata(BaseModel):
    receipt_id: str
    category: str
    date: Optional[str] = None
    amount: Optional[float] = None
    vendor: Optional[str] = None
    attachment_status: str = "attached"  # "attached" | "missing" | "damaged"


class ClaimItem(BaseModel):
    category: str  # flight | hotel | meals | transport | other
    description: str
    amount: float
    date: str
    vendor: str
    days: int = 1  # number of days/nights this item covers


class ClaimInput(BaseModel):
    claim_id: str
    employee_id: str
    employee_name: str
    employee_level: Literal["junior", "senior", "manager", "director", "vp"]
    trip_start: str  # YYYY-MM-DD
    trip_end: str    # YYYY-MM-DD
    destination: str
    destination_tier: Literal["tier1", "tier2", "tier3"]
    total_claimed: float
    purpose: str
    notes: Optional[str] = None
    items: list[ClaimItem]
    receipts: list[ReceiptMetadata]


class Deduction(BaseModel):
    category: str
    amount: float
    reason: str


class AuditEntry(BaseModel):
    tool: str
    input: dict
    output: dict
    timestamp: str


class ClaimDecision(BaseModel):
    claim_id: str
    decision: Literal["APPROVE", "PARTIALLY_APPROVE", "REJECT", "MANUAL_REVIEW"]
    approved_amount: float
    rejected_amount: float
    deductions: list[Deduction] = Field(default_factory=list)
    missing_documents: list[str] = Field(default_factory=list)
    policy_references: list[str] = Field(default_factory=list)
    confidence: float = Field(ge=0.0, le=1.0)
    explanation: str
    requires_senior_approval: bool = False
    audit_trail: list[AuditEntry] = Field(default_factory=list)
    processed_at: str
