from __future__ import annotations

import logging
import sys

from opentelemetry import trace

from app.observability.context import current_run_context


class TraceContextFilter(logging.Filter):
    """将统一 Trace Context 写入本地结构化日志。"""

    def filter(self, record: logging.LogRecord) -> bool:
        span_context = trace.get_current_span().get_span_context()
        run_context = current_run_context()
        record.trace_id = format(span_context.trace_id, "032x") if span_context.is_valid else ""
        record.run_id = run_context.run_id if run_context else ""
        return True


def setup_logging(level: str = "INFO") -> None:
    """配置应用日志，确保 uvicorn 下 app.* 日志能输出到 stdout。"""
    log_level = getattr(logging, level.upper(), logging.INFO)
    formatter = logging.Formatter(
        fmt=(
            "%(asctime)s %(levelname)s [%(name)s] "
            "trace_id=%(trace_id)s run_id=%(run_id)s %(message)s"
        ),
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    trace_filter = TraceContextFilter()

    app_logger = logging.getLogger("app")
    app_logger.setLevel(log_level)
    app_logger.propagate = False

    if not app_logger.handlers:
        handler = logging.StreamHandler(sys.stdout)
        handler.setLevel(log_level)
        handler.setFormatter(formatter)
        handler.addFilter(trace_filter)
        app_logger.addHandler(handler)
        return

    for handler in app_logger.handlers:
        handler.setLevel(log_level)
        handler.setFormatter(formatter)
        if not any(isinstance(item, TraceContextFilter) for item in handler.filters):
            handler.addFilter(trace_filter)
