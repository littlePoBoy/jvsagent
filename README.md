# JVS Agent — 智能设备管理助手

一个基于 LangChain 的 AI Agent，能通过自然语言帮你管理视频监控设备。

你可以对它说：
- "帮我查看 camera-001 的设备信息"
- "把大厅摄像头的画质调到 1080p H.265"
- "巡检一下所有设备的在线状态"
- "如何接入平台的视频流？"

它会自动选择合适的工具完成操作，或者从知识库中检索文档回答你的问题。

---

## 快速开始

### 1. 安装 Python（如果还没有）

本项目需要 Python 3.14 或更高版本。

```bash
# 检查是否已安装 Python
python3 --version

# 如果显示 3.14 以上，可以跳过这一步
# 否则需要安装：
# Ubuntu/Debian:
sudo apt update && sudo apt install python3.14
# macOS (用 Homebrew):
brew install python@3.14
```

### 2. 安装 uv（Python 包管理工具）

uv 是一个比 pip 更快的 Python 包管理器，本项目用它来管理依赖。

```bash
# Linux / macOS
curl -LsSf https://astral.sh/uv/install.sh | sh

# 安装后重新打开终端，或执行：
source ~/.bashrc   # Linux
source ~/.zshrc    # macOS
```

验证安装成功：

```bash
uv --version
# 本地版本可以是 uv 0.x.x；Docker 构建固定使用 uv 0.12.10
```

### 3. 克隆项目并安装依赖

```bash
# 进入项目目录
cd /opt/jvs/jvsAgent

# 安装所有依赖（包括开发工具）
uv sync --extra dev
```

这会自动创建一个虚拟环境（`.venv/` 文件夹），并安装所有需要的库。

> **什么是虚拟环境？**
> 虚拟环境是 Python 项目独立的"小房间"，每个项目的依赖互不干扰。
> `uv sync` 会自动帮你创建和管理它，不需要手动操作。

### 4. 配置环境变量

```bash
# 复制配置模板
cp .env.example .env

# 编辑 .env 文件，填入你的配置
nano .env   # 或用你喜欢的编辑器
```

下面是 `.env.example` 中的配置项。标为“是”的变量在对应功能启用时需要填写；其他变量可以先使用默认值或模板值。

<!-- AUTO-GENERATED: env -->
| 变量 | 必填 | 用途 | 示例 |
|------|------|------|------|
| `DOUBAO_API_KEY` | 是（对话） | 豆包/OpenAI 兼容模型 API Key | `your-api-key-here` |
| `DOUBAO_BASE_URL` | 否 | 模型 API 地址 | `https://ark.cn-beijing.volces.com/api/v3` |
| `DOUBAO_MODEL` | 否 | 对话模型名称 | `doubao-seed-2-1-lite-260915` |
| `MODEL_PROVIDER` | 否 | 模型供应商，写入 Trace 的 provider 字段 | `volcengine` |
| `MILVUS_URI` | RAG 使用时 | Milvus 服务地址 | `http://localhost:19530` |
| `MILVUS_DB` | 否 | Milvus 数据库名，留空使用默认库 | `zfx` |
| `MILVUS_COLLECTION` | RAG 使用时 | Milvus collection 名称 | `knowledge_base` |
| `MILVUS_USER` | 否 | Milvus 用户名 | `root` |
| `MILVUS_PASSWORD` | 否 | Milvus 密码 | `your-milvus-password` |
| `DEVICE_API_BASE_URL` | 设备工具使用时 | 设备平台 API 地址；容器内请填写实际服务地址 | `http://device-api.internal/api/v1` |
| `DEVICE_API_KEY` | 设备 API 需要鉴权时 | 设备平台 API Key | `your-device-api-key` |
| `CLOUDSEE_BASE_URL` | 慧视云工具使用时 | 慧视云开放平台地址 | `https://openapi.cloudsee.com` |
| `CLOUDSEE_APP_KEY` | 慧视云工具使用时 | 慧视云 App Key | `your-app-key` |
| `CLOUDSEE_APP_SECRET` | 慧视云工具使用时 | 慧视云 App Secret | `your-app-secret` |
| `EMBEDDING_MODEL` | RAG 使用时 | Embedding 模型名称 | `doubao-embedding` |
| `EMBEDDING_BASE_URL` | RAG 使用时 | Embedding API 地址 | `https://ark.cn-beijing.volces.com/api/v3` |
| `EMBEDDING_CONCURRENCY` | 否 | 文档向量化并发数 | `8` |
| `EMBEDDING_DIMENSIONS` | RAG 使用时 | 向量维度，需匹配 Milvus collection | `1024` |
| `POSTGRES_DSN` | 是（持久化） | PostgreSQL 连接串；Docker 容器内主机名用 `postgres` | `postgresql://jvs-agent:your-password@postgres:5432/jvs-agent` |
| `ACCESS_PASSWORD` | 是（公网部署） | 进入页面前需要输入的访问密码；留空则关闭登录校验 | 随机强密码 |
| `SESSION_SECRET` | 建议 | 登录 Cookie 的签名密钥；留空时由 `ACCESS_PASSWORD` 派生 | 随机长字符串 |
| `LOG_LEVEL` | 否 | 日志级别 | `DEBUG`、`INFO`、`WARNING`、`ERROR` |
| `TRACE_MAX_VALUE_CHARS` | 否 | 单个 Trace 属性最大字符数 | `8000` |
| `TRACE_EXCLUDE_PATHS` | 否 | 逗号分隔的路径前缀；GET 请求不进入 Trace | `/health,/api/v1/scheduled-tasks` |
| `GIT_COMMIT` | 否 | 部署版本；CI/CD 自动注入，本地显示 `dev` | `7bb41ff` |
<!-- /AUTO-GENERATED -->

