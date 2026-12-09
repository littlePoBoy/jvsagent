from __future__ import annotations

import json
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.config import settings
from app.db import Database


def _canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _extract_event_id(payload: dict[str, Any]) -> str:
    for key in ("alarmUUID", "alarmUuid", "alarm_uuid", "messageId", "messageID", "message_id"):
        value = payload.get(key)
        if value is not None and str(value).strip():
            return str(value)
    return ""


def _extract_field(message_data: dict[str, Any], key: str) -> str:
    value = message_data.get(key)
    if value is None:
        return ""
    return str(value)


class MessageStore:
    """慧视云消息回调存储（PostgreSQL；测试可传 SQLite 路径）。"""

    def __init__(
        self,
        database_path: str | Path | None = None,
        *,
        dsn: str | None = None,
    ):
        default_dsn = settings.postgres_dsn if database_path is None else ""
        self._dsn = (dsn if dsn is not None else default_dsn).strip()
        self.database_path: Path | None
        if self._dsn:
            self.database_path = None
        else:
            self.database_path = Path(database_path or settings.messages_db_path)
        self.initialize()

    def initialize(self) -> None:
        if self._dsn:
            self.database_path = None
            self.db = Database(dsn=self._dsn)
        else:
            self.database_path = Path(self.database_path or settings.messages_db_path)
            self.db = Database(sqlite_path=self.database_path)
        with self.db.connection() as connection:
            self._ensure_schema(connection)

    def _ensure_schema(self, connection: Any) -> None:
        self.db.execute_script(
            connection,
            """
            CREATE TABLE IF NOT EXISTS device_messages (
                id TEXT PRIMARY KEY,
                event_id TEXT NOT NULL DEFAULT '',
                message_type TEXT NOT NULL,
                alarm_time TEXT NOT NULL,
                device_sn TEXT NOT NULL DEFAULT '',
                device_name TEXT NOT NULL DEFAULT '',
                channel_id TEXT NOT NULL DEFAULT '',
                alarm_type TEXT NOT NULL DEFAULT '',
                alarm_status TEXT NOT NULL DEFAULT '',
                message_data TEXT NOT NULL,
                raw_payload TEXT NOT NULL,
                received_at TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_device_messages_received_at
            ON device_messages(received_at DESC);

            CREATE INDEX IF NOT EXISTS idx_device_messages_device_sn
            ON device_messages(device_sn, received_at DESC);

            CREATE INDEX IF NOT EXISTS idx_device_messages_message_type
            ON device_messages(message_type, received_at DESC);

            CREATE INDEX IF NOT EXISTS idx_device_messages_alarm_type
            ON device_messages(alarm_type, received_at DESC);
            """,
        )

    @contextmanager
    def _connection(self) -> Iterator[Any]:
        with self.db.connection() as connection:
            # SQLite 文件可能被外部删除，操作前确保表结构存在。
            if not self.db.is_postgres:
                self._ensure_schema(connection)
            yield connection

    def save(self, payload: dict[str, Any]) -> dict[str, Any] | None:
        """保存一条消息，并返回标准化后的消息记录。"""
        message_data = payload.get("messageData", {})
        event_id = _extract_event_id(payload)
        canonical_payload = _canonical_json(payload)

        message_id = str(uuid.uuid4())
        received_at = datetime.now(timezone.utc).isoformat()
        values = (
            message_id,
            event_id,
            str(payload["messageType"]),
            str(payload["alarmTime"]),
            _extract_field(message_data, "deviceSn"),
            _extract_field(message_data, "deviceName"),
            _extract_field(message_data, "channelId"),
            _extract_field(message_data, "alarmType"),
            _extract_field(message_data, "alarmStatus"),
            _canonical_json(message_data),
            canonical_payload,
            received_at,
        )
        with self._connection() as connection:
            cursor = connection.execute(
                self.db.sql(
                    """
                    INSERT INTO device_messages (
                        id, event_id, message_type, alarm_time,
                        device_sn, device_name, channel_id, alarm_type,
                        alarm_status, message_data, raw_payload, received_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """
                ),
                values,
            )
            if cursor.rowcount != 1:
                return None

        return {
            "id": message_id,
            "event_id": event_id,
            "message_type": str(payload["messageType"]),
            "alarm_time": str(payload["alarmTime"]),
            "device_sn": _extract_field(message_data, "deviceSn"),
            "device_name": _extract_field(message_data, "deviceName"),
            "channel_id": _extract_field(message_data, "channelId"),
            "alarm_type": _extract_field(message_data, "alarmType"),
            "alarm_status": _extract_field(message_data, "alarmStatus"),
            "message_data": message_data,
            "received_at": received_at,
        }

    def list_messages(
        self,
        alarm_type: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> list[dict[str, Any]]:
        """按接收时间倒序分页查询报警消息。"""
        where = ""
        params: list[Any] = []
        if alarm_type is not None and alarm_type.strip():
            where = "WHERE alarm_type = ?"
            params.append(alarm_type.strip())

        params.extend([page_size, (page - 1) * page_size])
        with self._connection() as connection:
            rows = connection.execute(
                self.db.sql(
                    f"""
                    SELECT id, event_id, message_type, alarm_time, device_sn,
                           device_name, channel_id, alarm_type, alarm_status,
                           message_data, received_at
                    FROM device_messages
                    {where}
                    ORDER BY received_at DESC, id DESC
                    LIMIT ? OFFSET ?
                    """
                ),
                params,
            ).fetchall()

        messages: list[dict[str, Any]] = []
        for row in rows:
            try:
                message_data = json.loads(row["message_data"])
            except TypeError, json.JSONDecodeError:
                message_data = {}
            messages.append(
                {
                    "id": row["id"],
                    "event_id": row["event_id"],
                    "message_type": row["message_type"],
                    "alarm_time": row["alarm_time"],
                    "device_sn": row["device_sn"],
                    "device_name": row["device_name"],
                    "channel_id": row["channel_id"],
                    "alarm_type": row["alarm_type"],
                    "alarm_status": row["alarm_status"],
                    "message_data": message_data,
                    "received_at": row["received_at"],
                }
            )
        return messages

    def count_messages(self, alarm_type: str | None = None) -> int:
        """统计符合条件的报警消息数量。"""
        where = ""
        params: list[Any] = []
        if alarm_type is not None and alarm_type.strip():
            where = "WHERE alarm_type = ?"
            params.append(alarm_type.strip())

        with self._connection() as connection:
            row = connection.execute(
                self.db.sql(f"SELECT COUNT(*) AS count FROM device_messages {where}"),
                params,
            ).fetchone()
        return int(row["count"]) if row else 0

    def list_alarm_types(self) -> list[str]:
        """返回已收到的报警类型。"""
        with self._connection() as connection:
            rows = connection.execute(
                """
                SELECT DISTINCT alarm_type
                FROM device_messages
                WHERE alarm_type != ''
                ORDER BY alarm_type
                """
            ).fetchall()
        return [str(row["alarm_type"]) for row in rows]

    def summarize_alarm_types(self) -> list[dict[str, Any]]:
        """按报警类型统计全部消息数量。"""
        with self._connection() as connection:
            rows = connection.execute(
                """
                SELECT
                    CASE
                        WHEN alarm_type != '' THEN alarm_type
                        WHEN message_type = 'device_login_message' THEN 'online'
                        WHEN message_type = 'device_logout_message' THEN 'offline'
                        ELSE ''
                    END AS alarm_type,
                    COUNT(*) AS count
                FROM device_messages
                GROUP BY
                    CASE
                        WHEN alarm_type != '' THEN alarm_type
                        WHEN message_type = 'device_login_message' THEN 'online'
                        WHEN message_type = 'device_logout_message' THEN 'offline'
                        ELSE ''
                    END
                ORDER BY count DESC, alarm_type ASC
                """
            ).fetchall()
        return [
            {"alarm_type": str(row["alarm_type"]), "count": int(row["count"])}
            for row in rows
        ]


message_store = MessageStore()
