from __future__ import annotations

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # 豆包模型 (OpenAI 兼容格式)
    doubao_api_key: str = ""
    doubao_base_url: str = "https://ark.cn-beijing.volces.com/api/v3"
    doubao_model: str = "doubao-seed-evolving"

    # Milvus
    milvus_uri: str = "http://localhost:19530"
    milvus_collection: str = "cloudsee_docs"
    milvus_db: str = ""
    milvus_user: str = ""
    milvus_password: str = ""

    # Embedding
    embedding_model: str = "doubao-embedding"
    embedding_base_url: str = "https://ark.cn-beijing.volces.com/api/v3"
    embedding_concurrency: int = 8
    embedding_dimensions: int = 1024

    # 设备平台 API (占位)
    device_api_base_url: str = "http://localhost:8080/api/v1"
    device_api_key: str = ""

    # 慧视云开放平台 API
    cloudsee_base_url: str = "https://openapi.cloudsee.com"
    cloudsee_app_key: str = ""
    cloudsee_app_secret: str = ""

    # 会话管理
    max_context_turns: int = 20

    # SQLite
    scheduled_tasks_db_path: str = "data/scheduled-tasks.db"
    conversations_db_path: str = "data/conversations.db"

    # 日志
    log_level: str = "INFO"

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}


settings = Settings()
