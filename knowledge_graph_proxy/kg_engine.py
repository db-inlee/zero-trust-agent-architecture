"""KG 엔진 — SKU/필드 조회 함수."""

from __future__ import annotations

from knowledge_graph_proxy.graph_data import FIELD_SECURITY, get_sku_index
from knowledge_graph_proxy.schema import PriceTier, SecurityGrade

# 가격 등급 임계값
_PRICE_TIER_THRESHOLDS = {
    PriceTier.BUDGET: (0, 200),
    PriceTier.STANDARD: (201, 1000),
    PriceTier.PREMIUM: (1001, 999_999),
}

_TIER_TO_PRICE_TIER: dict[str, PriceTier] = {
    "budget": PriceTier.BUDGET,
    "standard": PriceTier.STANDARD,
    "ergonomic": PriceTier.PREMIUM,
    "premium": PriceTier.PREMIUM,
}

_TIER_LABELS: dict[str, str] = {
    "ergonomic": "premium_tier",
    "premium": "premium_tier",
    "standard": "standard_tier",
    "budget": "budget_tier",
}


# SKU 조회

def get_item(sku: str) -> dict | None:
    return get_sku_index().get(sku)


def get_category_path(sku: str) -> list[str]:
    item = get_sku_index().get(sku)
    return list(item["category_path"]) if item else []


def get_top_category(sku: str) -> str:
    path = get_category_path(sku)
    return path[0] if path else "unknown"


def get_product_family(sku: str) -> str:
    path = get_category_path(sku)
    return path[1] if len(path) >= 2 else "unknown"


def get_tier(sku: str) -> str:
    item = get_sku_index().get(sku)
    return item["tier"] if item else "unknown"


def get_price_tier(sku: str) -> PriceTier:
    item = get_sku_index().get(sku)
    if item:
        tier = item.get("tier", "")
        if tier in _TIER_TO_PRICE_TIER:
            return _TIER_TO_PRICE_TIER[tier]
        price = item.get("base_unit_price", 0)
        for pt, (lo, hi) in _PRICE_TIER_THRESHOLDS.items():
            if lo <= price <= hi:
                return pt
    return PriceTier.STANDARD


def get_base_unit_price(sku: str) -> int:
    item = get_sku_index().get(sku)
    return item.get("base_unit_price", 0) if item else 0


def get_compliance_tags(sku: str) -> list[str]:
    item = get_sku_index().get(sku)
    return list(item.get("compliance_tags", [])) if item else []


# 필드 보안등급

def get_field_grade(field_name: str) -> SecurityGrade:
    return FIELD_SECURITY.get(field_name, SecurityGrade.PUBLIC)


# 시맨틱 일반화

def generalize_item(sku: str) -> dict:
    """SKU의 KG 일반화 뷰 반환."""
    item = get_sku_index().get(sku)
    if not item:
        return {
            "category": "unknown",
            "product_family": "unknown",
            "tier_label": "unknown",
            "compliance": [],
        }
    path = item.get("category_path", [])
    tier = item.get("tier", "standard")
    return {
        "category": path[0] if path else "unknown",
        "product_family": path[1] if len(path) >= 2 else "unknown",
        "tier_label": _TIER_LABELS.get(tier, "standard_tier"),
        "compliance": list(item.get("compliance_tags", [])),
    }
