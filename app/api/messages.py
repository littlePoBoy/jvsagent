from __future__ import annotations

import logging

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from app.messages.callback import message_store

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/messages", tags=["消息回调"])


def _callback_response(code: int, msg: str) -> JSONResponse:
    return JSONResponse(content={"code": code, "msg": msg, "data": {}})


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
