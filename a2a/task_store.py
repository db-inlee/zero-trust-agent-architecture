"""인메모리 A2A 태스크 저장소."""

from __future__ import annotations

import threading
from datetime import datetime, timezone

from a2a.models import (
    A2AError,
    TASK_NOT_CANCELABLE,
    TASK_NOT_FOUND,
    Artifact,
    Message,
    Part,
    Task,
    TaskState,
    TaskStatus,
)


class TaskStore:
    """스레드 안전 인메모리 태스크 저장소."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._tasks: dict[str, Task] = {}

    def create_task(self, message: Message) -> Task:
        """새 태스크 생성 (submitted 상태)."""
        task = Task(
            contextId=message.contextId,
            status=TaskStatus(state=TaskState.SUBMITTED),
            messages=[message],
        )
        with self._lock:
            self._tasks[task.id] = task
        return task

    def get_task(self, task_id: str) -> Task | None:
        """태스크 조회."""
        with self._lock:
            return self._tasks.get(task_id)

    def update_status(
        self,
        task_id: str,
        state: TaskState,
        *,
        response_parts: list[Part] | None = None,
        artifacts: list[Artifact] | None = None,
    ) -> Task | None:
        """태스크 상태 변경 + 선택적 응답 메시지/아티팩트 추가."""
        with self._lock:
            task = self._tasks.get(task_id)
            if task is None:
                return None
            task.status = TaskStatus(state=state)
            task.updatedAt = datetime.now(timezone.utc).isoformat()
            if response_parts:
                task.messages.append(
                    Message(role="agent", parts=response_parts),
                )
            if artifacts:
                task.artifacts.extend(artifacts)
            return task

    def cancel_task(self, task_id: str) -> Task | A2AError:
        """태스크 취소. 이미 완료/실패면 에러 반환."""
        with self._lock:
            task = self._tasks.get(task_id)
            if task is None:
                return A2AError(code=TASK_NOT_FOUND, message=f"task {task_id} not found")
            if task.status.state in (TaskState.COMPLETED, TaskState.FAILED):
                return A2AError(
                    code=TASK_NOT_CANCELABLE,
                    message=f"task {task_id} is already {task.status.state.value}",
                )
            task.status = TaskStatus(state=TaskState.CANCELED)
            task.updatedAt = datetime.now(timezone.utc).isoformat()
            return task
