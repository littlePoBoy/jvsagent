"""设备离线消息 SSE 事件测试。"""

from __future__ import annotations

from pathlib import Path
from unittest.mock import Mock

from fastapi.testclient import TestClient

from app.api.messages import (
    is_device_offline_message,
    is_device_online_message,
    message_events,
)
from app.main import app
from app.messages.callback import MessageStore
from app.messages.events import MessageEventBroker


class FakeRequest:
    async def is_disconnected(self) -> bool:
        return False


def _message(**overrides):
    message = {
        "id": "message-1",
        "event_id": "event-1",
        "message_type": "device_alarm_message",
        "alarm_time": "2026-10-26T10:00:00+08:00",
        "device_sn": "camera-1",
        "device_name": "大厅摄像头",
        "channel_id": "1",
        "alarm_type": "offline",
        "alarm_status": "start",
        "message_data": {"alarmType": "offline"},
        "received_at": "2026-10-26T10:00:01+08:00",
    }
    message.update(overrides)
    return message


def test_device_message_classification_only_uses_message_type():
    assert is_device_offline_message(
        _message(message_type="device_logout_message", alarm_type="")
    )
    assert not is_device_offline_message(
        _message(message_type="device_alarm_message", alarm_type="offline")
    )
    assert is_device_online_message(
        _message(message_type="device_login_message", alarm_type="")
    )
    assert not is_device_online_message(
        _message(message_type="device_alarm_message", alarm_type="online")
    )


async def test_message_events_streams_device_offline_event(monkeypatch):
    broker = MessageEventBroker()
    monkeypatch.setattr("app.api.messages.message_event_broker", broker)

    response = await message_events(FakeRequest())
    iterator = response.body_iterator

    assert await anext(iterator) == "retry: 5000\n\n"
    broker.publish(
        {
            "event": "device_offline",
            "data": _message(message_type="device_logout_message"),
        }
    )

    frame = await anext(iterator)
    assert frame.startswith("id: event-1\nevent: device_offline\ndata: ")
    assert '"device_sn":"camera-1"' in frame

    await iterator.aclose()


def test_callback_publishes_offline_and_online_messages(
    tmp_path: Path,
    monkeypatch,
):
    store = MessageStore(tmp_path / "messages.db")
    publish = Mock()
    monkeypatch.setattr("app.api.messages.message_store", store)
    monkeypatch.setattr("app.api.messages.message_event_broker.publish", publish)

    with TestClient(app) as client:
        offline_response = client.post(
            "/api/v1/messages/callback",
            json={
                "messageType": "device_logout_message",
                "alarmTime": "2026-10-26T10:00:00+08:00",
                "alarmUUID": "event-1",
                "messageData": {
                    "deviceSn": "camera-1",
                    "alarmStatus": "start",
                },
            },
        )
        online_response = client.post(
            "/api/v1/messages/callback",
            json={
                "messageType": "device_login_message",
                "alarmTime": "2026-10-26T10:01:00+08:00",
                "alarmUUID": "event-2",
                "messageData": {
                    "deviceSn": "camera-2",
                    "alarmStatus": "start",
                },
            },
        )
        motion_response = client.post(
            "/api/v1/messages/callback",
            json={
                "messageType": "device_alarm_message",
                "alarmTime": "2026-10-26T10:02:00+08:00",
                "alarmUUID": "event-3",
                "messageData": {
                    "deviceSn": "camera-3",
                    "alarmType": "offline",
                    "alarmStatus": "start",
                },
            },
        )

    assert offline_response.json()["code"] == 1000
    assert online_response.json()["code"] == 1000
    assert motion_response.json()["code"] == 1000
    assert publish.call_count == 2
    events = [call.args[0] for call in publish.call_args_list]
    assert [event["event"] for event in events] == [
        "device_offline",
        "device_online",
    ]
    assert [event["data"]["event_id"] for event in events] == [
        "event-1",
        "event-2",
    ]
