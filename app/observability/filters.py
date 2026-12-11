from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from app.config import settings


def excluded_path_prefixes() -> tuple[str, ...]:
    """读取逗号分隔的 Trace 排除路径，去掉空值和尾部斜杠。"""
    raw = getattr(settings, "trace_exclude_paths", "")
    return tuple(value.strip().rstrip("/") for value in raw.split(",") if value.strip())


def _path_matches(path: str, prefix: str) -> bool:
    return path == prefix or path.startswith(f"{prefix}/")


def should_exclude_from_telemetry(scope: Mapping[str, Any]) -> bool:
    """健康检查和前端轮询不进入 Trace。

    只跳过 GET，避免把 POST /api/v1/scheduled-tasks 这类会触发后台任务的
    业务请求一起排除。``/health`` 不区分方法。
    """
    if scope.get("type") != "http":
        return False
    path = str(scope.get("path", "/"))
    method = str(scope.get("method", "")).upper()
    if path == "/health":
        return True
    if method != "GET":
        return False
    return any(_path_matches(path, prefix) for prefix in excluded_path_prefixes())
