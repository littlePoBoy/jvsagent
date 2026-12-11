"""Agent 图流式模型调用测试。"""

from collections.abc import AsyncIterator
from types import SimpleNamespace

import pytest
from langchain_core.messages import AIMessageChunk
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.trace import StatusCode

from app.agent.graph import (
    DoubaoChatOpenAI,
    extract_chunk_content,
    stream_llm_response,
    trace_sensitive_tool_call,
)
from app.config import settings
from app.observability.tracing import configure_tracing_for_tests


class FakeStreamingLLM:
    """返回多个文本片段的模型替身。"""

    async def astream(self, _messages: list[object]) -> AsyncIterator[AIMessageChunk]:
        yield AIMessageChunk(content="第一段")
        yield AIMessageChunk(content="第二段")


class FakeToolCallingLLM:
    """返回分片工具调用的模型替身。"""

    async def astream(self, _messages: list[object]) -> AsyncIterator[AIMessageChunk]:
        yield AIMessageChunk(
            content="",
            tool_call_chunks=[
                {
                    "name": "get_device_info",
                    "args": '{"device_id":',
                    "id": "call-1",
                    "index": 0,
                }
            ],
        )
        yield AIMessageChunk(
            content="",
            tool_call_chunks=[
                {
                    "name": None,
                    "args": '"camera-001"}',
                    "id": None,
                    "index": 0,
                }
            ],
        )


@pytest.mark.asyncio
async def test_stream_llm_response_accumulates_chunks():
    response = await stream_llm_response(FakeStreamingLLM(), [])

    assert response.content == "第一段第二段"


@pytest.mark.asyncio
async def test_stream_llm_response_accumulates_tool_call_chunks():
    response = await stream_llm_response(FakeToolCallingLLM(), [])

    assert response.tool_calls == [
        {
            "name": "get_device_info",
            "args": {"device_id": "camera-001"},
            "id": "call-1",
            "type": "tool_call",
        }
    ]


def test_extract_chunk_content_reads_reasoning_content():
    chunk = AIMessageChunk(
        content="最终回答",
        additional_kwargs={"reasoning_content": "先分析问题"},
    )

    assert extract_chunk_content(chunk) == ("最终回答", "先分析问题")


def test_extract_chunk_content_reads_reasoning_content_block():
    chunk = AIMessageChunk(
        content=[
            {"type": "reasoning", "text": "先分析"},
            {"type": "text", "text": "最终回答"},
        ]
    )

    assert extract_chunk_content(chunk) == ("最终回答", "先分析")


def test_doubao_model_preserves_reasoning_content():
    llm = DoubaoChatOpenAI(api_key="test", model="test")
    generation = llm._convert_chunk_to_generation_chunk(
        {
            "choices": [
                {
                    "delta": {"reasoning_content": "先思考"},
                }
            ]
        },
        AIMessageChunk,
        {},
    )

    assert generation is not None
    assert generation.message.additional_kwargs["reasoning_content"] == "先思考"


def test_doubao_model_accepts_empty_finish_delta():
    llm = DoubaoChatOpenAI(api_key="test", model="test")

    generation = llm._convert_chunk_to_generation_chunk(
        {"choices": [{"delta": None, "finish_reason": "stop"}]},
        AIMessageChunk,
        {},
    )

    assert generation is None


@pytest.mark.asyncio
async def test_agent_node_injects_date_only_system_prompt(monkeypatch):
    import re

    from langchain_core.messages import HumanMessage
    from langchain_core.tools import tool

    import app.agent.graph as graph_module

    class RecordingLLM:
        def __init__(self):
            self.messages = None

        def bind_tools(self, _tools):
            return self

        async def astream(self, messages, **_kwargs):
            self.messages = messages
            yield AIMessageChunk(content="完成")

    @tool
    def search_knowledge_base(query: str) -> str:
        """测试检索工具。"""
        return query

    recording_llm = RecordingLLM()
    monkeypatch.setattr(graph_module, "create_llm", lambda: recording_llm)
    monkeypatch.setattr(graph_module, "all_tools", lambda: [])
    monkeypatch.setattr(graph_module, "get_retriever_tool", lambda: search_knowledge_base)

    graph = graph_module.build_graph()
    await graph.ainvoke(
        {
            "messages": [HumanMessage(content="播放昨晚18:00-18:10的视频")],
            "conversation_id": "test",
            "device_context": {},
        },
        config={"configurable": {"thread_id": "date-prompt-test"}},
    )

    system_prompt = recording_llm.messages[0].content
    assert system_prompt.startswith(graph_module.SYSTEM_PROMPT)
    assert re.search(r"当前日期：\d{4}-\d{2}-\d{2}$", system_prompt)
    assert not re.search(r"\d{2}:\d{2}", system_prompt)


def test_sensitive_tool_span_marks_success():
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    configure_tracing_for_tests(provider)
    request = SimpleNamespace(
        tool_call={
            "name": "reboot_device",
            "args": {"device_sn": "camera-001"},
            "id": "call-1",
        }
    )

    result = trace_sensitive_tool_call(request, lambda _request: "完成")

    assert result == "完成"
    span = exporter.get_finished_spans()[0]
    assert span.name == "tool.reboot_device"
    assert span.status.status_code == StatusCode.OK


def test_sensitive_tool_span_includes_run_context():
    from app.agent.graph import _start_tool_span
    from app.observability.context import RunContext, bind_run_context

    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    configure_tracing_for_tests(provider)
    context = RunContext(
        run_id="run-1",
        conversation_id="conversation-1",
        thread_id="thread-1",
    )

    with bind_run_context(context):
        span = _start_tool_span(
            {"name": "reboot_device", "args": {"device_sn": "camera-001"}, "id": "call-1"}
        )
        span.end()

    exported = exporter.get_finished_spans()[0]
    assert exported.attributes["session.id"] == "conversation-1"
    assert exported.attributes["jvs.agent.run_id"] == "run-1"


def test_graph_decision_node_is_not_named_agent(monkeypatch: pytest.MonkeyPatch):
    from app.agent.graph import build_graph

    monkeypatch.setattr(settings, "doubao_api_key", "test-key")
    graph = build_graph()
    node_names = set(graph.get_graph().nodes)

    assert "decide_next_step" in node_names
    assert "agent" not in node_names
