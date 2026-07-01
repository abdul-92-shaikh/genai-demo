#!/usr/bin/env bash
# Start only the Streamlit UI on port 8501.
# Requires the FastAPI server to be running on port 8001 (run scripts/run_api.sh first).
set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_ROOT"

if [ -f ".venv/bin/activate" ]; then
    source .venv/bin/activate
else
    echo "ERROR: .venv not found. Run: bash scripts/setup_local.sh"; exit 1
fi

# Warn if FastAPI is not reachable
if ! curl -sf http://localhost:8001/health > /dev/null 2>&1; then
    echo "WARNING: FastAPI server not detected at http://localhost:8001"
    echo "         Run 'bash scripts/run_api.sh' in another terminal first."
    echo ""
fi

echo "Starting Streamlit UI at http://localhost:8501"
echo "API backend: http://localhost:8001 (set in sidebar or via API_BASE_URL in .env)"
echo ""

STREAMLIT_EMAIL="" streamlit run src/ui/app.py \
    --server.port 8501 \
    --server.address 0.0.0.0 \
    --server.headless true
