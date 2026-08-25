# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

JVS Agent — a LangChain-based intelligent agent platform for open device management. The agent provides natural-language access to device-level capabilities including:

- **PTZ Control** — pan, tilt, zoom operations on cameras
- **Video Encoding** — configure codec, resolution, bitrate, frame rate
- **Device Management** — rename devices, query device info and status
- **Video Playback** — retrieve and stream recorded video
- **Device Patrol** — automated inspection workflows across device fleets
- **RAG Knowledge Base** — retrieve platform documentation and integration guides via retrieval-augmented generation
- **Platform Integration** — assist users in integrating platform APIs and SDKs

## Tech Stack

- **Agent Framework**: LangChain + LangGraph
- **Language**: Python 3.10+
- **Package Manager**: uv
- **API Framework**: FastAPI
- **Vector Store**: Milvus (via langchain-milvus)
- **LLM**: 豆包模型 (OpenAI 兼容格式)

## Build & Run Commands

```bash
# Install dependencies
uv sync --extra dev

# Run the agent API server
uv run uvicorn app.main:app --reload

# Run tests
uv run pytest

# Run a single test file
uv run pytest tests/test_tools.py

# Run a single test
uv run pytest tests/test_tools.py::TestPTZTool::test_invalid_direction -v

# Lint
uv run ruff check .
uv run ruff format .
```

## Architecture

```
app/
├── main.py                  # FastAPI 入口
├── config.py                # pydantic-settings 配置
├── agent/
│   ├── graph.py             # LangGraph 状态图 (START → agent → tools → agent → END)
│   ├── state.py             # AgentState (MessagesState + conversation_id + device_context)
│   ├── prompts.py           # 系统提示词
│   └── tools/
│       ├── _http.py         # 设备平台 HTTP 客户端 (占位实现，后续替换)
│       ├── ptz.py           # 云台控制
│       ├── encoding.py      # 视频编码设置
│       ├── device.py        # 设备信息/重命名
│       ├── playback.py      # 视频调阅
│       ├── patrol.py        # 设备巡检
│       └── platform.py      # 平台集成文档查询
├── rag/
│   ├── loader.py            # 文档加载 (Markdown + PDF)
│   ├── splitter.py          # 文本分块
│   └── retriever.py         # Milvus 检索器 + 暴露为 LangChain Tool
├── api/
│   ├── routes.py            # POST /chat, POST /knowledge/upload, GET /conversations/{id}/history
│   └── schemas.py           # Pydantic 请求/响应模型
└── memory/
    └── conversation.py      # 会话上下文管理 (内存存储，可扩展为 Redis)
```

### Key Design Decisions

- **One tool per capability**: each device action is a separate `@tool` with docstrings — the LLM selects tools based on user intent.
- **LangGraph orchestration**: state graph with `agent_node` → conditional `tool_node` routing, supports multi-step workflows.
- **HTTP placeholder**: `tools/_http.py` is the single point for device API calls — swap this file to connect real APIs.
- **RAG as a tool**: `search_knowledge_base` is a LangChain tool, so the agent autonomously decides when to consult docs vs. call device APIs.
- **Context window**: `memory/conversation.py` keeps last N turns per conversation, pruning older messages.

## API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| POST | `/api/v1/chat` | Send message to agent |
| POST | `/api/v1/knowledge/upload` | Upload document to RAG |
| GET | `/api/v1/conversations/{id}/history` | Get conversation history |
| GET | `/health` | Health check |

## Environment Variables

Copy `.env.example` to `.env` and configure:

- `DOUBAO_API_KEY` — 豆包 API key
- `DOUBAO_BASE_URL` — 豆包 API endpoint
- `DOUBAO_MODEL` — model name
- `MILVUS_URI` — Milvus connection URI
- `DEVICE_API_BASE_URL` — device platform API base URL
