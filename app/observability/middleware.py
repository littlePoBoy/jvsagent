from __future__ import annotations

from opentelemetry import trace
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.observability.attributes import HTTP_METHOD, HTTP_STATUS_CODE
from app.observability.context import extract_trace_context
from app.observability.tracing import get_tracer, record_span_error


class TraceContextMiddleware:
    """统一 HTTP 请求 Trace Context，并确保业务 Span 继承请求 Span。"""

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
        state = scope.setdefault("state", {})

        current_span = trace.get_current_span()
        if current_span.get_span_context().is_valid:
            state["trace_context"] = trace.set_span_in_context(current_span)
            await self.app(scope, receive, send)
            return

        method = str(scope.get("method", "HTTP"))
        path = str(scope.get("path", "/"))
        request_span = get_tracer("jvs.http").start_span(
            f"{method} {path}",
            context=extract_trace_context(headers),
            attributes={
                HTTP_METHOD: method,
                "url.path": path,
            },
        )
        state["trace_context"] = trace.set_span_in_context(request_span)
        status_code: int | None = None

        async def send_wrapper(message: Message) -> None:
            nonlocal status_code
            if message.get("type") == "http.response.start":
                status_code = int(message.get("status", 500))
            await send(message)

        try:
            with trace.use_span(request_span, end_on_exit=False):
                await self.app(scope, receive, send_wrapper)
        except Exception as exc:
            record_span_error(request_span, exc, error_code="HTTP_REQUEST_FAILED")
            raise
        else:
            request_span.set_attribute(HTTP_STATUS_CODE, status_code or 500)
            if status_code is not None and status_code < 500:
                request_span.set_status(trace.Status(trace.StatusCode.OK))
            else:
                request_span.set_status(
                    trace.Status(trace.StatusCode.ERROR, "HTTP request failed")
                )
        finally:
            request_span.end()
