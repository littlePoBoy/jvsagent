from __future__ import annotations

import json
import uuid
from datetime import datetime
from pathlib import Path

from langchain_core.messages import AIMessage, HumanMessage

from app.config import settings
from app.db import Database

"""会话上下文管理。

使用 PostgreSQL 持久化会话和消息，进程重启后仍可读取历史记录。
测试可通过 database_path 显式使用临时 SQLite 文件。
"""


class Conversation:
    """单个会话。"""

    def __init__(self, conversation_id: str):
        self.id = conversation_id
        self.messages: list[dict] = []
        self.created_at = datetime.now().isoformat()
        self.device_context: dict = {}


class ConversationStore:
    """会话存储（PostgreSQL；测试可传 SQLite 路径）。"""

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
            self.database_path = Path(database_path or settings.conversations_db_path)
        self._conversations: dict[str, Conversation] = {}
        self.initialize()

    def initialize(self) -> None:
        """初始化会话数据库。"""
        if self._dsn:
            self.database_path = None
            self.db = Database(dsn=self._dsn)
        else:
            self.database_path = Path(self.database_path or settings.conversations_db_path)
            self.db = Database(sqlite_path=self.database_path)
        with self.db.connection() as connection:
            self.db.execute_script(connection, self._schema())

    def _schema(self) -> str:
        if self.db.is_postgres:
            return """
                CREATE TABLE IF NOT EXISTS conversations (
                    id TEXT PRIMARY KEY,
                    created_at TEXT NOT NULL,
                    device_context TEXT NOT NULL DEFAULT '{}'
                );

                CREATE TABLE IF NOT EXISTS conversation_messages (
                    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                    conversation_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    timestamp TEXT NOT NULL,
                    FOREIGN KEY(conversation_id)
                        REFERENCES conversations(id) ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS idx_conversation_messages_conversation_id
                ON conversation_messages(conversation_id, id);
            """
        return """
            CREATE TABLE IF NOT EXISTS conversations (
                id TEXT PRIMARY KEY,
                created_at TEXT NOT NULL,
                device_context TEXT NOT NULL DEFAULT '{}'
            );

            CREATE TABLE IF NOT EXISTS conversation_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                conversation_id TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                timestamp TEXT NOT NULL,
                FOREIGN KEY(conversation_id)
                    REFERENCES conversations(id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_conversation_messages_conversation_id
            ON conversation_messages(conversation_id, id);
        """

    def create(self) -> Conversation:
        """创建新会话。"""
        conv_id = str(uuid.uuid4())
        conv = Conversation(conv_id)
        with self.db.connection() as connection:
            connection.execute(
                self.db.sql(
                    """
                    INSERT INTO conversations (id, created_at, device_context)
                    VALUES (?, ?, ?)
                    """
                ),
                (conv.id, conv.created_at, json.dumps(conv.device_context)),
            )
        self._conversations[conv_id] = conv
        return conv

    def get(self, conversation_id: str) -> Conversation | None:
        """获取会话。"""
        cached = self._conversations.get(conversation_id)
        if cached is not None:
            return cached

        with self.db.connection() as connection:
            conversation_row = connection.execute(
                self.db.sql("SELECT * FROM conversations WHERE id = ?"),
                (conversation_id,),
            ).fetchone()
            if conversation_row is None:
                return None

            message_rows = connection.execute(
                self.db.sql(
                    """
                    SELECT role, content, timestamp
                    FROM conversation_messages
                    WHERE conversation_id = ?
                    ORDER BY id
                    """
                ),
                (conversation_id,),
            ).fetchall()

        conversation = Conversation(conversation_id)
        conversation.created_at = conversation_row["created_at"]
        conversation.device_context = json.loads(conversation_row["device_context"])
        conversation.messages = [dict(row) for row in message_rows]
        self._conversations[conversation_id] = conversation
        return conversation

    def get_or_create(self, conversation_id: str | None) -> Conversation:
        """获取或创建会话。"""
        if conversation_id:
            conversation = self.get(conversation_id)
            if conversation is not None:
                return conversation
        return self.create()

    def add_message(self, conversation_id: str, role: str, content: str):
        """向会话添加消息。"""
        conv = self.get(conversation_id)
        if conv:
            timestamp = datetime.now().isoformat()
            if self.db.is_postgres:
                insert_conversation = """
                    INSERT INTO conversations (id, created_at, device_context)
                    VALUES (?, ?, ?)
                    ON CONFLICT (id) DO NOTHING
                """
            else:
                insert_conversation = """
                    INSERT OR IGNORE INTO conversations
                        (id, created_at, device_context)
                    VALUES (?, ?, ?)
                """
            with self.db.connection() as connection:
                connection.execute(
                    self.db.sql(insert_conversation),
                    (conv.id, conv.created_at, json.dumps(conv.device_context)),
                )
                connection.execute(
                    self.db.sql(
                        """
                        INSERT INTO conversation_messages
                            (conversation_id, role, content, timestamp)
                        VALUES (?, ?, ?, ?)
                        """
                    ),
                    (conversation_id, role, content, timestamp),
                )
            conv.messages.append(
                {
                    "role": role,
                    "content": content,
                    "timestamp": timestamp,
                }
            )

    def get_langchain_messages(self, conversation_id: str) -> list:
        """将会话历史转换为 LangChain 消息格式，应用上下文窗口限制。"""
        conv = self.get(conversation_id)
        if not conv:
            return []

        # 只保留最近 N 轮对话
        max_messages = settings.max_context_turns * 2  # 每轮 = human + ai
        recent = conv.messages[-max_messages:]

        messages = []
        for msg in recent:
            if msg["role"] == "user":
                messages.append(HumanMessage(content=msg["content"]))
            elif msg["role"] == "assistant":
                messages.append(AIMessage(content=msg["content"]))
        return messages

    def get_history(self, conversation_id: str) -> list[dict]:
        """获取完整对话历史。"""
        conv = self.get(conversation_id)
        return conv.messages if conv else []

    def list_conversations(self) -> list[dict[str, str]]:
        """按创建时间倒序返回会话摘要。"""
        order_by = (
            "conversations.created_at DESC"
            if self.db.is_postgres
            else "conversations.created_at DESC, conversations.rowid DESC"
        )
        with self.db.connection() as connection:
            rows = connection.execute(
                f"""
                SELECT
                    conversations.id,
                    conversations.created_at,
                    COALESCE(
                        (
                            SELECT content
                            FROM conversation_messages
                            WHERE conversation_id = conversations.id
                            AND role = 'user'
                            ORDER BY id
                            LIMIT 1
                        ),
                        '新会话'
                    ) AS title
                FROM conversations
                ORDER BY {order_by}
                """
            ).fetchall()
        return [
            {
                "conversation_id": row["id"],
                "title": row["title"],
                "created_at": row["created_at"],
            }
            for row in rows
        ]


# 全局会话存储实例
conversation_store = ConversationStore()
