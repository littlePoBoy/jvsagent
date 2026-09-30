from __future__ import annotations

from typing import Annotated

from langchain_core.tools import InjectedToolCallId, tool
from langgraph.types import interrupt

from app.agent.tools._http import cloudsee_api_request


@tool
def reboot_device(
    device_sn: str,
    tool_call_id: Annotated[str, InjectedToolCallId],
) -> str:
    """请求重启指定设备。

    这是高风险操作。工具会在调用设备接口前暂停，并要求用户在界面中明确确认；
    未确认时不会执行重启。

    Args:
        device_sn: 设备序列号，例如 "A10000010001"
    """
    device_sn = device_sn.strip()
    if not device_sn:
        return "错误: 设备序列号不能为空"
    if len(device_sn) > 128:
        return "错误: 设备序列号过长"

    decision = interrupt(
        {
            "action": "device_reboot",
            "tool_name": "reboot_device",
            "tool_call_id": tool_call_id,
            "device_sn": device_sn,
            "risk_level": "high",
            "summary": "重启设备",
        }
    )
    approved = decision is True or (
        isinstance(decision, dict) and decision.get("approved") is True
    )
    if not approved:
        return "用户取消了设备重启，未执行任何操作。"

    result = cloudsee_api_request(
        "/v1/api/device/control_reboot",
        json={"deviceSn": device_sn},
    )
    if "error" in result:
        return f"设备重启指令下发失败: {result['error']}"

    code = result.get("code")
    if code != 1000:
        error_messages = {
            1001: "参数错误",
            1002: "请求异常",
            1006: "AccessToken 异常或过期",
            2002: "设备不在线",
            2008: "设备不存在",
        }
        detail = error_messages.get(code, result.get("msg", "未知错误"))
        return f"设备重启指令下发失败: {detail}"

    return f"设备 {device_sn} 的重启指令已下发。"