> **什么是 .env 文件？**
> 它是一个存放配置（如 API Key、密码）的文件。
> 程序启动时会自动读取它。这个文件不会被 git 上传，所以密钥是安全的。

> **Docker 网络提示：** 容器内的 `localhost` 指向容器本身。Docker 部署时请将 `MILVUS_URI`、`DEVICE_API_BASE_URL` 等地址配置为实际可达的服务地址；`.env.example` 中的 `localhost` 仅适用于本地开发。

> **访问密码：** 设置 `ACCESS_PASSWORD` 后，前端登录页和业务 API 都需要先登录；`/health` 与慧视云回调 `/api/v1/messages/callback` 保持公开，供平台和健康检查使用。修改密码后执行 `docker compose up -d --force-recreate` 生效。公网部署请配合 HTTPS，并设置 `SESSION_COOKIE_SECURE=true`。

### 5. 启动服务

```bash
uv run uvicorn app.main:app --reload
```

看到以下输出说明启动成功：

```
INFO:     Uvicorn running on http://0.0.0.0:8000
INFO:     Application startup complete.
```

> **`--reload` 是什么意思？**
> 它会在你修改代码后自动重启服务，方便开发调试。
> 生产环境部署时去掉这个参数。

### 6. 启动前端界面

前端是一个基于 Vue 3、TypeScript 和 Vite 的聊天界面，支持流式展示 Agent 回复、思考过程和工具调用状态。

在**另一个终端**中执行：

```bash
cd frontend
npm install
npm run dev
```

启动后访问终端输出的地址（默认是 http://localhost:5173）。前端默认请求 `http://localhost:8000` 上启动的后端服务，因此请保持第 5 步的后端服务运行。

如果后端服务地址不是 `http://localhost:8000`，可在启动前端前设置环境变量：

```bash
VITE_API_BASE_URL=http://你的后端地址 npm run dev
```

前端常用命令：

```bash
cd frontend

# 构建生产版本
npm run build

# 运行前端测试
npm test

# 本地预览构建产物
npm run preview
```

### 7. 测试一下

打开浏览器访问 http://localhost:8000/docs 可以看到 API 文档。

或者用命令行测试：

```bash
# 健康检查
curl http://localhost:8000/health

# 发送消息给 Agent
curl -X POST http://localhost:8000/api/v1/chat \
  -H "Content-Type: application/json" \
  -d '{"message": "你好，你能做什么？"}'
```

---

<!-- AUTO-GENERATED: docker -->
## Docker 部署

项目使用单镜像多阶段构建，最终镜像同时包含：

- Vue 3 前端构建产物，由 Nginx 提供静态文件
- FastAPI 后端，由 Supervisor 管理
- Nginx 将 `/api/` 和 `/health` 代理到容器内部的 Uvicorn

