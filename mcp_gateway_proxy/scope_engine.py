"""역할별 Scope 검사."""

from __future__ import annotations

from mcp_gateway_proxy.models import Direction, Role, Scope, ScopeResult

# 역할별 허용 Scope
_ROLE_SCOPES: dict[Role, set[Scope]] = {
    Role.EMPLOYEE: {Scope.RELAY_INTERNAL},
    Role.MANAGER: {Scope.RELAY_INTERNAL, Scope.RELAY_OUTBOUND, Scope.RELAY_INBOUND, Scope.APPROVE_PURCHASE},
    Role.EXTERNAL_PARTNER: {Scope.RELAY_INBOUND},
    Role.ORCHESTRATOR: {Scope.RELAY_INTERNAL, Scope.RELAY_OUTBOUND, Scope.RELAY_INBOUND},
}

# 방향별 필요 Scope
_DIRECTION_SCOPE: dict[Direction, Scope] = {
    Direction.INTERNAL: Scope.RELAY_INTERNAL,
    Direction.OUTBOUND: Scope.RELAY_OUTBOUND,
    Direction.INBOUND: Scope.RELAY_INBOUND,
}


def enforce_scope(role: Role, direction: Direction) -> ScopeResult:
    """역할의 방향별 Scope 검사."""
    required = _DIRECTION_SCOPE.get(direction)
    if required is None:
        return ScopeResult(allowed=False, role=role, required_scope=None, missing_scope=f"unknown_direction:{direction}")

    granted = _ROLE_SCOPES.get(role, set())
    if required in granted:
        return ScopeResult(allowed=True, role=role, required_scope=required)

    return ScopeResult(
        allowed=False,
        role=role,
        required_scope=required,
        missing_scope=required.value,
    )
