from __future__ import annotations

import uuid
from datetime import datetime

from langchain_core.messages import AIMessage, HumanMessage

from app.config import settings

"""会话上下文管理。

开发阶段使用内存存储，接口可扩展为 Redis 等持久化方案。
"""


class Conversation:
    """单个会话。"""

    def __init__(self, conversation_id: str):
        self.id = conversation_id
        self.messages: list[dict] = []
        self.created_at = datetime.now().isoformat()
        self.device_context: dict = {}


class ConversationStore:
    """会话存储（内存实现）。"""

    def __init__(self):
        self._conversations: dict[str, Conversation] = {}

    def create(self) -> Conversation:
        """创建新会话。"""
        conv_id = str(uuid.uuid4())
        conv = Conversation(conv_id)
        self._conversations[conv_id] = conv
        return conv

    def get(self, conversation_id: str) -> Conversation | None:
        """获取会话。"""
        return self._conversations.get(conversation_id)

    def get_or_create(self, conversation_id: str | None) -> Conversation:
        """获取或创建会话。"""
        if conversation_id and conversation_id in self._conversations:
            return self._conversations[conversation_id]
        return self.create()

    def add_message(self, conversation_id: str, role: str, content: str):
        """向会话添加消息。"""
        conv = self.get(conversation_id)
        if conv:
            conv.messages.append(
                {
                    "role": role,
                    "content": content,
                    "timestamp": datetime.now().isoformat(),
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
        conversations = sorted(
            self._conversations.values(),
            key=lambda conversation: conversation.created_at,
            reverse=True,
        )
        return [
            {
                "conversation_id": conversation.id,
                "title": next(
                    (
                        message["content"]
                        for message in conversation.messages
                        if message["role"] == "user"
                    ),
                    "新会话",
                ),
                "created_at": conversation.created_at,
            }
            for conversation in conversations
        ]


# 全局会话存储实例
conversation_store = ConversationStore()
