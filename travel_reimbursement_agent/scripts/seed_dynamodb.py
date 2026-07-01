#!/usr/bin/env python3
"""
Seed DynamoDB with sample claim records for AWS mode testing.
This pre-populates claim CLM-001 so claim CLM-005 triggers the duplicate detector.

Usage:
    python scripts/seed_dynamodb.py --table travel-claims --region us-east-1
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

SEED_RECORDS = [
    {
        "employee_id": "E001",
        "claim_id": "CLM-001",
        "trip_start": "2026-06-15",
        "trip_end": "2026-06-17",
        "decision": "APPROVE",
        "approved_amount": "1290.0",
        "processed_at": "2026-07-01T08:00:00Z",
    }
]


def seed(table_name: str, region: str) -> None:
    import boto3
    dynamodb = boto3.resource("dynamodb", region_name=region)
    table = dynamodb.Table(table_name)

    for record in SEED_RECORDS:
        table.put_item(Item=record)
        print(f"Seeded: {record['claim_id']} for employee {record['employee_id']}")

    print(f"Done — {len(SEED_RECORDS)} records written to {table_name}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Seed DynamoDB for duplicate detection demo")
    parser.add_argument("--table", default="travel-claims", help="DynamoDB table name")
    parser.add_argument("--region", default="us-east-1", help="AWS region")
    args = parser.parse_args()
    seed(args.table, args.region)
