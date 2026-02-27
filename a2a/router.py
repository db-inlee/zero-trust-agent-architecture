"""A2A JSON-RPC 라우터 팩토리 — 각 에이전트에 공통 마운트."""

from __future__ import annotations

import logging
import traceback
from collections.abc import Awaitable, Callable
from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from a2a.models import (
    A2AError,
    INTERNAL_ERROR,
    INVALID_METHOD,
    TASK_NOT_FOUND,
    AgentCard,
    JSONRPCRequest,
    JSONRPCResponse,
    Message,
    Part,
    TaskState,
    TextPart,
)
from a2a.task_store import TaskStore

logger = logging.getLogger(__name__)

# handler_fn 시그니처: async (Message) -> list[Part]
HandlerFn = Callable[[Message], Awaitable[list[Part]]]


def create_a2a_router(
    agent_card: AgentCard,
    handler_fn: HandlerFn,
) -> APIRouter:
    """A2A JSON-RPC 라우터 생성.

    - GET /.well-known/agent.json  → Agent Card
    - POST /                       → JSON-RPC 2.0 디스패처
    """
    router = APIRouter(tags=["a2a"])
    store = TaskStore()

    @router.get("/.well-known/agent.json")
    async def get_agent_card() -> dict[str, Any]:
        return agent_card.model_dump()

    @router.post("/")
    async def jsonrpc_dispatch(request: Request) -> JSONResponse:
        """JSON-RPC 2.0 디스패치."""
        body = await request.json()

        try:
            rpc = JSONRPCRequest(**body)
        except Exception:
            return _error_response(0, INVALID_METHOD, "invalid JSON-RPC request")

        if rpc.method == "message/send":
            return await _handle_message_send(rpc, store, handler_fn)
        elif rpc.method == "tasks/get":
            return _handle_tasks_get(rpc, store)
        elif rpc.method == "tasks/cancel":
            return _handle_tasks_cancel(rpc, store)
        else:
            return _error_response(rpc.id, INVALID_METHOD, f"unknown method: {rpc.method}")

    return router


# --- 핸들러 ---

async def _handle_message_send(
    rpc: JSONRPCRequest,
    store: TaskStore,
    handler_fn: HandlerFn,
) -> JSONResponse:
    """message/send → 태스크 생성 → handler 호출 → 완료/실패."""
    params = rpc.params

    # Message 파싱
    msg_data = params.get("message", {})
    parts_raw = msg_data.get("parts", [])
    parts: list[Part] = []
    for p in parts_raw:
        kind = p.get("kind", "text")
        if kind == "data":
            from a2a.models import DataPart
            parts.append(DataPart(data=p.get("data", {})))
        else:
            parts.append(TextPart(text=p.get("text", "")))

    message = Message(
        role=msg_data.get("role", "user"),
        parts=parts,
        contextId=msg_data.get("contextId"),
    )

    # 태스크 생성
    task = store.create_task(message)

    # working 상태로 변경
    store.update_status(task.id, TaskState.WORKING)

    # handler 호출
    try:
        result_parts = await handler_fn(message)
        task = store.update_status(task.id, TaskState.COMPLETED, response_parts=result_parts)
    except Exception as exc:
        logger.exception("a2a handler error")
        error_parts = [TextPart(text=f"handler error: {exc}")]
        task = store.update_status(task.id, TaskState.FAILED, response_parts=error_parts)

    return JSONResponse(
        content=JSONRPCResponse(
            id=rpc.id,
            result=task.model_dump() if task else None,
        ).model_dump(),
    )


def _handle_tasks_get(rpc: JSONRPCRequest, store: TaskStore) -> JSONResponse:
    """tasks/get → task_id로 조회."""
    task_id = rpc.params.get("taskId", rpc.params.get("id", ""))
    task = store.get_task(task_id)

    if task is None:
        return _error_response(rpc.id, TASK_NOT_FOUND, f"task {task_id} not found")

    return JSONResponse(
        content=JSONRPCResponse(id=rpc.id, result=task.model_dump()).model_dump(),
    )


def _handle_tasks_cancel(rpc: JSONRPCRequest, store: TaskStore) -> JSONResponse:
    """tasks/cancel → 태스크 취소."""
    task_id = rpc.params.get("taskId", rpc.params.get("id", ""))
    result = store.cancel_task(task_id)

    if isinstance(result, A2AError):
        return JSONResponse(
            content=JSONRPCResponse(id=rpc.id, error=result).model_dump(),
        )

    return JSONResponse(
        content=JSONRPCResponse(id=rpc.id, result=result.model_dump()).model_dump(),
    )


def _error_response(rpc_id: int | str, code: int, message: str) -> JSONResponse:
    return JSONResponse(
        content=JSONRPCResponse(
            id=rpc_id,
            error=A2AError(code=code, message=message),
        ).model_dump(),
    )
