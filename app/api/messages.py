from __future__ import annotations

import logging

from fastapi import APIRouter, Query, Request
from fastapi.responses import JSONResponse

from app.api.schemas import (
    AlarmMessageListResponse,
    AlarmMessageResponse,
    AlarmTypeSummary,
)
from app.messages.callback import message_store

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/messages", tags=["消息回调"])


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

    logger.info(
        "收到消息回调 message_type=%s device_sn=%s event_id=%s created=%s",
        message_type,
        message_data.get("deviceSn", ""),
        payload.get("alarmUUID") or payload.get("alarmUuid") or payload.get("messageId", ""),
        created,
    )
    return _callback_response(1000, "OK")
