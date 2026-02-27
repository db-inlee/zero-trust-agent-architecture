"""Unit tests for knowledge_graph_proxy KG engine."""

from __future__ import annotations

from knowledge_graph_proxy.kg_engine import (
    generalize_item,
    get_base_unit_price,
    get_category_path,
    get_compliance_tags,
    get_field_grade,
    get_price_tier,
    get_product_family,
    get_tier,
    get_top_category,
)
from knowledge_graph_proxy.schema import PriceTier, SecurityGrade


class TestCategoryLookup:
    def test_category_path_known_sku(self) -> None:
        path = get_category_path("OFFIC-ERG-001")
        assert len(path) >= 2
        assert path[0] in ("furniture", "electronics", "office_supplies")

    def test_top_category(self) -> None:
        assert get_top_category("OFFIC-ERG-001") in ("furniture", "electronics", "office_supplies")

    def test_product_family(self) -> None:
        family = get_product_family("OFFIC-ERG-001")
        assert family != "unknown"

    def test_unknown_sku(self) -> None:
        assert get_category_path("NONEXIST-999") == []
        assert get_top_category("NONEXIST-999") == "unknown"
        assert get_product_family("NONEXIST-999") == "unknown"


class TestTierAndPrice:
    def test_tier(self) -> None:
        tier = get_tier("OFFIC-ERG-001")
        assert tier in ("ergonomic", "standard", "budget", "premium")

    def test_price_tier(self) -> None:
        pt = get_price_tier("OFFIC-ERG-001")
        assert isinstance(pt, PriceTier)

    def test_base_unit_price(self) -> None:
        price = get_base_unit_price("OFFIC-ERG-001")
        assert price > 0

    def test_unknown_price(self) -> None:
        assert get_base_unit_price("NONEXIST-999") == 0


class TestCompliance:
    def test_compliance_tags_returns_list(self) -> None:
        tags = get_compliance_tags("OFFIC-ERG-001")
        assert isinstance(tags, list)

    def test_restricted_material_item(self) -> None:
        tags = get_compliance_tags("OFFIC-STA-002")
        assert "restricted_material" in tags


class TestFieldGrade:
    def test_public_fields(self) -> None:
        assert get_field_grade("item_name") == SecurityGrade.PUBLIC
        assert get_field_grade("qty") == SecurityGrade.PUBLIC
        assert get_field_grade("desired_date") == SecurityGrade.PUBLIC
        assert get_field_grade("region") == SecurityGrade.PUBLIC

    def test_internal_fields(self) -> None:
        assert get_field_grade("tier") == SecurityGrade.INTERNAL
        assert get_field_grade("category_path") == SecurityGrade.INTERNAL

    def test_confidential_fields(self) -> None:
        assert get_field_grade("cost_center") == SecurityGrade.CONFIDENTIAL
        assert get_field_grade("internal_margin") == SecurityGrade.CONFIDENTIAL

    def test_restricted_fields(self) -> None:
        assert get_field_grade("requester_email") == SecurityGrade.RESTRICTED
        assert get_field_grade("budget_code") == SecurityGrade.RESTRICTED
        assert get_field_grade("sku") == SecurityGrade.RESTRICTED

    def test_unknown_field_defaults_public(self) -> None:
        assert get_field_grade("some_unknown_field") == SecurityGrade.PUBLIC


class TestGeneralizeItem:
    def test_known_sku(self) -> None:
        result = generalize_item("OFFIC-ERG-001")
        assert "category" in result
        assert "product_family" in result
        assert "tier_label" in result
        assert "compliance" in result
        assert result["category"] != "unknown"
        assert result["tier_label"].endswith("_tier")

    def test_unknown_sku(self) -> None:
        result = generalize_item("NONEXIST-999")
        assert result["category"] == "unknown"
        assert result["product_family"] == "unknown"
