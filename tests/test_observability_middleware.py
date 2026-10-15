"""请求 Trace Context 中间件测试。"""

from __future__ import annotations

from opentelemetry import trace

from app.observability.middleware import TraceContextMiddleware


async def test_trace_context_middleware_extracts_traceparent() -> None:
    captured: dict[str, object] = {}

    async def downstream(scope, _receive, _send):
        captured["context"] = scope["state"]["trace_context"]

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(_message):
        return None

    scope = {
        "type": "http",
        "headers": [
            (
                b"traceparent",
                b"00-0af7651916cd43dd8448eb211c80319c-b7ad6b7169203331-01",
            )
        ],
    }

    await TraceContextMiddleware(downstream)(scope, receive, send)

    parent = trace.get_current_span(captured["context"]).get_span_context()
    assert format(parent.trace_id, "032x") == "0af7651916cd43dd8448eb211c80319c"
    assert format(parent.span_id, "016x") == "b7ad6b7169203331"
