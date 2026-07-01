# Travel Reimbursement Approval Agent

An AI-powered agentic prototype that evaluates employee travel reimbursement claims against company policy and returns structured decisions: **Approve**, **Partially Approve**, **Reject**, or **Manual Review**.

**Stack:** Python 3.10+ · LangChain 1.x · Claude (Anthropic API / AWS Bedrock) · FastAPI · Streamlit · AWS CDK v2

---

## Table of Contents

1. [What This Does](#1-what-this-does)
2. [Architecture](#2-architecture)
3. [Project Structure](#3-project-structure)
4. [Quick Start — Local](#4-quick-start--local-no-aws-needed)
5. [Environment Variables](#5-environment-variables)
6. [Running the Services](#6-running-the-services)
7. [Testing the API](#7-testing-the-api)
8. [Running Tests](#8-running-tests)
9. [AWS Cloud Deployment](#9-aws-cloud-deployment)
10. [How the Agent Works](#10-how-the-agent-works)
11. [The 5 Tools](#11-the-5-tools)
12. [Sample Claims & Expected Decisions](#12-sample-claims--expected-decisions)
13. [Configuration — Limits & Thresholds](#13-configuration--limits--thresholds)
14. [Design Choices & Trade-offs](#14-design-choices--trade-offs)
15. [Assumptions & Limitations](#15-assumptions--limitations)

---

## 1. What This Does

Given a reimbursement claim JSON, the agent:

1. Looks up relevant policy sections for each expense category
2. Checks every receipt is attached and complete
3. Validates each expense item against Tier 1/2/3 per-diem daily limits
4. Detects duplicate submissions for the same employee and dates
5. Checks whether the total requires manager / director / VP sign-off
6. Returns a structured JSON decision with amounts, deductions, policy references, confidence score, and a full audit trail of every tool call

---

## 2. Architecture

### Two Run Modes

```
┌─────────────────────────────────────────────────────────────────┐
│  MODE A — Full Local (zero AWS)                                 │
│                                                                 │
│  Streamlit UI (port 8501)                                       │
│       │  HTTP                                                   │
│  FastAPI server (port 8001)                                     │
│       │                                                         │
│  LangChain Agent  ──► Anthropic API (claude-haiku-4-5)         │
│       │                                                         │
│  5 Tools ──► local JSON files + in-memory claim store          │
└─────────────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────────────┐
│  MODE B — AWS Cloud                                             │
│                                                                 │
│  Streamlit UI  ──►  API Gateway  ──►  Lambda (Mangum)          │
│                                           │                     │
│                              LangChain Agent                    │
│                                    │                            │
│                           AWS Bedrock (Claude Sonnet)           │
│                                    │                            │
│                    S3 (policy)  +  DynamoDB (claims)           │
└─────────────────────────────────────────────────────────────────┘
```

### Backend Abstraction

| Layer | Local Mode | AWS Mode |
|-------|-----------|---------|
| LLM | Anthropic API (`claude-haiku-4-5-20251001`) | AWS Bedrock (`claude-3-5-sonnet-20241022-v2:0`) |
| Policy store | `data/policy/travel_policy.md` | S3 bucket |
| Claims / dedup | Python in-memory dict | DynamoDB table |
| Server | `uvicorn` on port 8001 | Lambda + Mangum + API Gateway |

`config.py` reads env vars and returns the right client automatically — no code changes between modes.

---

## 3. Project Structure

```
travel_reimbursement_agent/
├── src/
│   ├── config.py                   # All env vars via pydantic-settings
│   ├── agent/
│   │   ├── agent.py                # ★ Main agent — LangChain 1.x tool-use loop
│   │   ├── langchain_tools.py      # @tool wrappers (LangChain schema generation)
│   │   ├── tools.py                # ★ Tool implementations (pure functions)
│   │   ├── prompts.py              # System prompt + claim formatter
│   │   └── models.py               # Pydantic I/O models
│   ├── api/
│   │   ├── main.py                 # FastAPI app + routes
│   │   └── lambda_handler.py       # Mangum entry point for AWS Lambda
│   ├── data_store/
│   │   ├── policy_store.py         # Load policy from local file or S3
│   │   └── claim_store.py          # In-memory (local) or DynamoDB (AWS)
│   └── ui/
│       └── app.py                  # Streamlit local UI
│
├── data/
│   ├── policy/travel_policy.md     # Mock corporate travel policy
│   ├── limits/
│   │   ├── per_diem_limits.json    # Tier 1/2/3 daily limits by category
│   │   └── approval_matrix.json    # Amount → approver level thresholds
│   ├── claims/                     # 5 sample claim JSONs
│   ├── receipts/                   # Mock receipt metadata
│   └── sample_outputs/             # Example API responses (for demo evidence)
│
├── deployment/
│   ├── cdk/                        # AWS CDK v2 Python stack
│   │   ├── app.py
│   │   └── stacks/travel_agent_stack.py
│   ├── Dockerfile                  # Lambda container image
│   └── deploy.sh                   # One-command deploy
│
├── tests/
│   ├── conftest.py                 # Shared fixtures
│   ├── unit/
│   │   ├── test_tools.py           # 31 tests — each tool, no LLM calls
│   │   ├── test_models.py          # Pydantic validation edge cases
│   │   └── test_agent.py           # Agent loop with mocked LLM graph
│   ├── integration/
│   │   └── test_api.py             # FastAPI TestClient — all endpoints
│   └── evaluation/
│       ├── evaluate.py             # End-to-end accuracy evaluation
│       ├── expected_outputs.json   # Ground-truth decisions per claim
│       └── report.py              # Pretty-print results + accuracy score
│
├── scripts/
│   ├── setup_local.sh              # Create venv + install deps
│   ├── run_local.sh                # Start FastAPI (8001) + Streamlit (8501)
│   ├── run_api.sh                  # Start only FastAPI
│   └── run_ui.sh                   # Start only Streamlit
│
├── Travel_Reimbursement_Agent.postman_collection.json   # 18 API test requests
├── .env.example
├── requirements.txt
└── pyproject.toml
```

---

## 4. Quick Start — Local (no AWS needed)

**Prerequisites:** Python 3.10+, an [Anthropic API key](https://console.anthropic.com/)

```bash
# 1. Enter the project directory
cd travel_reimbursement_agent

# 2. Create virtualenv and install all dependencies
bash scripts/setup_local.sh

# 3. Copy the example env file
cp .env.example .env

# 4. Add your Anthropic API key
#    Edit .env and set: ANTHROPIC_API_KEY=sk-ant-...

# 5. Start both services together
bash scripts/run_local.sh

# FastAPI  → http://localhost:8001
# Swagger  → http://localhost:8001/docs
# UI       → http://localhost:8501
```

---

## 5. Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `ANTHROPIC_API_KEY` | _(required for local)_ | Anthropic API key |
| `USE_BEDROCK` | `false` | `true` = AWS Bedrock, `false` = Anthropic direct |
| `ANTHROPIC_MODEL_ID` | `claude-haiku-4-5-20251001` | Model for local mode |
| `BEDROCK_MODEL_ID` | `anthropic.claude-3-5-sonnet-20241022-v2:0` | Model for AWS mode |
| `AWS_REGION` | `us-east-1` | AWS region for Bedrock + DynamoDB + S3 |
| `USE_LOCAL_DATA` | `true` | `true` = local files + in-memory store |
| `DYNAMODB_TABLE_NAME` | `travel-claims` | DynamoDB table name (AWS mode) |
| `S3_POLICY_BUCKET` | `travel-policy-docs` | S3 bucket for policy doc (AWS mode) |
| `POLICY_FILE` | `data/policy/travel_policy.md` | Path to policy file (local mode) |
| `LIMITS_FILE` | `data/limits/per_diem_limits.json` | Path to per-diem limits config |
| `APPROVAL_MATRIX_FILE` | `data/limits/approval_matrix.json` | Path to approval thresholds config |
| `API_BASE_URL` | `http://localhost:8001` | API URL used by Streamlit UI |

> **Note on limits:** Per-diem limits (`$180/night hotel`, `$75/day meals`, etc.) and approval thresholds are stored in JSON config files — not hardcoded in Python. Point `LIMITS_FILE` and `APPROVAL_MATRIX_FILE` to different files to switch policy versions without any code change.

Full example `.env` for local mode:

```env
ANTHROPIC_API_KEY=sk-ant-...
USE_BEDROCK=false
USE_LOCAL_DATA=true
API_BASE_URL=http://localhost:8001
```

---

## 6. Running the Services

### All services together
```bash
bash scripts/run_local.sh
```

### Individual services
```bash
# FastAPI only (port 8001, hot-reload)
bash scripts/run_api.sh

# Streamlit UI only (port 8501)
bash scripts/run_ui.sh

# MCP server only (port 8002, bonus demo)
bash scripts/run_mcp.sh
```

### Logs
```bash
tail -f /tmp/travel_api.log   # FastAPI logs
tail -f /tmp/travel_ui.log    # Streamlit logs
```

### Stop all services
```bash
fuser -k 8001/tcp 8501/tcp
```

---

## 7. Testing the API

### Swagger UI (browser)
Open **http://localhost:8001/docs** — interactive API docs with try-it-out for all endpoints.

### Postman Collection
Import `Travel_Reimbursement_Agent.postman_collection.json` into Postman. Contains **18 requests** across all endpoints:

| Folder | What's covered |
|--------|---------------|
| Health | `/health` check |
| Happy Path | CLM-001 APPROVE · CLM-002 PARTIALLY_APPROVE · CLM-003 REJECT · CLM-004 MANUAL_REVIEW · CLM-005 Duplicate |
| Edge Cases | Minimal claim · Near-threshold · All receipts missing · International with visa/insurance |
| Validation Errors | Missing fields · Invalid enum · Empty body · Negative amount |
| Claims Store | List all · Get by ID · 404 non-existent · Wrong owner |
| Policy | Get full policy document |

The collection variable `base_url` defaults to `http://localhost:8001`.

### cURL examples
```bash
# Health check
curl http://localhost:8001/health

# Submit CLM-001 (should APPROVE)
curl -X POST http://localhost:8001/claims/evaluate \
  -H "Content-Type: application/json" \
  -d @data/claims/claim_001_approve.json

# List all processed claims
curl http://localhost:8001/claims

# Get a specific claim
curl "http://localhost:8001/claims/CLM-001?employee_id=E001"

# Get the full travel policy
curl http://localhost:8001/policy
```

### API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/health` | Service health check |
| `POST` | `/claims/evaluate` | Submit claim → get AI decision |
| `GET` | `/claims` | List all processed claims |
| `GET` | `/claims/{id}?employee_id=X` | Get a specific claim |
| `GET` | `/policy` | Return full travel policy text |

---

## 8. Running Tests

### Unit tests — no LLM calls, fast (~1 second)
```bash
source .venv/bin/activate
pytest tests/unit/ -v
```
Covers: all 5 tool functions, Pydantic model validation, agent loop with mocked LLM graph. **62 tests, all pass.**

### Integration tests — mocked LLM, FastAPI TestClient
```bash
pytest tests/integration/ -v
```
Covers: all API endpoints, HTTP status codes, response schema completeness, error handling.

### All tests together
```bash
pytest tests/ -v
# Expected: 62 passed in ~1s
```

### Evaluation — real LLM calls (requires `ANTHROPIC_API_KEY`)
Runs all 5 sample claims through the live agent and compares decisions to expected outputs:

```bash
# Against local FastAPI server (must be running on port 8001)
python tests/evaluation/evaluate.py

# View the accuracy report
python tests/evaluation/report.py
```

Expected results:

| Claim | Expected | Notes |
|-------|----------|-------|
| CLM-001 | APPROVE | All within Tier 2 limits, full receipts |
| CLM-002 | PARTIALLY_APPROVE | Hotel + meals exceed Tier 1 limits |
| CLM-003 | REJECT | Personal vacation, no receipts |
| CLM-004 | MANUAL_REVIEW | Business class + missing receipt + high amount |
| CLM-005 | REJECT | Duplicate of CLM-001 (run CLM-001 first) |

> **Run CLM-001 before CLM-005.** The duplicate detector checks the in-memory store — CLM-001 must be processed first so it exists as a stored record.

---

## 9. AWS Cloud Deployment

### Prerequisites

```bash
# Install AWS CDK CLI
npm install -g aws-cdk

# Configure AWS credentials
aws configure

# Ensure Bedrock Claude model access is enabled in your account:
# AWS Console → Amazon Bedrock → Model access → Enable Claude models
```

### Deploy

```bash
# Bootstrap CDK (first time only, once per AWS account/region)
cd deployment/cdk
pip install -r requirements.txt
cdk bootstrap

# Deploy all resources (S3 + DynamoDB + Lambda + API Gateway)
cd ../..
bash deployment/deploy.sh
```

This creates:
- **S3 bucket** — stores the travel policy document
- **DynamoDB table** — persists all processed claims (PK: `employee_id`, SK: `claim_id`)
- **Lambda function** — runs the FastAPI app via Mangum, 512MB, 120s timeout
- **API Gateway** — public HTTPS endpoint proxying to Lambda
- **IAM role** — Lambda role with Bedrock `InvokeModel` + S3/DynamoDB permissions

### After deployment

```bash
# CDK outputs the API Gateway URL, e.g.:
# TravelAgentStack.ApiUrl = https://abc123.execute-api.us-east-1.amazonaws.com/prod

# Update your .env
echo "API_BASE_URL=https://abc123.execute-api.us-east-1.amazonaws.com/prod" >> .env
echo "USE_BEDROCK=true" >> .env
echo "USE_LOCAL_DATA=false" >> .env

# Seed DynamoDB with sample data (optional)
python scripts/seed_dynamodb.py --table travel-claims --region us-east-1

# Test the live endpoint
curl https://abc123.execute-api.us-east-1.amazonaws.com/prod/health

# Run evaluation against live AWS endpoint
python tests/evaluation/evaluate.py --api https://abc123.execute-api.us-east-1.amazonaws.com/prod
```

### Teardown
```bash
cd deployment/cdk
cdk destroy
```

---

## 10. How the Agent Works

The agent uses **LangChain 1.x `create_agent`** which returns a `CompiledStateGraph` (LangGraph under the hood). The graph runs a tool-use loop automatically until the model stops calling tools.

```
POST /claims/evaluate
        │
        ▼
  FastAPI route → process_claim(claim)
        │
        ▼
  create_agent(llm, tools=5_tools, system_prompt)
        │
        ▼
  agent.invoke({"messages": [claim_prompt]})
        │
   ┌────┴────────────────────────────────────┐
   │         LangGraph tool-use loop         │
   │                                         │
   │  Claude reasons about the claim         │
   │       │                                 │
   │  [tool_use] duplicate_detector(...)     │
   │       │ ← tool result                   │
   │  [tool_use] receipt_completeness_check  │
   │       │ ← tool result                   │
   │  [tool_use] per_diem_limit_checker(...) │
   │       │ ← tool result                   │
   │  [tool_use] policy_lookup(...)          │
   │       │ ← tool result                   │
   │  [tool_use] approval_threshold_check    │
   │       │ ← tool result                   │
   │  [end_turn] returns JSON decision       │
   └─────────────────────────────────────────┘
        │
        ▼
  Extract audit trail from AIMessage tool_calls
  + ToolMessages in result["messages"]
        │
        ▼
  Parse JSON → ClaimDecision model
        │
        ▼
  Save summary to claim store
        │
        ▼
  Return ClaimDecision to caller
```

The model decides which tools to call and in what order based on the claim content. It typically calls 4–5 tools per claim, making 2–3 HTTP round trips to the Anthropic API.

---

## 11. The 5 Tools

All tools are pure Python functions in `src/agent/tools.py`, wrapped with LangChain's `@tool` decorator in `src/agent/langchain_tools.py`.

### `policy_lookup(category, query)`
Searches the travel policy Markdown by keyword/section scoring. Returns the top 3 matching sections. Called once per expense category found in the claim.

### `receipt_completeness_check(receipts)`
Validates every receipt has all required fields (`receipt_id`, `category`, `date`, `amount`, `vendor`, `attachment_status`) and is marked `"attached"`. Returns a per-receipt completeness report and a list of incomplete receipt IDs.

### `per_diem_limit_checker(items, destination_tier)`
Compares each expense item against the Tier 1/2/3 daily limits from `per_diem_limits.json`. For multi-day items (e.g. transport bundled over 3 days), the tool computes `limit × days` as the total allowance. Flights are treated as per-trip, not per-day.

**Tier 2 (Seattle) limits example:**

| Category | Daily Limit |
|----------|------------|
| Flight | $800 per trip |
| Hotel | $180 / night |
| Meals | $75 / day |
| Transport | $50 / day |
| Other | $30 / day |

### `duplicate_detector(employee_id, trip_start, trip_end)`
Queries the claim store for any prior claim from the same employee whose trip dates overlap the new claim. Uses inclusive date range overlap: `start1 ≤ end2 AND start2 ≤ end1`.

### `approval_threshold_check(total_amount, employee_level)`
Looks up the approval matrix to determine if self-approval is sufficient or whether manager/director/VP sign-off is required.

**Example thresholds (senior employee):**

| Amount | Required Approver |
|--------|------------------|
| ≤ $2,000 | Self |
| $2,001 – $5,000 | Manager |
| $5,001 – $10,000 | Director |
| > $10,000 | VP |

---

## 12. Sample Claims & Expected Decisions

| File | Employee | Total | Scenario | Expected |
|------|----------|-------|----------|----------|
| `claim_001_approve.json` | Alice (senior) | $1,290 | Seattle (Tier 2), all within limits, 8 receipts attached | **APPROVE** |
| `claim_002_partial.json` | Bob (junior) | $2,290 | London (Tier 1), hotel $380 > $300 limit, meals over limit | **PARTIALLY_APPROVE** |
| `claim_003_reject.json` | Carol (junior) | $890 | Personal vacation, no receipts, no business purpose | **REJECT** |
| `claim_004_manual_review.json` | David (manager) | $6,790 | Singapore, business class + missing receipt + high amount | **MANUAL_REVIEW** |
| `claim_005_duplicate.json` | Alice (senior) | $1,290 | Same E001 + same dates as CLM-001 | **REJECT (duplicate)** |

Sample approved output is in `data/sample_outputs/clm_001_approved.json`.

---

## 13. Configuration — Limits & Thresholds

Per-diem limits and approval thresholds live in **JSON config files**, not Python source code. To update a limit, edit the JSON file or point the env var to a different file.

```
data/limits/per_diem_limits.json   ← hotel/meals/transport/flight limits per tier
data/limits/approval_matrix.json   ← approval thresholds per employee level
data/policy/travel_policy.md       ← full policy text (used by policy_lookup tool)
```

Override the file paths via env vars to support multiple environments without code changes:

```env
LIMITS_FILE=/etc/acme-policy/limits_2027.json
APPROVAL_MATRIX_FILE=/etc/acme-policy/approval_matrix_emea.json
```

---

## 14. Design Choices & Trade-offs

| Choice | Reason | Trade-off |
|--------|--------|-----------|
| **LangChain 1.x `create_agent`** | Modern agentic API — returns `CompiledStateGraph` (LangGraph), handles tool-use loop automatically, clean message-based interface | Less transparent than raw API loop; requires LangGraph under the hood |
| **`claude-haiku-4-5` for local** | 5× higher rate limits on free tier vs Sonnet; lower latency per call; capable enough for structured tool-use | Less reasoning depth than Sonnet for ambiguous edge cases |
| **`claude-3-5-sonnet` for Bedrock** | Best-in-class reasoning for production accuracy | Higher cost per call |
| **JSON config files for limits** | Policy limits change independently of code; file path is env-configurable per environment | Not hot-reloadable (restart needed after file change) |
| **FastAPI + Mangum** | Same `main.py` runs locally via uvicorn and in Lambda via Mangum — zero code divergence | Lambda cold start ~1–2s |
| **In-memory claim store (local)** | Zero setup, no SQLite dependency for demo | Resets on server restart; duplicate detection only works within a single session |
| **DynamoDB (AWS mode)** | Persistent, scalable, serverless | Requires AWS account; slight read latency vs in-memory |
| **Streamlit UI** | Python-native, zero frontend config, fast to build | Not production-grade; limited to single-user sessions |
| **CDK v2 Python** | Infra as code, repeatable deploys, same language as app | CDK bootstrap required first time; adds ~5min to first deploy |

---

## 16. Assumptions & Limitations

**Assumptions made:**
- Mock Acme Corp policy, limits, and claims — no real employee or financial data
- Tier classification (Tier 1 / 2 / 3) is provided by the submitter in the claim JSON — not auto-detected from city name
- `days` field on each claim item indicates how many days/nights the expense covers (e.g. a 3-day Uber bundle has `days: 3`)
- Confidence scores are model-estimated, not statistically calibrated against a labelled dataset
- Duplicate detection is date-range overlap within a session — cleared on server restart in local mode

**Known limitations:**
- **No authentication** on API endpoints — demo only, not production-ready
- **In-memory store resets** on uvicorn restart; run CLM-001 before CLM-005 in the same session
- **Rate limiting on Anthropic free tier** — back-to-back claims may cause 20–40s retry waits; Haiku model minimises this
- **No streaming** — the UI shows a spinner until the full decision is ready (~5–15s)
- **No receipt file parsing** — only receipt metadata (amount, vendor, attachment_status) is validated; actual PDF/image parsing not implemented

**What to improve next:**
- JWT authentication on API endpoints
- SQLite persistence for local mode (durable across restarts)
- Streaming agent responses for real-time progress in the UI
- PDF/image receipt parsing via Claude Vision
- Slack/email webhook for MANUAL_REVIEW decisions
- CI/CD pipeline with automated evaluation accuracy gate (target ≥ 4/5 claims correct)
- Region-specific per-diem config files (US / EMEA / APAC)
