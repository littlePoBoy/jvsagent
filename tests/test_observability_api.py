"""聊天接口 Trace 关联测试。"""

from unittest.mock import patch

from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from app.config import settings
from app.main import app
from app.observability.tracing import configure_tracing_for_tests


class FakeAgent:
    async def ainvoke(self, _state, config=None):
        return {"messages": [AIMessage(content="设备状态正常。")]}


class FakeStreamAgent:
    async def astream(self, _state, *args, **kwargs):
        yield (
            "messages",
            (
                AIMessage(content="设备状态正常。"),
                {"langgraph_node": "decide_next_step"},
            ),
        )


def test_sync_chat_returns_run_header_and_records_agent_span():
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    configure_tracing_for_tests(provider)

    with patch("app.api.routes.get_agent", return_value=FakeAgent()):
        with TestClient(app) as client:
            response = client.post("/api/v1/chat", json={"message": "查询设备状态"})

    assert response.status_code == 200
    assert response.headers["x-run-id"] == response.json()["run_id"]
    assert response.json()["trace_id"]
    spans = exporter.get_finished_spans()
    root_spans = [span for span in spans if span.name == "jvs.chat"]
    assert len(root_spans) == 1
    assert root_spans[0].attributes["openinference.span.kind"] == "AGENT"


def test_sync_chat_restores_incoming_trace_context():
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    configure_tracing_for_tests(provider)
    trace_id = "0af7651916cd43dd8448eb211c80319c"
    parent_span_id = "b7ad6b7169203331"

    with patch("app.api.routes.get_agent", return_value=FakeAgent()):
        with TestClient(app) as client:
            response = client.post(
                "/api/v1/chat",
                json={"message": "查询设备状态"},
                headers={"traceparent": f"00-{trace_id}-{parent_span_id}-01"},
            )

    spans = exporter.get_finished_spans()
    http_span = next(
        span
        for span in spans
        if span.attributes.get("http.request.method") == "POST"
        and span.attributes.get("url.path") == "/api/v1/chat"
    )
    root_span = next(span for span in spans if span.name == "jvs.chat")
    assert response.json()["trace_id"] == trace_id
    assert http_span.parent.span_id == int(parent_span_id, 16)
    assert root_span.parent.span_id == http_span.context.span_id


def test_stream_chat_records_http_and_agent_span_in_same_trace():
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    configure_tracing_for_tests(provider)

    with patch("app.api.routes.get_agent", return_value=FakeStreamAgent()):
        with TestClient(app) as client:
            response = client.post(
                "/api/v1/chat/stream",
                json={"message": "查询设备状态"},
            )

    assert response.status_code == 200
    spans = exporter.get_finished_spans()
    http_span = next(
        span
        for span in spans
        if span.attributes.get("http.request.method") == "POST"
        and span.attributes.get("url.path") == "/api/v1/chat/stream"
    )
    agent_span = next(span for span in spans if span.name == "jvs.chat.stream")

    assert agent_span.context.trace_id == http_span.context.trace_id
    assert agent_span.parent.span_id == http_span.context.span_id


def test_stream_chat_http_span_continues_traceparent_and_parents_agent_span():
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    configure_tracing_for_tests(provider)
    trace_id = "0af7651916cd43dd8448eb211c80319c"
    parent_span_id = "b7ad6b7169203331"

    with patch("app.api.routes.get_agent", return_value=FakeStreamAgent()):
        with TestClient(app) as client:
            response = client.post(
                "/api/v1/chat/stream",
                json={"message": "查询设备状态"},
                headers={"traceparent": f"00-{trace_id}-{parent_span_id}-01"},
            )

    assert response.status_code == 200
    spans = exporter.get_finished_spans()
    http_span = next(
        span
        for span in spans
        if span.attributes.get("http.request.method") == "POST"
        and span.attributes.get("url.path") == "/api/v1/chat/stream"
    )
    agent_span = next(span for span in spans if span.name == "jvs.chat.stream")

    assert format(http_span.context.trace_id, "032x") == trace_id
    assert http_span.parent.span_id == int(parent_span_id, 16)
    assert agent_span.context.trace_id == http_span.context.trace_id
    assert agent_span.parent.span_id == http_span.context.span_id


def test_health_endpoint_is_not_exported():
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    configure_tracing_for_tests(provider)

    with TestClient(app) as client:
        response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert not [span for span in exporter.get_finished_spans() if "health" in span.name]


def test_version_endpoint_returns_configured_commit(monkeypatch):
    monkeypatch.setattr(settings, "git_commit", "abc1234")

    with TestClient(app) as client:
        response = client.get("/api/v1/version")

    assert response.status_code == 200
    assert response.json() == {"version": "abc1234"}
