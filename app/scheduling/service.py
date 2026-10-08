from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4
from zoneinfo import ZoneInfo

from apscheduler.triggers.cron import CronTrigger

from app.config import settings
from app.scheduling.models import (
    ScheduleDraft,
    ScheduledTask,
    ScheduledTaskRun,
    TaskStatus,
)
from app.scheduling.parser import validate_schedule_draft
from app.scheduling.repository import ScheduledTaskRepository
from app.scheduling.runner import run_scheduled_task
from app.scheduling.scheduler import ScheduledTaskScheduler


class ScheduledTaskService:
    """协调任务持久化、调度注册与手动执行。"""

    def __init__(
        self,
        repository: ScheduledTaskRepository,
        scheduler: ScheduledTaskScheduler,
    ):
        self.repository = repository
        self.scheduler = scheduler

    def create_task(self, prompt: str, draft: ScheduleDraft) -> ScheduledTask:
        validated = validate_schedule_draft(draft)
        if validated.needs_clarification:
            raise ValueError(validated.clarification_question or "任务时间不明确")

        now = datetime.now(timezone.utc)
        task = ScheduledTask(
            id=str(uuid4()),
            title=validated.title,
            prompt=prompt.strip(),
            instructions=validated.instructions,
            schedule_expression=validated.schedule_expression,
            schedule_display=validated.schedule_display,
            timezone=validated.timezone,
            status=TaskStatus.ACTIVE,
            created_at=now,
            updated_at=now,
            next_run_at=self._next_run_at(validated),
        )
        self.repository.create_task(task)
        self.scheduler.register_task(task)
        return task

    def list_tasks(self, status: TaskStatus | None = None) -> list[ScheduledTask]:
        return self.repository.list_tasks(status)

    def set_task_status(self, task_id: str, status: TaskStatus) -> ScheduledTask:
        task = self.repository.get_task(task_id)
        if task is None:
            raise KeyError(task_id)

        updated = self.repository.update_task_status(
            task_id,
            status,
            next_run_at=self._next_run_at_from_task(task) if status == TaskStatus.ACTIVE else None,
        )
        if updated is None:
            raise KeyError(task_id)

        if status == TaskStatus.PAUSED:
            self.scheduler.pause_task(task_id)
        else:
            self.scheduler.resume_task(updated)
        return updated

    def delete_task(self, task_id: str) -> None:
        if not self.repository.delete_task(task_id):
            raise KeyError(task_id)
        self.scheduler.remove_task(task_id)

    async def run_task(self, task_id: str) -> ScheduledTaskRun:
        if self.repository.get_task(task_id) is None:
            raise KeyError(task_id)

        scheduled_for = datetime.now(timezone.utc).isoformat()
        run = await run_scheduled_task(
            task_id,
            scheduled_for=scheduled_for,
            repository=self.repository,
        )
        if run is None:
            raise RuntimeError("任务运行记录创建失败")
        return run

    def list_latest_runs(self) -> dict[str, ScheduledTaskRun]:
        return self.repository.list_latest_runs()

    def list_runs(self, task_id: str) -> list[ScheduledTaskRun]:
        if self.repository.get_task(task_id) is None:
            raise KeyError(task_id)
        return self.repository.list_runs(task_id)

    @staticmethod
    def _next_run_at(draft: ScheduleDraft) -> datetime:
        trigger = CronTrigger.from_crontab(
            draft.schedule_expression,
            timezone=ZoneInfo(draft.timezone),
        )
        return trigger.get_next_fire_time(None, datetime.now(timezone.utc))

    def _next_run_at_from_task(self, task: ScheduledTask) -> datetime:
        return self._next_run_at(
            ScheduleDraft(
                title=task.title,
                instructions=task.instructions,
                schedule_expression=task.schedule_expression,
                schedule_display=task.schedule_display,
                timezone=task.timezone,
            )
        )


scheduled_task_repository = ScheduledTaskRepository(settings.scheduled_tasks_db_path)
scheduled_task_scheduler = ScheduledTaskScheduler(scheduled_task_repository)
task_service = ScheduledTaskService(
    scheduled_task_repository,
    scheduled_task_scheduler,
)
