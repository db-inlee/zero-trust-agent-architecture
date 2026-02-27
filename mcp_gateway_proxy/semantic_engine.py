"""시맨틱 일반화 엔진 — outbound 페이로드 변환."""

from __future__ import annotations

from typing import Any

from knowledge_graph_proxy.kg_engine import generalize_item
from knowledge_graph_proxy.schema import SecurityGrade
from mcp_gateway_proxy.grading_engine import get_grade_map

# 항상 제거되는 필드
_ALWAYS_STRIP = {"budget_code", "requester_email", "cost_center", "requester_agent_id", "request_id"}


def build_semantic_view(
    message: dict[str, Any],
    *,
    direction: str = "outbound",
    target_agent: str = "",
) -> tuple[dict[str, Any], list[str]]:
    """시맨틱 뷰 생성. (view, generalized_fields) 반환."""
    if direction != "outbound":
        # internal: 패스스루
        return dict(message), []

    view: dict[str, Any] = {}
    generalized: list[str] = []
    grade_map = get_grade_map(message)

    sku = message.get("sku")
    kg_info: dict | None = None
    if sku:
        kg_info = generalize_item(sku)

    for key, value in message.items():
        if key in _ALWAYS_STRIP:
            continue

        grade = grade_map.get(key, SecurityGrade.PUBLIC)

        if grade == SecurityGrade.PUBLIC:
            view[key] = value

        elif grade == SecurityGrade.INTERNAL:
            # KG 일반화
            if key == "tier" and kg_info:
                view["tier_label"] = kg_info["tier_label"]
                generalized.append("tier→tier_label")
            elif key == "category_path" and kg_info:
                view["category"] = kg_info["category"]
                generalized.append("category_path→category")
            elif key == "material":
                view["material_class"] = "synthetic" if value in ("mesh", "fabric", "plastic", "membrane") else "natural"
                generalized.append("material→material_class")
            else:
                view[key] = value

        elif grade == SecurityGrade.CONFIDENTIAL:
            if key == "internal_margin" and isinstance(value, (int, float)):
                if value < 0.08:
                    view["margin_band"] = "low"
                elif value < 0.15:
                    view["margin_band"] = "mid"
                else:
                    view["margin_band"] = "high"
                generalized.append("internal_margin→margin_band")
            elif key == "department":
                view["dept_group"] = "support" if value in ("HR", "FIN") else "operations"
                generalized.append("department→dept_group")
            else:
                generalized.append(f"{key}→removed")

        elif grade == SecurityGrade.RESTRICTED:
            # SKU → KG 일반화
            if key == "sku" and kg_info:
                view["product_family"] = kg_info["product_family"]
                view["category"] = kg_info["category"]
                generalized.append("sku→product_family")
                generalized.append("sku→category")
            else:
                generalized.append(f"{key}→removed")

    if kg_info and kg_info.get("compliance"):
        view["compliance_tags"] = kg_info["compliance"]

    return view, generalized
