from __future__ import annotations

from langchain_core.tools import tool

from app.agent.tools._http import device_api_request


@tool
def get_playback_url(device_id: str, start_time: str, end_time: str) -> str:
    """获取设备的历史录像回放地址。

    Args:
        device_id: 设备 ID
        start_time: 开始时间，格式 "YYYY-MM-DD HH:MM:SS"
        end_time: 结束时间，格式 "YYYY-MM-DD HH:MM:SS"
    """
    result = device_api_request(
        "GET",
        f"/devices/{device_id}/playback",
        params={
            "start_time": start_time,
            "end_time": end_time,
        },
    )
    if "error" in result:
        return f"获取回放地址失败: {result['error']}"

    data = result.get("data", result)
    url = data.get("url", "N/A")
    duration = data.get("duration", "N/A")
    return f"回放地址: {url}\n时长: {duration}秒\n时间范围: {start_time} ~ {end_time}"
