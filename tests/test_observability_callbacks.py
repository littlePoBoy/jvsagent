"""LangChain OpenInference Span 补充属性测试。"""

from __future__ import annotations

import pytest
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
    JVS_ERROR_CODE,
    JVS_MODEL_PROVIDER,
    JVS_RUN_ID,
    JVS_USAGE_AVAILABLE,
    LLM_TOKEN_COUNT_TOTAL,
    SESSION_ID,
    TOOL_PARAMETERS,
)
from app.observability.callbacks import ObservabilityCallbackHandler
from app.observability.context import RunContext, bind_run_context
from app.observability.tracing import (
    configure_tracing_for_tests,
    get_tracer,
    langchain_parent_context,
    use_langchain_parent_span,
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


def test_llm_callback_records_usage_without_cost():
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
    assert span.attributes["jvs.prompt.id"] == "test-prompt"
    assert span.attributes["jvs.prompt.version"] == "2"
    assert span.status.status_code == StatusCode.OK
    assert not any(name.startswith(("llm.cost.", "jvs.cost.")) for name in span.attributes)


def test_llm_callback_records_provider_session_and_run_context():
    handler, exporter = _handler_with_exporter()
    context = RunContext(
        run_id="run-1",
        conversation_id="conversation-1",
        thread_id="thread-1",
        trigger="interactive",
    )

    with bind_run_context(context):
        UsageChatModel().invoke("你好", config={"callbacks": [handler]})

    span = exporter.get_finished_spans()[0]
    assert span.attributes[SESSION_ID] == "conversation-1"
    assert span.attributes[JVS_RUN_ID] == "run-1"
    assert span.attributes[JVS_MODEL_PROVIDER] == settings.model_provider


def test_tool_callback_records_business_error_code():
    handler, exporter = _handler_with_exporter()

    class MilvusError(Exception):
        pass

    MilvusError.__module__ = "pymilvus.exceptions"

    @tool
    def search_knowledge_base(query: str) -> str:
        """搜索知识库。"""
        raise MilvusError("milvus unavailable")

    with pytest.raises(MilvusError):
        search_knowledge_base.invoke({"query": "视频流"}, config={"callbacks": [handler]})

    span = exporter.get_finished_spans()[0]
    assert span.status.status_code == StatusCode.ERROR
    assert span.attributes[JVS_ERROR_CODE] == "KNOWLEDGE_BASE_UNAVAILABLE"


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
        span for span in spans.values() if span.attributes["openinference.span.kind"] == "LLM"
    )
    assert llm_span.parent.span_id == root_context.span_id


def test_nested_llm_span_uses_langchain_tool_span_as_parent():
    handler, exporter = _handler_with_exporter()

    @tool
    def inspect_device_scene(device_sn: str) -> str:
        """抓图并描述画面。"""
        with use_langchain_parent_span():
            UsageChatModel().invoke("描述画面", config={"callbacks": [handler]})
        return "完成"

    inspect_device_scene.invoke(
        {"device_sn": "camera-001"},
        config={
            "callbacks": [handler],
            "metadata": {"session_id": "conversation-1", "run_id": "run-1"},
        },
    )

    spans = {span.name: span for span in exporter.get_finished_spans()}
    llm_span = next(
        span for span in spans.values() if span.attributes.get("openinference.span.kind") == "LLM"
    )
    assert llm_span.parent.span_id == spans["inspect_device_scene"].context.span_id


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
    assert (
        spans["device_api.get_device_details"].parent.span_id
        == spans["get_device_info"].context.span_id
    )


class NoUsageChatModel(BaseChatModel):
    @property
    def _llm_type(self) -> str:
        return "no-usage"

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: object | None = None,
        **kwargs: object,
    ) -> ChatResult:
        return ChatResult(generations=[ChatGeneration(message=AIMessage(content="完成"))])


def test_llm_callback_writes_usage_available_false_without_usage():
    handler, exporter = _handler_with_exporter()

    NoUsageChatModel().invoke("你好", config={"callbacks": [handler]})

    span = exporter.get_finished_spans()[0]
    assert span.attributes[JVS_USAGE_AVAILABLE] is False
