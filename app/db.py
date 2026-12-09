from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any


class Database:
    """数据库连接封装。

    生产环境使用 PostgreSQL；测试或本地调试仍可显式传入 SQLite 路径。
    """

    def __init__(
        self,
        *,
        dsn: str | None = None,
        sqlite_path: str | Path | None = None,
    ) -> None:
        self.dsn = (dsn or "").strip() or None
        self.sqlite_path = Path(sqlite_path) if sqlite_path is not None else None
        if self.dsn is None and self.sqlite_path is None:
            raise ValueError("必须提供 PostgreSQL DSN 或 SQLite 路径")

    @property
    def is_postgres(self) -> bool:
        return self.dsn is not None

    def sql(self, query: str) -> str:
        """将 SQLite 风格的 ? 占位符转换为 PostgreSQL 的 %s。"""
        return query.replace("?", "%s") if self.is_postgres else query

    @contextmanager
    def connection(self) -> Iterator[Any]:
        if self.dsn is not None:
            import psycopg
            from psycopg.rows import dict_row

            connection = psycopg.connect(self.dsn, row_factory=dict_row)
        else:
            assert self.sqlite_path is not None
            self.sqlite_path.parent.mkdir(parents=True, exist_ok=True)
            connection = sqlite3.connect(self.sqlite_path)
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
    def execute_script(connection: Any, script: str) -> None:
        """执行多条 DDL；SQLite 与 psycopg 都支持逐条 execute。"""
        for statement in script.split(";"):
            statement = statement.strip()
            if statement:
                connection.execute(statement)
