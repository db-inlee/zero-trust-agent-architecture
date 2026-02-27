"""Zero-Trust 게이트웨이 — 10단계 파이프라인."""

from __future__ import annotations

import json
import logging
import time
from pathlib import Path
from typing import Any

from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, HTTPException
from fastmcp import FastMCP

from config.settings import traceable
from knowledge_graph_proxy.graph_data import FIELD_SECURITY, get_sku_index
from knowledge_graph_proxy.kg_engine import generalize_item, get_item
from mcp_gateway_proxy.agent_registry import get_agent_url, get_agent_card, list_agents
from mcp_gateway_proxy.audit_logger import get_audit_logger
from mcp_gateway_proxy.auth_engine import get_auth_engine
from mcp_gateway_proxy.masking_engine import apply_masking
from mcp_gateway_proxy.models import Direction, Intent, RelayRequest, RelayResponse, Role
from mcp_gateway_proxy.policy_engine import check_policies
from mcp_gateway_proxy.role_mapper import get_role_mapper
from mcp_gateway_proxy.schema_mapper import map_external_to_internal, map_internal_to_external
from mcp_gateway_proxy.scope_engine import enforce_scope
from mcp_gateway_proxy.semantic_engine import build_semantic_view
from mcp_gateway_proxy.trace_registry import get_trace_registry

logger = logging.getLogger(__name__)

# --- FastMCP 서버
mcp = FastMCP("Zero-Trust MCP Gateway")

# MCP http_app (마운트 + lifespan 용)
_mcp_http_app = mcp.http_app(path="/")


@asynccontextmanager
async def _lifespan(app: FastAPI):
    async with _mcp_http_app.lifespan(_mcp_http_app):
        yield


app = FastAPI(title="Zero-Trust MCP Proxy Gateway", lifespan=_lifespan)


# --- 헬스체크

@app.get("/health")
async def health(check_agents: bool = False) -> dict:
    """게이트웨이 헬스체크. check_agents=true 시 다운스트림 에이전트도 확인."""
    result: dict[str, Any] = {"status": "ok", "service": "proxy-gateway"}

    if check_agents:
        agent_health: dict[str, str] = {}
        from mcp_gateway_proxy.agent_registry import list_agents as _list_agents
        for agent in _list_agents():
            aid = agent["agent_id"]
            url = agent["url"]
            try:
                async with httpx.AsyncClient(timeout=3.0) as client:
                    resp = await client.get(f"{url}/health")
                    resp.raise_for_status()
                    agent_health[aid] = "ok"
            except Exception:
                agent_health[aid] = "unreachable"
        result["agents"] = agent_health
        if any(v != "ok" for v in agent_health.values()):
            result["status"] = "degraded"

    return result


@app.get("/traces")
async def list_traces(limit: int = 100, offset: int = 0) -> dict:
    reg = get_trace_registry()
    return {
        "total": reg.count(),
        "limit": limit,
        "offset": offset,
        "traces": reg.all_traces(limit=limit, offset=offset),
    }


# --- 파이프라인 핵심 로직 (MCP tool + legacy REST 공용)

