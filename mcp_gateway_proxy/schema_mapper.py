"""스키마 매퍼 — 내부 ↔ 외부 필드명 변환."""

from __future__ import annotations

import re
import uuid
from typing import Any

SENSITIVE_FIELDS = {"budget_code", "internal_margin", "requester_email", "department",
                    "cost_center", "requester_agent_id", "request_id", "sku"}

_INTERNAL_TO_EXTERNAL: dict[str, str] = {
    "item_name": "product",
    "product_family": "product",
    "qty": "quantity",
    "desired_date": "need_by",
}

_EXTERNAL_TO_INTERNAL: dict[str, str] = {
    "product": "item_name",
    "quantity": "qty",
    "need_by": "desired_date",
}

_QUOTE_ID_PATTERN = re.compile(r"^QT[E]?-[A-Z0-9]{4,8}$")


def _generate_client_ref() -> str:
    return f"REQ-{uuid.uuid4().hex[:6].upper()}"


def map_internal_to_external(
    internal: dict[str, Any],
    client_ref: str | None = None,
) -> tuple[dict[str, Any], str]:
    """내부 → 외부 스키마 변환."""
    external: dict[str, Any] = {}
    mapped_keys: list[str] = []

    for k, v in internal.items():
        if k in SENSITIVE_FIELDS:
            continue
        ext_key = _INTERNAL_TO_EXTERNAL.get(k, k)
        external[ext_key] = v
        if ext_key != k:
            mapped_keys.append(f"{k}→{ext_key}")

    ref = client_ref or _generate_client_ref()
    external["client_ref"] = ref
    mapped_keys.append(f"client_ref={ref}")

    summary = "; ".join(mapped_keys) if mapped_keys else "no mapping"
    return external, summary


def map_external_to_internal(external: dict[str, Any]) -> dict[str, Any]:
    """외부 → 내부 스키마 변환."""
    internal: dict[str, Any] = {}
    for k, v in external.items():
        int_key = _EXTERNAL_TO_INTERNAL.get(k, k)
        internal[int_key] = v
    return internal


def validate_vendor_response(response: dict[str, Any]) -> tuple[bool, str]:
    """벤더 응답 검증."""
    if "client_ref" not in response:
        return False, "vendor response missing required client_ref"

    quote_id = response.get("quote_id", "")
    if quote_id and not _QUOTE_ID_PATTERN.match(quote_id):
        return False, f"invalid quote_id format: {quote_id}"

    return True, ""
