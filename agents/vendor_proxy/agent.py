"""벤더 에이전트 — 견적 산출."""

from __future__ import annotations

import json
import logging
import uuid
from typing import Any

from fastapi import FastAPI

from a2a.models import AgentCard, AgentCapabilities, AgentSkill, DataPart, Message, Part, TextPart
from a2a.router import create_a2a_router
from agents.llm import get_llm
from config.settings import VENDOR_PROXY_URL

logger = logging.getLogger(__name__)

app = FastAPI(title="Vendor Proxy Agent")

# --- A2A Agent Card ---
_agent_card = AgentCard(
    name="Vendor Agent",
    description="Generates price quotes for purchase requests.",
    url=VENDOR_PROXY_URL,
    version="1.0.0",
    capabilities=AgentCapabilities(streaming=False),
    skills=[
        AgentSkill(
            id="generate_quote",
            name="Generate Quote",
            description="Generates a price quote with unit price, total, and optional LLM enrichment.",
            tags=["quote", "vendor", "pricing"],
        ),
    ],
)

from config.settings import VENDOR_UNIT_PRICE as UNIT_PRICE


def _safe_int(value: Any, default: int = 1) -> int:
    """안전한 int 변환. 실패 시 default 반환."""
    try:
        return int(value)
    except (ValueError, TypeError):
        logger.warning("[vendor_proxy] invalid quantity value: %r, using default=%d", value, default)
        return default

_ENRICH_SYSTEM_PROMPT = (
    "You are a vendor quoting system. Given a product and quantity, provide:\n"
    "1. A short product_description (1-2 sentences)\n"
    "2. A brief delivery_note (estimated delivery info)\n"
    "Respond ONLY with valid JSON: "
    "{\"product_description\": \"...\", \"delivery_note\": \"...\"}"
)


async def _llm_enrich(product: str, quantity: int) -> dict[str, str]:
    """LLM 견적 보강. 실패 시 빈 dict."""
    llm = get_llm()
    if llm is None:
        return {}

    try:
        from langchain_core.messages import HumanMessage, SystemMessage

        resp = await llm.ainvoke([
            SystemMessage(content=_ENRICH_SYSTEM_PROMPT),
            HumanMessage(content=f"Product: {product}, Quantity: {quantity}"),
        ])
        parsed = json.loads(resp.content)
        result = {}
        if "product_description" in parsed:
            result["product_description"] = str(parsed["product_description"])
        if "delivery_note" in parsed:
            result["delivery_note"] = str(parsed["delivery_note"])
        return result
    except Exception as exc:
        logger.warning("[vendor_proxy] LLM enrichment failed: %s", exc)
        return {}


@app.get("/health")
async def health() -> dict:
    return {"status": "ok", "agent": "vendor_proxy"}


@app.post("/receive")
async def receive(body: dict[str, Any]) -> dict[str, Any]:
    """구매 요청 수신 — 견적 생성."""
    intent = body.get("intent", "")
    trace_id = body.get("trace_id")
    message = body.get("message", {})

    logger.info("[vendor_proxy] received intent=%s trace=%s", intent, trace_id)

    if intent == "purchase_request":
        raw_qty = message.get("quantity", message.get("qty", 1))
        quantity = _safe_int(raw_qty)
        product = message.get("product", message.get("item_name", "unknown"))
        quote_id = f"QT-{uuid.uuid4().hex[:6].upper()}"
        total = UNIT_PRICE * quantity

        response = {
            "quote_id": quote_id,
            "product": product,
            "quantity": quantity,
            "unit_price": UNIT_PRICE,
            "total_price": total,
            "currency": "KRW",
            "trace_id": trace_id,
        }

        # LLM 보강 (가산만)
        enrichment = await _llm_enrich(product, quantity)
        response.update(enrichment)

        return response

    return {
        "status": "received",
        "trace_id": trace_id,
        "echo": message,
    }


# --- A2A Handler ---

async def _a2a_handler(message: Message) -> list[Part]:
    """A2A message/send 핸들러."""
    data: dict[str, Any] = {}
    for part in message.parts:
        if isinstance(part, DataPart):
            data.update(part.data)

    raw_qty = data.get("quantity", data.get("qty", 1))
    quantity = _safe_int(raw_qty)
    product = data.get("product", data.get("item_name", "unknown"))
    quote_id = f"QT-{uuid.uuid4().hex[:6].upper()}"
    total = UNIT_PRICE * quantity

    response = {
        "quote_id": quote_id,
        "product": product,
        "quantity": quantity,
        "unit_price": UNIT_PRICE,
        "total_price": total,
        "currency": "KRW",
    }

    enrichment = await _llm_enrich(product, quantity)
    response.update(enrichment)

    return [DataPart(data=response)]


app.include_router(create_a2a_router(_agent_card, _a2a_handler))
