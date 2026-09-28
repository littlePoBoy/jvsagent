"""视频播放工具与前端事件测试。"""

from collections.abc import AsyncIterator
from importlib import import_module
from unittest.mock import patch

from langchain_core.messages import ToolMessage

from app.agent.graph import stream_agent_events
from app.agent.tools.video_player import video_player

video_player_module = import_module("app.agent.tools.video_player")

PLAY_URL = "wss://video.example.com/live?token=secret"


class VideoToolStreamAgent:
    """返回视频工具 artifact 的测试替身。"""

    async def astream(self, *_args, **_kwargs) -> AsyncIterator[tuple[str, object]]:
        yield (
            "updates",
            {
                "tools": {
                    "messages": [
                        ToolMessage(
                            content="视频正在播放",
                            tool_call_id="call-video",
                            name="video_player",
                            artifact={
                                "type": "video",
                                "mode": "live",
                                "device_sn": "camera-001",
                                "channel_id": 2,
                                "play_url": PLAY_URL,
                            },
                        )
                    ]
                }
            },
        )


class TestVideoPlayerTool:
    @patch.object(video_player_module, "cloudsee_api_request")
    def test_realtime_only_sends_required_fields(self, mock_request):
        mock_request.return_value = {
            "code": 1000,
            "msg": "OK",
            "data": {"url": PLAY_URL, "streamUUID": "stream-1"},
        }

        result = video_player.run(
            {
                "mode": "live",
                "device_sn": "camera-001",
                "channel_id": 2,
                "stream_id": 1,
            },
            tool_call_id="call-video",
        )

        mock_request.assert_called_once_with(
            "/v1/api/device/video/get_realtime_url_standard",
            json={
                "deviceSn": "camera-001",
                "channelId": 2,
                "streamId": 1,
                "protocolType": "wss",
            },
        )
        assert isinstance(result, ToolMessage)
        assert result.content == "已获取设备 camera-001 的实况播放地址，视频正在播放。"
        assert result.artifact == {
            "type": "video",
            "mode": "live",
            "device_sn": "camera-001",
            "channel_id": 2,
            "play_url": PLAY_URL,
        }

    @patch.object(video_player_module, "cloudsee_api_request")
    def test_playback_converts_time_and_only_sends_required_fields(self, mock_request):
        mock_request.return_value = {
            "code": 1000,
            "msg": "OK",
            "data": {"url": PLAY_URL, "streamUUID": "stream-2"},
        }

        result = video_player.run(
            {
                "mode": "playback",
                "device_sn": "camera-002",
                "channel_id": 1,
                "start_time": "2026-09-28 10:00:00",
                "end_time": "2026-09-28 11:30:00",
            },
            tool_call_id="call-video",
        )

        mock_request.assert_called_once_with(
            "/v1/api/device/video/get_playback_wss_url_bytime",
            json={
                "deviceSn": "camera-002",
                "channelId": 1,
                "startTime": "20260928100000",
                "endTime": "20260928113000",
            },
        )
        assert isinstance(result, ToolMessage)
        assert result.artifact == {
            "type": "video",
            "mode": "playback",
            "device_sn": "camera-002",
            "channel_id": 1,
            "start_time": "2026-09-28 10:00:00",
            "end_time": "2026-09-28 11:30:00",
            "play_url": PLAY_URL,
        }

    @patch.object(video_player_module, "cloudsee_api_request")
    def test_playback_rejects_invalid_or_reversed_time_range(self, mock_request):
        invalid_time = video_player.invoke(
            {
                "mode": "playback",
                "device_sn": "camera-001",
                "start_time": "2026/09/28 10:00:00",
                "end_time": "2026-09-28 11:00:00",
            }
        )
        reversed_time = video_player.invoke(
            {
                "mode": "playback",
                "device_sn": "camera-001",
                "start_time": "2026-09-28 11:00:00",
                "end_time": "2026-09-28 10:00:00",
            }
        )

        assert "开始时间 格式错误" in invalid_time
        assert "结束时间必须晚于开始时间" in reversed_time
        mock_request.assert_not_called()

    @patch.object(video_player_module, "cloudsee_api_request")
    def test_reports_cloudsee_business_error(self, mock_request):
        mock_request.return_value = {"code": 2002, "msg": "device offline"}

        result = video_player.invoke({"mode": "live", "device_sn": "camera-001"})

        assert result == "获取视频播放地址失败: 设备不在线"
        mock_request.assert_called_once()

    @patch.object(video_player_module, "cloudsee_api_request")
    def test_rejects_non_wss_play_url(self, mock_request):
        mock_request.return_value = {
            "code": 1000,
            "data": {"url": "https://video.example.com/live"},
        }

        result = video_player.invoke({"mode": "live", "device_sn": "camera-001"})

        assert result == "获取视频播放地址失败: 接口未返回有效的 WSS 播放地址"


class TestVideoStreamEvent:
    async def test_emits_video_artifact_before_tool_completion(self):
        events = [
            event
            async for event in stream_agent_events(
                VideoToolStreamAgent(),
                {
                    "messages": [],
                    "conversation_id": "test",
                    "device_context": {},
                },
            )
        ]

        assert events == [
            {
                "event": "video",
                "tool_name": "video_player",
                "tool_call_id": "call-video",
                "device_sn": "camera-001",
                "mode": "live",
                "channel_id": 2,
                "play_url": PLAY_URL,
                "start_time": None,
                "end_time": None,
            },
            {
                "event": "tool_complete",
                "tool_name": "video_player",
                "tool_call_id": "call-video",
                "content": "视频正在播放",
            },
        ]
