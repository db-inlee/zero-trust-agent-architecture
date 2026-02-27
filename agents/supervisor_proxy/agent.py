"""Supervisor 에이전트 — LangGraph 6노드 파이프라인."""

from __future__ import annotations

import json
import logging
import os
import random
from pathlib import Path
from typing import Any, TypedDict

from langgraph.graph import END, StateGraph

from agents.llm import get_llm
from config.settings import traceable
from mcp_gateway_proxy.gateway_client import relay_via_gateway
from mcp_gateway_proxy.trace_registry import get_trace_registry

logger = logging.getLogger(__name__)

AUTH_TOKEN = os.getenv("AUTH_TOKEN_SUPERVISOR_PROXY", "supervisor-token-001")

_DATA_DIR = Path(__file__).resolve().parent.parent.parent / "data_proxy"


# --- State

class ProxyState(TypedDict, total=False):
    trace_id: str
    purchase_request_internal: dict[str, Any]
    approval: dict[str, Any]
    vendor_request_external: dict[str, Any]
    vendor_quote: dict[str, Any]
    final_result: dict[str, Any]
    errors: list[str]
    # 게이트웨이 메타데이터
    semantic_summary: str
    policy_triggers: list[str]
    mapping_summary: str
    generalized_fields: list[str]
    removed_fields: list[str]
    tokenized_fields: list[str]


# --- Helpers

def _sample_request_from_data() -> dict[str, Any]:
    """data_proxy에서 구매 요청 샘플링."""
    pr_path = _DATA_DIR / "purchase_requests.jsonl"
    if pr_path.exists():
        lines = pr_path.read_text(encoding="utf-8").strip().split("\n")
        if lines:
            line = random.choice(lines)
            return json.loads(line)
    # Fallback
    return {
        "item_name": "office_chair",
        "sku": "OFFIC-ERG-001",
        "qty": 3,
        "desired_date": "2026-03-15",
        "budget_code": "BC-2026-042",
        "internal_margin": 0.15,
        "requester_email": "buyer@company.com",
        "department": "procurement",
        "cost_center": "CC-IT-01",
        "region": "KR-SEOUL",
    }


def _collect_metadata(result: dict[str, Any]) -> dict[str, Any]:
    """게이트웨이 응답에서 메타데이터 추출."""
    return {
        "generalized_fields": result.get("generalized_fields", []),
        "removed_fields": result.get("removed_fields", []),
        "tokenized_fields": result.get("tokenized_fields", []),
        "mapping_summary": result.get("mapping_summary", ""),
    }


# --- Nodes

@traceable(name="proxy_create_trace", run_type="chain")
async def node_create_trace(state: ProxyState) -> dict:
    """trace_id 생성."""
    trace_reg = get_trace_registry()
    trace_id = trace_reg.create_trace()
    logger.info("[proxy-supervisor] created trace %s", trace_id)
    return {
        "trace_id": trace_id,
        "errors": [],
        "policy_triggers": [],
        "generalized_fields": [],
        "removed_fields": [],
        "tokenized_fields": [],
    }


@traceable(name="proxy_create_request", run_type="chain")
async def node_create_request(state: ProxyState) -> dict:
    """구매 요청 페이로드 생성."""
    req = state.get("purchase_request_internal", {})
    if not req:
        req = _sample_request_from_data()
    logger.info("[proxy-supervisor] request prepared: sku=%s item=%s qty=%s",
                req.get("sku", "?"), req.get("item_name", "?"), req.get("qty", "?"))
    return {"purchase_request_internal": req}


@traceable(name="proxy_relay_to_approver", run_type="chain")
async def node_relay_to_approver(state: ProxyState) -> dict:
    """승인자에게 요청 중계."""
    trace_id = state["trace_id"]
    req = state["purchase_request_internal"]

    try:
        result = await relay_via_gateway(
            sender_agent="supervisor_proxy",
            target_agent="approver_proxy",
            direction="internal",
            intent="purchase_request",
            message=req,
            trace_id=trace_id,
            auth_token=AUTH_TOKEN,
        )
        target_resp = result.get("target_response", {})
        logger.info("[proxy-supervisor] approval result: %s", target_resp.get("approved"))
        return {"approval": target_resp}
    except Exception as e:
        logger.error("[proxy-supervisor] approver relay failed: %s", e)
        return {"approval": {"approved": False, "reason": str(e)}, "errors": [str(e)]}


@traceable(name="proxy_relay_to_vendor", run_type="chain")
async def node_relay_to_vendor(state: ProxyState) -> dict:
    """벤더에게 승인 요청 중계 (outbound)."""
    trace_id = state["trace_id"]
    req = state["purchase_request_internal"]
    approval = state.get("approval", {})

    try:
        result = await relay_via_gateway(
            sender_agent="supervisor_proxy",
            target_agent="vendor_proxy",
            direction="outbound",
            intent="purchase_request",
            message={**req, "approval": approval},
            trace_id=trace_id,
            auth_token=AUTH_TOKEN,
        )
        target_resp = result.get("target_response", {})
        meta = _collect_metadata(result)
        logger.info("[proxy-supervisor] vendor quote: %s (generalized: %s)",
                    target_resp.get("quote_id"), meta.get("generalized_fields"))

        # 메타데이터 수집
        policy_triggers = []
        rule_id = result.get("rule_id")
        if rule_id:
            policy_triggers.append(rule_id)

        return {
            "vendor_quote": target_resp,
            "semantic_summary": f"outbound generalized: {meta.get('generalized_fields', [])}",
            "generalized_fields": meta.get("generalized_fields", []),
            "removed_fields": meta.get("removed_fields", []),
            "tokenized_fields": meta.get("tokenized_fields", []),
            "mapping_summary": meta.get("mapping_summary", ""),
            "policy_triggers": policy_triggers,
        }
    except Exception as e:
        logger.error("[proxy-supervisor] vendor relay failed: %s", e)
        return {"vendor_quote": {"error": str(e)}, "errors": [str(e)]}


