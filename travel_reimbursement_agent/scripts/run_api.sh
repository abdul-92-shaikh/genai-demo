#!/usr/bin/env bash
# Start only the FastAPI server on port 8001 with hot-reload.
set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_ROOT"

if [ -f ".venv/bin/activate" ]; then
    source .venv/bin/activate
else
    echo "ERROR: .venv not found. Run: bash scripts/setup_local.sh"; exit 1
fi

if [ ! -f ".env" ]; then
    echo "ERROR: .env not found. Copy .env.example → .env and set ANTHROPIC_API_KEY."; exit 1
fi

echo "Starting FastAPI + Agent at http://localhost:8001"
echo "API docs:  http://localhost:8001/docs"
echo "Health:    http://localhost:8001/health"
echo ""

uvicorn src.api.main:app --host 0.0.0.0 --port 8001 --reload
