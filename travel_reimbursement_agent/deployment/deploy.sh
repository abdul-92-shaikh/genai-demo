#!/usr/bin/env bash
# Deploy the Travel Reimbursement Agent to AWS using CDK
# Prerequisites: AWS CLI configured, Node.js installed (for CDK CLI)

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
CDK_DIR="$SCRIPT_DIR/cdk"

# Colours
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

echo -e "${GREEN}=== Travel Reimbursement Agent — AWS Deploy ===${NC}"

# 1. Ensure AWS CDK CLI is installed
if ! command -v cdk &>/dev/null; then
    echo "Installing AWS CDK CLI..."
    npm install -g aws-cdk
fi

# 2. Install CDK Python dependencies
echo -e "\n${YELLOW}Installing CDK dependencies...${NC}"
pip install -r "$CDK_DIR/requirements.txt" --quiet

# 3. Bootstrap CDK (idempotent — safe to re-run)
echo -e "\n${YELLOW}Bootstrapping CDK (if needed)...${NC}"
cd "$CDK_DIR"
cdk bootstrap

# 4. Deploy stack
echo -e "\n${YELLOW}Deploying stack...${NC}"
cdk deploy --require-approval never --outputs-file "$PROJECT_ROOT/cdk-outputs.json"

# 5. Print outputs
if [ -f "$PROJECT_ROOT/cdk-outputs.json" ]; then
    echo -e "\n${GREEN}=== Deployment Complete ===${NC}"
    echo "Stack outputs:"
    cat "$PROJECT_ROOT/cdk-outputs.json"

    API_URL=$(python3 -c "
import json, sys
data = json.load(open('$PROJECT_ROOT/cdk-outputs.json'))
stack = list(data.values())[0]
print(stack.get('ApiUrl', 'Not found'))
" 2>/dev/null || echo "")

    if [ -n "$API_URL" ]; then
        echo -e "\n${GREEN}API URL: $API_URL${NC}"
        echo ""
        echo "Next steps:"
        echo "  1. Update API_BASE_URL=$API_URL in your .env"
        echo "  2. Run: python tests/evaluation/evaluate.py --api $API_URL"
        echo "  3. Run UI: streamlit run src/ui/app.py  (then set API URL in sidebar)"
    fi
fi
