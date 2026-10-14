from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass


@dataclass(frozen=True)
class RunContext:
    """一次 Agent 执行的业务关联信息。"""

    run_id: str
    conversation_id: str
    thread_id: str
    trigger: str = "interactive"
    user_id: str = "anonymous"
    task_id: str | None = None
    approval_id: str | None = None


_run_context: ContextVar[RunContext | None] = ContextVar("jvs_run_context", default=None)


def current_run_context() -> RunContext | None:
    return _run_context.get()


@contextmanager
def bind_run_context(context: RunContext) -> Iterator[RunContext]:
    token = _run_context.set(context)
    try:
        yield context
    finally:
        _run_context.reset(token)
