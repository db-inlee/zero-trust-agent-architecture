"""필드 보안등급 조회."""

from __future__ import annotations

from typing import Any

from knowledge_graph_proxy.kg_engine import get_field_grade
from knowledge_graph_proxy.schema import SecurityGrade


def grade_field(field_name: str) -> SecurityGrade:
    return get_field_grade(field_name)


def get_grade_map(message: dict[str, Any]) -> dict[str, SecurityGrade]:
    return {key: get_field_grade(key) for key in message}
