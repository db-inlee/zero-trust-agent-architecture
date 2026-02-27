"""승인 에이전트 — 구매 요청 승인/거절."""

from __future__ import annotations

import json
import logging
from typing import Any

from fastapi import FastAPI

from a2a.models import AgentCard, AgentCapabilities, AgentSkill, DataPart, Message, Part, TextPart
from a2a.router import create_a2a_router
from agents.llm import get_llm
from config.settings import APPROVAL_QTY_LIMIT, APPROVER_PROXY_URL

logger = logging.getLogger(__name__)

app = FastAPI(title="Approver Proxy Agent")

# --- A2A Agent Card ---
_agent_card = AgentCard(
    name="Approver Agent",
    description="Evaluates and approves or rejects purchase requests.",
    url=APPROVER_PROXY_URL,
    version="1.0.0",
    capabilities=AgentCapabilities(streaming=False),
    skills=[
        AgentSkill(
            id="approve_purchase",
            name="Approve Purchase",
            description="Evaluates a purchase request and returns approval or rejection with reason.",
            tags=["approval", "purchase", "manager"],
        ),
    ],
)

_APPROVAL_SYSTEM_PROMPT = (
    "You are a purchase approval agent. Evaluate the purchase request and decide "
    "whether to approve or reject it. Consider quantity, budget, and reasonableness. "
    f"Generally approve requests with quantity <= {APPROVAL_QTY_LIMIT} and reject larger ones, "
    "but use your judgement for edge cases.\n"
    "Respond ONLY with valid JSON: {\"approved\": true/false, \"reason\": \"...\"}"
)


def _rule_based_approval(qty: int, trace_id: str | None) -> dict[str, Any]:
    """규칙 기반 승인: qty <= APPROVAL_QTY_LIMIT이면 승인."""
    approved = qty <= APPROVAL_QTY_LIMIT
    return {
        "approved": approved,
        "reason": "quantity within limit" if approved else f"quantity {qty} exceeds limit of {APPROVAL_QTY_LIMIT}",
        "trace_id": trace_id,
    }


async def _llm_approval(message: dict[str, Any], trace_id: str | None) -> dict[str, Any] | None:
    """LLM 승인 시도. 실패 시 None 반환."""
    llm = get_llm()
    if llm is None:
        return None

    try:
        from langchain_core.messages import HumanMessage, SystemMessage

        resp = await llm.ainvoke([
            SystemMessage(content=_APPROVAL_SYSTEM_PROMPT),
            HumanMessage(content=json.dumps(message, default=str)),
        ])
        parsed = json.loads(resp.content)
        return {
            "approved": bool(parsed["approved"]),
            "reason": str(parsed.get("reason", "")),
            "trace_id": trace_id,
        }
    except Exception as exc:
        logger.warning("[approver_proxy] LLM approval failed, falling back: %s", exc)
        return None


@app.get("/health")
async def health() -> dict:
    return {"status": "ok", "agent": "approver_proxy"}


@app.post("/receive")
async def receive(body: dict[str, Any]) -> dict[str, Any]:
    """구매 요청 수신 처리."""
    intent = body.get("intent", "")
    trace_id = body.get("trace_id")
    message = body.get("message", {})

    logger.info("[approver_proxy] received intent=%s trace=%s", intent, trace_id)

    if intent == "purchase_request":
        qty = message.get("qty", 0)

        # LLM 우선, 실패 시 규칙 기반
        result = await _llm_approval(message, trace_id)
        if result is not None:
            return result

        return _rule_based_approval(qty, trace_id)

    return {
        "status": "received",
        "trace_id": trace_id,
        "echo": message,
    }


# --- A2A Handler ---

async def _a2a_handler(message: Message) -> list[Part]:
    """A2A message/send 핸들러."""
    data: dict[str, Any] = {}
    for part in message.parts:
        if isinstance(part, DataPart):
            data.update(part.data)

    qty = data.get("qty", 0)

    # LLM 우선, 실패 시 규칙 기반
    result = await _llm_approval(data, None)
    if result is None:
        result = _rule_based_approval(qty, None)

    return [DataPart(data=result)]


app.include_router(create_a2a_router(_agent_card, _a2a_handler))
