"""Agent 图流式模型调用测试。"""

from collections.abc import AsyncIterator

import pytest
from langchain_core.messages import AIMessageChunk

from app.agent.graph import (
    DoubaoChatOpenAI,
    extract_chunk_content,
    stream_llm_response,
)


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
