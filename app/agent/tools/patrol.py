from __future__ import annotations

import logging

from langchain_core.messages import HumanMessage
from langchain_core.tools import tool
from langchain_openai import ChatOpenAI

from app.agent.tools._http import cloudsee_api_request, device_api_request
from app.config import settings
from app.observability.callbacks import ObservabilityCallbackHandler
from app.observability.context import current_run_context
from app.observability.prompt import prompt_metadata
from app.observability.redaction import redact
from app.observability.tracing import use_langchain_parent_span

logger = logging.getLogger(__name__)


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


SNAPSHOT_DESCRIPTION_PROMPT = """请简要描述当前监控画面中的内容，要求：
1. 使用一到两句简短中文；
2. 只描述图片中能够明确看到的内容；
3. 不要猜测人员身份、情绪、时间或图片外的信息；
4. 如果图片模糊、全黑、空白或无法识别，请直接说明。
"""


def create_snapshot_llm():
    """创建用于理解抓图内容的豆包视觉模型。"""
    return ChatOpenAI(
        api_key=settings.doubao_api_key,
        base_url=settings.doubao_base_url,
        model=settings.doubao_model,
        temperature=0.2,
    )


def describe_snapshot(image_url: str) -> str:
    """让豆包视觉模型直接理解远程抓图 URL。"""
    llm = create_snapshot_llm()
    run_context = current_run_context()
    metadata = {
        **prompt_metadata(SNAPSHOT_DESCRIPTION_PROMPT, "snapshot-description"),
    }
    if run_context is not None:
        metadata["session_id"] = run_context.conversation_id
        metadata["run_id"] = run_context.run_id
    with use_langchain_parent_span():
        response = llm.invoke(
            [
                HumanMessage(
                    content=[
                        {
                            "type": "image_url",
                            "image_url": {"url": image_url},
                        },
                        {
                            "type": "text",
                            "text": SNAPSHOT_DESCRIPTION_PROMPT,
                        },
                    ]
                )
            ],
            config={
                "callbacks": [ObservabilityCallbackHandler()],
                "run_name": "snapshot-description",
                "metadata": metadata,
            },
        )

    content = response.content
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        return "".join(
            block.get("text", "")
            for block in content
            if isinstance(block, dict) and block.get("type") in ("text", "output_text")
        ).strip()
    return ""


@tool(response_format="content_and_artifact")
def inspect_device_scene(device_sn: str, channel_id: int = 0) -> tuple[str, dict]:
    """抓取指定设备的当前画面并描述画面内容。

    Args:
        device_sn: 设备序列号，例如 "camera-001"
        channel_id: 视频通道号，默认为 0
    """
    device_sn = device_sn.strip()
    if not device_sn:
        return "错误: 设备序列号不能为空", {}
    if channel_id < 0:
        return "错误: 通道号不能小于 0", {}

    result = cloudsee_api_request(
        "/v1/api/device/control_stream_snapshot",
        json={"deviceSn": device_sn, "channelId": channel_id},
    )
    if "error" in result:
        return f"抓图失败: {result['error']}", {}

    code = result.get("code")
    if code != 1000:
        error_messages = {
            2002: "设备不在线",
            2008: "设备不存在",
            4003: "设备没有可抓取的当前画面",
        }
        reason = error_messages.get(code, f"code={code}, msg={result.get('msg')}")
        return f"抓图失败: {reason}", {}

    image_url = result.get("data", {}).get("url")
    if not isinstance(image_url, str) or not image_url.startswith(("http://", "https://")):
        return "抓图失败: 接口未返回有效的图片地址", {}

    logger.info(
        "设备抓图成功: device_sn=%s channel_id=%d image_url=%s",
        device_sn,
        channel_id,
        redact(image_url),
    )
    artifact = {
        "device_sn": device_sn,
        "image_url": image_url,
    }
    try:
        description = describe_snapshot(image_url)
    except Exception as exc:
        return f"画面识别失败: {exc}", artifact
    if not description:
        return "画面识别失败: 模型未返回画面描述", artifact
    return description, artifact
