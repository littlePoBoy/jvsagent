"""访问密码与登录会话测试。"""

from __future__ import annotations

import time

import pytest
from fastapi.testclient import TestClient

from app import auth
from app.config import settings
from app.main import app
from app.messages.callback import MessageStore


@pytest.fixture(autouse=True)
def reset_login_attempts():
    auth._login_attempts.clear()
    yield
    auth._login_attempts.clear()


def _alarm_payload() -> dict:
    return {
        "messageType": "device_alarm_message",
        "alarmTime": "2026-12-09T18:00:00+08:00",
        "alarmUUID": "auth-test-alarm",
        "messageData": {
            "deviceSn": "camera-auth",
            "deviceName": "鉴权测试",
            "channelId": 0,
            "alarmType": "test_alarm",
            "alarmStatus": "start",
        },
    }


def test_api_requires_login_when_password_is_configured(
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.setattr(settings, "access_password", "secret")

    with TestClient(app) as client:
        assert client.get("/health").status_code == 200
        assert client.get("/api/v1/conversations").status_code == 401
        status = client.get("/api/v1/auth/status")
        assert status.status_code == 200
        assert status.json() == {"authenticated": False, "enabled": True}


def test_login_sets_httponly_cookie_and_unlocks_api(
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.setattr(settings, "access_password", "secret")

    with TestClient(app) as client:
        response = client.post("/api/v1/auth/login", json={"password": "secret"})

        assert response.status_code == 200
        assert response.json() == {"authenticated": True}
        assert "jvs_session" in client.cookies
        set_cookie = response.headers["set-cookie"].lower()
        assert "httponly" in set_cookie
        assert "samesite=lax" in set_cookie
        assert "path=/" in set_cookie

        assert client.get("/api/v1/conversations").status_code == 200
        assert client.post("/api/v1/auth/logout").status_code == 200
        assert client.get("/api/v1/conversations").status_code == 401


def test_wrong_password_is_rejected(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(settings, "access_password", "secret")

    with TestClient(app) as client:
        response = client.post("/api/v1/auth/login", json={"password": "wrong"})

    assert response.status_code == 401
    assert response.json()["detail"] == "密码错误"


def test_login_is_rate_limited(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(settings, "access_password", "secret")
    monkeypatch.setattr(settings, "login_max_attempts", 2)

    with TestClient(app) as client:
        assert client.post("/api/v1/auth/login", json={"password": "wrong"}).status_code == 401
        assert client.post("/api/v1/auth/login", json={"password": "wrong"}).status_code == 401
        blocked = client.post("/api/v1/auth/login", json={"password": "wrong"})

    assert blocked.status_code == 429
    assert blocked.json()["detail"] == "尝试次数过多，请稍后再试"


def test_platform_callback_stays_public(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
):
    monkeypatch.setattr(settings, "access_password", "secret")
    store = MessageStore(tmp_path / "messages.db")
    monkeypatch.setattr("app.api.messages.message_store", store)

    with TestClient(app) as client:
        response = client.post("/api/v1/messages/callback", json=_alarm_payload())

    assert response.status_code == 200
    assert response.json() == {"code": 1000, "msg": "OK", "data": {}}
    assert store.count_messages("test_alarm") == 1


def test_auth_is_disabled_without_access_password():
    with TestClient(app) as client:
        status = client.get("/api/v1/auth/status")
        assert status.json() == {"authenticated": True, "enabled": False}
        assert client.get("/api/v1/conversations").status_code == 200


def test_session_token_rejects_tampering_and_expiry(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(settings, "access_password", "secret")
    monkeypatch.setattr(settings, "session_ttl_seconds", 60)

    token = auth._create_session_token()
    assert auth._session_token_valid(token) is True
    assert auth._session_token_valid(token + "0") is False
    assert auth._session_token_valid(auth._create_session_token(now=time.time() - 120)) is False
