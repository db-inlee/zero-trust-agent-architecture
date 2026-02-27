"""에이전트 레지스트리 — agent_id → URL 매핑 + Agent Card 메타데이터."""

from __future__ import annotations

from typing import Any

from config.settings import (
    APPROVER_PROXY_URL,
    REQUESTER_PROXY_URL,
    VENDOR_PROXY_URL,
)

_AGENT_ENDPOINTS: dict[str, str] = {
    "requester_proxy": REQUESTER_PROXY_URL,
    "approver_proxy": APPROVER_PROXY_URL,
    "vendor_proxy": VENDOR_PROXY_URL,
}

# Agent Card 메타데이터 (A2A spec)
_AGENT_CARDS: dict[str, dict[str, Any]] = {
    "requester_proxy": {
        "name": "Requester Agent",
        "description": "Receives and summarizes final purchase results.",
        "url": REQUESTER_PROXY_URL,
        "version": "1.0.0",
        "skills": [
            {"id": "receive_final_result", "name": "Receive Final Result",
             "description": "Receives the final purchase pipeline result and generates a summary.",
             "tags": ["final", "summary", "requester"]},
        ],
    },
    "approver_proxy": {
        "name": "Approver Agent",
        "description": "Evaluates and approves or rejects purchase requests.",
        "url": APPROVER_PROXY_URL,
        "version": "1.0.0",
        "skills": [
            {"id": "approve_purchase", "name": "Approve Purchase",
             "description": "Evaluates a purchase request and returns approval or rejection with reason.",
             "tags": ["approval", "purchase", "manager"]},
        ],
    },
    "vendor_proxy": {
        "name": "Vendor Agent",
        "description": "Generates price quotes for purchase requests.",
        "url": VENDOR_PROXY_URL,
        "version": "1.0.0",
        "skills": [
            {"id": "generate_quote", "name": "Generate Quote",
             "description": "Generates a price quote with unit price, total, and optional LLM enrichment.",
             "tags": ["quote", "vendor", "pricing"]},
        ],
    },
}


def get_agent_url(agent_id: str) -> str | None:
    return _AGENT_ENDPOINTS.get(agent_id)


def get_agent_card(agent_id: str) -> dict[str, Any] | None:
    """Agent Card JSON 반환."""
    return _AGENT_CARDS.get(agent_id)


def list_agents() -> list[dict[str, Any]]:
    """전체 등록 에이전트 목록."""
    result = []
    for agent_id, url in _AGENT_ENDPOINTS.items():
        card = _AGENT_CARDS.get(agent_id, {})
        result.append({
            "agent_id": agent_id,
            "url": url,
            "name": card.get("name", agent_id),
            "description": card.get("description", ""),
            "skills": card.get("skills", []),
        })
    return result
