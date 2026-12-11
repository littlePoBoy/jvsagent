from __future__ import annotations

from typing import Final

UNKNOWN_ERROR: Final = "TOOL_EXECUTION_FAILED"


def classify_error(error: BaseException) -> str:
    """把常见基础设施异常映射成稳定的业务错误码。"""
    module = type(error).__module__.lower()
    name = type(error).__name__.lower()
    message = str(error).lower()

    if "milvus" in module or "milvus" in name or "pymilvus" in module:
        return "KNOWLEDGE_BASE_UNAVAILABLE"
    if "openai" in module or "openai" in name:
        return "LLM_UNAVAILABLE"
    if "timeout" in name or "timedout" in message:
        return "UPSTREAM_TIMEOUT"
    if "connect" in name or "connection" in name:
        return "UPSTREAM_UNAVAILABLE"
    if "httpx" in module:
        return "UPSTREAM_HTTP_ERROR"
    return UNKNOWN_ERROR


def classify_error_or(error: BaseException, fallback: str) -> str:
    code = classify_error(error)
    return fallback if code == UNKNOWN_ERROR else code
