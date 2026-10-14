"""聊天接口 Trace 关联测试。"""

from unittest.mock import patch

from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from app.main import app
from app.observability.tracing import configure_tracing_for_tests


class FakeAgent:
    async def ainvoke(self, _state, config=None):
        return {"messages": [AIMessage(content="设备状态正常。")]}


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

    root_span = next(span for span in exporter.get_finished_spans() if span.name == "jvs.chat")
    assert response.json()["trace_id"] == trace_id
    assert root_span.parent.span_id == int(parent_span_id, 16)
