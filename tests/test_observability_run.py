"""Agent Run Trace 统一上下文测试。"""

from __future__ import annotations

import pytest
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.trace import StatusCode

from app.config import settings
from app.observability.attributes import (
    INPUT_VALUE,
    JVS_RUN_ID,
    OPENINFERENCE_SPAN_KIND,
    OUTPUT_VALUE,
)
from app.observability.context import RunContext, current_run_context, restore_trace_context
from app.observability.run import agent_trace, start_agent_trace
from app.observability.tracing import configure_tracing_for_tests, get_tracer


def _exporter() -> InMemorySpanExporter:
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    configure_tracing_for_tests(provider)
    return exporter


def _run_context() -> RunContext:
    return RunContext(
        run_id="run-1",
        conversation_id="conversation-1",
        thread_id="thread-1",
        trigger="interactive",
    )


def test_agent_trace_records_context_attributes_and_child_parent(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # 该用例专门验证采集与脱敏，显式开启开关，避免依赖全局默认配置。
    monkeypatch.setattr(settings, "trace_capture_inputs", True)
    exporter = _exporter()
    context = _run_context()

    with agent_trace(
        "jvs.test",
        context,
        tracer_name="tests",
        input_value={"token": "secret-value"},
        attributes={"jvs.test.value": "enabled"},
    ) as run:
        assert current_run_context() == context
        event_context = run.event_context
        response_headers = run.response_headers()
        with get_tracer("tests").start_as_current_span("child"):
            pass

    assert current_run_context() is None
    spans = {span.name: span for span in exporter.get_finished_spans()}
    root = spans["jvs.test"]
    child = spans["child"]
    assert root.attributes[OPENINFERENCE_SPAN_KIND] == "AGENT"
    assert root.attributes[JVS_RUN_ID] == "run-1"
    assert root.attributes["jvs.test.value"] == "enabled"
    assert "secret-value" not in root.attributes[INPUT_VALUE]
    assert child.parent.span_id == root.context.span_id
    assert event_context == {
        "run_id": "run-1",
        "trace_id": format(root.context.trace_id, "032x"),
        "span_id": format(root.context.span_id, "016x"),
    }
    assert response_headers == {
        "X-Run-ID": "run-1",
        "X-Trace-ID": format(root.context.trace_id, "032x"),
    }
    assert root.status.status_code == StatusCode.OK


def test_agent_trace_mirrors_io_to_parent_http_span(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "trace_capture_inputs", True)
    monkeypatch.setattr(settings, "trace_capture_outputs", True)
    exporter = _exporter()
    tracer = get_tracer("tests")
    parent = tracer.start_span("POST /api/v1/chat")
    parent_context = trace.set_span_in_context(parent)

    with agent_trace(
        "jvs.test",
        _run_context(),
        tracer_name="tests",
        parent_context=parent_context,
        input_value="token=secret-input",
    ) as run:
        run.set_output("plain output")
    parent.end()

    spans = {span.name: span for span in exporter.get_finished_spans()}
    root = spans["POST /api/v1/chat"]
    assert root.attributes[INPUT_VALUE] == "token=[REDACTED]"
    assert root.attributes[OUTPUT_VALUE] == "plain output"


def test_agent_trace_records_output_and_redacted_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "trace_capture_outputs", True)
    exporter = _exporter()

    with pytest.raises(RuntimeError, match="failed"):
        with agent_trace(
            "jvs.error",
            _run_context(),
            tracer_name="tests",
            error_code="TEST_FAILED",
        ) as run:
            run.set_output("token=secret-value")
            raise RuntimeError("api_key=secret-value failed")

    span = exporter.get_finished_spans()[0]
    assert span.attributes[OUTPUT_VALUE] == "token=[REDACTED]"
    assert span.status.status_code == StatusCode.ERROR
    assert span.attributes["jvs.error.code"] == "TEST_FAILED"
    assert span.events[0].attributes["exception.message"] == "api_key=[REDACTED] failed"


def test_agent_trace_output_honors_trace_max_value_chars(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "trace_capture_outputs", True)
    monkeypatch.setattr(settings, "trace_max_value_chars", 20)
    exporter = _exporter()

    with agent_trace("jvs.test", _run_context(), tracer_name="tests") as run:
        run.set_output("x" * 100)

    span = exporter.get_finished_spans()[0]
    assert "truncated" in span.attributes[OUTPUT_VALUE]


def test_agent_trace_restores_stored_parent_context() -> None:
    exporter = _exporter()
    parent_context = restore_trace_context(
        "0af7651916cd43dd8448eb211c80319c",
        "b7ad6b7169203331",
    )

    with agent_trace(
        "jvs.resume",
        _run_context(),
        tracer_name="tests",
        parent_context=parent_context,
    ) as run:
        assert run.trace_id == "0af7651916cd43dd8448eb211c80319c"

    span = exporter.get_finished_spans()[0]
    assert span.parent.span_id == int("b7ad6b7169203331", 16)


async def test_started_agent_trace_stays_open_until_stream_context_exits() -> None:
    exporter = _exporter()
    run = start_agent_trace(
        "jvs.stream",
        _run_context(),
        tracer_name="tests",
    )

    async def generate():
        with run:
            yield "first"
            assert exporter.get_finished_spans() == ()
            yield "second"

    chunks = [chunk async for chunk in generate()]

    assert chunks == ["first", "second"]
    assert len(exporter.get_finished_spans()) == 1
