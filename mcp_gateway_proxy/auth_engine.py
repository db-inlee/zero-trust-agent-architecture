"""토큰 기반 인증 엔진."""

from __future__ import annotations

import os
import threading

# 환경변수에서 토큰 로드. 미설정 시 데모용 기본값 사용.
_DEFAULT_TOKENS: dict[str, str] = {
    "requester-token-001": "requester_proxy",
    "approver-token-001": "approver_proxy",
    "vendor-token-001": "vendor_proxy",
    "supervisor-token-001": "supervisor_proxy",
}


def _load_token_table() -> dict[str, str]:
    """환경변수 AUTH_TOKEN_MAP (JSON) 또는 개별 변수에서 토큰 로드."""
    import json

    env_map = os.getenv("AUTH_TOKEN_MAP")
    if env_map:
        try:
            return json.loads(env_map)
        except (json.JSONDecodeError, TypeError):
            pass

    # 개별 환경변수 (AUTH_TOKEN_REQUESTER 등)
    tokens: dict[str, str] = {}
    agent_names = ["requester_proxy", "approver_proxy", "vendor_proxy", "supervisor_proxy"]
    for agent in agent_names:
        env_key = f"AUTH_TOKEN_{agent.upper()}"
        token = os.getenv(env_key)
        if token:
            tokens[token] = agent

    return tokens if tokens else dict(_DEFAULT_TOKENS)


class AuthEngine:
    """토큰 검증."""

    def __init__(self) -> None:
        self._tokens = _load_token_table()

    def verify(self, token: str, claimed_agent: str) -> bool:
        return self._tokens.get(token) == claimed_agent


_instance: AuthEngine | None = None
_lock = threading.Lock()


def get_auth_engine() -> AuthEngine:
    global _instance
    if _instance is None:
        with _lock:
            if _instance is None:
                _instance = AuthEngine()
    return _instance