async def _run_relay_pipeline(request: RelayRequest) -> dict[str, Any]:
    """10단계 릴레이 파이프라인. dict 반환 (HTTPException 대신 에러 dict)."""
    t0 = time.perf_counter()
    audit = get_audit_logger()
    trace_reg = get_trace_registry()

    sender_role_str = ""
    scope_detail = ""
    policy_detail = ""
    mapping_summary = ""
    removed_fields: list[str] = []
    tokenized_fields: list[str] = []
    generalized_fields: list[str] = []
    status_code = 200

    try:
        # 1. 인증
        auth = get_auth_engine()
        if not auth.verify(request.auth_token, request.sender_agent):
            status_code = 401
            return {"status": "error", "error": "invalid or missing auth token", "_http_error": 401}

        # 2. 역할 매핑
        mapper = get_role_mapper()
        role = mapper.get_role(request.sender_agent)
        if role is None:
            status_code = 403
            return {"status": "error", "error": f"unknown agent: {request.sender_agent}", "_http_error": 403}
        sender_role_str = role.value

        # 3. Scope 검사
        scope_result = enforce_scope(role, request.direction)
        scope_detail = f"allowed={scope_result.allowed} scope={scope_result.required_scope}"
        if not scope_result.allowed:
            status_code = 403
            return {
                "status": "blocked",
                "trace_id": request.trace_id,
                "error": "scope denied",
                "missing_scope": scope_result.missing_scope,
                "_http_error": 403,
            }

        # 4. 정책 검사
        policy_result = check_policies(request, role)
        policy_detail = f"allowed={policy_result.allowed} rule={policy_result.rule_id}"
        if not policy_result.allowed:
            status_code = 403
            return {
                "status": "blocked",
                "trace_id": request.trace_id,
                "error": policy_result.reason or "policy denied",
                "rule_id": policy_result.rule_id,
                "_http_error": 403,
            }

        # 5. 시맨틱 일반화
        payload = dict(request.message)
        if request.direction == Direction.OUTBOUND:
            payload, generalized_fields = build_semantic_view(
                payload,
                direction=request.direction.value,
                target_agent=request.target_agent,
            )

        # 6. 스키마 매핑
        if request.direction == Direction.OUTBOUND:
            payload, mapping_summary = map_internal_to_external(payload)
            if request.trace_id and "client_ref" in payload:
                trace_reg.link_client_ref(request.trace_id, payload["client_ref"])
        elif request.direction == Direction.INBOUND:
            payload = map_external_to_internal(payload)
            mapping_summary = "external→internal"

        # 7. 마스킹
        payload, removed_fields, tokenized_fields = apply_masking(
            payload, request.direction, request.target_agent,
        )

        # 8. 대상 에이전트 중계
        target_url = get_agent_url(request.target_agent)
        if target_url is None:
            status_code = 404
            return {"status": "error", "error": f"unknown target agent: {request.target_agent}", "_http_error": 404}

        relay_body = {
            "sender_agent": request.sender_agent,
            "intent": request.intent.value,
            "trace_id": request.trace_id,
            "message": payload,
        }

        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(f"{target_url}/receive", json=relay_body)
            resp.raise_for_status()
            target_response: dict[str, Any] = resp.json()

        # 9. 트레이스 갱신
        if request.trace_id:
            trace_reg.add_hop(
                request.trace_id,
                f"{request.sender_agent}→{request.target_agent}({request.direction.value})",
            )
            qid = target_response.get("quote_id")
            if qid:
                trace_reg.link_quote_id(request.trace_id, qid)

        return {
            "status": "relayed",
            "trace_id": request.trace_id,
            "target_response": target_response,
            "generalized_fields": generalized_fields,
            "removed_fields": removed_fields,
            "tokenized_fields": tokenized_fields,
            "mapping_summary": mapping_summary,
        }

    except Exception as e:
        status_code = 500
        logger.exception("relay pipeline error")
        return {"status": "error", "error": str(e), "_http_error": 500}
    finally:
        # 10. 감사 로그 (항상)
        latency_ms = (time.perf_counter() - t0) * 1000
        try:
            audit.create_entry(
                trace_id=request.trace_id,
                sender_agent=request.sender_agent,
                sender_role=sender_role_str,
                target_agent=request.target_agent,
                direction=request.direction.value,
                intent=request.intent.value,
                scope_allowed="denied" not in scope_detail,
                scope_detail=scope_detail,
                policy_allowed="denied" not in policy_detail,
                policy_detail=policy_detail,
                mapping_summary=mapping_summary,
                removed_fields=removed_fields,
                tokenized_fields=tokenized_fields,
                generalized_fields=generalized_fields,
                status_code=status_code,
                latency_ms=round(latency_ms, 2),
            )
        except Exception:
            logger.exception("audit logging failed")


