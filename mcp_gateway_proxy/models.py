"""게이트웨이 모델 및 Enum 정의."""

from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


# --- Enums

class Direction(str, Enum):
    INTERNAL = "internal"
    OUTBOUND = "outbound"
    INBOUND = "inbound"


class Intent(str, Enum):
    PURCHASE_REQUEST = "purchase_request"
    APPROVAL = "approval"
    QUOTE_RESPONSE = "quote_response"
    FINAL = "final"


class Role(str, Enum):
    EMPLOYEE = "EMPLOYEE"
    MANAGER = "MANAGER"
    EXTERNAL_PARTNER = "EXTERNAL_PARTNER"
    ORCHESTRATOR = "ORCHESTRATOR"


class Scope(str, Enum):
    RELAY_INTERNAL = "relay_internal"
    RELAY_OUTBOUND = "relay_outbound"
    RELAY_INBOUND = "relay_inbound"
    APPROVE_PURCHASE = "approve_purchase"


# --- Request / Response

class RelayRequest(BaseModel):
    sender_agent: str
    target_agent: str
    direction: Direction
    intent: Intent
    message: dict[str, Any] = Field(default_factory=dict)
    trace_id: str | None = None
    auth_token: str = ""


class RelayResponse(BaseModel):
    status: str  # "relayed", "blocked", "error"
    trace_id: str | None = None
    target_response: dict[str, Any] | None = None
    error: str | None = None
    rule_id: str | None = None
    missing_scope: str | None = None
    generalized_fields: list[str] = Field(default_factory=list)
    removed_fields: list[str] = Field(default_factory=list)
    tokenized_fields: list[str] = Field(default_factory=list)
    mapping_summary: str = ""


# --- 내부 결과

class ScopeResult(BaseModel):
    allowed: bool
    role: Role
    required_scope: Scope | None = None
    missing_scope: str | None = None


class PolicyResult(BaseModel):
    allowed: bool
    rule_id: str | None = None
    reason: str | None = None


class AuditEntry(BaseModel):
    ts: str
    trace_id: str | None = None
    sender_agent: str = ""
    sender_role: str = ""
    target_agent: str = ""
    direction: str = ""
    intent: str = ""
    scope_allowed: bool = True
    scope_detail: str = ""
    policy_allowed: bool = True
    policy_detail: str = ""
    mapping_summary: str = ""
    removed_fields: list[str] = Field(default_factory=list)
    tokenized_fields: list[str] = Field(default_factory=list)
    generalized_fields: list[str] = Field(default_factory=list)
    status_code: int = 200
    latency_ms: float = 0.0
