from unittest.mock import patch

import pytest
from langchain_core.messages import AIMessage, ToolMessage
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.errors import GraphBubbleUp
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode
from langgraph.types import Command

from app.agent.approvals import approval_store
from app.agent.graph import (
    register_approval_interrupts,
    reject_sensitive_tool_calls,
    route_tool_calls,
    tool_error_message,
    trace_sensitive_tool_call,
    trace_sensitive_tool_call_async,
)
from app.agent.tools.reboot import reboot_device


def build_reboot_graph():
    graph = StateGraph(MessagesState)
    graph.add_node(
        "tools",
        ToolNode(
            [reboot_device],
            handle_tool_errors=tool_error_message,
            wrap_tool_call=trace_sensitive_tool_call,
            awrap_tool_call=trace_sensitive_tool_call_async,
        ),
    )
    graph.add_edge(START, "tools")
    graph.add_edge("tools", END)
    return graph.compile(checkpointer=InMemorySaver())


def test_tool_error_message_handles_regular_errors():
    message = tool_error_message(ValueError("boom"))

    assert "工具执行失败" in message
    assert "ValueError" in message


def test_tool_error_message_reraises_control_flow_errors():
    error = GraphBubbleUp("stop")

    with pytest.raises(GraphBubbleUp):
        tool_error_message(error)


@patch("app.agent.tools.reboot.cloudsee_api_request")
@patch("app.agent.tools.reboot.interrupt", return_value={"approved": False})
def test_reboot_requires_approval_before_external_request(mock_interrupt, mock_request):
    result = reboot_device.run(
        {"device_sn": "camera-001"},
        tool_call_id="call-reboot",
    )

    assert result.content == "用户取消了设备重启，未执行任何操作。"
    mock_interrupt.assert_called_once()
    mock_request.assert_not_called()


@patch("app.agent.tools.reboot.cloudsee_api_request")
@patch("app.agent.tools.reboot.interrupt", return_value={"approved": True})
def test_approved_reboot_calls_cloudsee_once(mock_interrupt, mock_request):
    mock_request.return_value = {"code": 1000, "msg": "OK", "data": {}}

    result = reboot_device.run(
        {"device_sn": "camera-001"},
        tool_call_id="call-reboot",
    )

    assert result.content == "设备 camera-001 的重启指令已下发。"
    mock_request.assert_called_once_with(
        "/v1/api/device/control_reboot",
        json={"deviceSn": "camera-001"},
    )


@patch("app.agent.tools.reboot.cloudsee_api_request")
def test_reboot_rejects_empty_device_sn(mock_request):
    result = reboot_device.run(
        {"device_sn": "  "},
        tool_call_id="call-reboot",
    )

    assert result.content == "错误: 设备序列号不能为空"
    mock_request.assert_not_called()


@patch("app.agent.tools.reboot.cloudsee_api_request")
def test_reboot_maps_device_offline_error(mock_request):
    mock_request.return_value = {"code": 2002, "msg": "device offline"}

    with patch(
        "app.agent.tools.reboot.interrupt",
        return_value={"approved": True},
    ):
        result = reboot_device.run(
            {"device_sn": "camera-001"},
            tool_call_id="call-reboot",
        )

    assert result.content == "设备重启指令下发失败: 设备不在线"


def test_real_tool_node_interrupts_then_resumes_without_duplicate_call():
    approval_store.clear()
    graph = build_reboot_graph()
    config = {"configurable": {"thread_id": "reboot-run"}}
    initial_state = {
        "messages": [
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "name": "reboot_device",
                        "args": {"device_sn": "camera-001"},
                        "id": "call-reboot",
                    }
                ],
            )
        ]
    }

    with patch(
        "app.agent.tools.reboot.cloudsee_api_request",
        return_value={"code": 1000, "msg": "OK", "data": {}},
    ) as mock_request:
        interrupts = []
        for update in graph.stream(
            initial_state,
            config,
            stream_mode="updates",
        ):
            interrupts.extend(update.get("__interrupt__", ()))

        assert len(interrupts) == 1
        mock_request.assert_not_called()

        events = register_approval_interrupts(
            interrupts,
            thread_id="reboot-run",
            conversation_id="conversation-1",
        )
        assert events[0]["approval_id"] != interrupts[0].id
        assert approval_store.get(str(events[0]["approval_id"])).thread_id == "reboot-run"

        updates = list(
            graph.stream(
                Command(resume={"approved": True}),
                config,
                stream_mode="updates",
            )
        )
        mock_request.assert_called_once()

    tool_messages = [
        message
        for update in updates
        for message in update.get("tools", {}).get("messages", [])
        if isinstance(message, ToolMessage)
    ]
    assert len(tool_messages) == 1
    assert "重启指令已下发" in tool_messages[0].content
    approval_store.clear()


@pytest.mark.asyncio
async def test_async_tool_node_propagates_interrupt():
    graph = build_reboot_graph()
    config = {"configurable": {"thread_id": "reboot-async-run"}}
    initial_state = {
        "messages": [
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "name": "reboot_device",
                        "args": {"device_sn": "camera-001"},
                        "id": "call-reboot-async",
                    }
                ],
            )
        ]
    }

    with patch(
        "app.agent.tools.reboot.cloudsee_api_request",
        return_value={"code": 1000, "msg": "OK", "data": {}},
    ) as mock_request:
        interrupts = []
        async for update in graph.astream(
            initial_state,
            config,
            stream_mode="updates",
        ):
            interrupts.extend(update.get("__interrupt__", ()))

        assert len(interrupts) == 1
        mock_request.assert_not_called()


def test_rejects_multiple_sensitive_tool_calls_in_one_batch():
    message = AIMessage(
        content="",
        tool_calls=[
            {
                "name": "reboot_device",
                "args": {"device_sn": "camera-001"},
                "id": "call-1",
            },
            {
                "name": "reboot_device",
                "args": {"device_sn": "camera-002"},
                "id": "call-2",
            },
        ],
    )
    state = {"messages": [message]}

    assert route_tool_calls(state) == "reject_sensitive_batch"
    rejected = reject_sensitive_tool_calls(state)

    assert len(rejected["messages"]) == 2
    assert all(
        "每次只能请求一个敏感操作" in tool_message.content
        for tool_message in rejected["messages"]
    )
