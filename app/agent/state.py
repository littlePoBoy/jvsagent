from __future__ import annotations

from langgraph.graph.message import MessagesState


class AgentState(MessagesState):
    """Agent 状态，继承 MessagesState 自动管理消息列表。"""

    conversation_id: str
    device_context: dict  # 当前操作的设备上下文信息
