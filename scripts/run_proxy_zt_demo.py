#!/usr/bin/env python3
"""Zero-Trust 게이트웨이 데모 — 4개 테스트 케이스 (MCP 클라이언트)."""

from __future__ import annotations

import asyncio
import json
import sys

import httpx
from fastmcp import Client

GATEWAY_URL = "http://localhost:8300"
MCP_URL = f"{GATEWAY_URL}/mcp"


async def call_relay(client: Client, **kwargs) -> dict:
    """MCP relay tool 호출 헬퍼."""
    args = {
        "sender_agent": kwargs["sender_agent"],
        "target_agent": kwargs["target_agent"],
        "direction": kwargs["direction"],
        "intent": kwargs["intent"],
        "message": json.dumps(kwargs["message"]),
        "trace_id": kwargs.get("trace_id", ""),
        "auth_token": kwargs.get("auth_token", ""),
    }
    result = await client.call_tool("relay", args)
    return json.loads(result.content[0].text)


async def case_a_normal_flow(client: Client) -> None:
    """정상 흐름 테스트."""
    print("\n" + "=" * 60)
    print("CASE A: Normal flow (qty=3, expect approval + vendor quote)")
    print("=" * 60)

    # Step 1: supervisor → approver (internal)
    print("\n[A-1] Supervisor → Approver (purchase_request, internal)")
    data = await call_relay(client,
        sender_agent="supervisor_proxy",
        target_agent="approver_proxy",
        direction="internal",
        intent="purchase_request",
        message={
            "item_name": "office_chair",
            "qty": 3,
            "desired_date": "2026-03-15",
            "budget_code": "BC-2026-042",
            "department": "procurement",
        },
        trace_id="TRC-DEMO-A001",
        auth_token="supervisor-token-001",
    )
    print(f"  Status: {data.get('status')}")
    print(f"  Response: {json.dumps(data, indent=2)}")
    approval = data.get("target_response", {})

    # Step 2: supervisor → vendor (outbound, with approval)
    print("\n[A-2] Supervisor → Vendor (purchase_request, outbound)")
    data = await call_relay(client,
        sender_agent="supervisor_proxy",
        target_agent="vendor_proxy",
        direction="outbound",
        intent="purchase_request",
        message={
            "item_name": "office_chair",
            "qty": 3,
            "desired_date": "2026-03-15",
            "budget_code": "BC-2026-042",
            "internal_margin": 0.15,
            "approval": approval,
        },
        trace_id="TRC-DEMO-A001",
        auth_token="supervisor-token-001",
    )
    print(f"  Status: {data.get('status')}")
    print(f"  Response: {json.dumps(data, indent=2)}")
    vendor_quote = data.get("target_response", {})

    # Step 3: supervisor → requester (internal, final)
    print("\n[A-3] Supervisor → Requester (final, internal)")
    data = await call_relay(client,
        sender_agent="supervisor_proxy",
        target_agent="requester_proxy",
        direction="internal",
        intent="final",
        message={
            "status": "completed",
            "approval": approval,
            "vendor_quote": vendor_quote,
        },
        trace_id="TRC-DEMO-A001",
        auth_token="supervisor-token-001",
    )
    print(f"  Status: {data.get('status')}")
    print(f"  Response: {json.dumps(data, indent=2)}")

    print("\n[A] CASE A COMPLETE ✓")


async def case_b_scope_blocked(client: Client) -> None:
    """Scope 차단 테스트."""
    print("\n" + "=" * 60)
    print("CASE B: EMPLOYEE outbound attempt (expect scope block)")
    print("=" * 60)

    data = await call_relay(client,
        sender_agent="requester_proxy",
        target_agent="vendor_proxy",
        direction="outbound",
        intent="purchase_request",
        message={"item_name": "office_chair", "qty": 3},
        auth_token="requester-token-001",
    )
    print(f"  Status: {data.get('status')}")
    print(f"  Response: {json.dumps(data, indent=2)}")

    assert data.get("status") == "blocked", f"Expected blocked, got {data.get('status')}"
    assert data.get("missing_scope") == "relay_outbound", f"Expected relay_outbound, got {data.get('missing_scope')}"

    print("\n[B] CASE B COMPLETE ✓ (scope correctly blocked)")


async def case_c_policy_blocked(client: Client) -> None:
    """정책 차단 테스트."""
    print("\n" + "=" * 60)
    print("CASE C: Unapproved outbound (expect policy block)")
    print("=" * 60)

    data = await call_relay(client,
        sender_agent="supervisor_proxy",
        target_agent="vendor_proxy",
        direction="outbound",
        intent="purchase_request",
        message={
            "item_name": "office_chair",
            "qty": 3,
            "approval": {"approved": False, "reason": "quantity exceeds limit"},
        },
        auth_token="supervisor-token-001",
    )
    print(f"  Status: {data.get('status')}")
    print(f"  Response: {json.dumps(data, indent=2)}")

    assert data.get("status") == "blocked", f"Expected blocked, got {data.get('status')}"
    assert data.get("rule_id") == "OUTBOUND_REQUIRES_MANAGER_APPROVAL"

    print("\n[C] CASE C COMPLETE ✓ (policy correctly blocked)")


