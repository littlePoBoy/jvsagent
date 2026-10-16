"""LangChain OpenInference Span 补充属性测试。"""

from __future__ import annotations

from langchain_core.language_models.fake_chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.tools import tool
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.trace import StatusCode

from app.config import settings
from app.observability.attributes import (
    JVS_COST_TOTAL,
    JVS_USAGE_AVAILABLE,
    LLM_TOKEN_COUNT_TOTAL,
    TOOL_PARAMETERS,
)
from app.observability.callbacks import ObservabilityCallbackHandler
from app.observability.tracing import (
    configure_tracing_for_tests,
    get_tracer,
    langchain_parent_context,
)


class UsageChatModel(BaseChatModel):
    @property
    def _llm_type(self) -> str:
        return "fake"

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: object | None = None,
        **kwargs: object,
    ) -> ChatResult:
        return ChatResult(
            generations=[
                ChatGeneration(
                    message=AIMessage(
                        content="完成",
                        usage_metadata={
                            "input_tokens": 100,
                            "output_tokens": 20,
                            "total_tokens": 120,
                        },
                    )
                )
            ]
        )


def _handler_with_exporter() -> tuple[ObservabilityCallbackHandler, InMemorySpanExporter]:
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    configure_tracing_for_tests(provider)
    return ObservabilityCallbackHandler(), exporter


def test_llm_callback_records_usage_and_estimated_cost(monkeypatch):
    monkeypatch.setattr(settings, "doubao_input_cost_per_million", 1.0)
    monkeypatch.setattr(settings, "doubao_output_cost_per_million", 2.0)
    handler, exporter = _handler_with_exporter()

    UsageChatModel().invoke(
        "你好",
        config={
            "callbacks": [handler],
            "metadata": {"prompt_id": "test-prompt", "prompt_version": "2"},
        },
    )

    span = exporter.get_finished_spans()[0]
    assert span.attributes[LLM_TOKEN_COUNT_TOTAL] == 120
    assert span.attributes[JVS_USAGE_AVAILABLE] is True
    assert span.attributes[JVS_COST_TOTAL] == 0.00014
    assert span.attributes["jvs.prompt.id"] == "test-prompt"
    assert span.attributes["jvs.prompt.version"] == "2"
    assert span.status.status_code == StatusCode.OK


def test_tool_callback_redacts_input_and_output():
    handler, exporter = _handler_with_exporter()

    @tool
    def video_player(play_url: str) -> str:
        """播放视频。"""
        return "token=secret"

    video_player.invoke(
        {"play_url": "https://video.example.com/play?token=signed&channel=1"},
        config={"callbacks": [handler]},
    )

    span = exporter.get_finished_spans()[0]
    assert "signed" not in span.attributes[TOOL_PARAMETERS]
    assert "secret" not in span.attributes["output.value"]
    assert span.status.status_code == StatusCode.OK


def test_callback_spans_are_children_of_current_agent_span():
    handler, exporter = _handler_with_exporter()
    tracer = get_tracer("tests")

    with tracer.start_as_current_span("jvs.chat") as root:
        UsageChatModel().invoke("你好", config={"callbacks": [handler]})
        root_context = root.get_span_context()

    spans = {span.name: span for span in exporter.get_finished_spans()}
    llm_span = next(
        span
        for span in spans.values()
        if span.attributes["openinference.span.kind"] == "LLM"
    )
    assert llm_span.parent.span_id == root_context.span_id


def test_nested_api_span_uses_langchain_tool_span_as_parent():
    handler, exporter = _handler_with_exporter()
    tracer = get_tracer("tests")

    @tool
    def get_device_info(device_sn: str) -> str:
        """查询设备。"""
        with tracer.start_as_current_span(
            "device_api.get_device_details",
            context=langchain_parent_context(),
        ):
            pass
        return "完成"

    get_device_info.invoke({"device_sn": "camera-001"}, config={"callbacks": [handler]})

    spans = {span.name: span for span in exporter.get_finished_spans()}
    assert spans["device_api.get_device_details"].parent.span_id == spans[
        "get_device_info"
    ].context.span_id
