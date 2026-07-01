#!/usr/bin/env bash
# Start all local services:
#   - FastAPI  (port 8001, hot-reload — agent + REST API)
#   - Streamlit (port 8501 — UI)
# Press Ctrl+C to stop everything.
set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_ROOT"

GREEN='\033[0;32m'; YELLOW='\033[1;33m'; RED='\033[0;31m'; NC='\033[0m'

# Activate venv
if [ -f ".venv/bin/activate" ]; then
    source .venv/bin/activate
else
    echo -e "${RED}ERROR: .venv not found. Run: bash scripts/setup_local.sh${NC}"; exit 1
fi

# Check .env
if [ ! -f ".env" ]; then
    echo -e "${RED}ERROR: .env not found. Copy .env.example → .env and set ANTHROPIC_API_KEY.${NC}"; exit 1
fi

# Warn if ports are already taken
for PORT in 8001 8501; do
    if ss -tlnp 2>/dev/null | grep -q ":${PORT} "; then
        echo -e "${YELLOW}WARNING: Port ${PORT} is already in use.${NC}"
    fi
done

echo -e "${GREEN}"
echo "╔══════════════════════════════════════════════════════════╗"
echo "║      Travel Reimbursement Agent — Local Mode             ║"
echo "╠══════════════════════════════════════════════════════════╣"
echo "║  FastAPI   (agent + API)    →  http://localhost:8001    ║"
echo "║  API Docs  (Swagger UI)     →  http://localhost:8001/docs ║"
echo "║  Streamlit (UI)             →  http://localhost:8501    ║"
echo "╚══════════════════════════════════════════════════════════╝"
echo -e "${NC}"
echo "Press Ctrl+C to stop all services."
echo ""

cleanup() {
    echo -e "\n${YELLOW}Stopping all services...${NC}"
    kill "$API_PID" "$UI_PID" 2>/dev/null || true
    wait "$API_PID" "$UI_PID" 2>/dev/null || true
    echo "All services stopped."
    exit 0
}
trap cleanup INT TERM

# --- 1. FastAPI (port 8001) ---
uvicorn src.api.main:app --host 0.0.0.0 --port 8001 --reload \
    > /tmp/travel_api.log 2>&1 &
API_PID=$!
echo -e "[ ${GREEN}✓${NC} ] FastAPI starting (PID $API_PID) — logs: /tmp/travel_api.log"

for i in $(seq 1 15); do
    if curl -sf http://localhost:8001/health > /dev/null 2>&1; then
        echo -e "[ ${GREEN}✓${NC} ] FastAPI ready at http://localhost:8001"
        break
    fi
    sleep 1
done

# --- 2. Streamlit UI (port 8501) ---
STREAMLIT_EMAIL="" streamlit run src/ui/app.py \
    --server.port 8501 \
    --server.address 0.0.0.0 \
    --server.headless true \
    > /tmp/travel_ui.log 2>&1 &
UI_PID=$!
echo -e "[ ${GREEN}✓${NC} ] Streamlit starting (PID $UI_PID) — logs: /tmp/travel_ui.log"

echo ""
echo -e "All services running. Open ${GREEN}http://localhost:8501${NC} to test."
echo ""

wait "$API_PID" "$UI_PID"
