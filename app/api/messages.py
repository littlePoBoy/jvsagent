from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import AsyncGenerator
from typing import Any

from fastapi import APIRouter, Query, Request
from fastapi.responses import JSONResponse, StreamingResponse

from app.api.schemas import (
    AlarmMessageListResponse,
    AlarmMessageResponse,
    AlarmTypeSummary,
)
from app.messages.callback import message_store
from app.messages.events import MessageEvent, message_event_broker

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/messages", tags=["消息回调"])


def is_device_offline_message(message: dict[str, Any]) -> bool:
    """判断消息是否为设备离线事件。"""
    return message.get("message_type") == "device_logout_message"


def is_device_online_message(message: dict[str, Any]) -> bool:
    """判断消息是否为设备上线事件。"""
    return message.get("message_type") == "device_login_message"


def _event_id(message: dict[str, Any]) -> str:
    return str(message.get("event_id") or message.get("id") or "")


def _format_sse_event(event: MessageEvent) -> str:
    data = event["data"]
    event_id = _event_id(data)
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    prefix = f"id: {event_id}\n" if event_id else ""
    return f"{prefix}event: {event['event']}\ndata: {payload}\n\n"


def _callback_response(code: int, msg: str) -> JSONResponse:
    return JSONResponse(content={"code": code, "msg": msg, "data": {}})


@router.get("", response_model=AlarmMessageListResponse)
def list_alarm_messages(
    alarm_type: str | None = Query(None, description="报警类型"),
    page: int = Query(1, ge=1, description="页码，从 1 开始"),
    page_size: int = Query(20, ge=1, le=100, description="每页消息数量"),
) -> AlarmMessageListResponse:
    """分页查询报警消息，按接收时间倒序返回。"""
    messages = message_store.list_messages(
        alarm_type=alarm_type,
        page=page,
        page_size=page_size,
    )
    return AlarmMessageListResponse(
        messages=[AlarmMessageResponse(**message) for message in messages],
        alarm_types=message_store.list_alarm_types(),
        alarm_type_summary=[
            AlarmTypeSummary(**summary)
            for summary in message_store.summarize_alarm_types()
        ],
        total=message_store.count_messages(alarm_type=alarm_type),
        page=page,
        page_size=page_size,
    )


@router.get("/events")
async def message_events(request: Request) -> StreamingResponse:
    """通过 SSE 推送设备离线事件。"""

    queue = message_event_broker.subscribe()

    async def generate() -> AsyncGenerator[str, None]:
        yield "retry: 5000\n\n"
        try:
            while True:
                if await request.is_disconnected():
                    return
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=15.0)
                except TimeoutError:
                    yield ": keepalive\n\n"
                    continue
                yield _format_sse_event(event)
        finally:
            message_event_broker.unsubscribe(queue)

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/callback")
async def receive_message(request: Request) -> JSONResponse:
    """接收慧视云开放平台的消息回调并保存到 SQLite。"""
    try:
        payload = await request.json()
    except Exception:
        logger.warning("收到无法解析的消息回调")
        return _callback_response(9999, "invalid json")

    if not isinstance(payload, dict):
        return _callback_response(9999, "invalid payload")

    message_type = payload.get("messageType")
    alarm_time = payload.get("alarmTime")
    message_data = payload.get("messageData")
    if (
        not isinstance(message_type, str)
        or not message_type.strip()
        or not isinstance(alarm_time, str)
        or not alarm_time.strip()
        or not isinstance(message_data, dict)
    ):
        return _callback_response(9999, "missing required fields")

    try:
        created = message_store.save(payload)
    except Exception:
        logger.exception("保存消息回调失败 message_type=%s", message_type)
        return _callback_response(9999, "save failed")

    if created:
        if is_device_offline_message(created):
            message_event_broker.publish({"event": "device_offline", "data": created})
        elif is_device_online_message(created):
            message_event_broker.publish({"event": "device_online", "data": created})

    logger.info(
        "收到消息回调 message_type=%s device_sn=%s event_id=%s created=%s",
        message_type,
        message_data.get("deviceSn", ""),
        payload.get("alarmUUID") or payload.get("alarmUuid") or payload.get("messageId", ""),
        created is not None,
    )
    return _callback_response(1000, "OK")
