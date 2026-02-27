"""MCP Tool 통합 테스트 — fastmcp Client로 in-process 검증."""

from __future__ import annotations

import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastmcp import Client

from mcp_gateway_proxy.main import mcp


@pytest.fixture
def mcp_client():
    """In-process MCP 클라이언트 (네트워크 불필요)."""
    return Client(mcp)


class TestMCPRelayTool:
    async def test_normal_relay(self, mcp_client: Client) -> None:
        """정상 internal relay — approver에게 구매 요청 (에이전트 서비스 mocked)."""
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"approved": True, "approver": "manager-001"}
        mock_response.raise_for_status = MagicMock()

        mock_client_instance = AsyncMock()
        mock_client_instance.post.return_value = mock_response
        mock_client_instance.__aenter__ = AsyncMock(return_value=mock_client_instance)
        mock_client_instance.__aexit__ = AsyncMock(return_value=False)

        with patch("mcp_gateway_proxy.main.httpx.AsyncClient", return_value=mock_client_instance):
            async with mcp_client as client:
                result = await client.call_tool("relay", {
                    "sender_agent": "supervisor_proxy",
                    "target_agent": "approver_proxy",
                    "direction": "internal",
                    "intent": "purchase_request",
                    "message": json.dumps({
                        "item_name": "office_chair",
                        "qty": 3,
                        "desired_date": "2026-03-15",
                    }),
                    "trace_id": "TRC-MCP-TEST-001",
                    "auth_token": "supervisor-token-001",
                })
                data = json.loads(result.content[0].text)
                assert data["status"] == "relayed"
                assert data["target_response"] is not None

    async def test_auth_failure(self, mcp_client: Client) -> None:
        """잘못된 토큰 → error 응답."""
        async with mcp_client as client:
            result = await client.call_tool("relay", {
                "sender_agent": "supervisor_proxy",
                "target_agent": "approver_proxy",
                "direction": "internal",
                "intent": "purchase_request",
                "message": json.dumps({"item_name": "chair"}),
                "auth_token": "bad-token",
            }, raise_on_error=False)
            data = json.loads(result.content[0].text)
            assert data["status"] == "error"
            assert "auth" in data["error"].lower() or "token" in data["error"].lower()

    async def test_scope_blocked(self, mcp_client: Client) -> None:
        """EMPLOYEE의 outbound 시도 → blocked 응답."""
        async with mcp_client as client:
            result = await client.call_tool("relay", {
                "sender_agent": "requester_proxy",
                "target_agent": "vendor_proxy",
                "direction": "outbound",
                "intent": "purchase_request",
                "message": json.dumps({"item_name": "chair", "qty": 1}),
                "auth_token": "requester-token-001",
            }, raise_on_error=False)
            data = json.loads(result.content[0].text)
            assert data["status"] == "blocked"
            assert data["missing_scope"] == "relay_outbound"
