"""KG 정적 데이터 — master_items.json 로드."""

from __future__ import annotations

import json
from pathlib import Path

from knowledge_graph_proxy.schema import SecurityGrade

_DATA_DIR = Path(__file__).resolve().parent.parent / "data_proxy"

# 필드별 보안등급

FIELD_SECURITY: dict[str, SecurityGrade] = {
    # PUBLIC
    "item_name": SecurityGrade.PUBLIC,
    "qty": SecurityGrade.PUBLIC,
    "desired_date": SecurityGrade.PUBLIC,
    "region": SecurityGrade.PUBLIC,
    "need_by": SecurityGrade.PUBLIC,
    "quantity": SecurityGrade.PUBLIC,
    "product": SecurityGrade.PUBLIC,
    # INTERNAL
    "tier": SecurityGrade.INTERNAL,
    "category_path": SecurityGrade.INTERNAL,
    "material": SecurityGrade.INTERNAL,
    "budget_range": SecurityGrade.INTERNAL,
    "category": SecurityGrade.INTERNAL,
    "product_family": SecurityGrade.INTERNAL,
    "tier_label": SecurityGrade.INTERNAL,
    # CONFIDENTIAL
    "cost_center": SecurityGrade.CONFIDENTIAL,
    "internal_margin": SecurityGrade.CONFIDENTIAL,
    "approver_id": SecurityGrade.CONFIDENTIAL,
    "department": SecurityGrade.CONFIDENTIAL,
    # RESTRICTED
    "requester_email": SecurityGrade.RESTRICTED,
    "budget_code": SecurityGrade.RESTRICTED,
    "sku": SecurityGrade.RESTRICTED,
    "vendor_id": SecurityGrade.RESTRICTED,
    "requester_agent_id": SecurityGrade.RESTRICTED,
    "request_id": SecurityGrade.RESTRICTED,
}

# SKU 인덱스

_SKU_INDEX: dict[str, dict] = {}


_BUILTIN_ITEMS: list[dict] = [
    {
        "sku": "OFFIC-ERG-001",
        "item_name": "office_chair",
        "category_path": ["furniture", "chair", "office_chair"],
        "tier": "ergonomic",
        "material": "mesh",
        "base_unit_price": 450,
        "compliance_tags": [],
    },
    {
        "sku": "ULTRA-PRE-020",
        "item_name": "ultrabook",
        "category_path": ["electronics", "laptop", "ultrabook"],
        "tier": "premium",
        "material": "aluminum",
        "base_unit_price": 2200,
        "compliance_tags": [],
    },
    {
        "sku": "OFFIC-STA-002",
        "item_name": "office_chair",
        "category_path": ["furniture", "chair", "office_chair"],
        "tier": "standard",
        "material": "PU_leather",
        "base_unit_price": 300,
        "compliance_tags": ["restricted_material"],
    },
]


def _load_items() -> None:
    global _SKU_INDEX
    # 내장 아이템 (테스트용)
    _SKU_INDEX = {item["sku"]: item for item in _BUILTIN_ITEMS}
    # 생성 데이터 오버레이
    items_path = _DATA_DIR / "master_items.json"
    if items_path.exists():
        items = json.loads(items_path.read_text(encoding="utf-8"))
        _SKU_INDEX.update({item["sku"]: item for item in items})


_load_items()


def get_sku_index() -> dict[str, dict]:
    return _SKU_INDEX


def reload_items() -> None:
    _load_items()
