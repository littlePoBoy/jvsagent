from __future__ import annotations

from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from apscheduler.triggers.cron import CronTrigger
from pydantic import ValidationError

from app.agent.graph import create_llm
from app.observability.callbacks import ObservabilityCallbackHandler
from app.observability.prompt import prompt_metadata
from app.scheduling.models import ScheduleDraft

SCHEDULE_PARSER_PROMPT = """将用户的定时任务描述解析为结构化调度草稿。
只支持周期性 cron 任务。必须给出五字段 cron 表达式，并使用 24 小时制。
如果执行频率或时间不明确，不要猜测，设置 needs_clarification=true 并给出中文澄清问题。
title 应简短描述任务，instructions 是执行任务时交给 Agent 的完整指令。
时间统一使用 Asia/Shanghai。"""


def create_schedule_parser_llm() -> Any:
    """创建用于解析定时任务的结构化输出模型。"""
    return create_llm().with_structured_output(ScheduleDraft)


def validate_schedule_draft(draft: ScheduleDraft) -> ScheduleDraft:
    """校验模型输出，确保调度规则可以被调度器执行。"""
    if draft.needs_clarification:
        if not draft.clarification_question.strip():
            raise ValueError("需要澄清时必须提供 clarification_question")
        return draft

    if not draft.schedule_display.strip():
        raise ValueError("缺少任务执行时间展示文本")

    try:
        CronTrigger.from_crontab(draft.schedule_expression)
    except (ValueError, TypeError) as exc:
        raise ValueError("cron 表达式无效") from exc

    try:
        ZoneInfo(draft.timezone)
    except ZoneInfoNotFoundError as exc:
        raise ValueError("时区无效") from exc

    return draft


async def parse_schedule_prompt(prompt: str) -> ScheduleDraft:
    """使用结构化 LLM 将自然语言转换成调度草稿。"""
    normalized = prompt.strip()
    if not normalized:
        raise ValueError("任务描述不能为空")

    try:
        result = await create_schedule_parser_llm().ainvoke(
            f"{SCHEDULE_PARSER_PROMPT}\n\n用户描述：{normalized}",
            config={
                "callbacks": [ObservabilityCallbackHandler()],
                "run_name": "schedule-parser",
                "metadata": {
                    **prompt_metadata(SCHEDULE_PARSER_PROMPT, "schedule-parser"),
                },
            },
        )
        draft = (
            result if isinstance(result, ScheduleDraft) else ScheduleDraft.model_validate(result)
        )
        return validate_schedule_draft(draft)
    except ValidationError as exc:
        raise ValueError("模型返回的任务草稿格式无效") from exc
