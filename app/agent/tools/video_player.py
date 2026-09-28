from __future__ import annotations

from datetime import datetime
from typing import Literal

from langchain_core.tools import tool

from app.agent.tools._http import cloudsee_api_request


def _format_playback_time(value: str, field_name: str) -> tuple[str | None, str | None]:
    value = value.strip()
    try:
        parsed = datetime.strptime(value, "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return None, f"{field_name} 格式错误，应为 YYYY-MM-DD HH:MM:SS"
    return parsed.strftime("%Y%m%d%H%M%S"), None


@tool(response_format="content_and_artifact")
def video_player(
    mode: Literal["live", "playback"],
    device_sn: str,
    channel_id: int = 0,
    stream_id: int = 0,
    start_time: str | None = None,
    end_time: str | None = None,
) -> tuple[str, dict]:
    """获取视频播放地址，并在对话框中播放实况或回放视频。

    Args:
        mode: 播放类型，"live" 表示实况，"playback" 表示历史录像回放
        device_sn: 设备序列号，例如 "camera-001"
        channel_id: 视频通道号，默认为 0
        stream_id: 码流编号，0 表示主码流，默认为 0
        start_time: 回放开始时间，格式 "YYYY-MM-DD HH:MM:SS"
        end_time: 回放结束时间，格式 "YYYY-MM-DD HH:MM:SS"
    """
    device_sn = device_sn.strip()
    if not device_sn:
        return "错误: 设备序列号不能为空", {}
    if mode not in ("live", "playback"):
        return "错误: 播放类型只能是 live 或 playback", {}
    if channel_id < 0:
        return "错误: 通道号不能小于 0", {}
    if stream_id < 0:
        return "错误: 码流编号不能小于 0", {}

    artifact: dict = {
        "type": "video",
        "mode": mode,
        "device_sn": device_sn,
        "channel_id": channel_id,
    }

    if mode == "live":
        path = "/v1/api/device/video/get_realtime_url_standard"
        payload = {
            "deviceSn": device_sn,
            "channelId": channel_id,
            "streamId": stream_id,
            "protocolType": "wss",
        }
    else:
        if not start_time or not end_time:
            return "错误: 回放必须提供开始时间和结束时间", {}
        formatted_start, start_error = _format_playback_time(start_time, "开始时间")
        if start_error:
            return f"错误: {start_error}", {}
        formatted_end, end_error = _format_playback_time(end_time, "结束时间")
        if end_error:
            return f"错误: {end_error}", {}
        if formatted_start >= formatted_end:
            return "错误: 回放结束时间必须晚于开始时间", {}

        path = "/v1/api/device/video/get_playback_wss_url_bytime"
        payload = {
            "deviceSn": device_sn,
            "channelId": channel_id,
            "startTime": formatted_start,
            "endTime": formatted_end,
        }
        artifact["start_time"] = start_time.strip()
        artifact["end_time"] = end_time.strip()

    result = cloudsee_api_request(path, json=payload)
    if "error" in result:
        return f"获取视频播放地址失败: {result['error']}", {}

    code = result.get("code")
    if code != 1000:
        error_messages = {
            1001: "参数错误",
            2002: "设备不在线",
            2006: "设备能力不支持",
            2008: "设备不存在",
            2009: "视频通道号不合法",
            2017: "通道未启用",
            4001: "获取视频播放地址异常",
            4002: "获取录像播放地址异常",
            4003: "回放资源不存在",
            4004: "码流编号不合法",
        }
        reason = error_messages.get(code, f"code={code}, msg={result.get('msg')}")
        return f"获取视频播放地址失败: {reason}", {}

    data = result.get("data", {})
    play_url = data.get("url")
    if not isinstance(play_url, str) or not play_url.startswith("wss://"):
        return "获取视频播放地址失败: 接口未返回有效的 WSS 播放地址", {}

    artifact["play_url"] = play_url
    action = "实况" if mode == "live" else "回放"
    return f"已获取设备 {device_sn} 的{action}播放地址，视频正在播放。", artifact
