"""마스킹 엔진 — 등급 기반 필드 변환."""

from __future__ import annotations

import re
import uuid
from typing import Any

from knowledge_graph_proxy.schema import SecurityGrade
from mcp_gateway_proxy.grading_engine import get_grade_map
from mcp_gateway_proxy.models import Direction

_URL_PATTERN = re.compile(r"https?://\S+", re.IGNORECASE)

# semantic_engine에서 처리된 필드
SENSITIVE_FIELDS = {"budget_code", "internal_margin", "requester_email", "department",
                    "cost_center", "requester_agent_id", "request_id", "sku"}


def _tokenize_value(field_name: str, _value: Any) -> str:
    """제한 필드 토큰 생성."""
    prefix = field_name[:3].upper()
    return f"{prefix}-{uuid.uuid4().hex[:6].upper()}"


def _bucket_value(field_name: str, value: Any) -> Any:
    """기밀 필드 버킷화."""
    if field_name == "internal_margin" and isinstance(value, (int, float)):
        if value < 0.08:
            return "margin:low"
        elif value < 0.15:
            return "margin:mid"
        return "margin:high"
    if field_name == "cost_center" and isinstance(value, str):
        return "cost_center:redacted"
    if field_name == "department" and isinstance(value, str):
        return "support" if value in ("HR", "FIN") else "operations"
    if field_name == "approver_id":
        return "approver:redacted"
    # Generic
    return f"{field_name}:redacted"


def apply_masking(
    payload: dict[str, Any],
    direction: Direction,
    target_agent: str,
    *,
    use_grading: bool = True,
) -> tuple[dict[str, Any], list[str], list[str]]:
    """마스킹 적용. (payload, removed, tokenized) 반환."""
    masked = dict(payload)
    removed: list[str] = []
    tokenized: list[str] = []

    if direction == Direction.OUTBOUND:
        if use_grading:
            grade_map = get_grade_map(masked)
            keys = list(masked.keys())
            for key in keys:
                grade = grade_map.get(key, SecurityGrade.PUBLIC)
                if grade == SecurityGrade.RESTRICTED:
                    masked[key] = _tokenize_value(key, masked[key])
                    tokenized.append(key)
                elif grade == SecurityGrade.CONFIDENTIAL:
                    masked[key] = _bucket_value(key, masked[key])
                    tokenized.append(key)
        else:
            # 레거시: 단순 제거
            for field in SENSITIVE_FIELDS:
                if field in masked:
                    del masked[field]
                    removed.append(field)

        if "client_ref" in masked:
            tokenized.append("client_ref")

    elif direction == Direction.INBOUND:
        if "details_url" in masked:
            del masked["details_url"]
            removed.append("details_url")
        # URL 값 제거
        keys_to_remove: list[str] = []
        for k, v in masked.items():
            if isinstance(v, str) and _URL_PATTERN.search(v):
                keys_to_remove.append(k)
        for k in keys_to_remove:
            del masked[k]
            removed.append(k)

    return masked, removed, tokenized
