from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.scheduling.models import (
    ScheduleDraft,
    ScheduledTask,
    ScheduledTaskRun,
    TaskStatus,
)
from app.scheduling.parser import parse_schedule_prompt, validate_schedule_draft
from app.scheduling.service import task_service

router = APIRouter(prefix="/scheduled-tasks", tags=["定时任务"])


class SchedulePreviewRequest(BaseModel):
    prompt: str = Field(..., min_length=1)


class ScheduledTaskCreateRequest(BaseModel):
    prompt: str = Field(..., min_length=1)
    draft: ScheduleDraft


class ScheduledTaskResponse(BaseModel):
    id: str
    title: str
    instructions: str
    schedule: str
    status: TaskStatus
    created_at: str
    next_run_at: str | None = None
    last_run_at: str | None = None
    last_run: ScheduledTaskRunResponse | None = None


class ScheduledTaskListResponse(BaseModel):
    tasks: list[ScheduledTaskResponse]


class ScheduledTaskRunResponse(BaseModel):
    id: str
    task_id: str
    scheduled_for: str
    status: str
    started_at: str | None = None
    finished_at: str | None = None
    result_summary: str = ""
    error: str = ""


class ScheduledTaskRunListResponse(BaseModel):
    runs: list[ScheduledTaskRunResponse]


def to_task_response(
    task: ScheduledTask,
    last_run: ScheduledTaskRun | None = None,
) -> ScheduledTaskResponse:
    return ScheduledTaskResponse(
        id=task.id,
        title=task.title,
        instructions=task.instructions,
        schedule=task.schedule_display,
        status=task.status,
        created_at=task.created_at.isoformat(),
        next_run_at=task.next_run_at.isoformat() if task.next_run_at else None,
        last_run_at=task.last_run_at.isoformat() if task.last_run_at else None,
        last_run=to_run_response(last_run) if last_run else None,
    )


def to_run_response(run: ScheduledTaskRun) -> ScheduledTaskRunResponse:
    return ScheduledTaskRunResponse(
        id=run.id,
        task_id=run.task_id,
        scheduled_for=run.scheduled_for.isoformat(),
        status=run.status,
        started_at=run.started_at.isoformat() if run.started_at else None,
        finished_at=run.finished_at.isoformat() if run.finished_at else None,
        result_summary=run.result_summary,
        error=run.error,
    )


@router.post("/preview", response_model=ScheduleDraft)
async def preview_schedule(body: SchedulePreviewRequest) -> ScheduleDraft:
    try:
        return await parse_schedule_prompt(body.prompt)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("", response_model=ScheduledTaskResponse, status_code=201)
def create_schedule(body: ScheduledTaskCreateRequest) -> ScheduledTaskResponse:
    try:
        draft = validate_schedule_draft(body.draft)
        task = task_service.create_task(body.prompt, draft)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return to_task_response(task)


@router.get("", response_model=ScheduledTaskListResponse)
def list_schedules(status: TaskStatus | None = None) -> ScheduledTaskListResponse:
    latest_runs = task_service.list_latest_runs()
    return ScheduledTaskListResponse(
        tasks=[
            to_task_response(task, latest_runs.get(task.id))
            for task in task_service.list_tasks(status)
        ]
    )


@router.post("/{task_id}/pause", response_model=ScheduledTaskResponse)
def pause_schedule(task_id: str) -> ScheduledTaskResponse:
    try:
        return to_task_response(task_service.set_task_status(task_id, TaskStatus.PAUSED))
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="定时任务不存在") from exc


@router.post("/{task_id}/resume", response_model=ScheduledTaskResponse)
def resume_schedule(task_id: str) -> ScheduledTaskResponse:
    try:
        return to_task_response(task_service.set_task_status(task_id, TaskStatus.ACTIVE))
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="定时任务不存在") from exc


@router.delete("/{task_id}", status_code=204)
def delete_schedule(task_id: str) -> None:
    try:
        task_service.delete_task(task_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="定时任务不存在") from exc


@router.post("/{task_id}/runs", response_model=ScheduledTaskRunResponse, status_code=201)
async def run_schedule(task_id: str) -> ScheduledTaskRunResponse:
    try:
        return to_run_response(await task_service.run_task(task_id))
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="定时任务不存在") from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.get("/{task_id}/runs", response_model=ScheduledTaskRunListResponse)
def list_schedule_runs(task_id: str) -> ScheduledTaskRunListResponse:
    try:
        return ScheduledTaskRunListResponse(
            runs=[to_run_response(run) for run in task_service.list_runs(task_id)]
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="定时任务不存在") from exc
