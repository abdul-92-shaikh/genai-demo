"""
LangChain-powered Travel Reimbursement Approval Agent.

Uses LangChain 1.x create_agent (returns CompiledStateGraph) to orchestrate
tool calls and produce a structured ClaimDecision.

LLM backend:
  - Local / direct:  ChatAnthropic  (USE_BEDROCK=false, ANTHROPIC_API_KEY set)
  - AWS cloud:       ChatBedrock    (USE_BEDROCK=true, IAM credentials)
"""

from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timezone

from langchain.agents import create_agent
from langchain_core.messages import AIMessage, ToolMessage

from .langchain_tools import LANGCHAIN_TOOLS
from .models import AuditEntry, ClaimDecision, ClaimInput, Deduction
from .prompts import SYSTEM_PROMPT, format_claim_prompt
from ..config import get_config

logger = logging.getLogger(__name__)


def _get_llm():
    cfg = get_config()
    if cfg.USE_BEDROCK:
        from langchain_aws import ChatBedrock
        return ChatBedrock(
            model=cfg.BEDROCK_MODEL_ID,
            region_name=cfg.AWS_REGION,
        )
    if not cfg.ANTHROPIC_API_KEY:
        raise ValueError(
            "ANTHROPIC_API_KEY is not set. "
            "Add it to .env or set USE_BEDROCK=true for AWS Bedrock."
        )
    from langchain_anthropic import ChatAnthropic
    return ChatAnthropic(
        model=cfg.ANTHROPIC_MODEL_ID,
        api_key=cfg.ANTHROPIC_API_KEY,
    )


def _extract_json(text: str) -> dict:
    """Extract the first JSON object from the agent's final text output."""
    text = text.strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    match = re.search(r"\{[\s\S]+\}", text)
    if match:
        try:
            return json.loads(match.group())
        except json.JSONDecodeError:
            pass
    raise ValueError(f"No valid JSON found in output: {text[:200]}")


def _extract_audit_trail(messages: list) -> list[AuditEntry]:
    """
    Build an AuditEntry list from the LangChain message history.

    LangChain 1.x stores tool calls as AIMessage.tool_calls (list of dicts with
    id/name/args) and tool results as ToolMessage (with matching tool_call_id).
    """
    audit: list[AuditEntry] = []
    pending: dict[str, dict] = {}

    for msg in messages:
        if isinstance(msg, AIMessage) and msg.tool_calls:
            for tc in msg.tool_calls:
                pending[tc["id"]] = {"tool": tc["name"], "input": tc["args"]}
        elif isinstance(msg, ToolMessage):
            call_info = pending.pop(msg.tool_call_id, {})
            try:
                output = json.loads(msg.content) if isinstance(msg.content, str) else msg.content
            except (json.JSONDecodeError, TypeError):
                output = {"raw": str(msg.content)}
            audit.append(
                AuditEntry(
                    tool=call_info.get("tool", "unknown"),
                    input=call_info.get("input", {}),
                    output=output,
                    timestamp=datetime.now(timezone.utc).isoformat(),
                )
            )

    return audit


def _get_final_text(messages: list) -> str:
    """Return the content of the last AIMessage that has no pending tool calls."""
    for msg in reversed(messages):
        if isinstance(msg, AIMessage) and not msg.tool_calls:
            content = msg.content
            if isinstance(content, list):
                parts = [b.get("text", "") if isinstance(b, dict) else str(b) for b in content]
                return " ".join(parts)
            return content or ""
    return ""


def _fallback_decision(claim: ClaimInput, audit_trail: list, reason: str) -> ClaimDecision:
    return ClaimDecision(
        claim_id=claim.claim_id,
        decision="MANUAL_REVIEW",
        approved_amount=0.0,
        rejected_amount=claim.total_claimed,
        deductions=[],
        missing_documents=[],
        policy_references=[],
        confidence=0.0,
        explanation=f"Agent could not produce an automatic decision. Reason: {reason}",
        requires_senior_approval=True,
        audit_trail=audit_trail,
        processed_at=datetime.now(timezone.utc).isoformat(),
    )


def process_claim(claim: ClaimInput) -> ClaimDecision:
    """
    Evaluate a reimbursement claim using a LangChain 1.x tool-calling agent.

    Flow:
      1. Build ChatAnthropic or ChatBedrock LLM
      2. create_agent() returns a CompiledStateGraph (LangGraph under the hood)
      3. agent.invoke() runs the tool-use loop until the model stops calling tools
      4. Extract audit trail from AIMessage tool_calls + ToolMessages in result["messages"]
      5. Parse JSON decision from the final AIMessage text content
    """
    llm = _get_llm()

    agent = create_agent(
        model=llm,
        tools=LANGCHAIN_TOOLS,
        system_prompt=SYSTEM_PROMPT,
    )

    logger.info("Agent evaluating claim %s with %d tools", claim.claim_id, len(LANGCHAIN_TOOLS))

    try:
        result = agent.invoke(
            {"messages": [{"role": "user", "content": format_claim_prompt(claim)}]}
        )
    except Exception as exc:
        logger.error("Agent invocation failed: %s", exc)
        return _fallback_decision(claim, [], f"Agent error: {exc}")

    messages = result.get("messages", [])
    audit_trail = _extract_audit_trail(messages)
    final_text = _get_final_text(messages)

    try:
        raw = _extract_json(final_text)
        decision = ClaimDecision(
            claim_id=raw.get("claim_id", claim.claim_id),
            decision=raw["decision"],
            approved_amount=float(raw.get("approved_amount", 0)),
            rejected_amount=float(raw.get("rejected_amount", 0)),
            deductions=[Deduction(**d) for d in raw.get("deductions", [])],
            missing_documents=raw.get("missing_documents", []),
            policy_references=raw.get("policy_references", []),
            confidence=float(raw.get("confidence", 0.5)),
            explanation=raw.get("explanation", ""),
            requires_senior_approval=bool(raw.get("requires_senior_approval", False)),
            audit_trail=audit_trail,
            processed_at=datetime.now(timezone.utc).isoformat(),
        )
        _store_claim(claim, decision)
        return decision

    except Exception as exc:
        logger.warning("Could not parse decision JSON: %s | output: %s", exc, final_text[:200])
        return _fallback_decision(claim, audit_trail, f"Output parse error: {exc}")


def _store_claim(claim: ClaimInput, decision: ClaimDecision) -> None:
    try:
        from ..data_store.claim_store import get_claim_store
        get_claim_store().save(claim, decision)
    except Exception as exc:
        logger.warning("Could not persist claim result: %s", exc)
