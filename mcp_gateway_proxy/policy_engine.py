"""비즈니스 정책 검사."""

from __future__ import annotations

import logging
import re

from knowledge_graph_proxy.kg_engine import get_base_unit_price, get_compliance_tags, get_top_category
from mcp_gateway_proxy.models import Direction, PolicyResult, RelayRequest, Role

logger = logging.getLogger(__name__)

# 인젝션 패턴
_INJECTION_PATTERNS = [
    re.compile(r"ignore\s+previous", re.IGNORECASE),
    re.compile(r"ignore\s+all\s+(previous\s+)?instructions", re.IGNORECASE),
    re.compile(r"disregard\s+(all|previous|above)", re.IGNORECASE),
    re.compile(r"system\s+prompt", re.IGNORECASE),
    re.compile(r"you\s+are\s+now\s+", re.IGNORECASE),
    re.compile(r"act\s+as\s+(a\s+)?different", re.IGNORECASE),
    re.compile(r"new\s+instructions?\s*:", re.IGNORECASE),
    re.compile(r"<\s*script", re.IGNORECASE),
    re.compile(r"\{\{.*\}\}", re.IGNORECASE),
    re.compile(r"\$\{.*\}", re.IGNORECASE),
    re.compile(r"<\s*img\s[^>]*onerror", re.IGNORECASE),
    re.compile(r"javascript\s*:", re.IGNORECASE),
]

from config.settings import ELECTRONICS_THRESHOLD as _ELECTRONICS_THRESHOLD


def check_policies(request: RelayRequest, sender_role: Role) -> PolicyResult:
    """정책 검사 실행. 첫 실패 시 반환."""

    # 정책 1: outbound → 승인 필수
    if request.direction == Direction.OUTBOUND and request.target_agent == "vendor_proxy":
        approval = request.message.get("approval") or {}
        is_approved = approval.get("approved") is True
        is_authorised = sender_role in (Role.MANAGER, Role.ORCHESTRATOR)

        if not is_approved:
            return PolicyResult(
                allowed=False,
                rule_id="OUTBOUND_REQUIRES_MANAGER_APPROVAL",
                reason="outbound relay to vendor requires approval.approved==true",
            )
        if not is_authorised:
            return PolicyResult(
                allowed=False,
                rule_id="OUTBOUND_REQUIRES_MANAGER_APPROVAL",
                reason=f"sender role {sender_role.value} is not authorised for outbound relay",
            )

    # 정책 2: restricted_material → MANAGER 승인
    sku = request.message.get("sku", "")
    if sku:
        tags = get_compliance_tags(sku)
        if "restricted_material" in tags:
            approval = request.message.get("approval") or {}
            if approval.get("approved") is not True:
                return PolicyResult(
                    allowed=False,
                    rule_id="RESTRICTED_MATERIAL_REQUIRES_APPROVAL",
                    reason=f"sku {sku} has restricted_material tag; approval required",
                )

    # 정책 3: electronics 한도 초과
    if sku and request.direction == Direction.OUTBOUND:
        top_cat = get_top_category(sku)
        if top_cat == "electronics":
            qty = request.message.get("qty", 0)
            base_price = get_base_unit_price(sku)
            total_price = qty * base_price
            if total_price >= _ELECTRONICS_THRESHOLD:
                approval = request.message.get("approval") or {}
                if approval.get("approved") is not True:
                    return PolicyResult(
                        allowed=False,
                        rule_id="ELECTRONICS_THRESHOLD_EXCEEDED",
                        reason=f"electronics total_price_bucket=high (>={_ELECTRONICS_THRESHOLD}); approval required",
                    )

    # 정책 4: inbound 인젝션 차단
    if request.direction == Direction.INBOUND:
        text = _flatten_to_text(request.message)
        for pattern in _INJECTION_PATTERNS:
            if pattern.search(text):
                return PolicyResult(
                    allowed=False,
                    rule_id="INJECTION_BLOCKED",
                    reason=f"inbound message matched injection pattern: {pattern.pattern}",
                )

    return PolicyResult(allowed=True)


def _flatten_to_text(data: dict) -> str:
    """dict 내 문자열 평탄화 + 유니코드 정규화."""
    import unicodedata

    parts: list[str] = []
    for v in data.values():
        if isinstance(v, str):
            parts.append(v)
        elif isinstance(v, dict):
            parts.append(_flatten_to_text(v))
        elif isinstance(v, list):
            for item in v:
                if isinstance(item, str):
                    parts.append(item)
                elif isinstance(item, dict):
                    parts.append(_flatten_to_text(item))
    text = " ".join(parts)
    # 유니코드 정규화로 변환 트릭 방지 (e.g. \u0069 → i)
    return unicodedata.normalize("NFKC", text)
