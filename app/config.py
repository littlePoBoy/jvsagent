from __future__ import annotations

from pydantic import Field
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # 豆包模型 (OpenAI 兼容格式)
    doubao_api_key: str = ""
    doubao_base_url: str = "https://ark.cn-beijing.volces.com/api/v3"
    doubao_model: str = "doubao-seed-evolving"
    model_provider: str = "volcengine"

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

    # 访问密码 / 登录会话（access_password 为空时关闭登录校验）
    access_password: str = ""
    session_secret: str = ""
    session_ttl_seconds: int = Field(default=604800, ge=60)
    session_cookie_secure: bool = False
    login_max_attempts: int = Field(default=10, ge=1)
    login_window_seconds: int = Field(default=300, ge=1)

    # PostgreSQL（生产）；为空时回退到 SQLite（测试/本地调试）
    postgres_dsn: str = ""

    # SQLite（仅测试或本地调试使用）
    scheduled_tasks_db_path: str = "data/scheduled-tasks.db"
    messages_db_path: str = "data/messages.db"
    conversations_db_path: str = "data/conversations.db"

    # 部署版本（由 CI/CD 注入；本地默认 dev）
    git_commit: str = "dev"

    # 日志
    log_level: str = "INFO"

    # Phoenix / Agent Observability
    phoenix_enabled: bool = False
    phoenix_collector_endpoint: str = "http://localhost:6006"
    phoenix_project_name: str = "jvs-agent"
    phoenix_api_key: str = ""

    # OpenTelemetry
    otel_service_name: str = "jvs-agent"
    otel_service_version: str = "0.1.0"
    trace_sample_rate: float = Field(default=1.0, ge=0.0, le=1.0)
    trace_flush_timeout_seconds: int = Field(default=5, ge=1)

    # Trace 采集与脱敏
    # 默认不采集对话内容；开启后提示词和模型输出会发送到遥测后端，请先评估隐私合规。
    trace_capture_inputs: bool = False
    trace_capture_outputs: bool = False
    trace_capture_prompts: bool = False
    trace_capture_tool_definitions: bool = False
    trace_capture_images: bool = False
    trace_max_value_chars: int = Field(default=8000, ge=1000)
    # 逗号分隔的路径前缀；健康检查和前端轮询默认不进入 Trace。
    trace_exclude_paths: str = (
        "/health,/api/v1/auth/status,/api/v1/scheduled-tasks,/api/v1/messages,/api/v1/conversations"
    )

    model_config = {
        "env_file": ".env",
        "env_file_encoding": "utf-8",
        "extra": "ignore",
    }


settings = Settings()