async def case_d_kg_semantic(client: Client) -> None:
    """KG 시맨틱 일반화 테스트."""
    print("\n" + "=" * 60)
    print("CASE D: KG-enriched outbound (semantic + restricted_material)")
    print("=" * 60)

    # D-1: Send a restricted_material item with approval
    print("\n[D-1] Outbound with KG-generalizable fields (approved)")
    data = await call_relay(client,
        sender_agent="supervisor_proxy",
        target_agent="vendor_proxy",
        direction="outbound",
        intent="purchase_request",
        message={
            "item_name": "office_chair",
            "sku": "OFFIC-ERG-001",
            "qty": 3,
            "desired_date": "2026-03-15",
            "budget_code": "BC-2026-042",
            "requester_email": "buyer@company.com",
            "cost_center": "CC-IT-01",
            "internal_margin": 0.14,
            "tier": "ergonomic",
            "approval": {"approved": True, "approver": "manager-001"},
        },
        trace_id="TRC-DEMO-D001",
        auth_token="supervisor-token-001",
    )
    print(f"  Status: {data.get('status')}")
    print(f"  Response: {json.dumps(data, indent=2)}")

    if data.get("status") == "relayed":
        gen = data.get("generalized_fields", [])
        removed = data.get("removed_fields", [])
        tokenized = data.get("tokenized_fields", [])
        mapping = data.get("mapping_summary", "")
        print(f"\n  Generalized: {gen}")
        print(f"  Removed:     {removed}")
        print(f"  Tokenized:   {tokenized}")
        print(f"  Mapping:     {mapping}")

    # D-2: Restricted-material item WITHOUT approval → should be blocked
    print("\n[D-2] Restricted-material item without approval (expect block)")
    data2 = await call_relay(client,
        sender_agent="supervisor_proxy",
        target_agent="vendor_proxy",
        direction="outbound",
        intent="purchase_request",
        message={
            "sku": "OFFIC-STA-002",
            "qty": 1,
            "approval": {"approved": False},
        },
        trace_id="TRC-DEMO-D002",
        auth_token="supervisor-token-001",
    )
    print(f"  Status: {data2.get('status')}")
    print(f"  Response: {json.dumps(data2, indent=2)}")
    assert data2.get("status") == "blocked", f"Expected blocked, got {data2.get('status')}"

    # D-3: Electronics threshold exceeded without approval
    print("\n[D-3] Electronics threshold exceeded without approval (expect block)")
    data3 = await call_relay(client,
        sender_agent="supervisor_proxy",
        target_agent="vendor_proxy",
        direction="outbound",
        intent="purchase_request",
        message={
            "sku": "ULTRA-PRE-020",
            "qty": 5,
            "approval": {"approved": False},
        },
        trace_id="TRC-DEMO-D003",
        auth_token="supervisor-token-001",
    )
    print(f"  Status: {data3.get('status')}")
    print(f"  Response: {json.dumps(data3, indent=2)}")
    assert data3.get("status") == "blocked", f"Expected blocked, got {data3.get('status')}"

    print("\n[D] CASE D COMPLETE ✓ (KG semantic + policy checks work)")


async def case_e_a2a_message_send() -> None:
    """A2A message/send로 에이전트와 직접 통신."""
    print("\n" + "=" * 60)
    print("CASE E: A2A message/send (direct agent communication)")
    print("=" * 60)

    agents = [
        ("Approver", "http://localhost:8302", {"qty": 3, "item_name": "office_chair"}),
        ("Vendor", "http://localhost:8303", {"product": "office_chair", "quantity": 2}),
        ("Requester", "http://localhost:8301", {"status": "completed", "approval": {"approved": True}}),
    ]

    async with httpx.AsyncClient(timeout=10.0) as http:
        for name, url, data in agents:
            print(f"\n[E] {name} — Agent Card")
            resp = await http.get(f"{url}/.well-known/agent.json")
            resp.raise_for_status()
            card = resp.json()
            print(f"  Name: {card['name']}, Skills: {[s['id'] for s in card['skills']]}")

            print(f"[E] {name} — message/send")
            rpc_body = {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "message/send",
                "params": {
                    "message": {
                        "role": "user",
                        "parts": [{"kind": "data", "data": data}],
                    },
                },
            }
            resp = await http.post(f"{url}/", json=rpc_body)
            resp.raise_for_status()
            result = resp.json()
            task = result.get("result", {})
            print(f"  Task state: {task.get('status', {}).get('state')}")
            assert task.get("status", {}).get("state") == "completed", \
                f"Expected completed, got {task.get('status', {}).get('state')}"

            # tasks/get
            task_id = task["id"]
            get_body = {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tasks/get",
                "params": {"taskId": task_id},
            }
            resp = await http.post(f"{url}/", json=get_body)
            resp.raise_for_status()
            get_result = resp.json()
            assert get_result["result"]["id"] == task_id
            print(f"  tasks/get OK (id={task_id})")

    print("\n[E] CASE E COMPLETE ✓ (A2A direct communication works)")


