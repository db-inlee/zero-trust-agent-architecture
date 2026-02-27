"""요청자 에이전트 — 최종 결과 수신."""

from __future__ import annotations

import json
import logging
from typing import Any

from fastapi import FastAPI

from a2a.models import AgentCard, AgentCapabilities, AgentSkill, DataPart, Message, Part, TextPart
from a2a.router import create_a2a_router
from agents.llm import get_llm
from config.settings import REQUESTER_PROXY_URL

logger = logging.getLogger(__name__)

app = FastAPI(title="Requester Proxy Agent")

# --- A2A Agent Card ---
_agent_card = AgentCard(
    name="Requester Agent",
    description="Receives and summarizes final purchase results.",
    url=REQUESTER_PROXY_URL,
    version="1.0.0",
    capabilities=AgentCapabilities(streaming=False),
    skills=[
        AgentSkill(
            id="receive_final_result",
            name="Receive Final Result",
            description="Receives the final purchase pipeline result and generates a summary.",
            tags=["final", "summary", "requester"],
        ),
    ],
)

_SUMMARY_SYSTEM_PROMPT = (
    "You are a purchase order assistant. Summarize the final purchase result "
    "in 3 sentences or fewer. Be concise and informative."
)


async def _llm_summary(message: dict[str, Any]) -> str | None:
    """LLM 요약 생성. 실패 시 None."""
    llm = get_llm()
    if llm is None:
        return None

    try:
        from langchain_core.messages import HumanMessage, SystemMessage

        resp = await llm.ainvoke([
            SystemMessage(content=_SUMMARY_SYSTEM_PROMPT),
            HumanMessage(content=json.dumps(message, default=str)),
        ])
        return resp.content.strip()
    except Exception as exc:
        logger.warning("[requester_proxy] LLM summary failed: %s", exc)
        return None


@app.get("/health")
async def health() -> dict:
    return {"status": "ok", "agent": "requester_proxy"}


@app.post("/receive")
async def receive(body: dict[str, Any]) -> dict[str, Any]:
    """게이트웨이 메시지 수신 처리."""
    intent = body.get("intent", "")
    trace_id = body.get("trace_id")
    message = body.get("message", {})

    logger.info("[requester_proxy] received intent=%s trace=%s", intent, trace_id)

    if intent == "final":
        status = message.get("status", "unknown")

        # LLM 요약 우선, 실패 시 템플릿
        summary = await _llm_summary(message)
        if summary is None:
            summary = f"Purchase result received: {status}"

        return {
            "status": "acknowledged",
            "trace_id": trace_id,
            "summary": summary,
        }

    return {
        "status": "received",
        "trace_id": trace_id,
        "echo": message,
    }


# --- A2A Handler ---

async def _a2a_handler(message: Message) -> list[Part]:
    """A2A message/send 핸들러."""
    # DataPart에서 데이터 추출
    data: dict[str, Any] = {}
    for part in message.parts:
        if isinstance(part, DataPart):
            data.update(part.data)

    status = data.get("status", "unknown")
    summary = await _llm_summary(data)
    if summary is None:
        summary = f"Purchase result received: {status}"

    return [TextPart(text=summary)]


app.include_router(create_a2a_router(_agent_card, _a2a_handler))
