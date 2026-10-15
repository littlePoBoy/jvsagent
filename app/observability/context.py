from __future__ import annotations

from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass

from opentelemetry import propagate, trace
from opentelemetry.context import Context
from opentelemetry.trace import NonRecordingSpan, SpanContext, TraceFlags


@dataclass(frozen=True)
class RunContext:
    """一次 Agent 执行的业务关联信息。"""

    run_id: str
    conversation_id: str
    thread_id: str
    trigger: str = "interactive"
    user_id: str = "anonymous"
    task_id: str | None = None
    approval_id: str | None = None


_run_context: ContextVar[RunContext | None] = ContextVar("jvs_run_context", default=None)


def current_run_context() -> RunContext | None:
    return _run_context.get()


@contextmanager
def bind_run_context(context: RunContext) -> Iterator[RunContext]:
    token = _run_context.set(context)
    try:
        yield context
    finally:
        _run_context.reset(token)


def extract_trace_context(carrier: Mapping[str, str]) -> Context:
    return propagate.extract(carrier=dict(carrier))


def restore_trace_context(trace_id: str, span_id: str) -> Context | None:
    try:
        return trace.set_span_in_context(
            NonRecordingSpan(
                SpanContext(
                    trace_id=int(trace_id, 16),
                    span_id=int(span_id, 16),
                    is_remote=True,
                    trace_flags=TraceFlags(TraceFlags.SAMPLED),
                )
            )
        )
    except ValueError:
        return None
