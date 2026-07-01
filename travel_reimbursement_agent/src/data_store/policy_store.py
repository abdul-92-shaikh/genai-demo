"""
Policy document loader.
Local mode: reads from data/policy/travel_policy.md
AWS mode:   reads from S3
"""

from __future__ import annotations
import logging
from pathlib import Path

logger = logging.getLogger(__name__)
_cache: str | None = None


def load_policy() -> str:
    global _cache
    if _cache is not None:
        return _cache

    from ..config import get_config
    cfg = get_config()

    if cfg.USE_LOCAL_DATA:
        path = Path(cfg.POLICY_FILE)
        if not path.exists():
            raise FileNotFoundError(f"Policy file not found: {path}")
        _cache = path.read_text(encoding="utf-8")
        logger.info("Loaded policy from local file: %s", path)
    else:
        import boto3
        s3 = boto3.client("s3", region_name=cfg.AWS_REGION)
        obj = s3.get_object(Bucket=cfg.S3_POLICY_BUCKET, Key="travel_policy.md")
        _cache = obj["Body"].read().decode("utf-8")
        logger.info("Loaded policy from S3: s3://%s/travel_policy.md", cfg.S3_POLICY_BUCKET)

    return _cache


def invalidate_cache() -> None:
    global _cache
    _cache = None
