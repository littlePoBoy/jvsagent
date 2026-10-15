from __future__ import annotations

from starlette.types import ASGIApp, Receive, Scope, Send

from app.observability.context import extract_trace_context


class TraceContextMiddleware:
    """从请求 Header 提取 W3C Trace Context。"""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        headers = {
            key.decode("latin1").lower(): value.decode("latin1")
            for key, value in scope.get("headers", [])
        }
        scope.setdefault("state", {})["trace_context"] = extract_trace_context(headers)
        await self.app(scope, receive, send)
