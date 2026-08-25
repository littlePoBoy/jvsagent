from __future__ import annotations

from typing import Annotated

from langchain_core.messages import AnyMessage
from langgraph.graph import add_messages
from langgraph.graph.message import MessagesState


class AgentState(MessagesState):
    """Agent 状态，继承 MessagesState 自动管理消息列表。"""

    conversation_id: str
    device_context: dict  # 当前操作的设备上下文信息
