"""LLM 싱글톤 팩토리."""

from __future__ import annotations

import logging
import threading
from typing import Optional

from config.settings import LLM_ENABLED, LLM_MODEL

logger = logging.getLogger(__name__)

_llm_instance = None
_llm_lock = threading.Lock()


def get_llm() -> Optional[object]:
    """LLM 인스턴스 반환. 미설정 시 None."""
    global _llm_instance

    if not LLM_ENABLED:
        return None

    if _llm_instance is not None:
        return _llm_instance

    with _llm_lock:
        if _llm_instance is not None:
            return _llm_instance

        try:
            from langchain_openai import ChatOpenAI

            _llm_instance = ChatOpenAI(model=LLM_MODEL, temperature=0.3)
            logger.info("[llm] ChatOpenAI initialised with model=%s", LLM_MODEL)
            return _llm_instance
        except Exception as exc:
            logger.warning("[llm] Failed to initialise ChatOpenAI: %s", exc)
            return None
