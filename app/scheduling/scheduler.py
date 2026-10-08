from __future__ import annotations

from zoneinfo import ZoneInfo

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from app.scheduling.models import ScheduledTask, TaskStatus
from app.scheduling.repository import ScheduledTaskRepository
from app.scheduling.runner import run_scheduled_task


class ScheduledTaskScheduler:
    """管理单进程内的周期任务。"""

    def __init__(self, repository: ScheduledTaskRepository):
        self.repository = repository
        self.scheduler = AsyncIOScheduler(timezone="UTC")

    def start(self) -> None:
        self.repository.initialize()
        self.scheduler.start()
        for task in self.repository.list_tasks(TaskStatus.ACTIVE):
            self._add_job(task)

    def shutdown(self) -> None:
        if self.scheduler.running:
            self.scheduler.shutdown(wait=False)

    def register_task(self, task: ScheduledTask) -> None:
        self.remove_task(task.id)
        if task.status == TaskStatus.ACTIVE:
            self._add_job(task)

    def pause_task(self, task_id: str) -> None:
        self.remove_task(task_id)

    def resume_task(self, task: ScheduledTask) -> None:
        self.register_task(task)

    def remove_task(self, task_id: str) -> None:
        if self.scheduler.get_job(task_id):
            self.scheduler.remove_job(task_id)

    def has_job(self, task_id: str) -> bool:
        return self.scheduler.get_job(task_id) is not None

    def _add_job(self, task: ScheduledTask) -> None:
        trigger = CronTrigger.from_crontab(
            task.schedule_expression,
            timezone=ZoneInfo(task.timezone),
        )
        job = self.scheduler.add_job(
            run_scheduled_task,
            trigger=trigger,
            id=task.id,
            args=[task.id],
            kwargs={"repository": self.repository},
            replace_existing=True,
            max_instances=1,
            coalesce=True,
            misfire_grace_time=3600,
        )
        self.repository.update_task_status(
            task.id,
            task.status,
            next_run_at=job.next_run_time,
            last_run_at=task.last_run_at,
        )
