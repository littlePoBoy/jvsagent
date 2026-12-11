import json
from collections.abc import AsyncIterator
from unittest.mock import patch

from fastapi.testclient import TestClient
from langchain_core.messages import AIMessageChunk, ToolMessage
from langgraph.types import Command, Interrupt
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.trace import StatusCode

from app.agent.approvals import approval_store
from app.main import app
from app.memory.conversation import Conversation, conversation_store
from app.observability.tracing import configure_tracing_for_tests


class ApprovalStreamAgent:
    """模拟工具 interrupt 与恢复执行的 Agent。"""

    async def astream(self, input, **_kwargs) -> AsyncIterator[tuple[str, object]]:
        if isinstance(input, Command):
            yield (
                "updates",
                {
                    "tools": {
                        "messages": [
                            ToolMessage(
                                content="设备 camera-001 的重启指令已下发。",
                                tool_call_id="call-reboot",
                                name="reboot_device",
                            )
                        ]
                    }
                },
            )
            yield (
                "messages",
                (
                    AIMessageChunk(content="已下发"),
                    {"langgraph_node": "decide_next_step"},
                ),
            )
            return

        yield (
            "updates",
            {
                "__interrupt__": (
                    Interrupt(
                        value={
                            "action": "device_reboot",
                            "tool_name": "reboot_device",
                            "tool_call_id": "call-reboot",
                            "device_sn": "camera-001",
                            "risk_level": "high",
                            "summary": "重启设备",
                        },
                        id="approval-api",
                    ),
                )
            },
        )


def parse_sse_events(text: str) -> list[tuple[str, dict]]:
    events = []
    for frame in text.split("\n\n"):
        lines = frame.splitlines()
        event = next((line[7:] for line in lines if line.startswith("event: ")), None)
        data = next((line[6:] for line in lines if line.startswith("data: ")), None)
        if event and data:
            payload = json.loads(data)
            for key in ("run_id", "trace_id", "span_id", "tool_span_id", "duration_ms"):
                payload.pop(key, None)
            events.append((event, payload))
    return events


def test_chat_stream_emits_approval_and_resume_decision():
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    configure_tracing_for_tests(provider)
    approval_store.clear()
    conversation_store._conversations["conversation-reboot"] = Conversation("conversation-reboot")
    try:
        with patch("app.api.routes.get_agent", return_value=ApprovalStreamAgent()):
            with TestClient(app) as client:
                initial = client.post(
                    "/api/v1/chat/stream",
                    json={
                        "message": "重启 camera-001",
                        "conversation_id": "conversation-reboot",
                    },
                )

                initial_events = parse_sse_events(initial.text)
                assert initial_events[0][0] == "approval_required"
                approval_id = initial_events[0][1]["approval_id"]
                assert approval_id != "approval-api"
                assert initial_events[0][1]["device_sn"] == "camera-001"
                assert approval_store.get(str(approval_id)).status == "pending"

                decision = client.post(
                    f"/api/v1/approvals/{approval_id}/decision",
                    json={"decision": "approve", "device_sn": "camera-001"},
                )

                decision_events = parse_sse_events(decision.text)
                assert (
                    "tool_complete",
                    {
                        "conversation_id": "conversation-reboot",
                        "tool_name": "reboot_device",
                        "tool_call_id": "call-reboot",
                        "content": "设备 camera-001 的重启指令已下发。",
                    },
                ) in decision_events
                assert decision_events[-1][0] == "done"
                assert decision_events[-1][1]["reply"] == "已下发"
                assert approval_store.get(str(approval_id)).status == "completed"

                approval_spans = [
                    span
                    for span in exporter.get_finished_spans()
                    if span.attributes.get("jvs.approval.id") == approval_id
                ]
                assert any(
                    span.name == "jvs.approval.required"
                    and span.attributes.get("openinference.span.kind") == "GUARDRAIL"
                    for span in approval_spans
                )
                assert all(
                    span.attributes.get("session.id") == "conversation-reboot"
                    for span in approval_spans
                )

                duplicate = client.post(
                    f"/api/v1/approvals/{approval_id}/decision",
                    json={"decision": "approve", "device_sn": "camera-001"},
                )
                assert duplicate.status_code == 409

                spans = exporter.get_finished_spans()
                required_span = next(span for span in spans if span.name == "jvs.approval.required")
                decision_spans = [span for span in spans if span.name == "jvs.approval.decision"]
                assert required_span.status.status_code == StatusCode.OK
                assert [span.status.status_code for span in decision_spans] == [
                    StatusCode.OK,
                    StatusCode.ERROR,
                ]
                assert all(
                    span.attributes.get("session.id") == "conversation-reboot"
                    for span in decision_spans
                )
    finally:
        conversation_store._conversations.pop("conversation-reboot", None)
        approval_store.clear()