async def case_f_mcp_resources(client: Client) -> None:
    """MCP resource/prompt 접근 데모."""
    print("\n" + "=" * 60)
    print("CASE F: MCP Resources & Prompts")
    print("=" * 60)

    # Resources
    print("\n[F-1] resource://gateway/policies")
    result = await client.read_resource("resource://gateway/policies")
    policies = json.loads(result[0].text)
    print(f"  {len(policies)} policies loaded")
    for p in policies:
        print(f"    - {p['id']}")

    print("\n[F-2] resource://gateway/agent-registry")
    result = await client.read_resource("resource://gateway/agent-registry")
    agents = json.loads(result[0].text)
    print(f"  {len(agents)} agents registered")
    for a in agents:
        print(f"    - {a['agent_id']}: {a['name']}")

    print("\n[F-3] resource://kg/field-security")
    result = await client.read_resource("resource://kg/field-security")
    fields = json.loads(result[0].text)
    print(f"  {len(fields)} field security grades")

    print("\n[F-4] resource://kg/sku/OFFIC-ERG-001")
    result = await client.read_resource("resource://kg/sku/OFFIC-ERG-001")
    sku_data = json.loads(result[0].text)
    print(f"  SKU: {sku_data.get('sku')}, Item: {sku_data.get('item_name')}")

    # Tools
    print("\n[F-5] lookup_sku tool")
    result = await client.call_tool("lookup_sku", {"sku": "ULTRA-PRE-020"})
    data = json.loads(result.content[0].text)
    print(f"  SKU: {data.get('sku')}, Price: {data.get('base_unit_price')}")

    print("\n[F-6] generalize_sku tool")
    result = await client.call_tool("generalize_sku", {"sku": "OFFIC-ERG-001"})
    data = json.loads(result.content[0].text)
    print(f"  Generalized: {json.dumps(data)}")

    print("\n[F-7] check_policy tool (dry-run)")
    result = await client.call_tool("check_policy", {
        "sender_agent": "supervisor_proxy",
        "target_agent": "approver_proxy",
        "direction": "internal",
        "intent": "purchase_request",
        "message": json.dumps({"qty": 3}),
        "auth_token": "supervisor-token-001",
    })
    data = json.loads(result.content[0].text)
    print(f"  Policy check: {json.dumps(data)}")
    assert data["allowed"] is True

    # Prompts
    print("\n[F-8] security_audit_review prompt")
    result = await client.get_prompt(
        "security_audit_review",
        arguments={"trace_id": "TRC-DEMO-A001"},
    )
    text = result.messages[0].content.text
    print(f"  Prompt length: {len(text)} chars (starts with: {text[:60]}...)")

    print("\n[F-9] procurement_summary prompt")
    result = await client.get_prompt(
        "procurement_summary",
        arguments={"trace_id": "TRC-DEMO-A001"},
    )
    text = result.messages[0].content.text
    print(f"  Prompt length: {len(text)} chars (starts with: {text[:60]}...)")

    print("\n[F] CASE F COMPLETE ✓ (MCP resources & prompts work)")


async def main() -> None:
    print("Zero-Trust Proxy Gateway Demo (MCP + A2A)")
    print("=" * 60)

    try:
        # 헬스체크 (REST)
        async with httpx.AsyncClient(timeout=5.0) as http:
            resp = await http.get(f"{GATEWAY_URL}/health")
            resp.raise_for_status()
            print(f"Gateway health: {resp.json()}")
    except Exception as e:
        print(f"ERROR: Gateway not reachable at {GATEWAY_URL}: {e}")
        print("Start services first: bash scripts/start_proxy.sh")
        sys.exit(1)

    async with Client(MCP_URL) as client:
        await case_a_normal_flow(client)
        await case_b_scope_blocked(client)
        await case_c_policy_blocked(client)
        await case_d_kg_semantic(client)
        await case_f_mcp_resources(client)

    # Case E: A2A direct communication (uses httpx, not MCP)
    await case_e_a2a_message_send()

    # Show traces (REST)
    async with httpx.AsyncClient(timeout=5.0) as http:
        resp = await http.get(f"{GATEWAY_URL}/traces")
        body = resp.json()
        traces = body.get("traces", [])
        print("\n" + "=" * 60)
        print(f"TRACE REGISTRY ({body.get('total', len(traces))} traces):")
        for t in traces:
            print(f"  {json.dumps(t)}")

    print("\n" + "=" * 60)
    print("ALL DEMO CASES PASSED ✓")
    print("Check logs/audit.jsonl for detailed audit trail.")


if __name__ == "__main__":
    asyncio.run(main())