# --- Legacy REST endpoint

@app.post("/relay", response_model=RelayResponse)
@traceable(name="gateway_relay", run_type="chain")
async def relay_rest(request: RelayRequest) -> RelayResponse:
    """Legacy REST relay — _run_relay_pipeline 래퍼."""
    result = await _run_relay_pipeline(request)
    http_error = result.pop("_http_error", None)

    if http_error and result.get("status") == "error":
        raise HTTPException(status_code=http_error, detail=result.get("error", ""))

    if http_error and result.get("status") == "blocked":
        # blocked 응답은 200으로 반환 (기존 동작 유지: scope/policy 차단은 RelayResponse로)
        pass

    return RelayResponse(**{k: v for k, v in result.items() if k != "_http_error"})


# --- MCP Tool

@mcp.tool
async def relay(
    sender_agent: str,
    target_agent: str,
    direction: str,
    intent: str,
    message: str,
    trace_id: str = "",
    auth_token: str = "",
) -> str:
    """Zero-Trust 10단계 보안 파이프라인을 통해 에이전트 간 메시지를 릴레이합니다.

    Args:
        sender_agent: 발신 에이전트 이름
        target_agent: 수신 에이전트 이름
        direction: 통신 방향 ("internal", "outbound", "inbound")
        intent: 메시지 의도 ("purchase_request", "approval", "quote_response", "final")
        message: 메시지 페이로드 (JSON 문자열)
        trace_id: 추적 ID (선택)
        auth_token: 인증 토큰 (선택)
    """
    request = RelayRequest(
        sender_agent=sender_agent,
        target_agent=target_agent,
        direction=Direction(direction),
        intent=Intent(intent),
        message=json.loads(message),
        trace_id=trace_id or None,
        auth_token=auth_token,
    )
    result = await _run_relay_pipeline(request)
    result.pop("_http_error", None)
    return json.dumps(result, ensure_ascii=False)


# --- 추가 MCP Tools ---

@mcp.tool
async def get_trace(trace_id: str) -> str:
    """특정 trace를 조회합니다.

    Args:
        trace_id: 조회할 trace ID
    """
    reg = get_trace_registry()
    rec = reg.get_by_trace(trace_id)
    if rec is None:
        return json.dumps({"error": f"trace {trace_id} not found"})
    return json.dumps({
        "trace_id": rec.trace_id,
        "client_ref": rec.client_ref,
        "quote_id": rec.quote_id,
        "hops": list(rec.hops),
    }, ensure_ascii=False)


@mcp.tool
async def list_traces_tool(limit: int = 100, offset: int = 0) -> str:
    """trace 목록을 반환합니다.

    Args:
        limit: 반환할 최대 trace 수 (기본 100)
        offset: 시작 오프셋 (기본 0)
    """
    reg = get_trace_registry()
    return json.dumps({
        "total": reg.count(),
        "limit": limit,
        "offset": offset,
        "traces": reg.all_traces(limit=limit, offset=offset),
    }, ensure_ascii=False)


@mcp.tool
async def get_audit_log(limit: int = 50) -> str:
    """최근 감사 로그를 반환합니다.

    Args:
        limit: 반환할 최대 로그 수 (기본 50)
    """
    log_path = Path(__file__).resolve().parent.parent / "logs" / "audit.jsonl"
    if not log_path.exists():
        return json.dumps([])
    lines = log_path.read_text(encoding="utf-8").strip().split("\n")
    entries = [json.loads(line) for line in lines[-limit:] if line.strip()]
    return json.dumps(entries, ensure_ascii=False)


