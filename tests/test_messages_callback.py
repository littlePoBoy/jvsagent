"""慧视云消息回调接口测试。"""

import sqlite3

from fastapi.testclient import TestClient

from app.main import app
from app.messages.callback import MessageStore


def _alarm_payload() -> dict:
    return {
        "messageType": "device_alarm_message",
        "alarmTime": "2026-10-19T10:30:00+08:00",
        "alarmUUID": "alarm-001",
        "messageData": {
            "deviceSn": "camera-001",
            "deviceName": "大厅摄像头",
            "channelId": 0,
            "channelName": "通道0",
            "alarmType": "cover_alarm",
            "alarmTypeName": "视频遮挡",
            "alarmStatus": "start",
            "filePath": "/tmp/alarm.jpg",
        },
    }


def test_callback_saves_message_and_returns_platform_success(tmp_path, monkeypatch):
    store = MessageStore(tmp_path / "messages.db")
    monkeypatch.setattr("app.api.messages.message_store", store)

    with TestClient(app) as client:
        response = client.post(
            "/api/v1/messages/callback",
            json=_alarm_payload(),
        )

    assert response.status_code == 200
    assert response.json() == {"code": 1000, "msg": "OK", "data": {}}

    with sqlite3.connect(store.database_path) as connection:
        row = connection.execute(
            """
            SELECT message_type, alarm_time, device_sn, alarm_type, alarm_status
            FROM device_messages
            """
        ).fetchone()

    assert row == (
        "device_alarm_message",
        "2026-10-19T10:30:00+08:00",
        "camera-001",
        "cover_alarm",
        "start",
    )


def test_callback_stores_each_platform_request(tmp_path, monkeypatch):
    store = MessageStore(tmp_path / "messages.db")
    monkeypatch.setattr("app.api.messages.message_store", store)

    with TestClient(app) as client:
        first = client.post("/api/v1/messages/callback", json=_alarm_payload())
        second = client.post("/api/v1/messages/callback", json=_alarm_payload())

    assert first.json()["code"] == 1000
    assert second.json()["code"] == 1000
    with sqlite3.connect(store.database_path) as connection:
        count = connection.execute("SELECT COUNT(*) FROM device_messages").fetchone()[0]
    assert count == 2


def test_callback_keeps_start_and_stop_as_separate_messages(tmp_path, monkeypatch):
    store = MessageStore(tmp_path / "messages.db")
    monkeypatch.setattr("app.api.messages.message_store", store)

    start = _alarm_payload()
    stop = _alarm_payload()
    stop["messageData"]["alarmStatus"] = "stop"

    with TestClient(app) as client:
        client.post("/api/v1/messages/callback", json=start)
        client.post("/api/v1/messages/callback", json=stop)

    with sqlite3.connect(store.database_path) as connection:
        count = connection.execute("SELECT COUNT(*) FROM device_messages").fetchone()[0]
    assert count == 2


def test_callback_rejects_missing_required_fields(tmp_path, monkeypatch):
    store = MessageStore(tmp_path / "messages.db")
    monkeypatch.setattr("app.api.messages.message_store", store)

    with TestClient(app) as client:
        response = client.post(
            "/api/v1/messages/callback",
            json={"messageType": "device_logout_message"},
        )

    assert response.status_code == 200
    assert response.json()["code"] == 9999
    with sqlite3.connect(store.database_path) as connection:
        count = connection.execute("SELECT COUNT(*) FROM device_messages").fetchone()[0]
    assert count == 0


def test_callback_recreates_database_if_deleted(tmp_path, monkeypatch):
    store = MessageStore(tmp_path / "messages.db")
    monkeypatch.setattr("app.api.messages.message_store", store)

    with TestClient(app) as client:
        first = client.post("/api/v1/messages/callback", json=_alarm_payload())
        store.database_path.unlink()
        second = client.post("/api/v1/messages/callback", json=_alarm_payload())

    assert first.json()["code"] == 1000
    assert second.json()["code"] == 1000
    with sqlite3.connect(store.database_path) as connection:
        count = connection.execute("SELECT COUNT(*) FROM device_messages").fetchone()[0]
    assert count == 1