版本和缓存策略由 `Dockerfile` 统一管理：

| 组件 | 固定版本 | 说明 |
|------|----------|------|
| Python | `3.14.7` | 后端运行时 |
| Node.js | `22.14.0` | 前端构建 |
| uv | `0.12.10` | Python 依赖安装 |

构建镜像：

```bash
docker build -t jvs-agent .
```

运行容器：

```bash
docker run --rm \
  --env-file .env \
  -p 8080:8080 \
  jvs-agent
```

运行后访问 `http://localhost:8080`。容器端口分配如下：

| 路径 | 处理方 | 说明 |
|------|--------|------|
| `/` | Nginx | Vue 前端入口 |
| `/assets/*`、`/websdk/*` | Nginx | 前端静态资源 |
| `/api/*` | FastAPI | Agent、设备、知识库和定时任务接口 |
| `/health` | FastAPI | 健康检查 |

本地开发仍使用 `http://localhost:8000` 启动 FastAPI；Docker 部署使用 `8080` 端口对外提供前后端服务。

> Docker 构建默认让前端使用相对 API 地址，由 Nginx 进行同源代理。如果前后端需要分域部署，可在构建时传入 `--build-arg VITE_API_BASE_URL=http://你的后端地址`。
<!-- /AUTO-GENERATED -->

---

## 项目结构

```
jvsAgent/
├── app/                          # 主代码
│   ├── main.py                   # 程序入口，启动 FastAPI 服务
│   ├── config.py                 # 配置文件，读取 .env 中的变量
│   ├── agent/                    # AI Agent 核心
│   │   ├── graph.py              # Agent 的"大脑"，决定调用哪个工具
│   │   ├── state.py              # Agent 的状态定义
│   │   ├── prompts.py            # 给 AI 的系统提示词
│   │   └── tools/                # 各种工具（AI 可以调用的能力）
│   │       ├── _http.py          # HTTP 请求客户端（对接设备 API）
│   │       ├── ptz.py            # 云台控制
│   │       ├── encoding.py       # 视频编码设置
│   │       ├── device.py         # 设备信息查询/重命名
│   │       ├── playback.py       # 视频回放
│   │       ├── patrol.py         # 设备巡检
│   │       └── platform.py       # 平台文档查询
│   ├── rag/                      # RAG 知识库
│   │   ├── loader.py             # 加载文档（Markdown / PDF）
│   │   ├── splitter.py           # 把长文档切成小块
│   │   └── retriever.py          # 从 Milvus 中检索相关内容
│   ├── api/                      # HTTP 接口
│   │   ├── routes.py             # API 路由定义
│   │   └── schemas.py            # 请求/响应数据结构
│   └── memory/                   # 会话管理
│       └── conversation.py       # 保存对话历史
├── frontend/                     # Vue 3 前端聊天界面
│   ├── src/App.vue               # 聊天页面和流式消息展示
│   ├── src/composables/          # 前端组合式逻辑（SSE 流式请求）
│   └── package.json              # 前端依赖和开发命令
├── docker/                       # Docker 运行配置
│   ├── nginx.conf                # Nginx 静态文件和反向代理配置
│   └── supervisord.conf          # Nginx / Uvicorn 进程管理配置
├── knowledge/                    # 知识库文档（放这里会被 RAG 索引）
│   └── device-guide.md           # 设备管理平台集成指南
├── tests/                        # 测试代码
├── Dockerfile                    # 前后端单镜像多阶段构建
├── .dockerignore                 # Docker 构建上下文排除规则
├── pyproject.toml                # 项目配置和依赖列表
├── .env.example                  # 环境变量模板
└── CLAUDE.md                     # Claude Code 开发指导
```

---

## 核心概念解释

### 什么是 Agent？

Agent 是一个"有脑子的程序"。普通程序按固定顺序执行，而 Agent 能根据用户的问题**自己决定**该做什么：

```
用户: "帮我查看 camera-001 的信息"
  ↓
Agent 思考: 需要用 get_device_info 工具
  ↓
调用工具 → 获取设备信息 → 返回给用户
```

### 什么是 Tool（工具）？

工具是 Agent 能调用的"能力"。本项目有 9 个工具：

