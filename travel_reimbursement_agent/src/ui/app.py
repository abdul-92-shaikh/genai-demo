"""
Streamlit local UI for the Travel Reimbursement Approval Agent.

Run with:  streamlit run src/ui/app.py
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import requests
import streamlit as st
from dotenv import load_dotenv
import os

# Add project root to path so imports work when running from any directory
ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))

# Load .env so API_BASE_URL is available
load_dotenv(ROOT / ".env")

CLAIMS_DIR = ROOT / "data" / "claims"
DECISION_COLORS = {
    "APPROVE": "#28a745",
    "PARTIALLY_APPROVE": "#fd7e14",
    "REJECT": "#dc3545",
    "MANUAL_REVIEW": "#007bff",
}
DECISION_ICONS = {
    "APPROVE": "✅",
    "PARTIALLY_APPROVE": "⚠️",
    "REJECT": "❌",
    "MANUAL_REVIEW": "🔍",
}

# ---------------------------------------------------------------------------
# Page config
# ---------------------------------------------------------------------------
st.set_page_config(
    page_title="Travel Reimbursement Agent",
    page_icon="✈️",
    layout="wide",
)

# ---------------------------------------------------------------------------
# Custom CSS
# ---------------------------------------------------------------------------
st.markdown("""
<style>
.decision-badge {
    display: inline-block;
    padding: 0.4rem 1.2rem;
    border-radius: 999px;
    font-size: 1.4rem;
    font-weight: 700;
    color: white;
    margin-bottom: 1rem;
}
.metric-box {
    background: #f8f9fa;
    border-radius: 8px;
    padding: 1rem;
    text-align: center;
}
.audit-tool {
    background: #e9ecef;
    border-radius: 4px;
    padding: 0.4rem 0.8rem;
    font-family: monospace;
    font-weight: 600;
}
</style>
""", unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def load_sample_claims() -> dict[str, dict]:
    samples: dict[str, dict] = {}
    for f in sorted(CLAIMS_DIR.glob("*.json")):
        try:
            samples[f.stem] = json.loads(f.read_text())
        except Exception:
            pass
    return samples


def submit_claim(api_url: str, claim_data: dict) -> dict:
    resp = requests.post(
        f"{api_url.rstrip('/')}/claims/evaluate",
        json=claim_data,
        timeout=180,
    )
    resp.raise_for_status()
    return resp.json()


def render_decision(result: dict) -> None:
    decision = result.get("decision", "UNKNOWN")
    color = DECISION_COLORS.get(decision, "#6c757d")
    icon = DECISION_ICONS.get(decision, "❓")

    st.markdown(
        f'<div class="decision-badge" style="background:{color}">'
        f"{icon} {decision}</div>",
        unsafe_allow_html=True,
    )

    # Amounts row
    col1, col2, col3 = st.columns(3)
    col1.metric("Approved Amount", f"${result.get('approved_amount', 0):,.2f}")
    col2.metric("Rejected Amount", f"${result.get('rejected_amount', 0):,.2f}")
    col3.metric("Confidence", f"{result.get('confidence', 0) * 100:.0f}%")

    if result.get("requires_senior_approval"):
        st.warning("⚡ Senior approval required before reimbursement can be processed.")

    # Explanation
    st.info(f"**Decision explanation:** {result.get('explanation', '')}")

    # Deductions
    deductions = result.get("deductions", [])
    if deductions:
        st.subheader("Deductions")
        for d in deductions:
            st.warning(
                f"**{d.get('category', 'N/A').upper()}** — "
                f"-${d.get('amount', 0):,.2f}: {d.get('reason', '')}"
            )

    # Missing documents
    missing = result.get("missing_documents", [])
    if missing:
        st.subheader("Missing Documents")
        for doc in missing:
            st.error(f"❌ {doc}")

    # Policy references
    refs = result.get("policy_references", [])
    if refs:
        with st.expander("📋 Policy References"):
            for ref in refs:
                st.markdown(f"• {ref}")

    # Audit trail
    audit = result.get("audit_trail", [])
    if audit:
        with st.expander(f"🔍 Audit Trail ({len(audit)} tool calls)"):
            for i, entry in enumerate(audit, 1):
                st.markdown(
                    f'<span class="audit-tool">#{i} {entry.get("tool", "unknown")}</span>',
                    unsafe_allow_html=True,
                )
                tcol1, tcol2 = st.columns(2)
                with tcol1:
                    st.caption("Input")
                    st.json(entry.get("input", {}))
                with tcol2:
                    st.caption("Output")
                    st.json(entry.get("output", {}))
                st.divider()

    # Raw JSON
    with st.expander("📄 Raw JSON Response"):
        st.json(result)


# ---------------------------------------------------------------------------
# Sidebar
# ---------------------------------------------------------------------------
with st.sidebar:
    st.image("https://via.placeholder.com/200x60?text=Acme+Corp", use_container_width=True)
    st.title("⚙️ Settings")

    api_url = st.text_input(
        "API Base URL",
        value=os.getenv("API_BASE_URL", "http://localhost:8001"),
        help="URL of the FastAPI server (local or AWS API Gateway)",
    )

    st.divider()
    st.markdown("### Quick Links")
    st.markdown(f"[API Docs]({api_url}/docs)")
    st.markdown(f"[Health Check]({api_url}/health)")
    st.markdown(f"[View All Claims]({api_url}/claims)")

    st.divider()
    st.caption("Travel Reimbursement Agent v0.1.0")
    st.caption("FastAPI + Streamlit + LangChain")


# ---------------------------------------------------------------------------
# Main panel
# ---------------------------------------------------------------------------
st.title("✈️ Travel Reimbursement Approval Agent")
st.markdown(
    "Submit an employee travel expense claim for AI-assisted policy evaluation. "
    "The agent checks policy compliance, receipt completeness, per-diem limits, "
    "duplicate detection, and approval thresholds before making a decision."
)

samples = load_sample_claims()
tab_submit, tab_results = st.tabs(["📋 Submit Claim", "📊 Previous Results"])

# ── Submit tab ────────────────────────────────────────────────────────────────
with tab_submit:
    col_left, col_right = st.columns([1, 1], gap="large")

    with col_left:
        st.subheader("Claim Input")

        sample_options = ["✏️ Custom (blank)"] + list(samples.keys())
        selected = st.selectbox("Load a sample claim", sample_options)

        if selected == "✏️ Custom (blank)":
            default_json = json.dumps(
                {
                    "claim_id": "CLM-NEW",
                    "employee_id": "E001",
                    "employee_name": "Jane Doe",
                    "employee_level": "senior",
                    "trip_start": "2026-08-01",
                    "trip_end": "2026-08-03",
                    "destination": "Chicago, IL",
                    "destination_tier": "tier2",
                    "total_claimed": 1200.00,
                    "purpose": "Client meeting",
                    "items": [
                        {"category": "flight", "description": "ORD-MIA round trip", "amount": 600.0, "date": "2026-08-01", "vendor": "United", "days": 1},
                        {"category": "hotel", "description": "Marriott, 2 nights at $160/night", "amount": 160.0, "date": "2026-08-01", "vendor": "Marriott", "days": 1},
                        {"category": "hotel", "description": "Marriott, night 2", "amount": 160.0, "date": "2026-08-02", "vendor": "Marriott", "days": 1},
                        {"category": "meals", "description": "Day 1 meals", "amount": 65.0, "date": "2026-08-01", "vendor": "Various", "days": 1},
                        {"category": "meals", "description": "Day 2 meals", "amount": 58.0, "date": "2026-08-02", "vendor": "Various", "days": 1},
                        {"category": "transport", "description": "Airport transfer", "amount": 45.0, "date": "2026-08-01", "vendor": "Uber", "days": 1}
                    ],
                    "receipts": [
                        {"receipt_id": "R1", "category": "flight", "date": "2026-08-01", "amount": 600.0, "vendor": "United", "attachment_status": "attached"},
                        {"receipt_id": "R2", "category": "hotel", "date": "2026-08-01", "amount": 160.0, "vendor": "Marriott", "attachment_status": "attached"},
                        {"receipt_id": "R3", "category": "hotel", "date": "2026-08-02", "amount": 160.0, "vendor": "Marriott", "attachment_status": "attached"},
                        {"receipt_id": "R4", "category": "meals", "date": "2026-08-01", "amount": 65.0, "vendor": "Various", "attachment_status": "attached"},
                        {"receipt_id": "R5", "category": "meals", "date": "2026-08-02", "amount": 58.0, "vendor": "Various", "attachment_status": "attached"},
                        {"receipt_id": "R6", "category": "transport", "date": "2026-08-01", "amount": 45.0, "vendor": "Uber", "attachment_status": "attached"}
                    ]
                },
                indent=2,
            )
        else:
            default_json = json.dumps(samples[selected], indent=2)

        claim_text = st.text_area(
            "Claim JSON",
            value=default_json,
            height=500,
            help="Paste or edit claim JSON. Must follow the ClaimInput schema.",
        )

        submit_btn = st.button("🚀 Evaluate Claim", type="primary", use_container_width=True)

    with col_right:
        st.subheader("Decision")

        if submit_btn:
            try:
                claim_data = json.loads(claim_text)
            except json.JSONDecodeError as exc:
                st.error(f"Invalid JSON: {exc}")
                st.stop()

            with st.spinner("Agent is evaluating the claim... (this may take 20–60 seconds)"):
                start = time.time()
                try:
                    result = submit_claim(api_url, claim_data)
                    elapsed = time.time() - start
                    st.success(f"Decision ready in {elapsed:.1f}s")
                    st.session_state["last_result"] = result
                    render_decision(result)
                except requests.exceptions.ConnectionError:
                    st.error(
                        f"Cannot connect to API at **{api_url}**. "
                        f"Is the FastAPI server running? Run: `bash scripts/run_api.sh`"
                    )
                except requests.exceptions.HTTPError as exc:
                    st.error(f"API error {exc.response.status_code}: {exc.response.text}")
                except Exception as exc:
                    st.error(f"Unexpected error: {exc}")
        else:
            st.info("Configure your claim on the left and click **Evaluate Claim**.")

            st.markdown("#### Sample Claim Scenarios")
            scenarios = {
                "claim_001_approve": "✅ Clean approval — senior, Seattle, within all limits",
                "claim_002_partial": "⚠️ Partial — junior, London, hotel & meals over per-diem",
                "claim_003_reject": "❌ Reject — personal vacation, no receipts",
                "claim_004_manual_review": "🔍 Manual Review — manager, Singapore, biz class + missing receipt",
                "claim_005_duplicate": "❌ Duplicate — same employee & dates as CLM-001",
            }
            for key, desc in scenarios.items():
                st.markdown(f"- **{key}**: {desc}")

# ── Results tab ───────────────────────────────────────────────────────────────
with tab_results:
    if "last_result" in st.session_state:
        st.subheader(f"Last Decision — Claim {st.session_state['last_result'].get('claim_id')}")
        render_decision(st.session_state["last_result"])
    else:
        st.info("Submit a claim from the **Submit Claim** tab to see results here.")
