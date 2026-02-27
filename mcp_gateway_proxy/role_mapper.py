"""agent_id → Role 매핑."""

from __future__ import annotations

import threading

from mcp_gateway_proxy.models import Role

_AGENT_ROLE_MAP: dict[str, Role] = {
    "requester_proxy": Role.EMPLOYEE,
    "approver_proxy": Role.MANAGER,
    "vendor_proxy": Role.EXTERNAL_PARTNER,
    "supervisor_proxy": Role.ORCHESTRATOR,
}


class RoleMapper:
    """역할 조회."""

    def get_role(self, agent_id: str) -> Role | None:
        return _AGENT_ROLE_MAP.get(agent_id)


_instance: RoleMapper | None = None
_lock = threading.Lock()


def get_role_mapper() -> RoleMapper:
    global _instance
    if _instance is None:
        with _lock:
            if _instance is None:
                _instance = RoleMapper()
    return _instance
