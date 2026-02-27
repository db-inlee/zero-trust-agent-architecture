"""A2A 프로토콜 테스트 — Agent Card, message/send, tasks/get, tasks/cancel."""

from __future__ import annotations

import pytest
from httpx import ASGITransport, AsyncClient

from agents.approver_proxy.agent import app as approver_app
from agents.requester_proxy.agent import app as requester_app
from agents.vendor_proxy.agent import app as vendor_app


# --- Agent Card 테스트 ---

@pytest.mark.parametrize("test_app,expected_name", [
    (requester_app, "Requester Agent"),
    (approver_app, "Approver Agent"),
    (vendor_app, "Vendor Agent"),
])
async def test_agent_card_format(test_app, expected_name):
    """각 에이전트 Agent Card 형식 검증."""
    async with AsyncClient(
        transport=ASGITransport(app=test_app), base_url="http://test"
    ) as ac:
        resp = await ac.get("/.well-known/agent.json")
    assert resp.status_code == 200
    card = resp.json()
    assert card["name"] == expected_name
    assert "version" in card
    assert "skills" in card
    assert len(card["skills"]) >= 1
    skill = card["skills"][0]
    assert "id" in skill
    assert "name" in skill


# --- message/send 테스트 ---

async def test_message_send_approver():
    """Approver message/send JSON-RPC 호출 테스트."""
    rpc_body = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "message/send",
        "params": {
            "message": {
                "role": "user",
                "parts": [
                    {"kind": "data", "data": {"qty": 3, "item_name": "office_chair"}},
                ],
            },
        },
    }
    async with AsyncClient(
        transport=ASGITransport(app=approver_app), base_url="http://test"
    ) as ac:
        resp = await ac.post("/", json=rpc_body)
    assert resp.status_code == 200
    result = resp.json()
    assert result["jsonrpc"] == "2.0"
    assert result["id"] == 1
    assert result["error"] is None
    task = result["result"]
    assert task["status"]["state"] == "completed"
    assert len(task["messages"]) >= 2  # user + agent


async def test_message_send_vendor():
    """Vendor message/send JSON-RPC 호출 테스트."""
    rpc_body = {
        "jsonrpc": "2.0",
        "id": 2,
        "method": "message/send",
        "params": {
            "message": {
                "role": "user",
                "parts": [
                    {"kind": "data", "data": {"product": "office_chair", "quantity": 5}},
                ],
            },
        },
    }
    async with AsyncClient(
        transport=ASGITransport(app=vendor_app), base_url="http://test"
    ) as ac:
        resp = await ac.post("/", json=rpc_body)
    assert resp.status_code == 200
    result = resp.json()
    task = result["result"]
    assert task["status"]["state"] == "completed"
    # Check agent response has DataPart with quote
    agent_msg = task["messages"][-1]
    assert agent_msg["role"] == "agent"
    data_part = agent_msg["parts"][0]
    assert data_part["kind"] == "data"
    assert "quote_id" in data_part["data"]
    assert data_part["data"]["total_price"] == 1200 * 5


async def test_message_send_requester():
    """Requester message/send JSON-RPC 호출 테스트."""
    rpc_body = {
        "jsonrpc": "2.0",
        "id": 3,
        "method": "message/send",
        "params": {
            "message": {
                "role": "user",
                "parts": [
                    {"kind": "data", "data": {"status": "completed", "approval": {"approved": True}}},
                ],
            },
        },
    }
    async with AsyncClient(
        transport=ASGITransport(app=requester_app), base_url="http://test"
    ) as ac:
        resp = await ac.post("/", json=rpc_body)
    assert resp.status_code == 200
    result = resp.json()
    task = result["result"]
    assert task["status"]["state"] == "completed"
    agent_msg = task["messages"][-1]
    assert agent_msg["role"] == "agent"
    assert agent_msg["parts"][0]["kind"] == "text"


# --- tasks/get 테스트 ---

