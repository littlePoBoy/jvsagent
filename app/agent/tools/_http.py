from __future__ import annotations

import json as json_lib
import logging
import time
from threading import Lock

import httpx

from app.config import settings
from app.observability.attributes import (
    HTTP_METHOD,
    HTTP_STATUS_CODE,
    OUTPUT_MIME_TYPE,
    OUTPUT_VALUE,
    SPAN_KIND_TOOL,
    TOOL_NAME,
    TOOL_PARAMETERS,
    set_current_run_attributes,
    set_span_kind,
)
from app.observability.redaction import redact, truncate_for_trace
from app.observability.tracing import (
    get_tracer,
    langchain_parent_context,
    mark_span_ok,
    record_span_error,
)

logger = logging.getLogger(__name__)


class CloudSeeTokenManager:
    """慧视云 AccessToken 管理器，自动获取和刷新 token。

    AccessToken 有效期 2 小时，每天最多刷新 1000 次。
    """

    def __init__(self):
        self._token: str | None = None
        self._expire_at: float = 0
        self._lock = Lock()

    def get_token(self) -> str:
        """获取有效的 AccessToken，过期时自动刷新。"""
        with self._lock:
            if self._token and time.time() < self._expire_at - 60:
                return self._token
            return self._refresh_token()

    def _refresh_token(self) -> str:
        """调用 /v1/api/token/get_token 获取新 token。"""
        url = f"{settings.cloudsee_base_url}/v1/api/token/get_token"
        payload = {
            "appKey": settings.cloudsee_app_key,
            "appSecret": settings.cloudsee_app_secret,
        }
        logger.info("正在刷新慧视云 AccessToken")
        try:
            with httpx.Client(timeout=10.0, verify=False) as client:
                resp = client.post(url, json=payload)
                resp.raise_for_status()
                data = resp.json()

            if data.get("code") != 1000:
                raise RuntimeError(
                    f"获取 token 失败: code={data.get('code')}, msg={data.get('msg')}"
                )

            token_data = data["data"]
            self._token = token_data["accessToken"]
            expire_seconds = token_data.get("expire", 7200)
            self._expire_at = time.time() + expire_seconds
            logger.info("AccessToken 刷新成功，有效期 %d 秒", expire_seconds)
            return self._token
        except Exception as e:
            logger.exception("刷新 AccessToken 异常")
            raise RuntimeError(f"刷新 AccessToken 失败: {e}")


# 全局 token 管理器实例
_token_manager = CloudSeeTokenManager()


