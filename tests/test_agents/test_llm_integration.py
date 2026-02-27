"""LLM integration tests — verifies fallback paths when no API key is set.

All tests mock get_llm() → None to ensure rule-based fallback works
and response shapes remain unchanged.
"""

from __future__ import annotations

from unittest.mock import patch

import pytest
from httpx import ASGITransport, AsyncClient


# ── Approver fallback ───────────────────────────────────────────

@pytest.fixture
def approver_client():
    from agents.approver_proxy.agent import app
    transport = ASGITransport(app=app)
    return AsyncClient(transport=transport, base_url="http://test")


@pytest.mark.asyncio
async def test_approver_fallback_approved(approver_client):
    """qty <= 10 → approved via rule-based fallback."""
    with patch("agents.approver_proxy.agent.get_llm", return_value=None):
        async with approver_client as client:
            resp = await client.post("/receive", json={
                "intent": "purchase_request",
                "trace_id": "t-001",
                "message": {"qty": 5, "item_name": "pen"},
            })
    data = resp.json()
    assert resp.status_code == 200
    assert data["approved"] is True
    assert "trace_id" in data
    assert "reason" in data


@pytest.mark.asyncio
async def test_approver_fallback_rejected(approver_client):
    """qty > 10 → rejected via rule-based fallback."""
    with patch("agents.approver_proxy.agent.get_llm", return_value=None):
        async with approver_client as client:
            resp = await client.post("/receive", json={
                "intent": "purchase_request",
                "trace_id": "t-002",
                "message": {"qty": 50, "item_name": "desk"},
            })
    data = resp.json()
    assert resp.status_code == 200
    assert data["approved"] is False
    assert "50" in data["reason"]


# ── Vendor fallback ─────────────────────────────────────────────

@pytest.fixture
def vendor_client():
    from agents.vendor_proxy.agent import app
    transport = ASGITransport(app=app)
    return AsyncClient(transport=transport, base_url="http://test")


@pytest.mark.asyncio
async def test_vendor_fallback_quote(vendor_client):
    """Vendor produces base quote without LLM enrichment fields."""
    with patch("agents.vendor_proxy.agent.get_llm", return_value=None):
        async with vendor_client as client:
            resp = await client.post("/receive", json={
                "intent": "purchase_request",
                "trace_id": "t-003",
                "message": {"qty": 3, "item_name": "monitor"},
            })
    data = resp.json()
    assert resp.status_code == 200
    assert data["quantity"] == 3
    assert data["product"] == "monitor"
    assert data["unit_price"] == 1200
    assert data["total_price"] == 3600
    assert data["currency"] == "KRW"
    assert data["quote_id"].startswith("QT-")
    # No LLM enrichment fields when LLM is off
    assert "product_description" not in data
    assert "delivery_note" not in data


# ── Requester fallback ──────────────────────────────────────────

@pytest.fixture
def requester_client():
    from agents.requester_proxy.agent import app
    transport = ASGITransport(app=app)
    return AsyncClient(transport=transport, base_url="http://test")


@pytest.mark.asyncio
async def test_requester_fallback_summary(requester_client):
    """Requester returns template summary without LLM."""
    with patch("agents.requester_proxy.agent.get_llm", return_value=None):
        async with requester_client as client:
            resp = await client.post("/receive", json={
                "intent": "final",
                "trace_id": "t-004",
                "message": {"status": "completed"},
            })
    data = resp.json()
    assert resp.status_code == 200
    assert data["status"] == "acknowledged"
    assert data["summary"] == "Purchase result received: completed"
    assert data["trace_id"] == "t-004"


# ── get_llm factory ────────────────────────────────────────────

def test_get_llm_returns_none_when_disabled():
    """get_llm() returns None when LLM_ENABLED is False."""
    with patch("agents.llm.LLM_ENABLED", False):
        from agents.llm import get_llm
        assert get_llm() is None


def test_get_llm_returns_none_when_import_fails():
    """get_llm() returns None when langchain_openai is not importable."""
    import agents.llm as llm_mod

    # Reset singleton
    original = llm_mod._llm_instance
    llm_mod._llm_instance = None

    with patch.object(llm_mod, "LLM_ENABLED", True):
        # Simulate import failure inside get_llm
        import builtins
        real_import = builtins.__import__

        def fake_import(name, *args, **kwargs):
            if name == "langchain_openai":
                raise ImportError("no module")
            return real_import(name, *args, **kwargs)

        with patch("builtins.__import__", side_effect=fake_import):
            result = llm_mod.get_llm()
            assert result is None

    # Restore
    llm_mod._llm_instance = original
