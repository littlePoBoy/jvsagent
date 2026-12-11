"""聊天 SSE 流接口测试。"""

import json
from collections.abc import AsyncIterator
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage, AIMessageChunk, ToolMessage

from app.main import app
from app.memory.conversation import Conversation, ConversationStore, conversation_store


class FakeStreamingAgent:
    """提供固定 LangGraph 流事件的测试替身。"""

    async def astream(self, *_args, **_kwargs) -> AsyncIterator[tuple[str, object]]:
        yield (
            "messages",
            (
                AIMessageChunk(content="正在"),
                {"langgraph_node": "decide_next_step"},
            ),
        )
        yield (
            "updates",
            {
                "decide_next_step": {
                    "messages": [
                        AIMessage(
                            content="",
                            tool_calls=[
                                {
                                    "name": "inspect_device_scene",
                                    "args": {"device_id": "camera-001"},
                                    "id": "call-1",
                                }
                            ],
                        )
                    ]
                }
            },
        )
        yield (
            "updates",
            {
                "tools": {
                    "messages": [
                        ToolMessage(
                            content="画面中是一条空旷的走廊。",
                            tool_call_id="call-1",
                            name="inspect_device_scene",
                            artifact={
                                "device_sn": "camera-001",
                                "image_url": "https://snapshot.example.com/camera-001",
                            },
                        )
                    ]
                }
            },
        )
        yield (
            "messages",
            (
                AIMessageChunk(content="完成"),
                {"langgraph_node": "decide_next_step"},
            ),
        )


class FailingStreamingAgent:
    """在工具开始后抛出异常的测试替身。"""

    async def astream(self, *_args, **_kwargs) -> AsyncIterator[tuple[str, object]]:
        yield (
            "updates",
            {
                "decide_next_step": {
                    "messages": [
                        AIMessage(
                            content="",
                            tool_calls=[
                                {
                                    "name": "get_device_info",
                                    "args": {"device_id": "camera-001"},
                                    "id": "call-1",
                                }
                            ],
                        )
                    ]
                }
            },
        )
        raise RuntimeError("device platform unavailable")


class DisconnectableStreamingAgent:
    """可验证断连时上游生成器被关闭的测试替身。"""

    def __init__(self):
        self.closed = False

    async def astream(self, *_args, **_kwargs) -> AsyncIterator[tuple[str, object]]:
        try:
            yield (
                "messages",
                (
                    AIMessageChunk(content="正在"),
                    {"langgraph_node": "decide_next_step"},
                ),
            )
        finally:
            self.closed = True


TRACE_FIELDS = ("run_id", "trace_id", "span_id", "tool_span_id", "duration_ms")


def parse_raw_sse_events(body: str) -> list[tuple[str, dict]]:
    """将 SSE 响应体解析为事件与 JSON 数据。"""
    events = []
    for frame in body.strip().split("\n\n"):
        event_line, data_line = frame.split("\n")
        event_name = event_line.removeprefix("event: ")
        data = json.loads(data_line.removeprefix("data: "))
        events.append((event_name, data))
    return events


def parse_sse_events(body: str) -> list[tuple[str, dict]]:
    events = []
    for event_name, data in parse_raw_sse_events(body):
        for key in TRACE_FIELDS:
            data.pop(key, None)
        events.append((event_name, data))
    return events


class TestChatStream:
    def test_streams_text_snapshot_and_tool_lifecycle(self):
        old_store = conversation_store._conversations
        conversation_store._conversations = ConversationStore()._conversations
        conversation_store._conversations["test"] = Conversation("test")
        try:
            with patch("app.api.routes.get_agent", return_value=FakeStreamingAgent()):
                with TestClient(app) as client:
                    response = client.post(
                        "/api/v1/chat/stream",
                        json={"message": "查询设备状态", "conversation_id": "test"},
                    )

            assert response.status_code == 200
            assert response.headers["content-type"].startswith("text/event-stream")
            assert response.headers["x-run-id"]
            raw_events = parse_raw_sse_events(response.text)
            done_data = raw_events[-1][1]
            assert done_data["run_id"] == response.headers["x-run-id"]
            assert done_data["duration_ms"] >= 0
            assert parse_sse_events(response.text) == [
                ("text", {"conversation_id": "test", "content": "正在"}),
                (
                    "tool_start",
                    {
                        "conversation_id": "test",
                        "tool_name": "inspect_device_scene",
                        "tool_call_id": "call-1",
                    },
                ),
                (
                    "snapshot",
                    {
                        "conversation_id": "test",
                        "tool_name": "inspect_device_scene",
                        "tool_call_id": "call-1",
                        "device_sn": "camera-001",
                        "image_url": "https://snapshot.example.com/camera-001",
                    },
                ),
                (
                    "tool_complete",
                    {
                        "conversation_id": "test",
                        "tool_name": "inspect_device_scene",
                        "tool_call_id": "call-1",
                        "content": "画面中是一条空旷的走廊。",
                    },
                ),
                ("text", {"conversation_id": "test", "content": "完成"}),
                (
                    "done",
                    {
                        "conversation_id": "test",
                        "reply": "正在完成",
                        "tool_calls": ["inspect_device_scene"],
                    },
                ),
            ]
            assert conversation_store.get_history("test")[-1]["content"] == "正在完成"
        finally:
            conversation_store._conversations = old_store

    def test_disconnect_saves_cancellation_and_closes_upstream_stream(self):
        old_store = conversation_store._conversations
        conversation_store._conversations = ConversationStore()._conversations
        conversation_store._conversations["test"] = Conversation("test")
        agent = DisconnectableStreamingAgent()
        try:
            with (
                patch("app.api.routes.get_agent", return_value=agent),
                patch(
                    "app.api.routes.Request.is_disconnected",
                    new=AsyncMock(return_value=True),
                ),
                TestClient(app) as client,
            ):
                response = client.post(
                    "/api/v1/chat/stream",
                    json={"message": "查询设备状态", "conversation_id": "test"},
                )

            assert response.text == ""
            assert agent.closed is True
            assert conversation_store.get_history("test")[-1]["content"] == "请求已取消"
        finally:
            conversation_store._conversations = old_store

    def test_sends_error_and_does_not_save_incomplete_reply(self):
        old_store = conversation_store._conversations
        conversation_store._conversations = ConversationStore()._conversations
        conversation_store._conversations["test"] = Conversation("test")
        try:
            with patch("app.api.routes.get_agent", return_value=FailingStreamingAgent()):
                with TestClient(app) as client:
                    response = client.post(
                        "/api/v1/chat/stream",
                        json={"message": "查询设备状态", "conversation_id": "test"},
                    )

            assert parse_sse_events(response.text)[-2:] == [
                (
                    "tool_error",
                    {
                        "conversation_id": "test",
                        "tool_name": "get_device_info",
                        "tool_call_id": "call-1",
                        "error": "工具调用失败",
                    },
                ),
                (
                    "error",
                    {
                        "conversation_id": "test",
                        "error": "Agent 执行失败，请稍后重试",
                    },
                ),
            ]
            assert len(conversation_store.get_history("test")) == 1
        finally:
            conversation_store._conversations = old_store
