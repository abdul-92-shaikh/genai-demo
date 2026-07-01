from functools import lru_cache
from pathlib import Path
from pydantic_settings import BaseSettings

BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    # LLM backend
    ANTHROPIC_API_KEY: str = ""
    USE_BEDROCK: bool = False
    BEDROCK_MODEL_ID: str = "anthropic.claude-3-5-sonnet-20241022-v2:0"
    ANTHROPIC_MODEL_ID: str = "claude-haiku-4-5-20251001"
    AWS_REGION: str = "us-east-1"

    # Storage
    USE_LOCAL_DATA: bool = True
    DYNAMODB_TABLE_NAME: str = "travel-claims"
    S3_POLICY_BUCKET: str = "travel-policy-docs"

    # Local data paths
    POLICY_FILE: Path = BASE_DIR / "data" / "policy" / "travel_policy.md"
    LIMITS_FILE: Path = BASE_DIR / "data" / "limits" / "per_diem_limits.json"
    APPROVAL_MATRIX_FILE: Path = BASE_DIR / "data" / "limits" / "approval_matrix.json"
    CLAIMS_DIR: Path = BASE_DIR / "data" / "claims"

    # Agent tuning
    MAX_AGENT_ITERATIONS: int = 10
    LOG_LEVEL: str = "INFO"

    # API
    API_BASE_URL: str = "http://localhost:8000"

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}


@lru_cache(maxsize=1)
def get_config() -> Settings:
    return Settings()
