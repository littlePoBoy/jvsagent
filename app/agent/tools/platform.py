from __future__ import annotations

from langchain_core.tools import tool

from app.agent.tools._http import device_api_request


@tool
def get_api_docs(topic: str) -> str:
    """查询平台 API 文档，帮助用户了解如何集成平台能力。

    Args:
        topic: 查询主题，例如 "视频流接入"、"设备注册"、"事件订阅"、"Webhook"
    """
    result = device_api_request("GET", "/docs/search", params={"q": topic})
    if "error" in result:
        return f"文档查询失败: {result['error']}"

    docs = result.get("data", {}).get("results", [])
    if not docs:
        return f"未找到与 '{topic}' 相关的文档"

    lines = [f"找到 {len(docs)} 篇相关文档:"]
    for doc in docs[:3]:
        lines.append(f"\n## {doc.get('title', 'N/A')}")
        lines.append(doc.get("summary", ""))
    return "\n".join(lines)
