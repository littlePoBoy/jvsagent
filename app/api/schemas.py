from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    """聊天请求。"""

    message: str = Field(..., min_length=1, description="用户消息")
    conversation_id: str | None = Field(None, description="会话 ID，为空则创建新会话")


class ApprovalRequest(BaseModel):
    """需要用户确认的敏感操作。"""

    approval_id: str
    action: str
    tool_name: str
    tool_call_id: str
    device_sn: str
    risk_level: str = "high"
    summary: str
    expires_at: str
    run_id: str | None = None
    trace_id: str | None = None


class ChatResponse(BaseModel):
    """聊天响应。"""

    reply: str = Field(..., description="Agent 回复")
    conversation_id: str = Field(..., description="会话 ID")
    tool_calls: list[str] = Field(default_factory=list, description="本次调用的工具列表")
    approval_required: ApprovalRequest | None = Field(
        None,
        description="需要用户确认的敏感操作",
    )
    run_id: str | None = Field(None, description="Agent 运行 ID")
    trace_id: str | None = Field(None, description="OpenTelemetry Trace ID")
    duration_ms: int | None = Field(None, description="Agent 运行耗时")


class ApprovalDecisionRequest(BaseModel):
    """用户对敏感操作的确认结果。"""

    decision: Literal["approve", "reject"]
    device_sn: str = Field(..., min_length=1, description="确认的设备序列号")


class ChatStreamEvent(BaseModel):
    """聊天 SSE 事件。"""

    event: Literal[
        "text",
        "reasoning",
        "tool_start",
        "tool_complete",
        "tool_error",
        "approval_required",
        "snapshot",
        "video",
        "done",
        "error",
    ]
    conversation_id: str
    content: str | None = None
    reasoning_content: str | None = None
    tool_name: str | None = None
    tool_call_id: str | None = None
    approval_id: str | None = None
    action: str | None = None
    risk_level: str | None = None
    summary: str | None = None
    expires_at: str | None = None
    device_sn: str | None = None
    image_url: str | None = None
    mode: str | None = None
    play_url: str | None = None
    channel_id: int | None = None
    start_time: str | None = None
    end_time: str | None = None
    reply: str | None = None
    tool_calls: list[str] | None = None
    error: str | None = None
    run_id: str | None = None
    trace_id: str | None = None
    span_id: str | None = None
    tool_span_id: str | None = None
    duration_ms: int | None = None


class KnowledgeUploadResponse(BaseModel):
    """知识库上传响应。"""

    chunks: int = Field(..., description="写入的文档块数量")
    message: str


class AlarmMessageResponse(BaseModel):
    """接收到的报警消息。"""

    id: str
    event_id: str
    message_type: str
    alarm_time: str
    device_sn: str
    device_name: str
    channel_id: str
    alarm_type: str
    alarm_status: str
    message_data: dict
    received_at: str


class AlarmTypeSummary(BaseModel):
    """按报警类型汇总的消息数量。"""

    alarm_type: str
    count: int


class AlarmMessageListResponse(BaseModel):
    """报警消息列表。"""

    messages: list[AlarmMessageResponse]
    alarm_types: list[str]
    alarm_type_summary: list[AlarmTypeSummary]
    total: int
    page: int
    page_size: int


class ConversationHistoryResponse(BaseModel):
    """对话历史响应。"""

    conversation_id: str
    messages: list[dict]


class ConversationSummary(BaseModel):
    """会话列表项。"""

    conversation_id: str
    title: str
    created_at: str


class ConversationListResponse(BaseModel):
    """会话列表响应。"""

    conversations: list[ConversationSummary]


class DeviceListResponse(BaseModel):
    """设备列表响应。"""

    total: int = Field(..., description="设备总数")
    page: int = Field(..., description="当前页码")
    items: list[dict] = Field(default_factory=list, description="设备列表")


class DeviceDetailResponse(BaseModel):
    """设备详情响应。"""

    data: dict = Field(..., description="设备详情")
