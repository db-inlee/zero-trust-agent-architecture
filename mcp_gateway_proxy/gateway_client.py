"""게이트웨이 MCP relay tool 호출 클라이언트."""

from __future__ import annotations

import json
import threading
from contextlib import asynccontextmanager
from typing import Any

from fastmcp import Client

from config.settings import MCP_GATEWAY_URL, traceable

# 모듈 레벨 클라이언트 재사용 (세션 내 연결 유지)
_client: Client | None = None
_client_lock = threading.Lock()


def _get_client() -> Client:
    global _client
    if _client is None:
        with _client_lock:
            if _client is None:
                _client = Client(MCP_GATEWAY_URL)
    return _client


@asynccontextmanager
async def _session():
    """MCP 클라이언트 세션. 동일 Client 인스턴스 재사용."""
    client = _get_client()
    async with client as session:
        yield session


@traceable(name="relay_via_gateway", run_type="tool")
async def relay_via_gateway(
    *,
    sender_agent: str,
    target_agent: str,
    direction: str,
    intent: str,
    message: dict[str, Any],
    trace_id: str | None = None,
    auth_token: str = "",
) -> dict[str, Any]:
    """게이트웨이 MCP relay tool 호출."""
    async with _session() as client:
        result = await client.call_tool("relay", {
            "sender_agent": sender_agent,
            "target_agent": target_agent,
            "direction": direction,
            "intent": intent,
            "message": json.dumps(message),
            "trace_id": trace_id or "",
            "auth_token": auth_token,
        })
        return json.loads(result.content[0].text)
