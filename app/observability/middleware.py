from __future__ import annotations

from opentelemetry import trace
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.observability.attributes import HTTP_METHOD, HTTP_STATUS_CODE
from app.observability.context import extract_trace_context
from app.observability.filters import should_exclude_from_telemetry
from app.observability.tracing import get_tracer, mark_span_ok, record_span_error


class TraceContextMiddleware:
    """统一 HTTP 请求 Trace Context，并确保业务 Span 继承请求 Span。"""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        if should_exclude_from_telemetry(scope):
            await self.app(scope, receive, send)
            return

        headers = {
            key.decode("latin1").lower(): value.decode("latin1")
            for key, value in scope.get("headers", [])
        }
        state = scope.setdefault("state", {})

        current_span = trace.get_current_span()
        span_is_valid = current_span.get_span_context().is_valid
        method = str(scope.get("method", "HTTP"))
        path = str(scope.get("path", "/"))
        if span_is_valid:
            request_span = current_span
        else:
            request_span = get_tracer("jvs.http").start_span(
                f"{method} {path}",
                context=extract_trace_context(headers),
                attributes={
                    HTTP_METHOD: method,
                    "url.path": path,
                },
            )
        state["trace_context"] = trace.set_span_in_context(request_span)
        status_recorded = False
        response_completed = False

        async def send_wrapper(message: Message) -> None:
            nonlocal response_completed, status_recorded
            if message.get("type") == "http.response.start":
                status_code = int(message.get("status", 500))
                request_span.set_attribute(HTTP_STATUS_CODE, status_code)
                if status_code < 500:
                    mark_span_ok(request_span)
                else:
                    request_span.set_status(
                        trace.Status(trace.StatusCode.ERROR, "HTTP request failed")
                    )
                status_recorded = True
            if message.get("type") == "http.response.body" and not message.get("more_body", False):
                response_completed = True
            await send(message)

        try:
            with trace.use_span(request_span, end_on_exit=False):
                await self.app(scope, receive, send_wrapper)
        except Exception as exc:
            if not response_completed:
                record_span_error(request_span, exc, error_code="HTTP_REQUEST_FAILED")
            raise
        else:
            if not status_recorded and not response_completed:
                request_span.set_attribute(HTTP_STATUS_CODE, 500)
                request_span.set_status(trace.Status(trace.StatusCode.ERROR, "HTTP request failed"))
        finally:
            if not span_is_valid:
                request_span.end()
