from __future__ import annotations

import logging
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.api.messages import router as messages_router
from app.api.routes import router
from app.api.scheduled_tasks import router as scheduled_tasks_router
from app.auth import AuthMiddleware
from app.auth import router as auth_router
from app.config import settings
from app.logging import setup_logging
from app.observability.filters import should_exclude_from_telemetry
from app.observability.middleware import TraceContextMiddleware
from app.observability.tracing import init_tracing, shutdown_tracing
from app.scheduling.service import scheduled_task_scheduler

setup_logging(settings.log_level)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_tracing()
    scheduled_task_scheduler.start()
    try:
        yield
    finally:
        scheduled_task_scheduler.shutdown()
        shutdown_tracing(settings.trace_flush_timeout_seconds * 1000)


app = FastAPI(
    title="JVS Agent",
    description="智能设备管理 Agent API",
    version="0.1.0",
    lifespan=lifespan,
    telemetry={
        # 关闭 fastapi.endpoint / fastapi.dependencies 等内部 Span，只保留请求级 Span。
        "operation_spans": False,
        # 健康检查和前端轮询不进入 Trace，避免把业务 Trace 淹没。
        "exclude": should_exclude_from_telemetry,
    },
)

app.add_middleware(TraceContextMiddleware)
app.add_middleware(AuthMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "traceparent", "X-Run-ID"],
    expose_headers=["X-Run-ID", "X-Trace-ID"],
)

app.include_router(router, prefix="/api/v1")
app.include_router(messages_router, prefix="/api/v1")
app.include_router(scheduled_tasks_router, prefix="/api/v1")
app.include_router(auth_router, prefix="/api/v1")

logger.info("应用启动 log_level=%s", settings.log_level)


@app.middleware("http")
async def log_requests(request: Request, call_next):
    if request.url.path == "/health":
        return await call_next(request)

    start = time.perf_counter()
    logger.info("请求开始 %s %s", request.method, request.url.path)
    try:
        response = await call_next(request)
    except Exception:
        elapsed = time.perf_counter() - start
        logger.exception(
            "请求异常 %s %s elapsed=%.2fs",
            request.method,
            request.url.path,
            elapsed,
        )
        raise
    elapsed = time.perf_counter() - start
    logger.info(
        "请求结束 %s %s status=%s elapsed=%.2fs",
        request.method,
        request.url.path,
        response.status_code,
        elapsed,
    )
    return response


@app.get("/health")
async def health():
    return {"status": "ok"}
