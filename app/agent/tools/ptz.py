from __future__ import annotations

from langchain_core.tools import tool

from app.agent.tools._http import device_api_request


@tool
def control_ptz(device_id: str, direction: str, speed: int = 5) -> str:
    """控制摄像头云台（PTZ）。

    Args:
        device_id: 设备 ID，例如 "camera-001"
        direction: 运动方向，可选值: left, right, up, down, zoom_in, zoom_out
        speed: 运动速度，范围 1-10，默认 5
    """
    if direction not in ("left", "right", "up", "down", "zoom_in", "zoom_out"):
        return f"错误: 无效的方向 '{direction}'，可选值: left, right, up, down, zoom_in, zoom_out"
    if not 1 <= speed <= 10:
        return "错误: 速度必须在 1-10 之间"

    result = device_api_request(
        "POST",
        f"/devices/{device_id}/ptz",
        json={
            "direction": direction,
            "speed": speed,
        },
    )
    if "error" in result:
        return f"云台控制失败: {result['error']}"
    return f"设备 {device_id} 云台已向{direction}移动，速度 {speed}"
