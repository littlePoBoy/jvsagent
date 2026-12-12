from __future__ import annotations

from collections.abc import Mapping
from contextlib import ExitStack
from time import perf_counter
from typing import Any

from opentelemetry import trace
from opentelemetry.context import Context
from opentelemetry.trace import Span

from app.config import settings
from app.observability.attributes import (
    INPUT_MIME_TYPE,
    INPUT_VALUE,
    OUTPUT_MIME_TYPE,
    OUTPUT_VALUE,
    SPAN_KIND_AGENT,
    set_attributes,
    set_run_attributes,
    set_span_kind,
)
from app.observability.context import RunContext, bind_run_context
from app.observability.errors import UNKNOWN_ERROR, classify_error
from app.observability.redaction import redact, truncate_for_trace
from app.observability.tracing import get_tracer, mark_span_ok, record_span_error


class AgentRunTrace:
    """统一管理 Agent 根 Span 生命周期和业务上下文。"""

    def __init__(
        self,
        name: str,
        run_context: RunContext,
        *,
        tracer_name: str = "jvs.agent",
        parent_context: Context | None = None,
        input_value: Any = None,
        input_mime_type: str = "text/plain",
        attributes: Mapping[str, Any] | None = None,
        error_code: str = "AGENT_EXECUTION_FAILED",
    ) -> None:
        self.name = name
        self.run_context = run_context
        self.tracer_name = tracer_name
        self.parent_context = parent_context
        self.input_value = input_value
        self.input_mime_type = input_mime_type
        self.attributes = dict(attributes or {})
        self.error_code = error_code
        self._span: Span | None = None
        self._stack: ExitStack | None = None
        self._started_at = perf_counter()
        self._finished = False
        self._errored = False

    def start(self) -> AgentRunTrace:
        if self._span is not None:
            return self

        self._started_at = perf_counter()
        self._span = get_tracer(self.tracer_name).start_span(
            self.name,
            context=self.parent_context,
        )
        set_span_kind(self._span, SPAN_KIND_AGENT)
        set_run_attributes(self._span, self.run_context)
        set_attributes(self._span, self.attributes)
        if self.input_value is not None and settings.trace_capture_inputs:
            input_attributes = {
                INPUT_VALUE: str(redact(self.input_value)),
                INPUT_MIME_TYPE: self.input_mime_type,
            }
            set_attributes(self._span, input_attributes)
            # Phoenix 的 Sessions 页面从 Trace 根 Span 读取 first input / last output。
            # 聊天请求的根 Span 是 HTTP 请求 Span，这里同步一份，避免 Session 展示为空。
            self._mirror_to_parent(input_attributes)
        return self

    def _mirror_to_parent(self, attributes: dict[str, Any]) -> None:
        if self.parent_context is None:
            return
        parent_span = trace.get_current_span(self.parent_context)
        if not parent_span.get_span_context().is_valid:
            return
        if (
            self._span is not None
            and parent_span.get_span_context().span_id
            == self._span.get_span_context().span_id
        ):
            return
        set_attributes(parent_span, attributes)

    @property
    def span(self) -> Span:
        if self._span is None:
            raise RuntimeError("AgentRunTrace 尚未启动")
        return self._span

    @property
    def trace_id(self) -> str:
        context = self.span.get_span_context()
        return format(context.trace_id, "032x") if context.is_valid else ""

    @property
    def span_id(self) -> str:
        context = self.span.get_span_context()
        return format(context.span_id, "016x") if context.is_valid else ""

    @property
    def event_context(self) -> dict[str, str | None]:
        return {
            "run_id": self.run_context.run_id,
            "trace_id": self.trace_id or None,
            "span_id": self.span_id or None,
        }

    @property
    def duration_ms(self) -> int:
        return round((perf_counter() - self._started_at) * 1000)

    def response_headers(self) -> dict[str, str]:
        return {
            "X-Run-ID": self.run_context.run_id,
            "X-Trace-ID": self.trace_id,
        }

    def set_attribute(self, name: str, value: Any) -> None:
        if value is not None:
            self.span.set_attribute(name, value)

    def set_output(self, value: Any, *, mime_type: str = "text/plain") -> None:
        if not settings.trace_capture_outputs:
            return
        output_attributes = {
            OUTPUT_VALUE: truncate_for_trace(value, settings.trace_max_value_chars),
            OUTPUT_MIME_TYPE: mime_type,
        }
        set_attributes(self.span, output_attributes)
        self._mirror_to_parent(output_attributes)

    def record_error(self, error: BaseException) -> None:
        self._errored = True
        error_code = classify_error(error)
        if error_code == UNKNOWN_ERROR:
            error_code = self.error_code
        record_span_error(self.span, error, error_code=error_code)

    def finish(self) -> None:
        if self._finished or self._span is None:
            return
        if not self._errored:
            mark_span_ok(self._span)
        self._span.end()
        self._finished = True

    def __enter__(self) -> AgentRunTrace:
        self.start()
        self._stack = ExitStack()
        self._stack.enter_context(
            trace.use_span(
                self.span,
                end_on_exit=False,
            )
        )
        self._stack.enter_context(bind_run_context(self.run_context))
        return self

    def __exit__(self, exc_type: object, exc: BaseException | None, tb: object) -> bool:
        try:
            if exc is not None:
                self.record_error(exc)
        finally:
            if self._stack is not None:
                self._stack.close()
                self._stack = None
            self.finish()
        return False


def agent_trace(
    name: str,
    run_context: RunContext,
    **kwargs: Any,
) -> AgentRunTrace:
    return AgentRunTrace(name, run_context, **kwargs)


def start_agent_trace(
    name: str,
    run_context: RunContext,
    **kwargs: Any,
) -> AgentRunTrace:
    return AgentRunTrace(name, run_context, **kwargs).start()
