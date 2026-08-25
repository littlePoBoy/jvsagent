"""工具单元测试。"""

from unittest.mock import patch

from app.agent.tools.device import get_device_info, rename_device
from app.agent.tools.encoding import set_video_encoding
from app.agent.tools.patrol import start_patrol
from app.agent.tools.playback import get_playback_url
from app.agent.tools.ptz import control_ptz


class TestPTZTool:
    def test_invalid_direction(self):
        result = control_ptz.invoke({"device_id": "cam-001", "direction": "diagonal"})
        assert "错误" in result

    def test_invalid_speed(self):
        result = control_ptz.invoke({"device_id": "cam-001", "direction": "left", "speed": 15})
        assert "错误" in result

    @patch("app.agent.tools.ptz.device_api_request")
    def test_valid_ptz_control(self, mock_request):
        mock_request.return_value = {"status": "ok"}
        result = control_ptz.invoke({"device_id": "cam-001", "direction": "left", "speed": 5})
        assert "cam-001" in result
        assert "left" in result


class TestEncodingTool:
    def test_invalid_codec(self):
        result = set_video_encoding.invoke({"device_id": "cam-001", "codec": "AV1"})
        assert "错误" in result

    def test_invalid_resolution(self):
        result = set_video_encoding.invoke({"device_id": "cam-001", "resolution": "8K"})
        assert "错误" in result

    @patch("app.agent.tools.encoding.device_api_request")
    def test_valid_encoding(self, mock_request):
        mock_request.return_value = {"status": "ok"}
        result = set_video_encoding.invoke(
            {"device_id": "cam-001", "codec": "H.265", "resolution": "1080p"}
        )
        assert "H.265" in result
        assert "1080p" in result


class TestDeviceTool:
    @patch("app.agent.tools.device.device_api_request")
    def test_get_device_info(self, mock_request, mock_device_response):
        mock_request.return_value = mock_device_response
        result = get_device_info.invoke({"device_id": "camera-001"})
        assert "大厅摄像头" in result
        assert "DS-2CD2143G2-I" in result

    @patch("app.agent.tools.device.device_api_request")
    def test_get_device_info_error(self, mock_request):
        mock_request.return_value = {"error": "设备不存在"}
        result = get_device_info.invoke({"device_id": "nonexistent"})
        assert "查询失败" in result

    @patch("app.agent.tools.device.device_api_request")
    def test_rename_device(self, mock_request):
        mock_request.return_value = {"status": "ok"}
        result = rename_device.invoke({"device_id": "cam-001", "new_name": "新名称"})
        assert "新名称" in result

    def test_rename_empty_name(self):
        result = rename_device.invoke({"device_id": "cam-001", "new_name": "  "})
        assert "错误" in result


class TestPlaybackTool:
    @patch("app.agent.tools.playback.device_api_request")
    def test_get_playback_url(self, mock_request):
        mock_request.return_value = {
            "data": {"url": "rtsp://example.com/playback", "duration": 3600}
        }
        result = get_playback_url.invoke(
            {
                "device_id": "cam-001",
                "start_time": "2024-01-15 10:00:00",
                "end_time": "2024-01-15 11:00:00",
            }
        )
        assert "rtsp://example.com/playback" in result


class TestPatrolTool:
    def test_empty_device_list(self):
        result = start_patrol.invoke({"device_ids": []})
        assert "错误" in result

    @patch("app.agent.tools.patrol.device_api_request")
    def test_patrol(self, mock_request, mock_patrol_response):
        mock_request.return_value = mock_patrol_response
        result = start_patrol.invoke({"device_ids": ["camera-001", "camera-002"]})
        assert "巡检完成" in result
        assert "✅" in result
        assert "❌" in result
