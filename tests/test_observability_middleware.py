"""请求 Trace Context 中间件测试。"""

from __future__ import annotations

from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.trace import StatusCode

from app.observability.middleware import TraceContextMiddleware
from app.observability.tracing import configure_tracing_for_tests, get_tracer


async def test_trace_context_middleware_extracts_traceparent() -> None:
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    configure_tracing_for_tests(provider)
    captured: dict[str, object] = {}

    async def downstream(scope, _receive, send):
        captured["context"] = scope["state"]["trace_context"]
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"", "more_body": False})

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

    request_span = trace.get_current_span(captured["context"])
    request_context = request_span.get_span_context()
    assert format(request_context.trace_id, "032x") == "0af7651916cd43dd8448eb211c80319c"
    assert format(request_span.parent.span_id, "016x") == "b7ad6b7169203331"
    assert exporter.get_finished_spans()[0].status.status_code == StatusCode.OK


async def test_trace_context_middleware_skips_excluded_path() -> None:
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    configure_tracing_for_tests(provider)

    async def downstream(_scope, _receive, send):
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"", "more_body": False})

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(_message):
        return None

    scope = {"type": "http", "path": "/health", "method": "GET", "headers": []}
    await TraceContextMiddleware(downstream)(scope, receive, send)

    assert not exporter.get_finished_spans()


async def test_trace_context_middleware_reuses_active_request_span() -> None:
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    configure_tracing_for_tests(provider)
    captured: dict[str, object] = {}

    async def downstream(scope, _receive, send):
        captured["span"] = trace.get_current_span(scope["state"]["trace_context"])
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"", "more_body": False})

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(_message):
        return None

    scope = {"type": "http", "headers": []}
    with get_tracer("tests").start_as_current_span("HTTP server") as server_span:
        await TraceContextMiddleware(downstream)(scope, receive, send)

    downstream_span = captured["span"].get_span_context()
    assert downstream_span.span_id == server_span.context.span_id
    assert server_span.status.status_code == StatusCode.OK
    assert len(exporter.get_finished_spans()) == 1


async def test_trace_context_middleware_sets_status_before_outer_send_ends_span() -> None:
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    configure_tracing_for_tests(provider)
    tracer = get_tracer("tests")

    async def downstream(_scope, _receive, send):
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"", "more_body": False})

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(_message):
        return None

    async def outer_telemetry(scope, receive, send):
        span = tracer.start_span("HTTP server")
        finished = False

        async def end_on_send(message):
            nonlocal finished
            await send(message)
            if message["type"] == "http.response.body" and not message.get("more_body"):
                finished = True
                span.end()

        try:
            with trace.use_span(span, end_on_exit=False):
                await TraceContextMiddleware(downstream)(scope, receive, end_on_send)
        finally:
            if not finished:
                span.end()

    scope = {"type": "http", "headers": []}
    await outer_telemetry(scope, receive, send)

    span = exporter.get_finished_spans()[0]
    assert span.status.status_code == StatusCode.OK