| 工具 | 功能 | 示例 |
|------|------|------|
| `list_devices` | 获取设备列表 | "我有哪些设备？" |
| `get_device_details` | 获取设备详情 | "查看设备 A10000010001 的详细信息" |
| `control_ptz` | 控制云台 | "把摄像头向左转" |
| `set_video_encoding` | 设置编码 | "改成 H.265 1080p" |
| `get_device_info` | 查设备信息 | "camera-001 什么状态？" |
| `rename_device` | 重命名设备 | "把 cam-001 改名大厅摄像头" |
| `get_playback_url` | 获取回放 | "查看今天的录像" |
| `start_patrol` | 批量巡检 | "检查所有设备是否在线" |
| `search_knowledge_base` | 搜索知识库 | "怎么接入视频流？" |

### 什么是 RAG（检索增强生成）？

RAG 让 AI 能"查资料再回答"：

```
用户: "如何接入平台的视频流？"
  ↓
Agent 判断: 这是文档问题，用 search_knowledge_base 工具
  ↓
从 Milvus 向量数据库中检索相关文档片段
  ↓
AI 结合检索到的文档内容，生成回答
```

### 什么是 LangGraph？

LangGraph 是 LangChain 的状态机框架，用来编排 Agent 的工作流程：

```
START → Agent 思考 → 需要工具？ → 调用工具 → Agent 再思考 → 输出结果
                    ↓
                   不需要 → 直接回答
```

---

## 常用开发命令

<!-- AUTO-GENERATED: commands -->
| 命令 | 用途 |
|------|------|
| `uv sync --extra dev` | 安装后端依赖和开发工具 |
| `uv run uvicorn app.main:app --reload` | 启动后端开发服务 |
| `uv run pytest` | 运行后端测试 |
| `uv run ruff check .` | 检查 Python 代码 |
| `uv run ruff format .` | 格式化 Python 代码 |
| `cd frontend && npm run dev` | 启动前端开发服务 |
| `cd frontend && npm run build` | 构建前端生产产物并进行类型检查 |
| `cd frontend && npm test` | 运行前端测试 |
| `cd frontend && npm run preview` | 本地预览前端构建产物 |
| `docker build -t jvs-agent .` | 构建前后端单镜像 |
<!-- /AUTO-GENERATED -->

```bash
# 启动开发服务（修改代码自动重启）
uv run uvicorn app.main:app --reload

# 运行所有测试
uv run pytest

# 运行某个测试文件
uv run pytest tests/test_tools.py

# 运行某个具体测试
uv run pytest tests/test_tools.py::TestPTZTool::test_invalid_direction -v

# 代码检查
uv run ruff check .

# 自动修复代码风格
uv run ruff format .

# 添加新的依赖
uv add 包名

# 添加开发依赖
uv add --dev 包名
```

---

## API 接口说明

<!-- AUTO-GENERATED: api -->
| 方法 | 路径 | 说明 |
|------|------|------|
| `GET` | `/api/v1/devices` | 查询设备列表 |
| `GET` | `/api/v1/devices/{device_sn}` | 查询设备详情 |
| `GET` | `/api/v1/version` | 查询当前部署版本 |
| `POST` | `/api/v1/chat` | 同步发送 Agent 消息 |
| `POST` | `/api/v1/chat/stream` | 以 SSE 流式接收 Agent 回复 |
| `GET` | `/api/v1/conversations` | 获取会话列表 |
| `GET` | `/api/v1/conversations/{conversation_id}/history` | 获取会话历史 |
| `POST` | `/api/v1/approvals/{approval_id}/decision` | 提交敏感操作审批结果 |
| `POST` | `/api/v1/knowledge/upload` | 上传知识库文档 |
| `POST` | `/api/v1/knowledge/ingest` | 导入 `knowledge/` 目录文档 |
| `POST` | `/api/v1/scheduled-tasks/preview` | 预览定时任务草稿 |
| `POST` | `/api/v1/scheduled-tasks` | 创建定时任务 |
| `GET` | `/api/v1/scheduled-tasks` | 查询定时任务 |
| `POST` | `/api/v1/scheduled-tasks/{task_id}/pause` | 暂停定时任务 |
| `POST` | `/api/v1/scheduled-tasks/{task_id}/resume` | 恢复定时任务 |
| `DELETE` | `/api/v1/scheduled-tasks/{task_id}` | 删除定时任务 |
| `POST` | `/api/v1/scheduled-tasks/{task_id}/runs` | 立即执行定时任务 |
| `GET` | `/api/v1/scheduled-tasks/{task_id}/runs` | 查询定时任务执行记录 |
<!-- /AUTO-GENERATED -->

