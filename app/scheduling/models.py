from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field


class TaskStatus(str, Enum):
    ACTIVE = "active"
    PAUSED = "paused"


class ScheduleDraft(BaseModel):
    """自然语言解析后的任务草稿。"""

    title: str = Field(..., min_length=1, max_length=100)
    instructions: str = Field(..., min_length=1)
    schedule_expression: str = ""
    schedule_display: str = ""
    timezone: str = "Asia/Shanghai"
    needs_clarification: bool = False
    clarification_question: str = ""
    warnings: list[str] = Field(default_factory=list)


class ScheduledTask(BaseModel):
    """已持久化的周期任务。"""

    id: str
    title: str
    prompt: str
    instructions: str
    schedule_expression: str
    schedule_display: str
    timezone: str
    status: TaskStatus
    created_at: datetime
    updated_at: datetime
    next_run_at: datetime | None = None
    last_run_at: datetime | None = None


class ScheduledTaskRun(BaseModel):
    """一次定时或手动执行记录。"""

    id: str
    task_id: str
    scheduled_for: datetime
    status: Literal["running", "succeeded", "failed", "blocked", "missed"]
    started_at: datetime | None = None
    finished_at: datetime | None = None
    result_summary: str = ""
    error: str = ""
