"""Unit tests for proxy-mode semantic engine, grading, and masking integration."""

from __future__ import annotations

from knowledge_graph_proxy.schema import SecurityGrade
from mcp_gateway_proxy.grading_engine import get_grade_map, grade_field
from mcp_gateway_proxy.masking_engine import apply_masking
from mcp_gateway_proxy.models import Direction
from mcp_gateway_proxy.schema_mapper import (
    map_internal_to_external,
    validate_vendor_response,
)
from mcp_gateway_proxy.semantic_engine import build_semantic_view


class TestGradingEngine:
    def test_grade_field(self) -> None:
        assert grade_field("budget_code") == SecurityGrade.RESTRICTED
        assert grade_field("qty") == SecurityGrade.PUBLIC
        assert grade_field("internal_margin") == SecurityGrade.CONFIDENTIAL

    def test_grade_map(self) -> None:
        msg = {"item_name": "chair", "budget_code": "BC-001", "qty": 5}
        gmap = get_grade_map(msg)
        assert gmap["item_name"] == SecurityGrade.PUBLIC
        assert gmap["budget_code"] == SecurityGrade.RESTRICTED
        assert gmap["qty"] == SecurityGrade.PUBLIC


class TestSemanticEngine:
    def test_outbound_removes_restricted(self) -> None:
        msg = {
            "item_name": "office_chair",
            "sku": "OFFIC-ERG-001",
            "qty": 3,
            "desired_date": "2026-03-15",
            "budget_code": "BC-2026-042",
            "requester_email": "buyer@company.com",
            "cost_center": "CC-IT-01",
            "internal_margin": 0.14,
            "tier": "ergonomic",
        }
        view, generalized = build_semantic_view(msg, direction="outbound")

        # RESTRICTED fields must be gone
        assert "budget_code" not in view
        assert "requester_email" not in view
        assert "cost_center" not in view
        assert "sku" not in view  # replaced by product_family/category

        # PUBLIC fields kept
        assert view["item_name"] == "office_chair"
        assert view["qty"] == 3

        # Generalized fields recorded
        assert any("sku" in g for g in generalized)

    def test_outbound_generalizes_sku(self) -> None:
        msg = {"sku": "OFFIC-ERG-001", "qty": 2, "desired_date": "2026-04-01"}
        view, generalized = build_semantic_view(msg, direction="outbound")
        assert "product_family" in view or "category" in view
        assert "sku" not in view

    def test_outbound_buckets_margin(self) -> None:
        msg = {"internal_margin": 0.14, "qty": 1}
        view, generalized = build_semantic_view(msg, direction="outbound")
        assert "margin_band" in view
        assert view["margin_band"] in ("low", "mid", "high")
        assert "internal_margin→margin_band" in generalized

    def test_internal_passthrough(self) -> None:
        msg = {"budget_code": "BC-001", "qty": 3}
        view, generalized = build_semantic_view(msg, direction="internal")
        assert view["budget_code"] == "BC-001"  # internal: pass-through
        assert generalized == []


class TestMaskingGradeBased:
    def test_outbound_tokenizes_restricted(self) -> None:
        payload = {
            "qty": 3,
            "budget_code": "BC-2026-042",
            "requester_email": "buyer@company.com",
            "client_ref": "REQ-ABC123",
        }
        masked, removed, tokenized = apply_masking(
            payload, Direction.OUTBOUND, "vendor_proxy",
        )
        # budget_code and requester_email should be tokenized (not plain text)
        assert masked.get("budget_code") != "BC-2026-042"
        assert masked.get("requester_email") != "buyer@company.com"
        assert "budget_code" in tokenized or "requester_email" in tokenized

    def test_outbound_buckets_confidential(self) -> None:
        payload = {
            "internal_margin": 0.14,
            "cost_center": "CC-IT-01",
            "qty": 3,
        }
        masked, _, tokenized = apply_masking(
            payload, Direction.OUTBOUND, "vendor_proxy",
        )
        assert masked["internal_margin"] == "margin:mid"
        assert masked["cost_center"] == "cost_center:redacted"

    def test_inbound_strips_urls(self) -> None:
        payload = {
            "quote_id": "QTE-123ABC",
            "details_url": "https://evil.com/phish",
        }
        masked, removed, _ = apply_masking(
            payload, Direction.INBOUND, "requester_proxy",
        )
        assert "details_url" in removed
        assert "details_url" not in masked


class TestSchemaMapperExtended:
    def test_product_family_maps_to_product(self) -> None:
        internal = {
            "product_family": "chair",
            "qty": 3,
            "desired_date": "2026-03-15",
        }
        external, summary = map_internal_to_external(internal)
        assert external["product"] == "chair"
        assert external["quantity"] == 3
        assert external["need_by"] == "2026-03-15"
        assert "client_ref" in external

    def test_vendor_response_validation_ok(self) -> None:
        resp = {"quote_id": "QTE-ABC123", "client_ref": "REQ-123", "unit_price": 1200}
        ok, err = validate_vendor_response(resp)
        assert ok is True

    def test_vendor_response_missing_client_ref(self) -> None:
        resp = {"quote_id": "QTE-ABC123", "unit_price": 1200}
        ok, err = validate_vendor_response(resp)
        assert ok is False
        assert "client_ref" in err

    def test_vendor_response_bad_quote_id(self) -> None:
        resp = {"quote_id": "BAD", "client_ref": "REQ-123"}
        ok, err = validate_vendor_response(resp)
        assert ok is False
        assert "quote_id" in err


class TestPolicyKG:
    def test_restricted_material_requires_approval(self) -> None:
        from mcp_gateway_proxy.models import Direction, Intent, RelayRequest, Role
        from mcp_gateway_proxy.policy_engine import check_policies

        req = RelayRequest(
            sender_agent="supervisor_proxy",
            target_agent="vendor_proxy",
            direction=Direction.OUTBOUND,
            intent=Intent.PURCHASE_REQUEST,
            message={
                "sku": "OFFIC-STA-002",
                "qty": 1,
                "approval": {"approved": False},
            },
            auth_token="supervisor-token-001",
        )
        result = check_policies(req, Role.ORCHESTRATOR)
        # Should be blocked by either OUTBOUND_REQUIRES or RESTRICTED_MATERIAL
        assert result.allowed is False

    def test_electronics_threshold(self) -> None:
        from mcp_gateway_proxy.models import Direction, Intent, RelayRequest, Role
        from mcp_gateway_proxy.policy_engine import check_policies

        req = RelayRequest(
            sender_agent="supervisor_proxy",
            target_agent="vendor_proxy",
            direction=Direction.OUTBOUND,
            intent=Intent.PURCHASE_REQUEST,
            message={
                "sku": "ULTRA-PRE-020",
                "qty": 5,
                "approval": {"approved": False},
            },
            auth_token="supervisor-token-001",
        )
        result = check_policies(req, Role.ORCHESTRATOR)
        assert result.allowed is False


class TestTraceClientRef:
    def test_client_ref_binding(self) -> None:
        from mcp_gateway_proxy.trace_registry import TraceRegistry

        reg = TraceRegistry()
        tid = reg.create_trace()
        reg.link_client_ref(tid, "REQ-TEST01")
        assert reg.get_trace_by_client_ref("REQ-TEST01") == tid

    def test_quote_id_binding(self) -> None:
        from mcp_gateway_proxy.trace_registry import TraceRegistry

        reg = TraceRegistry()
        tid = reg.create_trace()
        reg.link_quote_id(tid, "QTE-TEST01")
        assert reg.get_trace_by_quote_id("QTE-TEST01") == tid
