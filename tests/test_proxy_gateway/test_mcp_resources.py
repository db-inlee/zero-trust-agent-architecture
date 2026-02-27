"""MCP Resources, 신규 Tools, Prompts 테스트."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastmcp import Client

from mcp_gateway_proxy.main import mcp
from mcp_gateway_proxy.trace_registry import get_trace_registry


@pytest.fixture
def mcp_client():
    """In-process MCP 클라이언트."""
    return Client(mcp)


# --- MCP Tools ---

class TestMCPTools:
    async def test_get_trace_not_found(self, mcp_client: Client) -> None:
        """존재하지 않는 trace 조회."""
        async with mcp_client as client:
            result = await client.call_tool("get_trace", {"trace_id": "TRC-NONEXIST"})
            data = json.loads(result.content[0].text)
            assert "error" in data

    async def test_get_trace_found(self, mcp_client: Client) -> None:
        """존재하는 trace 조회."""
        reg = get_trace_registry()
        tid = reg.create_trace()
        reg.add_hop(tid, "supervisor→approver(internal)")

        async with mcp_client as client:
            result = await client.call_tool("get_trace", {"trace_id": tid})
            data = json.loads(result.content[0].text)
            assert data["trace_id"] == tid
            assert len(data["hops"]) == 1

    async def test_list_traces(self, mcp_client: Client) -> None:
        """전체 trace 목록 반환."""
        async with mcp_client as client:
            result = await client.call_tool("list_traces_tool", {})
            data = json.loads(result.content[0].text)
            assert "traces" in data
            assert isinstance(data["traces"], list)
            assert "total" in data

    async def test_get_audit_log(self, mcp_client: Client) -> None:
        """감사 로그 조회."""
        async with mcp_client as client:
            result = await client.call_tool("get_audit_log", {"limit": 10})
            data = json.loads(result.content[0].text)
            assert isinstance(data, list)

    async def test_check_policy_auth_fail(self, mcp_client: Client) -> None:
        """정책 dry-run — 인증 실패."""
        async with mcp_client as client:
            result = await client.call_tool("check_policy", {
                "sender_agent": "supervisor_proxy",
                "target_agent": "approver_proxy",
                "direction": "internal",
                "intent": "purchase_request",
                "message": json.dumps({"qty": 3}),
                "auth_token": "bad-token",
            })
            data = json.loads(result.content[0].text)
            assert data["step"] == "auth"
            assert data["allowed"] is False

    async def test_check_policy_scope_blocked(self, mcp_client: Client) -> None:
        """정책 dry-run — scope 차단."""
        async with mcp_client as client:
            result = await client.call_tool("check_policy", {
                "sender_agent": "requester_proxy",
                "target_agent": "vendor_proxy",
                "direction": "outbound",
                "intent": "purchase_request",
                "message": json.dumps({"qty": 1}),
                "auth_token": "requester-token-001",
            })
            data = json.loads(result.content[0].text)
            assert data["step"] == "scope"
            assert data["allowed"] is False

    async def test_check_policy_allowed(self, mcp_client: Client) -> None:
        """정책 dry-run — 통과."""
        async with mcp_client as client:
            result = await client.call_tool("check_policy", {
                "sender_agent": "supervisor_proxy",
                "target_agent": "approver_proxy",
                "direction": "internal",
                "intent": "purchase_request",
                "message": json.dumps({"qty": 3}),
                "auth_token": "supervisor-token-001",
            })
            data = json.loads(result.content[0].text)
            assert data["step"] == "policy"
            assert data["allowed"] is True

    async def test_lookup_sku_found(self, mcp_client: Client) -> None:
        """KG SKU 조회 — 존재하는 SKU."""
        async with mcp_client as client:
            result = await client.call_tool("lookup_sku", {"sku": "OFFIC-ERG-001"})
            data = json.loads(result.content[0].text)
            assert data["item_name"] == "office_chair"
            assert data["tier"] == "ergonomic"

    async def test_lookup_sku_not_found(self, mcp_client: Client) -> None:
        """KG SKU 조회 — 존재하지 않는 SKU."""
        async with mcp_client as client:
            result = await client.call_tool("lookup_sku", {"sku": "UNKNOWN-001"})
            data = json.loads(result.content[0].text)
            assert "error" in data

    async def test_generalize_sku(self, mcp_client: Client) -> None:
        """KG 시맨틱 일반화."""
        async with mcp_client as client:
            result = await client.call_tool("generalize_sku", {"sku": "OFFIC-ERG-001"})
            data = json.loads(result.content[0].text)
            assert data["category"] == "furniture"
            assert data["product_family"] == "chair"
            assert data["tier_label"] == "premium_tier"


# --- MCP Resources ---

class TestMCPResources:
    async def test_resource_traces(self, mcp_client: Client) -> None:
        """resource://gateway/traces 접근."""
        async with mcp_client as client:
            result = await client.read_resource("resource://gateway/traces")
            data = json.loads(result[0].text)
            assert isinstance(data, list)

    async def test_resource_audit_log(self, mcp_client: Client) -> None:
        """resource://gateway/audit-log 접근."""
        async with mcp_client as client:
            result = await client.read_resource("resource://gateway/audit-log")
            data = json.loads(result[0].text)
            assert isinstance(data, list)

    async def test_resource_policies(self, mcp_client: Client) -> None:
        """resource://gateway/policies 접근."""
        async with mcp_client as client:
            result = await client.read_resource("resource://gateway/policies")
            data = json.loads(result[0].text)
            assert isinstance(data, list)
            assert len(data) == 4
            policy_ids = [p["id"] for p in data]
            assert "OUTBOUND_REQUIRES_MANAGER_APPROVAL" in policy_ids

    async def test_resource_agent_registry(self, mcp_client: Client) -> None:
        """resource://gateway/agent-registry 접근."""
        async with mcp_client as client:
            result = await client.read_resource("resource://gateway/agent-registry")
            data = json.loads(result[0].text)
            assert isinstance(data, list)
            agent_ids = [a["agent_id"] for a in data]
            assert "requester_proxy" in agent_ids
            assert "approver_proxy" in agent_ids
            assert "vendor_proxy" in agent_ids

    async def test_resource_sku(self, mcp_client: Client) -> None:
        """resource://kg/sku/{sku} 접근."""
        async with mcp_client as client:
            result = await client.read_resource("resource://kg/sku/OFFIC-ERG-001")
            data = json.loads(result[0].text)
            assert data["item_name"] == "office_chair"

    async def test_resource_field_security(self, mcp_client: Client) -> None:
        """resource://kg/field-security 접근."""
        async with mcp_client as client:
            result = await client.read_resource("resource://kg/field-security")
            data = json.loads(result[0].text)
            assert data["budget_code"] == "RESTRICTED"
            assert data["item_name"] == "PUBLIC"


# --- MCP Prompts ---

class TestMCPPrompts:
    async def test_security_audit_review(self, mcp_client: Client) -> None:
        """security_audit_review 프롬프트 테스트."""
        async with mcp_client as client:
            result = await client.get_prompt(
                "security_audit_review",
                arguments={"trace_id": "TRC-NONEXIST"},
            )
            # 프롬프트 메시지가 반환되어야 함
            assert len(result.messages) >= 1
            text = result.messages[0].content.text
            assert "security auditor" in text.lower()
            assert "TRC-NONEXIST" in text or "not found" in text.lower()

    async def test_procurement_summary(self, mcp_client: Client) -> None:
        """procurement_summary 프롬프트 테스트."""
        async with mcp_client as client:
            result = await client.get_prompt(
                "procurement_summary",
                arguments={"trace_id": "TRC-NONEXIST"},
            )
            assert len(result.messages) >= 1
            text = result.messages[0].content.text
            assert "procurement" in text.lower()