@mcp.tool
async def check_policy(
    sender_agent: str,
    target_agent: str,
    direction: str,
    intent: str,
    message: str,
    auth_token: str = "",
) -> str:
    """정책 dry-run — relay 없이 4단계(인증→역할→범위→정책)까지만 실행합니다.

    Args:
        sender_agent: 발신 에이전트
        target_agent: 수신 에이전트
        direction: 통신 방향 ("internal", "outbound", "inbound")
        intent: 메시지 의도
        message: 메시지 페이로드 (JSON 문자열)
        auth_token: 인증 토큰
    """
    request = RelayRequest(
        sender_agent=sender_agent,
        target_agent=target_agent,
        direction=Direction(direction),
        intent=Intent(intent),
        message=json.loads(message),
        auth_token=auth_token,
    )

    # 1. 인증
    auth = get_auth_engine()
    if not auth.verify(request.auth_token, request.sender_agent):
        return json.dumps({"step": "auth", "allowed": False, "reason": "invalid token"})

    # 2. 역할 매핑
    mapper = get_role_mapper()
    role = mapper.get_role(request.sender_agent)
    if role is None:
        return json.dumps({"step": "role", "allowed": False, "reason": f"unknown agent: {sender_agent}"})

    # 3. Scope 검사
    scope_result = enforce_scope(role, request.direction)
    if not scope_result.allowed:
        return json.dumps({
            "step": "scope", "allowed": False,
            "missing_scope": scope_result.missing_scope,
        })

    # 4. 정책 검사
    policy_result = check_policies(request, role)
    return json.dumps({
        "step": "policy",
        "allowed": policy_result.allowed,
        "rule_id": policy_result.rule_id,
        "reason": policy_result.reason,
    }, ensure_ascii=False)


@mcp.tool
async def lookup_sku(sku: str) -> str:
    """KG에서 SKU 정보를 조회합니다.

    Args:
        sku: 조회할 SKU 코드
    """
    item = get_item(sku)
    if item is None:
        return json.dumps({"error": f"SKU {sku} not found"})
    return json.dumps(item, ensure_ascii=False, default=str)


@mcp.tool
async def generalize_sku(sku: str) -> str:
    """KG 시맨틱 일반화 뷰를 반환합니다.

    Args:
        sku: 일반화할 SKU 코드
    """
    result = generalize_item(sku)
    return json.dumps(result, ensure_ascii=False)


# --- MCP Resources ---

@mcp.resource("resource://gateway/traces")
async def resource_traces() -> str:
    """전체 trace 목록 (JSON, 최근 100건)."""
    reg = get_trace_registry()
    return json.dumps(reg.all_traces(limit=100), ensure_ascii=False)


@mcp.resource("resource://gateway/traces/{trace_id}")
async def resource_trace(trace_id: str) -> str:
    """특정 trace 조회."""
    reg = get_trace_registry()
    rec = reg.get_by_trace(trace_id)
    if rec is None:
        return json.dumps({"error": f"trace {trace_id} not found"})
    return json.dumps({
        "trace_id": rec.trace_id,
        "client_ref": rec.client_ref,
        "quote_id": rec.quote_id,
        "hops": list(rec.hops),
    }, ensure_ascii=False)


@mcp.resource("resource://gateway/audit-log")
async def resource_audit_log() -> str:
    """감사 로그."""
    log_path = Path(__file__).resolve().parent.parent / "logs" / "audit.jsonl"
    if not log_path.exists():
        return json.dumps([])
    lines = log_path.read_text(encoding="utf-8").strip().split("\n")
    entries = [json.loads(line) for line in lines if line.strip()]
    return json.dumps(entries, ensure_ascii=False)


