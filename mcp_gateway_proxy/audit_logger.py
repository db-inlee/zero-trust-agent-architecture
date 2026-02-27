"""JSONL 감사 로거."""

from __future__ import annotations

import json
import os
import threading
from datetime import datetime, timezone
from pathlib import Path

from mcp_gateway_proxy.models import AuditEntry

_LOG_DIR = Path(__file__).resolve().parent.parent / "logs"
_LOG_FILE = _LOG_DIR / "audit.jsonl"


class AuditLogger:
    """스레드 안전 JSONL 감사 로거."""

    def __init__(self, log_path: Path | None = None) -> None:
        self._path = log_path or _LOG_FILE
        self._lock = threading.Lock()
        self._path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        self._ensure_file()

    def create_entry(
        self,
        *,
        trace_id: str | None = None,
        sender_agent: str = "",
        sender_role: str = "",
        target_agent: str = "",
        direction: str = "",
        intent: str = "",
        scope_allowed: bool = True,
        scope_detail: str = "",
        policy_allowed: bool = True,
        policy_detail: str = "",
        mapping_summary: str = "",
        removed_fields: list[str] | None = None,
        tokenized_fields: list[str] | None = None,
        generalized_fields: list[str] | None = None,
        status_code: int = 200,
        latency_ms: float = 0.0,
    ) -> AuditEntry:
        entry = AuditEntry(
            ts=datetime.now(timezone.utc).isoformat(),
            trace_id=trace_id,
            sender_agent=sender_agent,
            sender_role=sender_role,
            target_agent=target_agent,
            direction=direction,
            intent=intent,
            scope_allowed=scope_allowed,
            scope_detail=scope_detail,
            policy_allowed=policy_allowed,
            policy_detail=policy_detail,
            mapping_summary=mapping_summary,
            removed_fields=removed_fields or [],
            tokenized_fields=tokenized_fields or [],
            generalized_fields=generalized_fields or [],
            status_code=status_code,
            latency_ms=latency_ms,
        )
        self._write(entry)
        return entry

    def _ensure_file(self) -> None:
        """파일이 없으면 owner-only 권한(0o600)으로 생성."""
        if not self._path.exists():
            fd = os.open(str(self._path), os.O_CREAT | os.O_WRONLY, 0o600)
            os.close(fd)
        else:
            try:
                os.chmod(str(self._path), 0o600)
            except OSError:
                pass

    def _write(self, entry: AuditEntry) -> None:
        with self._lock:
            with open(self._path, "a", encoding="utf-8") as f:
                f.write(entry.model_dump_json() + "\n")


_instance: AuditLogger | None = None
_global_lock = threading.Lock()


def get_audit_logger() -> AuditLogger:
    global _instance
    if _instance is None:
        with _global_lock:
            if _instance is None:
                _instance = AuditLogger()
    return _instance
