"""
Claim persistence layer.

Local mode:  in-memory dict (module-level singleton; resets on process restart).
AWS mode:    DynamoDB table with PK=employee_id, SK=claim_id.

The store is used by:
  - duplicate_detector tool — to check for overlapping trips
  - agent.py              — to save processed claims after a decision
"""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

logger = logging.getLogger(__name__)


class InMemoryClaimStore:
    """Thread-safe enough for a single-process demo server."""

    def __init__(self) -> None:
        # Keyed by (employee_id, claim_id)
        self._records: dict[tuple[str, str], dict] = {}

    def save(self, claim: Any, decision: Any) -> None:
        key = (claim.employee_id, claim.claim_id)
        self._records[key] = {
            "employee_id": claim.employee_id,
            "claim_id": claim.claim_id,
            "trip_start": claim.trip_start,
            "trip_end": claim.trip_end,
            "decision": decision.decision,
            "approved_amount": decision.approved_amount,
            "processed_at": decision.processed_at,
        }
        logger.debug("Stored claim %s for employee %s", claim.claim_id, claim.employee_id)

    def find_overlapping(self, employee_id: str, trip_start: str, trip_end: str) -> list[dict]:
        """Return claims for the same employee whose dates overlap [trip_start, trip_end]."""
        results = []
        try:
            start = datetime.fromisoformat(trip_start)
            end = datetime.fromisoformat(trip_end)
        except ValueError:
            return []

        for (eid, cid), rec in self._records.items():
            if eid != employee_id:
                continue
            try:
                rec_start = datetime.fromisoformat(rec["trip_start"])
                rec_end = datetime.fromisoformat(rec["trip_end"])
            except (ValueError, KeyError):
                continue

            # Overlap check: two ranges overlap if start1 <= end2 AND start2 <= end1
            if start <= rec_end and rec_start <= end:
                results.append({
                    "claim_id": cid,
                    "trip_start": rec["trip_start"],
                    "trip_end": rec["trip_end"],
                    "decision": rec.get("decision"),
                })

        return results

    def get(self, employee_id: str, claim_id: str) -> dict | None:
        return self._records.get((employee_id, claim_id))

    def all_claims(self) -> list[dict]:
        return list(self._records.values())

    def seed(self, records: list[dict]) -> None:
        """Pre-seed the store (e.g., for demo/test purposes)."""
        for rec in records:
            key = (rec["employee_id"], rec["claim_id"])
            self._records[key] = rec


class DynamoDBClaimStore:
    def __init__(self) -> None:
        from ..config import get_config
        import boto3
        cfg = get_config()
        self._table = boto3.resource("dynamodb", region_name=cfg.AWS_REGION).Table(
            cfg.DYNAMODB_TABLE_NAME
        )

    def save(self, claim: Any, decision: Any) -> None:
        self._table.put_item(Item={
            "employee_id": claim.employee_id,
            "claim_id": claim.claim_id,
            "trip_start": claim.trip_start,
            "trip_end": claim.trip_end,
            "decision": decision.decision,
            "approved_amount": str(decision.approved_amount),
            "processed_at": decision.processed_at,
        })

    def find_overlapping(self, employee_id: str, trip_start: str, trip_end: str) -> list[dict]:
        from boto3.dynamodb.conditions import Key
        resp = self._table.query(
            KeyConditionExpression=Key("employee_id").eq(employee_id)
        )
        results = []
        try:
            start = datetime.fromisoformat(trip_start)
            end = datetime.fromisoformat(trip_end)
        except ValueError:
            return []

        for item in resp.get("Items", []):
            try:
                rec_start = datetime.fromisoformat(item["trip_start"])
                rec_end = datetime.fromisoformat(item["trip_end"])
            except (ValueError, KeyError):
                continue
            if start <= rec_end and rec_start <= end:
                results.append({
                    "claim_id": item["claim_id"],
                    "trip_start": item["trip_start"],
                    "trip_end": item["trip_end"],
                    "decision": item.get("decision"),
                })
        return results

    def get(self, employee_id: str, claim_id: str) -> dict | None:
        resp = self._table.get_item(
            Key={"employee_id": employee_id, "claim_id": claim_id}
        )
        return resp.get("Item")

    def all_claims(self) -> list[dict]:
        resp = self._table.scan()
        return resp.get("Items", [])


_store_instance: InMemoryClaimStore | DynamoDBClaimStore | None = None


def get_claim_store() -> InMemoryClaimStore | DynamoDBClaimStore:
    global _store_instance
    if _store_instance is None:
        from ..config import get_config
        cfg = get_config()
        if cfg.USE_LOCAL_DATA:
            _store_instance = InMemoryClaimStore()
            logger.info("Using in-memory claim store (local mode)")
        else:
            _store_instance = DynamoDBClaimStore()
            logger.info("Using DynamoDB claim store (AWS mode)")
    return _store_instance


def reset_store() -> None:
    """Reset the store singleton (useful in tests)."""
    global _store_instance
    _store_instance = None
