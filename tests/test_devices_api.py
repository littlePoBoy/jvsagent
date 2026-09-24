"""设备查询接口测试。"""

from unittest.mock import patch

from fastapi.testclient import TestClient

from app.main import app


class TestDevicesApi:
    @patch("app.api.routes.cloudsee_api_request")
    def test_list_devices(self, mock_request):
        mock_request.return_value = {
            "code": 1000,
            "data": {
                "page": {"total": 1, "curPage": 2},
                "items": [{"deviceSn": "camera-001", "deviceName": "大厅摄像头"}],
            },
        }

        with TestClient(app) as client:
            response = client.get(
                "/api/v1/devices",
                params={"page_start": 2, "page_size": 20},
            )

        assert response.status_code == 200
        assert response.json() == {
            "total": 1,
            "page": 2,
            "items": [{"deviceSn": "camera-001", "deviceName": "大厅摄像头"}],
        }
        mock_request.assert_called_once_with(
            "/v1/api/device/get_list",
            json={"pageStart": 2, "pageSize": 20},
        )

    @patch("app.api.routes.cloudsee_api_request")
    def test_get_device_details(self, mock_request):
        mock_request.return_value = {
            "code": 1000,
            "data": {"deviceSn": "camera-001", "deviceState": 1},
        }

        with TestClient(app) as client:
            response = client.get("/api/v1/devices/camera-001")

        assert response.status_code == 200
        assert response.json() == {
            "data": {"deviceSn": "camera-001", "deviceState": 1},
        }
        mock_request.assert_called_once_with(
            "/v1/api/device/get_device_details",
            json={"deviceSn": "camera-001"},
        )

    @patch("app.api.routes.cloudsee_api_request")
    def test_upstream_error_returns_bad_gateway(self, mock_request):
        mock_request.return_value = {"error": "无法连接慧视云平台"}

        with TestClient(app) as client:
            response = client.get("/api/v1/devices")

        assert response.status_code == 502
        assert response.json()["detail"] == "无法连接慧视云平台"