def cloudsee_api_request(path: str, json: dict | None = None) -> dict:
    """向慧视云开放平台发送 POST 请求。

    Args:
        path: API 路径，例如 "/v1/api/device/get_list"
        json: 请求体 JSON

    Returns:
        响应 JSON，错误时返回 {"error": "错误描述"}
    """
    url = f"{settings.cloudsee_base_url}{path}"
    token = _token_manager.get_token()
    headers = {
        "Content-Type": "application/json",
        "X-Token": token,
    }

    tracer = get_tracer("jvs.cloudsee")
    span = tracer.start_span(
        f"cloudsee.{path.rsplit('/', 1)[-1]}",
        context=langchain_parent_context(),
    )
    set_span_kind(span, SPAN_KIND_TOOL)
    set_current_run_attributes(span)
    span.set_attribute(TOOL_NAME, "cloudsee_api_request")
    span.set_attribute(
        TOOL_PARAMETERS,
        json_lib.dumps(redact({"path": path, "json": json}), ensure_ascii=False),
    )
    span.set_attribute(HTTP_METHOD, "POST")
    span.set_attribute("url.full", redact(url))
    logger.info("慧视云 API 请求: POST %s", redact(url))
    try:
        with httpx.Client(timeout=15.0, verify=False) as client:
            resp = client.post(url, json=json or {}, headers=headers)
            span.set_attribute(HTTP_STATUS_CODE, resp.status_code)
            logger.info("慧视云 API 响应: POST %s status=%s", redact(url), resp.status_code)
            resp.raise_for_status()
            result = resp.json()
            span.set_attribute(
                OUTPUT_VALUE, truncate_for_trace(result, settings.trace_max_value_chars)
            )
            span.set_attribute(OUTPUT_MIME_TYPE, "application/json")
            mark_span_ok(span)
            return result
    except httpx.ConnectError as e:
        span.set_attribute("jvs.error.code", "DEVICE_API_UNAVAILABLE")
        record_span_error(span, e, error_code="DEVICE_API_UNAVAILABLE")
        logger.error("慧视云 API 无法连接: %s", redact(url))
        return {"error": f"无法连接慧视云平台 ({redact(url)})，请检查网络"}
    except httpx.HTTPStatusError as e:
        record_span_error(span, e, error_code="DEVICE_API_HTTP_ERROR")
        logger.error(
            "慧视云 API HTTP 错误: POST %s status=%s",
            redact(url),
            e.response.status_code,
        )
        return {"error": f"HTTP {e.response.status_code}: {redact(e.response.text)}"}
    except Exception as e:
        record_span_error(span, e, error_code="DEVICE_API_REQUEST_FAILED")
        logger.exception("慧视云 API 请求异常: POST %s", redact(url))
        return {"error": f"请求异常: {redact(str(e))}"}
    finally:
        span.end()


def device_api_request(
    method: str,
    path: str,
    params: dict | None = None,
    json: dict | None = None,
) -> dict:
    """向设备平台发送 HTTP 请求（兼容旧接口）。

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

    tracer = get_tracer("jvs.device-api")
    span = tracer.start_span(
        f"device_api.{method.lower()}",
        context=langchain_parent_context(),
    )
    set_span_kind(span, SPAN_KIND_TOOL)
    set_current_run_attributes(span)
    span.set_attribute(TOOL_NAME, "device_api_request")
    span.set_attribute(
        TOOL_PARAMETERS,
        json_lib.dumps(redact({"path": path, "params": params, "json": json}), ensure_ascii=False),
    )
    span.set_attribute(HTTP_METHOD, method)
    span.set_attribute("url.full", redact(url))
    logger.info("设备 API 请求: %s %s", method, redact(url))
    try:
        with httpx.Client(timeout=10.0) as client:
            resp = client.request(method, url, params=params, json=json, headers=headers)
            span.set_attribute(HTTP_STATUS_CODE, resp.status_code)
            logger.info("设备 API 响应: %s %s status=%s", method, redact(url), resp.status_code)
            resp.raise_for_status()
            result = resp.json()
            span.set_attribute(
                OUTPUT_VALUE, truncate_for_trace(result, settings.trace_max_value_chars)
            )
            span.set_attribute(OUTPUT_MIME_TYPE, "application/json")
            mark_span_ok(span)
            return result
    except httpx.ConnectError as e:
        span.set_attribute("jvs.error.code", "DEVICE_API_UNAVAILABLE")
        record_span_error(span, e, error_code="DEVICE_API_UNAVAILABLE")
        logger.error("设备 API 无法连接: %s", redact(url))
        return {"error": f"无法连接设备平台 ({redact(url)})，请检查服务是否启动"}
    except httpx.HTTPStatusError as e:
        record_span_error(span, e, error_code="DEVICE_API_HTTP_ERROR")
        logger.error(
            "设备 API HTTP 错误: %s %s status=%s",
            method,
            redact(url),
            e.response.status_code,
        )
        return {"error": f"HTTP {e.response.status_code}: {redact(e.response.text)}"}
    except Exception as e:
        record_span_error(span, e, error_code="DEVICE_API_REQUEST_FAILED")
        logger.exception("设备 API 请求异常: %s %s", method, redact(url))
        return {"error": f"请求异常: {redact(str(e))}"}
    finally:
        span.end()
