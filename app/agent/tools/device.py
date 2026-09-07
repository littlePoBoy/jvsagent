from __future__ import annotations

from langchain_core.tools import tool

from app.agent.tools._http import cloudsee_api_request, device_api_request


@tool
def list_devices(page_start: int = 1, page_size: int = 10) -> str:
    """获取慧视云平台上的设备列表。

    Args:
        page_start: 分页起始页，从 1 开始，默认 1
        page_size: 每页数量，范围 1-500，默认 10
    """
    if page_start < 1:
        return "错误: page_start 必须大于等于 1"
    if not 1 <= page_size <= 500:
        return "错误: page_size 必须在 1-500 之间"

    result = cloudsee_api_request(
        "/v1/api/device/get_list",
        json={
            "pageStart": page_start,
            "pageSize": page_size,
        },
    )

    if "error" in result:
        return f"查询设备列表失败: {result['error']}"

    if result.get("code") != 1000:
        return f"查询设备列表失败: code={result.get('code')}, msg={result.get('msg')}"

    data = result.get("data", {})
    page = data.get("page", {})
    items = data.get("items", [])

    if not items:
        return "没有找到任何设备"

    total = page.get("total", 0)
    cur_page = page.get("curPage", page_start)

    lines = [f"设备列表 (共 {total} 台设备，第 {cur_page} 页):", ""]
    for item in items:
        state_map = {0: "离线", 1: "在线", 3: "未注册"}
        state_text = state_map.get(item.get("deviceState"), "未知")
        lines.append(
            f"- {item.get('deviceName', 'N/A')} "
            f"(SN: {item.get('deviceSn', 'N/A')}, "
            f"类型: {item.get('deviceType', 'N/A')}, "
            f"状态: {state_text}, "
            f"型号: {item.get('model', 'N/A')})"
        )

    return "\n".join(lines)


@tool
def get_device_details(device_sn: str) -> str:
    """获取指定设备的详细信息，包括名称、型号、状态、固件版本、通道信息等。

    Args:
        device_sn: 设备序列号，例如 "A10000010001"
    """
    if not device_sn.strip():
        return "错误: 设备序列号不能为空"

    result = cloudsee_api_request(
        "/v1/api/device/get_device_details",
        json={"deviceSn": device_sn},
    )

    if "error" in result:
        return f"查询设备详情失败: {result['error']}"

    if result.get("code") != 1000:
        return f"查询设备详情失败: code={result.get('code')}, msg={result.get('msg')}"

    data = result.get("data", {})

    state_map = {0: "离线", 1: "在线", 3: "未注册"}
    state_text = state_map.get(data.get("deviceState"), "未知")

    lines = [
        f"设备序列号: {data.get('deviceSn', 'N/A')}",
        f"设备名称: {data.get('deviceName', 'N/A')}",
        f"设备类型: {data.get('deviceType', 'N/A')}",
        f"设备状态: {state_text}",
        f"设备型号: {data.get('model', 'N/A')}",
        f"内部型号: {data.get('modType', 'N/A')}",
        f"固件版本: {data.get('firmware', 'N/A')}",
        f"MAC 地址: {data.get('mac', 'N/A')}",
        f"设备 IP: {data.get('deviceIp', 'N/A')}",
        f"协议类型: {data.get('protocolType', 'N/A')}",
        f"协议版本: {data.get('protocolVersion', 'N/A')}",
        f"通道数量: {data.get('channelCount', 0)}",
        f"码流数量: {data.get('streamCount', 0)}",
        f"添加时间: {data.get('addTime', 'N/A')}",
    ]

    # 设备能力集
    ability = data.get("ability", [])
    if ability:
        lines.append(f"设备能力: {', '.join(ability)}")

    # 通道信息
    video_channels = data.get("videoChannels", [])
    if video_channels:
        lines.append("")
        lines.append(f"通道信息 ({len(video_channels)} 个通道):")
        for ch in video_channels:
            ch_state_map = {0: "离线", 1: "在线", 2: "未配置"}
            ch_state = ch_state_map.get(ch.get("channelState"), "未知")
            ch_ability = ", ".join(ch.get("channelAbility", []))
            lines.append(
                f"  - 通道 {ch.get('channelId', 'N/A')}: "
                f"{ch.get('channelName', 'N/A')} "
                f"(类型: {ch.get('channelType', 'N/A')}, "
                f"状态: {ch_state})"
            )
            if ch_ability:
                lines.append(f"    能力: {ch_ability}")

    return "\n".join(lines)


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
