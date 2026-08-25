"""前端开发服务器跨域访问测试。"""

from fastapi.testclient import TestClient

from app.main import app


def test_allows_vite_development_origin():
    with TestClient(app) as client:
        response = client.options(
            "/api/v1/chat/stream",
            headers={
                "Origin": "http://localhost:5173",
                "Access-Control-Request-Method": "POST",
            },
        )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"


def test_allows_preflight_for_conversation_history():
    with TestClient(app) as client:
        response = client.options(
            "/api/v1/conversations/example/history",
            headers={
                "Origin": "http://localhost:5173",
                "Access-Control-Request-Method": "GET",
                "Access-Control-Request-Headers": "Content-Type",
            },
        )

    assert response.status_code == 200
    assert "GET" in response.headers["access-control-allow-methods"]
