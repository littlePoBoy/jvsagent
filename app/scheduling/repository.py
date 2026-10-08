from __future__ import annotations

import sqlite3
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from app.scheduling.models import ScheduledTask, ScheduledTaskRun, TaskStatus


def _parse_datetime(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value) if value else None


class ScheduledTaskRepository:
    """SQLite 任务和运行记录存储。"""

    def __init__(self, database_path: str | Path):
        self.database_path = Path(database_path)

    def initialize(self) -> None:
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connection() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS scheduled_tasks (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    prompt TEXT NOT NULL,
                    instructions TEXT NOT NULL,
                    schedule_expression TEXT NOT NULL,
                    schedule_display TEXT NOT NULL,
                    timezone TEXT NOT NULL,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    next_run_at TEXT,
                    last_run_at TEXT
                );

                CREATE TABLE IF NOT EXISTS scheduled_task_runs (
                    id TEXT PRIMARY KEY,
                    task_id TEXT NOT NULL,
                    scheduled_for TEXT NOT NULL,
                    status TEXT NOT NULL,
                    started_at TEXT,
                    finished_at TEXT,
                    result_summary TEXT NOT NULL DEFAULT '',
                    error TEXT NOT NULL DEFAULT '',
                    UNIQUE(task_id, scheduled_for),
                    FOREIGN KEY(task_id) REFERENCES scheduled_tasks(id) ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS idx_scheduled_task_runs_task_id
                ON scheduled_task_runs(task_id, scheduled_for DESC);
                """
            )

    def create_task(self, task: ScheduledTask) -> ScheduledTask:
        with self._connection() as connection:
            connection.execute(
                """
                INSERT INTO scheduled_tasks (
                    id, title, prompt, instructions, schedule_expression,
                    schedule_display, timezone, status, created_at, updated_at,
                    next_run_at, last_run_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                self._task_values(task),
            )
        return task

    def get_task(self, task_id: str) -> ScheduledTask | None:
        with self._connection() as connection:
            row = connection.execute(
                "SELECT * FROM scheduled_tasks WHERE id = ?", (task_id,)
            ).fetchone()
        return self._task_from_row(row) if row else None

    def list_tasks(self, status: TaskStatus | None = None) -> list[ScheduledTask]:
        query = "SELECT * FROM scheduled_tasks"
        params: tuple[str, ...] = ()
        if status is not None:
            query += " WHERE status = ?"
            params = (status.value,)
        query += " ORDER BY created_at DESC"

        with self._connection() as connection:
            rows = connection.execute(query, params).fetchall()
        return [self._task_from_row(row) for row in rows]

    def update_task_status(
        self,
        task_id: str,
        status: TaskStatus,
        *,
        next_run_at: datetime | None = None,
        last_run_at: datetime | None = None,
    ) -> ScheduledTask | None:
        now = datetime.now(timezone.utc)
        with self._connection() as connection:
            connection.execute(
                """
                UPDATE scheduled_tasks
                SET status = ?, updated_at = ?, next_run_at = ?,
                    last_run_at = COALESCE(?, last_run_at)
                WHERE id = ?
                """,
                (
                    status.value,
                    now.isoformat(),
                    next_run_at.isoformat() if next_run_at else None,
                    last_run_at.isoformat() if last_run_at else None,
                    task_id,
                ),
            )
        return self.get_task(task_id)

    def list_latest_runs(self) -> dict[str, ScheduledTaskRun]:
        with self._connection() as connection:
            rows = connection.execute(
                """
                SELECT * FROM (
                    SELECT
                        *,
                        ROW_NUMBER() OVER (
                            PARTITION BY task_id
                            ORDER BY julianday(scheduled_for) DESC
                        ) AS run_rank
                    FROM scheduled_task_runs
                )
                WHERE run_rank = 1
                """
            ).fetchall()
        return {row["task_id"]: self._run_from_row(row) for row in rows}

    def delete_task(self, task_id: str) -> bool:
        with self._connection() as connection:
            cursor = connection.execute("DELETE FROM scheduled_tasks WHERE id = ?", (task_id,))
        return cursor.rowcount > 0

    def create_run(
        self,
        task_id: str,
        scheduled_for: str,
        *,
        status: str = "running",
        started_at: str | None = None,
    ) -> tuple[ScheduledTaskRun, bool]:
        run_id = str(uuid.uuid4())
        with self._connection() as connection:
            cursor = connection.execute(
                """
                INSERT OR IGNORE INTO scheduled_task_runs (
                    id, task_id, scheduled_for, status, started_at
                ) VALUES (?, ?, ?, ?, ?)
                """,
                (run_id, task_id, scheduled_for, status, started_at),
            )
            created = cursor.rowcount == 1
            row = connection.execute(
                """
                SELECT * FROM scheduled_task_runs
                WHERE task_id = ? AND scheduled_for = ?
                """,
                (task_id, scheduled_for),
            ).fetchone()
        return self._run_from_row(row), created

    def update_run(
        self,
        run_id: str,
        *,
        status: str,
        finished_at: str | None = None,
        result_summary: str = "",
        error: str = "",
    ) -> ScheduledTaskRun | None:
        with self._connection() as connection:
            connection.execute(
                """
                UPDATE scheduled_task_runs
                SET status = ?, finished_at = ?, result_summary = ?, error = ?
                WHERE id = ?
                """,
                (status, finished_at, result_summary, error, run_id),
            )
            row = connection.execute(
                "SELECT * FROM scheduled_task_runs WHERE id = ?", (run_id,)
            ).fetchone()
        return self._run_from_row(row) if row else None

    def list_runs(self, task_id: str) -> list[ScheduledTaskRun]:
        with self._connection() as connection:
            rows = connection.execute(
                """
                SELECT * FROM scheduled_task_runs
                WHERE task_id = ?
                ORDER BY scheduled_for DESC
                """,
                (task_id,),
            ).fetchall()
        return [self._run_from_row(row) for row in rows]

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.database_path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    @staticmethod
    def _task_values(task: ScheduledTask) -> tuple[object, ...]:
        return (
            task.id,
            task.title,
            task.prompt,
            task.instructions,
            task.schedule_expression,
            task.schedule_display,
            task.timezone,
            task.status.value,
            task.created_at.isoformat(),
            task.updated_at.isoformat(),
            task.next_run_at.isoformat() if task.next_run_at else None,
            task.last_run_at.isoformat() if task.last_run_at else None,
        )

    @staticmethod
    def _task_from_row(row: sqlite3.Row) -> ScheduledTask:
        values = dict(row)
        values["status"] = TaskStatus(values["status"])
        values["created_at"] = _parse_datetime(values["created_at"])
        values["updated_at"] = _parse_datetime(values["updated_at"])
        values["next_run_at"] = _parse_datetime(values["next_run_at"])
        values["last_run_at"] = _parse_datetime(values["last_run_at"])
        return ScheduledTask(**values)

    @staticmethod
    def _run_from_row(row: sqlite3.Row) -> ScheduledTaskRun:
        values = dict(row)
        values["scheduled_for"] = _parse_datetime(values["scheduled_for"])
        values["started_at"] = _parse_datetime(values["started_at"])
        values["finished_at"] = _parse_datetime(values["finished_at"])
        return ScheduledTaskRun(**values)
