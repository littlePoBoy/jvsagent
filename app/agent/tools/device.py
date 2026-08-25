from __future__ import annotations

from langchain_core.tools import tool

from app.agent.tools._http import device_api_request


@tool
def get_device_info(device_id: str) -> str:
    """查询设备的基本信息，包括名称、型号、状态、IP 地址等。

    Args:
        device_id: 设备 ID，例如 "camera-001"
    """
    result = device_api_request("GET", f"/devices/{device_id}")
    if "error" in result:
        return f"查询失败: {result['error']}"

    info = result.get("data", result)
    lines = [
        f"设备 ID: {info.get('device_id', device_id)}",
        f"名称: {info.get('name', 'N/A')}",
        f"型号: {info.get('model', 'N/A')}",
        f"状态: {info.get('status', 'N/A')}",
        f"IP 地址: {info.get('ip', 'N/A')}",
        f"固件版本: {info.get('firmware', 'N/A')}",
    ]
    return "\n".join(lines)


@tool
def rename_device(device_id: str, new_name: str) -> str:
    """重命名设备。

    Args:
        device_id: 设备 ID
        new_name: 新的设备名称
    """
    if not new_name.strip():
        return "错误: 设备名称不能为空"

    result = device_api_request(
        "PUT",
        f"/devices/{device_id}/name",
        json={
            "name": new_name,
        },
    )
    if "error" in result:
        return f"重命名失败: {result['error']}"
    return f"设备 {device_id} 已重命名为 '{new_name}'"