### 发送消息

```
POST /api/v1/chat
```

请求体：
```json
{
  "message": "帮我查看 camera-001 的信息",
  "conversation_id": null
}
```

响应：
```json
{
  "reply": "设备 camera-001 的信息如下：...",
  "conversation_id": "abc-123",
  "tool_calls": ["get_device_info"]
}
```

> **conversation_id 有什么用？**
> 它是对话的 ID。第一次请求不传（或传 null），会自动创建。
> 后续请求带上这个 ID，Agent 就能记住之前的对话内容。

### 上传文档到知识库

```
POST /api/v1/knowledge/upload
```

```bash
curl -X POST http://localhost:8000/api/v1/knowledge/upload \
  -F "file=@你的文档.md"
```

支持格式：`.md`、`.txt`、`.pdf`

### 查看对话历史

```
GET /api/v1/conversations/{conversation_id}/history
```

---

## 下一步

### 已完成

- [x] 配置 `.env` 中的豆包 API Key
- [x] 启动 Milvus（可用 Docker: `docker run -d -p 19530:19530 milvusdb/milvus`）
- [x] 修改 `app/agent/tools/_http.py`，对接真实的设备 API
- [x] 在 `knowledge/` 目录下添加更多知识库文档
- [x] 编写 tools
- [x] 安全护栏：提示词注入
- [x] 设备重启，固件升级，通过 human-in-the-loop 实现
- [x] 播放视频 tool
- [x] 创建定时任务，每日简报，报警监控等
- [x] 历史会话可折叠
- [x] 会话记录存入 PostgreSQL
- [x] **可观测性与调用链**：可视化展示 Agent 调用链、每次工具调用、模型 token/费用、耗时、重试次数和失败原因；为每次运行提供 `run_id/trace_id` 并支持查询。
- [x] **报警接入与联动**：接收报警消息（Webhook、消息队列或平台推送），完成去重、规则匹配、通知、任务触发和人工确认；联动执行只读查询或高风险操作必须可审计。

### 功能完备 Agent 路线图

- [ ] **补全并统一工具能力**：启用、联调并测试当前被注释的 PTZ、编码、设备信息/重命名、回放、巡检和平台文档工具；为每个工具明确输入校验、超时、错误映射和是否允许执行。
- [ ] **统一风险分级与审批**：为所有会修改设备状态的工具配置读/写/高风险等级，复用 human-in-the-loop 审批，补齐审批过期、撤回、幂等和审计记录。
- [ ] **持久化 Agent 运行状态**：将 LangGraph checkpointer、审批记录和待恢复线程从内存迁移到 SQLite/Redis 等持久化存储，服务重启后可继续审批和恢复任务。
- [ ] **完善记忆与上下文管理**：保存工具调用结果，支持历史摘要、关键信息抽取、长期记忆和按用户/会话隔离，避免简单截断上下文导致遗忘。
- [ ] **登录认证与权限隔离**：增加登录、会话/JWT、API 鉴权、RBAC 和多用户/多租户数据隔离，确保会话、定时任务、审批和设备操作只能由授权用户访问。
- [ ] **可靠性与故障恢复**：为 LLM、Embedding、Milvus 和设备 API 增加超时、重试/退避、熔断、降级和幂等保护；统一处理流式断连、部分失败和可恢复错误。
- [ ] **知识库管理与检索评测**：在现有上传/导入基础上支持文档删除、更新、版本/重建索引、来源引用和检索质量评估，验证 RAG 命中率与答案忠实度。
- [ ] **自动化评测与回归**：建立覆盖工具选择、参数正确性、审批流程、提示词注入、报警联动和端到端对话的 golden set/回归测试，持续评估模型或提示词变更。

---

## 许可证

本项目基于 [Apache License 2.0](LICENSE) 开源。

第三方组件说明：`frontend/public/websdk/` 下的 JWebPlayer 等视频播放 SDK 由厂商（慧视云 / Jovision）提供，
随本仓库分发，其使用受厂商许可协议约束；前端 npm 依赖与 Python 依赖分别遵循各自的许可证。
