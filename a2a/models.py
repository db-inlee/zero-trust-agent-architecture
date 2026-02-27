"""A2A 스펙 Pydantic 모델 — Google Agent-to-Agent Protocol."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, Field


# --- Task 상태 ---

class TaskState(str, Enum):
    SUBMITTED = "submitted"
    WORKING = "working"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELED = "canceled"


# --- Part 타입 ---

class TextPart(BaseModel):
    kind: Literal["text"] = "text"
    text: str


class DataPart(BaseModel):
    kind: Literal["data"] = "data"
    data: dict[str, Any]


Part = TextPart | DataPart


# --- Message ---

class Message(BaseModel):
    role: str  # "user" | "agent"
    parts: list[Part]
    messageId: str = Field(default_factory=lambda: uuid.uuid4().hex[:12])
    contextId: str | None = None


# --- Artifact ---

class Artifact(BaseModel):
    artifactId: str = Field(default_factory=lambda: uuid.uuid4().hex[:12])
    name: str = ""
    parts: list[Part] = Field(default_factory=list)


# --- Task ---

class TaskStatus(BaseModel):
    state: TaskState
    message: Message | None = None


class Task(BaseModel):
    id: str = Field(default_factory=lambda: uuid.uuid4().hex[:16])
    contextId: str | None = None
    status: TaskStatus = Field(
        default_factory=lambda: TaskStatus(state=TaskState.SUBMITTED),
    )
    messages: list[Message] = Field(default_factory=list)
    artifacts: list[Artifact] = Field(default_factory=list)
    createdAt: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat(),
    )
    updatedAt: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat(),
    )


# --- Agent Card ---

class AgentSkill(BaseModel):
    id: str
    name: str
    description: str = ""
    tags: list[str] = Field(default_factory=list)


class AgentCapabilities(BaseModel):
    streaming: bool = False
    pushNotifications: bool = False


class AgentCard(BaseModel):
    name: str
    description: str = ""
    url: str = ""
    version: str = "1.0.0"
    capabilities: AgentCapabilities = Field(default_factory=AgentCapabilities)
    skills: list[AgentSkill] = Field(default_factory=list)
    defaultInputModes: list[str] = Field(default_factory=lambda: ["application/json"])
    defaultOutputModes: list[str] = Field(default_factory=lambda: ["application/json"])


# --- JSON-RPC 2.0 ---

class JSONRPCRequest(BaseModel):
    jsonrpc: Literal["2.0"] = "2.0"
    id: str | int
    method: str
    params: dict[str, Any] = Field(default_factory=dict)


class A2AError(BaseModel):
    code: int
    message: str
    data: Any = None


class JSONRPCResponse(BaseModel):
    jsonrpc: Literal["2.0"] = "2.0"
    id: str | int
    result: Any = None
    error: A2AError | None = None


# --- 표준 에러 코드 ---

TASK_NOT_FOUND = -32000
TASK_NOT_CANCELABLE = -32001
INVALID_METHOD = -32601
INTERNAL_ERROR = -32603
