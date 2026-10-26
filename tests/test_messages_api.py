"""报警消息存储与查询 API 测试。"""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.main import app
from app.messages.callback import MessageStore


def make_payload(alarm_type: str, alarm_time: str, device_sn: str) -> dict:
    return {
        "messageType": "alarm",
        "alarmTime": alarm_time,
        "messageData": {
            "deviceSn": device_sn,
            "deviceName": f"设备-{device_sn}",
            "channelId": "1",
            "alarmType": alarm_type,
            "alarmStatus": "active",
        },
    }


def test_alarm_messages_are_returned_newest_first(
    tmp_path: Path,
    monkeypatch,
):
    store = MessageStore(tmp_path / "messages.db")
    monkeypatch.setattr("app.api.messages.message_store", store)
    store.save(make_payload("motion", "2026-10-19T09:00:00+08:00", "camera-1"))
    store.save(make_payload("offline", "2026-10-19T10:00:00+08:00", "camera-2"))
    store.save(make_payload("motion", "2026-10-19T11:00:00+08:00", "camera-3"))

    response = TestClient(app).get("/api/v1/messages")

    assert response.status_code == 200
    payload = response.json()
    assert [item["device_sn"] for item in payload["messages"]] == [
        "camera-3",
        "camera-2",
        "camera-1",
    ]
    assert payload["alarm_types"] == ["motion", "offline"]
    assert payload["alarm_type_summary"] == [
        {"alarm_type": "motion", "count": 2},
        {"alarm_type": "offline", "count": 1},
    ]
    assert payload["messages"][0]["alarm_type"] == "motion"
    assert payload["total"] == 3
    assert payload["page"] == 1
    assert payload["page_size"] == 20


def test_alarm_messages_can_be_filtered_by_alarm_type(
    tmp_path: Path,
    monkeypatch,
):
    store = MessageStore(tmp_path / "messages.db")
    monkeypatch.setattr("app.api.messages.message_store", store)
    store.save(make_payload("motion", "2026-10-19T09:00:00+08:00", "camera-1"))
    store.save(make_payload("offline", "2026-10-19T10:00:00+08:00", "camera-2"))

    response = TestClient(app).get(
        "/api/v1/messages",
        params={"alarm_type": "offline"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert [item["alarm_type"] for item in payload["messages"]] == ["offline"]
    assert payload["alarm_types"] == ["motion", "offline"]
    assert payload["total"] == 1


def test_alarm_messages_support_pagination(tmp_path: Path, monkeypatch):
    store = MessageStore(tmp_path / "messages.db")
    monkeypatch.setattr("app.api.messages.message_store", store)
    store.save(make_payload("motion", "2026-10-19T09:00:00+08:00", "camera-1"))
    store.save(make_payload("motion", "2026-10-19T10:00:00+08:00", "camera-2"))
    store.save(make_payload("motion", "2026-10-19T11:00:00+08:00", "camera-3"))

    response = TestClient(app).get(
        "/api/v1/messages",
        params={"page": 2, "page_size": 2},
    )

    assert response.status_code == 200
    payload = response.json()
    assert [item["device_sn"] for item in payload["messages"]] == ["camera-1"]
    assert payload["total"] == 3
    assert payload["page"] == 2
    assert payload["page_size"] == 2


def test_alarm_type_summary_is_not_limited_to_current_page(
    tmp_path: Path,
    monkeypatch,
):
    store = MessageStore(tmp_path / "messages.db")
    monkeypatch.setattr("app.api.messages.message_store", store)
    for index in range(3):
        store.save(
            make_payload(
                "motion",
                f"2026-10-19T0{index}:00:00+08:00",
                f"camera-{index}",
            )
        )
    store.save(make_payload("offline", "2026-10-19T10:00:00+08:00", "camera-3"))

    response = TestClient(app).get(
        "/api/v1/messages",
        params={"page_size": 1},
    )

    assert response.status_code == 200
    payload = response.json()
    assert len(payload["messages"]) == 1
    assert payload["alarm_type_summary"] == [
        {"alarm_type": "motion", "count": 3},
        {"alarm_type": "offline", "count": 1},
    ]


def test_alarm_type_summary_labels_login_and_logout_messages(
    tmp_path: Path,
    monkeypatch,
):
    store = MessageStore(tmp_path / "messages.db")
    monkeypatch.setattr("app.api.messages.message_store", store)

    for index in range(2):
        store.save(
            {
                "messageType": "device_login_message",
                "alarmTime": f"2026-10-26T10:0{index}:00+08:00",
                "messageData": {"deviceSn": f"camera-login-{index}"},
            }
        )
    store.save(
        {
            "messageType": "device_logout_message",
            "alarmTime": "2026-10-26T10:02:00+08:00",
            "messageData": {"deviceSn": "camera-logout"},
        }
    )
    store.save(make_payload("", "2026-10-26T10:03:00+08:00", "camera-other"))

    response = TestClient(app).get("/api/v1/messages")

    assert response.status_code == 200
    summary = {
        item["alarm_type"]: item["count"]
        for item in response.json()["alarm_type_summary"]
    }
    assert summary == {"online": 2, "offline": 1, "": 1}
