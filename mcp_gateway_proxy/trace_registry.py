"""트레이스 레지스트리 — trace_id ↔ client_ref ↔ quote_id 매핑."""

from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass, field


def _make_trace_id() -> str:
    return f"TRC-{uuid.uuid4().hex[:8].upper()}"


@dataclass
class TraceRecord:
    trace_id: str
    client_ref: str | None = None
    quote_id: str | None = None
    hops: list[str] = field(default_factory=list)


class TraceRegistry:
    """스레드 안전 양방향 트레이스 매핑."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._by_trace: dict[str, TraceRecord] = {}
        self._by_client_ref: dict[str, str] = {}   # client_ref → trace_id
        self._by_quote_id: dict[str, str] = {}      # quote_id → trace_id

    def create_trace(self) -> str:
        trace_id = _make_trace_id()
        with self._lock:
            self._by_trace[trace_id] = TraceRecord(trace_id=trace_id)
        return trace_id

    def link_client_ref(self, trace_id: str, client_ref: str) -> None:
        with self._lock:
            rec = self._by_trace.get(trace_id)
            if rec:
                rec.client_ref = client_ref
                self._by_client_ref[client_ref] = trace_id

    def link_quote_id(self, trace_id: str, quote_id: str) -> None:
        with self._lock:
            rec = self._by_trace.get(trace_id)
            if rec:
                rec.quote_id = quote_id
                self._by_quote_id[quote_id] = trace_id

    def add_hop(self, trace_id: str, hop: str) -> None:
        with self._lock:
            rec = self._by_trace.get(trace_id)
            if rec:
                rec.hops.append(hop)

    def get_by_trace(self, trace_id: str) -> TraceRecord | None:
        """방어적 복사본 반환 — 외부 변경으로부터 원본 보호."""
        with self._lock:
            rec = self._by_trace.get(trace_id)
            if rec is None:
                return None
            return TraceRecord(
                trace_id=rec.trace_id,
                client_ref=rec.client_ref,
                quote_id=rec.quote_id,
                hops=list(rec.hops),
            )

    def get_trace_by_client_ref(self, client_ref: str) -> str | None:
        with self._lock:
            return self._by_client_ref.get(client_ref)

    def get_trace_by_quote_id(self, quote_id: str) -> str | None:
        with self._lock:
            return self._by_quote_id.get(quote_id)

    def all_traces(self, *, limit: int = 100, offset: int = 0) -> list[dict]:
        with self._lock:
            records = list(self._by_trace.values())[offset:offset + limit]
            return [
                {
                    "trace_id": r.trace_id,
                    "client_ref": r.client_ref,
                    "quote_id": r.quote_id,
                    "hops": list(r.hops),
                }
                for r in records
            ]

    def count(self) -> int:
        with self._lock:
            return len(self._by_trace)


_instance: TraceRegistry | None = None
_lock = threading.Lock()


def get_trace_registry() -> TraceRegistry:
    global _instance
    if _instance is None:
        with _lock:
            if _instance is None:
                _instance = TraceRegistry()
    return _instance
