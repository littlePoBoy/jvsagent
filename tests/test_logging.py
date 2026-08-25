"""应用日志配置测试。"""

import logging

from app.config import settings
from app.logging import setup_logging


class TestSetupLogging:
    def test_attaches_handler_to_app_logger(self):
        setup_logging("INFO")
        app_logger = logging.getLogger("app")
        assert app_logger.level == logging.INFO
        assert app_logger.handlers
        assert app_logger.propagate is False

    def test_child_logger_propagates_to_app(self):
        setup_logging("INFO")
        child = logging.getLogger("app.rag.retriever")
        assert child.getEffectiveLevel() == logging.INFO

    def test_debug_level(self):
        setup_logging("DEBUG")
        try:
            assert logging.getLogger("app").level == logging.DEBUG
        finally:
            setup_logging(settings.log_level)

    def test_settings_default_log_level(self):
        assert settings.log_level.upper() in {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
