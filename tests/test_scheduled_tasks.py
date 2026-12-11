"""定时任务解析、持久化、API 与执行测试。"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage, HumanMessage
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from app.main import app
from app.observability.tracing import configure_tracing_for_tests, get_tracer
from app.scheduling.models import ScheduleDraft, ScheduledTask, ScheduledTaskRun, TaskStatus
from app.scheduling.parser import parse_schedule_prompt, validate_schedule_draft
from app.scheduling.repository import ScheduledTaskRepository
from app.scheduling.runner import run_scheduled_task
from app.scheduling.scheduler import ScheduledTaskScheduler


def make_draft(**overrides) -> ScheduleDraft:
    values = {
        "title": "每日设备状态简报",
        "instructions": "汇总在线和离线设备，并发送状态简报。",
        "schedule_expression": "0 9 * * *",
        "schedule_display": "每天 09:00",
        "timezone": "Asia/Shanghai",
        "needs_clarification": False,
        "clarification_question": "",
        "warnings": [],
    }
    values.update(overrides)
    return ScheduleDraft(**values)


def make_task(task_id: str = "task-1", **overrides) -> ScheduledTask:
    now = datetime.now(timezone.utc).isoformat()
    values = {
        "id": task_id,
        "title": "每日设备状态简报",
        "prompt": "每天早上 9 点汇总在线和离线设备",
        "instructions": "汇总在线和离线设备，并发送状态简报。",
        "schedule_expression": "0 9 * * *",
        "schedule_display": "每天 09:00",
        "timezone": "Asia/Shanghai",
        "status": TaskStatus.ACTIVE,
        "created_at": now,
        "updated_at": now,
        "next_run_at": None,
        "last_run_at": None,
    }
    values.update(overrides)
    return ScheduledTask(**values)


class FakeStructuredLLM:
    def __init__(self, result: ScheduleDraft):
        self.result = result
        self.prompt = ""

    async def ainvoke(self, prompt: str, config: dict | None = None) -> ScheduleDraft:
        self.prompt = prompt
        return self.result


async def test_schedule_parser_uses_structured_llm_output():
    result = make_draft()
    fake_llm = FakeStructuredLLM(result)

    with patch("app.scheduling.parser.create_schedule_parser_llm", return_value=fake_llm):
        parsed = await parse_schedule_prompt("每天早上 9 点汇总在线和离线设备")

    assert parsed == result
    assert "每天早上 9 点汇总在线和离线设备" in fake_llm.prompt


def test_schedule_draft_rejects_invalid_cron_and_timezone():
    with pytest.raises(ValueError, match="cron"):
        validate_schedule_draft(make_draft(schedule_expression="99 * * * *"))

    with pytest.raises(ValueError, match="时区"):
        validate_schedule_draft(make_draft(timezone="Not/AZone"))


def test_schedule_draft_requires_clarification_for_incomplete_schedule():
    draft = validate_schedule_draft(
        make_draft(
            schedule_expression="",
            schedule_display="",
            needs_clarification=True,
            clarification_question="请选择执行时间",
        )
    )

    assert draft.needs_clarification is True
    assert draft.clarification_question == "请选择执行时间"


def test_repository_persists_tasks_and_prevents_duplicate_runs(tmp_path: Path):
    repository = ScheduledTaskRepository(tmp_path / "scheduled-tasks.db")
    repository.initialize()
    task = make_task()
    scheduled_for = "2026-10-08T09:00:00+08:00"

    repository.create_task(task)
    loaded = repository.get_task(task.id)

    assert loaded == task
    assert repository.list_tasks() == [task]

    first_run, created = repository.create_run(task.id, scheduled_for)
    duplicate_run, duplicate_created = repository.create_run(task.id, scheduled_for)

    assert created is True
    assert duplicate_created is False
    assert duplicate_run.id == first_run.id

    repository.update_run(
        first_run.id,
        status="succeeded",
        finished_at="2026-10-08T09:00:03+08:00",
        result_summary="10 台在线，2 台离线",
    )

    assert repository.list_runs(task.id)[0].status == "succeeded"
    assert repository.list_runs(task.id)[0].result_summary == "10 台在线，2 台离线"


def test_repository_restart_keeps_tasks_and_filters_status(tmp_path: Path):
    database = tmp_path / "scheduled-tasks.db"
    repository = ScheduledTaskRepository(database)
    repository.initialize()
    repository.create_task(make_task("task-active"))
    repository.create_task(make_task("task-paused", status=TaskStatus.PAUSED))

    reopened = ScheduledTaskRepository(database)
    reopened.initialize()

    assert [task.id for task in reopened.list_tasks(TaskStatus.ACTIVE)] == ["task-active"]
    assert reopened.list_tasks(TaskStatus.PAUSED)[0].id == "task-paused"


class FakeAgent:
    def __init__(self):
        self.state = None

    async def ainvoke(self, state, config=None):
        self.state = state
        return {"messages": [AIMessage(content="设备状态简报已生成。")]}


async def test_run_scheduled_task_records_success_and_blocks_disabled_task(tmp_path: Path):
    repository = ScheduledTaskRepository(tmp_path / "scheduled-tasks.db")
    repository.initialize()
    task = make_task()
    repository.create_task(task)
    agent = FakeAgent()

    with patch("app.scheduling.runner.get_scheduled_agent", return_value=agent):
        await run_scheduled_task(
            task.id,
            scheduled_for="2026-10-08T09:00:00+08:00",
            repository=repository,
        )

    run = repository.list_runs(task.id)[0]
    assert run.status == "succeeded"
    assert run.result_summary == "设备状态简报已生成。"
    assert isinstance(agent.state["messages"][0], HumanMessage)

    repository.update_task_status(task.id, TaskStatus.PAUSED)
    with patch("app.scheduling.runner.get_scheduled_agent") as get_agent:
        await run_scheduled_task(
            task.id,
            scheduled_for="2026-10-08T10:00:00+08:00",
            repository=repository,
        )

    get_agent.assert_not_called()
    assert repository.list_runs(task.id)[0].status == "blocked"


async def test_scheduled_task_trace_is_independent_from_http_parent(tmp_path: Path):
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    configure_tracing_for_tests(provider)
    repository = ScheduledTaskRepository(tmp_path / "scheduled-tasks.db")
    repository.initialize()
    task = make_task()
    repository.create_task(task)

    with patch("app.scheduling.runner.get_scheduled_agent", return_value=FakeAgent()):
        with get_tracer("tests").start_as_current_span("POST /scheduled-tasks"):
            await run_scheduled_task(
                task.id,
                scheduled_for="2026-10-08T09:00:00+08:00",
                repository=repository,
            )

    scheduled = next(
        span for span in exporter.get_finished_spans() if span.name == "jvs.scheduled_task"
    )
    assert scheduled.parent is None


async def test_scheduler_registers_only_active_tasks(tmp_path: Path):
    repository = ScheduledTaskRepository(tmp_path / "scheduled-tasks.db")
    repository.initialize()
    repository.create_task(make_task("active-task"))
    repository.create_task(make_task("paused-task", status=TaskStatus.PAUSED))

    scheduler = ScheduledTaskScheduler(repository)
    scheduler.start()
    try:
        assert scheduler.has_job("active-task") is True
        assert scheduler.has_job("paused-task") is False
        scheduler.pause_task("active-task")
        assert scheduler.has_job("active-task") is False
    finally:
        scheduler.shutdown()


def test_scheduled_task_api_crud_and_manual_run(tmp_path: Path):
    repository = ScheduledTaskRepository(tmp_path / "scheduled-tasks.db")
    repository.initialize()
    draft = make_draft()
    task = make_task()
    repository.create_task(task)
    fake_service = MagicMock()
    fake_service.create_task.return_value = task
    fake_service.list_tasks.return_value = [task]
    fake_service.list_latest_runs.return_value = {}
    fake_service.set_task_status.return_value = make_task(status=TaskStatus.PAUSED)
    fake_service.delete_task.return_value = None
    fake_service.run_task = AsyncMock(
        return_value=repository.create_run(
            task.id,
            "2026-10-08T09:00:00+08:00",
        )[0]
    )

    with (
        patch("app.api.scheduled_tasks.parse_schedule_prompt", return_value=draft),
        patch("app.api.scheduled_tasks.task_service", fake_service),
        patch("app.main.scheduled_task_scheduler"),
    ):
        with TestClient(app) as client:
            preview = client.post(
                "/api/v1/scheduled-tasks/preview",
                json={"prompt": "每天早上 9 点汇总设备状态"},
            )
            created = client.post(
                "/api/v1/scheduled-tasks",
                json={"prompt": "每天早上 9 点汇总设备状态", "draft": draft.model_dump()},
            )
            listed = client.get("/api/v1/scheduled-tasks")
            paused = client.post("/api/v1/scheduled-tasks/task-1/pause")
            deleted = client.delete("/api/v1/scheduled-tasks/task-1")
            manual_run = client.post("/api/v1/scheduled-tasks/task-1/runs")

    assert preview.status_code == 200
    assert preview.json()["schedule_expression"] == "0 9 * * *"
    assert created.status_code == 201
    assert created.json()["id"] == "task-1"
    assert listed.json()["tasks"][0]["schedule"] == "每天 09:00"
    assert paused.json()["status"] == "paused"
    assert deleted.status_code == 204
    assert manual_run.status_code == 201


def test_repository_returns_latest_run_for_each_task(tmp_path: Path):
    repository = ScheduledTaskRepository(tmp_path / "scheduled-tasks.db")
    repository.initialize()
    task = make_task()
    repository.create_task(task)
    repository.create_run(task.id, "2026-10-07T09:00:00+08:00")
    repository.update_run(
        repository.list_runs(task.id)[0].id,
        status="failed",
        finished_at="2026-10-07T09:00:01+08:00",
        error="设备平台超时",
    )
    repository.create_run(task.id, "2026-10-08T09:00:00+08:00")
    repository.update_run(
        repository.list_runs(task.id)[0].id,
        status="succeeded",
        finished_at="2026-10-08T09:00:02+08:00",
        result_summary="设备状态正常",
    )

    latest_runs = repository.list_latest_runs()

    assert latest_runs[task.id].status == "succeeded"
    assert latest_runs[task.id].result_summary == "设备状态正常"


def test_scheduled_task_api_returns_last_run():
    task = make_task()
    run = ScheduledTaskRun(
        id="run-1",
        task_id=task.id,
        scheduled_for=datetime.fromisoformat("2026-10-08T09:00:00+08:00"),
        status="succeeded",
        started_at=datetime.fromisoformat("2026-10-08T09:00:00+08:00"),
        finished_at=datetime.fromisoformat("2026-10-08T09:00:02+08:00"),
        result_summary="设备状态正常",
    )
    fake_service = MagicMock()
    fake_service.list_tasks.return_value = [task]
    fake_service.list_latest_runs.return_value = {task.id: run}

    with (
        patch("app.api.scheduled_tasks.task_service", fake_service),
        patch("app.main.scheduled_task_scheduler"),
    ):
        with TestClient(app) as client:
            response = client.get("/api/v1/scheduled-tasks")

    assert response.status_code == 200
    assert response.json()["tasks"][0]["last_run"] == {
        "id": "run-1",
        "task_id": "task-1",
        "scheduled_for": "2026-10-08T09:00:00+08:00",
        "status": "succeeded",
        "started_at": "2026-10-08T09:00:00+08:00",
        "finished_at": "2026-10-08T09:00:02+08:00",
        "result_summary": "设备状态正常",
        "error": "",
    }
