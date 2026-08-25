from __future__ import annotations

import logging
import sys


def setup_logging(level: str = "INFO") -> None:
    """配置应用日志，确保 uvicorn 下 app.* 日志能输出到 stdout。"""
    log_level = getattr(logging, level.upper(), logging.INFO)
    formatter = logging.Formatter(
        fmt="%(asctime)s %(levelname)s [%(name)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    app_logger = logging.getLogger("app")
    app_logger.setLevel(log_level)
    app_logger.propagate = False

    if not app_logger.handlers:
        handler = logging.StreamHandler(sys.stdout)
        handler.setLevel(log_level)
        handler.setFormatter(formatter)
        app_logger.addHandler(handler)
        return

    for handler in app_logger.handlers:
        handler.setLevel(log_level)