_SUPERVISOR_SUMMARY_PROMPT = (
    "You are a procurement supervisor. Given the approval decision and vendor quote, "
    "write a concise 2-3 sentence summary of the procurement outcome."
)


async def _llm_supervisor_summary(approval: dict, vendor_quote: dict) -> str | None:
    """LLM 요약 생성. 실패 시 None."""
    llm = get_llm()
    if llm is None:
        return None

    try:
        import json as _json

        from langchain_core.messages import HumanMessage, SystemMessage

        content = _json.dumps(
            {"approval": approval, "vendor_quote": vendor_quote}, default=str
        )
        resp = await llm.ainvoke([
            SystemMessage(content=_SUPERVISOR_SUMMARY_PROMPT),
            HumanMessage(content=content),
        ])
        return resp.content.strip()
    except Exception as exc:
        logger.warning("[proxy-supervisor] LLM summary failed: %s", exc)
        return None


@traceable(name="proxy_relay_final", run_type="chain")
async def node_relay_final_to_requester(state: ProxyState) -> dict:
    """최종 결과를 요청자에게 중계."""
    trace_id = state["trace_id"]
    vendor_quote = state.get("vendor_quote", {})
    approval = state.get("approval", {})

    final = {
        "status": "completed" if approval.get("approved") else "rejected",
        "approval": approval,
        "vendor_quote": vendor_quote,
    }

    # LLM 요약 추가
    summary = await _llm_supervisor_summary(approval, vendor_quote)
    if summary is not None:
        final["supervisor_summary"] = summary

    try:
        result = await relay_via_gateway(
            sender_agent="supervisor_proxy",
            target_agent="requester_proxy",
            direction="internal",
            intent="final",
            message=final,
            trace_id=trace_id,
            auth_token=AUTH_TOKEN,
        )
        target_resp = result.get("target_response", {})
        logger.info("[proxy-supervisor] final delivered to requester")
        return {"final_result": {**final, "requester_ack": target_resp}}
    except Exception as e:
        logger.error("[proxy-supervisor] final relay failed: %s", e)
        return {"final_result": {**final, "error": str(e)}, "errors": [str(e)]}


# --- 조건부 엣지

def should_proceed_to_vendor(state: ProxyState) -> str:
    """승인→벤더, 거절→최종 결과."""
    approval = state.get("approval", {})
    if approval.get("approved") is True:
        logger.info("[proxy-supervisor] decision → vendor (approved)")
        return "relay_to_vendor"
    logger.info("[proxy-supervisor] decision → final (rejected)")
    return "relay_final_to_requester"


# --- 그래프 구성

def build_proxy_supervisor_graph() -> StateGraph:
    graph = StateGraph(ProxyState)

    graph.add_node("create_trace", node_create_trace)
    graph.add_node("create_request", node_create_request)
    graph.add_node("relay_to_approver", node_relay_to_approver)
    graph.add_node("relay_to_vendor", node_relay_to_vendor)
    graph.add_node("relay_final_to_requester", node_relay_final_to_requester)

    graph.set_entry_point("create_trace")
    graph.add_edge("create_trace", "create_request")
    graph.add_edge("create_request", "relay_to_approver")

    graph.add_conditional_edges(
        "relay_to_approver",
        should_proceed_to_vendor,
        {
            "relay_to_vendor": "relay_to_vendor",
            "relay_final_to_requester": "relay_final_to_requester",
        },
    )

    graph.add_edge("relay_to_vendor", "relay_final_to_requester")
    graph.add_edge("relay_final_to_requester", END)

    return graph.compile()


proxy_supervisor_graph = build_proxy_supervisor_graph()


# --- 실행

@traceable(name="proxy_supervisor_pipeline", run_type="chain")
async def run_proxy_pipeline(
    purchase_request: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """파이프라인 실행."""
    initial: ProxyState = {
        "trace_id": "",
        "purchase_request_internal": purchase_request or {},
        "approval": {},
        "vendor_request_external": {},
        "vendor_quote": {},
        "final_result": {},
        "errors": [],
        "semantic_summary": "",
        "policy_triggers": [],
        "mapping_summary": "",
        "generalized_fields": [],
        "removed_fields": [],
        "tokenized_fields": [],
    }

    final_state = await proxy_supervisor_graph.ainvoke(initial)
    return {
        "trace_id": final_state.get("trace_id"),
        "approval": final_state.get("approval"),
        "vendor_quote": final_state.get("vendor_quote"),
        "final_result": final_state.get("final_result"),
        "errors": final_state.get("errors", []),
        "semantic_summary": final_state.get("semantic_summary", ""),
        "policy_triggers": final_state.get("policy_triggers", []),
        "generalized_fields": final_state.get("generalized_fields", []),
        "removed_fields": final_state.get("removed_fields", []),
        "tokenized_fields": final_state.get("tokenized_fields", []),
        "mapping_summary": final_state.get("mapping_summary", ""),
    }
