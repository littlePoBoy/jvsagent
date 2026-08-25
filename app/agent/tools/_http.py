from __future__ import annotations

import logging

import httpx

from app.config import settings

"""设备平台 HTTP 客户端（占位实现）。

后续对接真实 API 时，只需修改此文件中的 BASE_URL 和认证逻辑。
"""

logger = logging.getLogger(__name__)


def device_api_request(
    method: str,
    path: str,
    params: dict | None = None,
    json: dict | None = None,
) -> dict:
    """向设备平台发送 HTTP 请求。

    Args:
        method: HTTP 方法 (GET, POST, PUT, DELETE)
        path: API 路径，例如 "/devices/camera-001"
        params: URL 查询参数
        json: 请求体 JSON

    Returns:
        响应 JSON，错误时返回 {"error": "错误描述"}
    """
    url = f"{settings.device_api_base_url}{path}"
    headers = {}
    if settings.device_api_key:
        headers["Authorization"] = f"Bearer {settings.device_api_key}"

    logger.info("设备 API 请求: %s %s", method, url)
    try:
        with httpx.Client(timeout=10.0) as client:
            resp = client.request(method, url, params=params, json=json, headers=headers)
            logger.info("设备 API 响应: %s %s status=%s", method, url, resp.status_code)
            resp.raise_for_status()
            return resp.json()
    except httpx.ConnectError:
        logger.error("设备 API 无法连接: %s", url)
        return {"error": f"无法连接设备平台 ({url})，请检查服务是否启动"}
    except httpx.HTTPStatusError as e:
        logger.error(
            "设备 API HTTP 错误: %s %s status=%s body=%s",
            method,
            url,
            e.response.status_code,
            e.response.text[:500],
        )
        return {"error": f"HTTP {e.response.status_code}: {e.response.text}"}
    except Exception as e:
        logger.exception("设备 API 请求异常: %s %s", method, url)
        return {"error": f"请求异常: {str(e)}"}
