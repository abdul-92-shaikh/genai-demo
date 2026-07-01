#!/usr/bin/env bash
# Set up local development environment
set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_ROOT"

GREEN='\033[0;32m'; YELLOW='\033[1;33m'; RED='\033[0;31m'; NC='\033[0m'

echo -e "${GREEN}=== Travel Reimbursement Agent — Local Setup ===${NC}"

# Check Python
if ! command -v python3 &>/dev/null; then
    echo -e "${RED}Python 3 not found. Please install Python 3.12+${NC}"; exit 1
fi
PYTHON_VER=$(python3 --version | awk '{print $2}')
echo "Python: $PYTHON_VER"

# Create virtualenv
if [ ! -d ".venv" ]; then
    echo -e "\n${YELLOW}Creating virtual environment...${NC}"
    python3 -m venv .venv
fi

source .venv/bin/activate

# Install dependencies
echo -e "\n${YELLOW}Installing dependencies...${NC}"
pip install --upgrade pip --quiet
pip install -r requirements-dev.txt --quiet
echo "Dependencies installed."

# Copy .env if missing
if [ ! -f ".env" ]; then
    echo -e "\n${YELLOW}Creating .env from .env.example...${NC}"
    cp .env.example .env
    echo -e "${RED}ACTION REQUIRED: Edit .env and set your ANTHROPIC_API_KEY${NC}"
else
    echo -e "\n.env already exists — skipping copy."
fi

echo -e "\n${GREEN}=== Setup complete! ===${NC}"
echo ""
echo "Next steps:"
echo "  1. Edit .env: set ANTHROPIC_API_KEY=sk-ant-..."
echo "  2. Run both server + UI: bash scripts/run_local.sh"
echo "  3. Run unit tests:       pytest tests/unit/ -v"
echo "  4. Run evaluation:       python tests/evaluation/evaluate.py"
