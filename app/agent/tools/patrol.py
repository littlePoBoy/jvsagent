from __future__ import annotations

from langchain_core.tools import tool

from app.agent.tools._http import device_api_request


@tool
def start_patrol(device_ids: list[str]) -> str:
    """批量巡检设备，检查设备在线状态和健康状况。

    Args:
        device_ids: 设备 ID 列表，例如 ["camera-001", "camera-002"]
    """
    if not device_ids:
        return "错误: 设备列表不能为空"

    result = device_api_request(
        "POST",
        "/devices/patrol",
        json={
            "device_ids": device_ids,
        },
    )
    if "error" in result:
        return f"巡检请求失败: {result['error']}"

    devices = result.get("data", {}).get("devices", [])
    if not devices:
        return "未返回巡检结果"

    lines = [f"巡检完成，共 {len(devices)} 台设备:"]
    for d in devices:
        status = "✅ 在线" if d.get("online") else "❌ 离线"
        health = d.get("health", "N/A")
        lines.append(f"  - {d.get('device_id')}: {status}, 健康度 {health}")
    return "\n".join(lines)