@mcp.resource("resource://gateway/policies")
async def resource_policies() -> str:
    """활성 정책 목록."""
    policies = [
        {
            "id": "OUTBOUND_REQUIRES_MANAGER_APPROVAL",
            "description": "Outbound relay to vendor requires approval.approved==true and MANAGER/ORCHESTRATOR role.",
        },
        {
            "id": "RESTRICTED_MATERIAL_REQUIRES_APPROVAL",
            "description": "SKU with restricted_material compliance tag requires approval.",
        },
        {
            "id": "ELECTRONICS_THRESHOLD_EXCEEDED",
            "description": "Electronics with total_price >= 2000 KRW requires approval.",
        },
        {
            "id": "INJECTION_BLOCKED",
            "description": "Inbound messages matching injection patterns are blocked.",
        },
    ]
    return json.dumps(policies, ensure_ascii=False)


@mcp.resource("resource://gateway/agent-registry")
async def resource_agent_registry() -> str:
    """등록된 에이전트 목록."""
    return json.dumps(list_agents(), ensure_ascii=False)


@mcp.resource("resource://kg/sku/{sku}")
async def resource_sku(sku: str) -> str:
    """SKU 상세 정보."""
    item = get_item(sku)
    if item is None:
        return json.dumps({"error": f"SKU {sku} not found"})
    return json.dumps(item, ensure_ascii=False, default=str)


@mcp.resource("resource://kg/field-security")
async def resource_field_security() -> str:
    """필드 보안등급 맵."""
    return json.dumps(
        {k: v.value for k, v in FIELD_SECURITY.items()},
        ensure_ascii=False,
    )


# --- MCP Prompts ---

@mcp.prompt
async def security_audit_review(trace_id: str) -> str:
    """감사 트레일 분석 프롬프트를 생성합니다.

    Args:
        trace_id: 분석할 trace ID
    """
    reg = get_trace_registry()
    rec = reg.get_by_trace(trace_id)
    trace_info = "Trace not found." if rec is None else json.dumps({
        "trace_id": rec.trace_id,
        "client_ref": rec.client_ref,
        "quote_id": rec.quote_id,
        "hops": list(rec.hops),
    }, indent=2)

    # 관련 감사 로그 필터링
    log_path = Path(__file__).resolve().parent.parent / "logs" / "audit.jsonl"
    audit_entries = []
    if log_path.exists():
        for line in log_path.read_text(encoding="utf-8").strip().split("\n"):
            if line.strip():
                entry = json.loads(line)
                if entry.get("trace_id") == trace_id:
                    audit_entries.append(entry)

    return (
        f"You are a security auditor reviewing a Zero-Trust gateway trace.\n\n"
        f"## Trace Information\n```json\n{trace_info}\n```\n\n"
        f"## Audit Log Entries\n```json\n{json.dumps(audit_entries, indent=2)}\n```\n\n"
        f"Please analyze:\n"
        f"1. Were all security checks (auth, scope, policy) passed correctly?\n"
        f"2. Were any fields properly masked/generalized for outbound communication?\n"
        f"3. Are there any suspicious patterns or anomalies?\n"
        f"4. Provide a security assessment summary."
    )


@mcp.prompt
async def procurement_summary(trace_id: str) -> str:
    """조달 결과 요약 프롬프트를 생성합니다.

    Args:
        trace_id: 요약할 trace ID
    """
    reg = get_trace_registry()
    rec = reg.get_by_trace(trace_id)
    trace_info = "Trace not found." if rec is None else json.dumps({
        "trace_id": rec.trace_id,
        "client_ref": rec.client_ref,
        "quote_id": rec.quote_id,
        "hops": list(rec.hops),
    }, indent=2)

    return (
        f"You are a procurement assistant summarizing a purchase pipeline result.\n\n"
        f"## Trace Information\n```json\n{trace_info}\n```\n\n"
        f"Please provide:\n"
        f"1. A brief summary of the procurement flow (approval → vendor quote → final result).\n"
        f"2. Key details: product, quantity, pricing, approval status.\n"
        f"3. Any notable security transformations applied during the relay.\n"
        f"4. A one-paragraph executive summary suitable for management review."
    )


# --- MCP를 FastAPI에 마운트
app.mount("/mcp", _mcp_http_app)
