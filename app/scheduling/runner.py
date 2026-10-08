from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4
from zoneinfo import ZoneInfo

from apscheduler.triggers.cron import CronTrigger
from langchain_core.messages import HumanMessage

from app.agent.graph import get_scheduled_agent
from app.scheduling.models import ScheduledTaskRun, TaskStatus
from app.scheduling.repository import ScheduledTaskRepository

logger = logging.getLogger(__name__)


async def run_scheduled_task(
    task_id: str,
    *,
    scheduled_for: str | None = None,
    repository: ScheduledTaskRepository,
    agent: Any | None = None,
) -> ScheduledTaskRun | None:
    """执行一次定时任务，并保存可查询的运行摘要。"""
    task = repository.get_task(task_id)
    if task is None:
        return

    occurrence = scheduled_for or datetime.now(timezone.utc).isoformat()
    started_at = datetime.now(timezone.utc).isoformat()
    run, created = repository.create_run(
        task_id,
        occurrence,
        started_at=started_at,
    )
    if not created:
        return run

    if task.status != TaskStatus.ACTIVE:
        return repository.update_run(
            run.id,
            status="blocked",
            finished_at=datetime.now(timezone.utc).isoformat(),
            error="任务已暂停或删除",
        )

    try:
        active_agent = agent or get_scheduled_agent()
        result = await active_agent.ainvoke(
            {"messages": [HumanMessage(content=task.instructions)]},
            config={"configurable": {"thread_id": f"scheduled-{uuid4()}"}},
        )
        messages = result.get("messages", [])
        summary = str(messages[-1].content) if messages else "任务执行完成"
        completed = repository.update_run(
            run.id,
            status="succeeded",
            finished_at=datetime.now(timezone.utc).isoformat(),
            result_summary=summary,
        )
        trigger = CronTrigger.from_crontab(
            task.schedule_expression,
            timezone=ZoneInfo(task.timezone),
        )
        repository.update_task_status(
            task_id,
            TaskStatus.ACTIVE,
            next_run_at=trigger.get_next_fire_time(None, datetime.now(timezone.utc)),
            last_run_at=datetime.fromisoformat(started_at),
        )
        return completed
    except Exception as exc:
        logger.exception("定时任务执行失败 task_id=%s", task_id)
        return repository.update_run(
            run.id,
            status="failed",
            finished_at=datetime.now(timezone.utc).isoformat(),
            error=str(exc),
        )