async def test_tasks_get():
    """tasks/get 조회 테스트."""
    # 먼저 태스크 생성
    send_body = {
        "jsonrpc": "2.0",
        "id": 10,
        "method": "message/send",
        "params": {
            "message": {
                "role": "user",
                "parts": [{"kind": "data", "data": {"qty": 2}}],
            },
        },
    }
    async with AsyncClient(
        transport=ASGITransport(app=approver_app), base_url="http://test"
    ) as ac:
        resp = await ac.post("/", json=send_body)
        task = resp.json()["result"]
        task_id = task["id"]

        # tasks/get 호출
        get_body = {
            "jsonrpc": "2.0",
            "id": 11,
            "method": "tasks/get",
            "params": {"taskId": task_id},
        }
        resp2 = await ac.post("/", json=get_body)

    assert resp2.status_code == 200
    result = resp2.json()
    assert result["error"] is None
    assert result["result"]["id"] == task_id
    assert result["result"]["status"]["state"] == "completed"


async def test_tasks_get_not_found():
    """tasks/get — 존재하지 않는 태스크."""
    get_body = {
        "jsonrpc": "2.0",
        "id": 12,
        "method": "tasks/get",
        "params": {"taskId": "nonexistent-id"},
    }
    async with AsyncClient(
        transport=ASGITransport(app=approver_app), base_url="http://test"
    ) as ac:
        resp = await ac.post("/", json=get_body)
    result = resp.json()
    assert result["error"] is not None
    assert result["error"]["code"] == -32000


# --- tasks/cancel 테스트 ---

async def test_tasks_cancel():
    """tasks/cancel 취소 테스트 — 완료된 태스크는 취소 불가."""
    send_body = {
        "jsonrpc": "2.0",
        "id": 20,
        "method": "message/send",
        "params": {
            "message": {
                "role": "user",
                "parts": [{"kind": "data", "data": {"qty": 1}}],
            },
        },
    }
    async with AsyncClient(
        transport=ASGITransport(app=approver_app), base_url="http://test"
    ) as ac:
        resp = await ac.post("/", json=send_body)
        task = resp.json()["result"]
        task_id = task["id"]

        # 이미 completed인 태스크 취소 시도
        cancel_body = {
            "jsonrpc": "2.0",
            "id": 21,
            "method": "tasks/cancel",
            "params": {"taskId": task_id},
        }
        resp2 = await ac.post("/", json=cancel_body)

    result = resp2.json()
    assert result["error"] is not None
    assert result["error"]["code"] == -32001  # TASK_NOT_CANCELABLE


# --- Task lifecycle 테스트 ---

async def test_task_lifecycle():
    """Task lifecycle (submitted → working → completed) 검증."""
    rpc_body = {
        "jsonrpc": "2.0",
        "id": 30,
        "method": "message/send",
        "params": {
            "message": {
                "role": "user",
                "parts": [{"kind": "data", "data": {"qty": 5, "item_name": "monitor"}}],
            },
        },
    }
    async with AsyncClient(
        transport=ASGITransport(app=approver_app), base_url="http://test"
    ) as ac:
        resp = await ac.post("/", json=rpc_body)

    task = resp.json()["result"]
    # 최종 상태는 completed (동기 핸들러)
    assert task["status"]["state"] == "completed"
    assert task["createdAt"] is not None
    assert task["updatedAt"] is not None
    # 메시지: user(1) + agent(1)
    assert len(task["messages"]) == 2
    assert task["messages"][0]["role"] == "user"
    assert task["messages"][1]["role"] == "agent"


# --- Unknown method 테스트 ---

async def test_unknown_method():
    """알 수 없는 JSON-RPC method 호출."""
    rpc_body = {
        "jsonrpc": "2.0",
        "id": 40,
        "method": "unknown/method",
        "params": {},
    }
    async with AsyncClient(
        transport=ASGITransport(app=approver_app), base_url="http://test"
    ) as ac:
        resp = await ac.post("/", json=rpc_body)
    result = resp.json()
    assert result["error"] is not None
    assert result["error"]["code"] == -32601  # INVALID_METHOD
