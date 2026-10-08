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

本项目需要 Python 3.10 或更高版本。

```bash
# 检查是否已安装 Python
python3 --version

# 如果显示 3.10 以上，可以跳过这一步
# 否则需要安装：
# Ubuntu/Debian:
sudo apt update && sudo apt install python3.10
# macOS (用 Homebrew):
brew install python@3.10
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
# 应该显示类似: uv 0.x.x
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

你需要填的关键配置：

```env
# 豆包 API Key（必须）— 在火山引擎控制台获取
DOUBAO_API_KEY=你的api-key

# Milvus 地址（RAG 知识库需要）
MILVUS_URI=http://localhost:19530

# 设备平台 API（暂时不用改，用占位地址即可）
DEVICE_API_BASE_URL=http://localhost:8080/api/v1
```

> **什么是 .env 文件？**
> 它是一个存放配置（如 API Key、密码）的文件。
> 程序启动时会自动读取它。这个文件不会被 git 上传，所以密钥是安全的。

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
├── knowledge/                    # 知识库文档（放这里会被 RAG 索引）
│   └── device-guide.md           # 设备管理平台集成指南
├── tests/                        # 测试代码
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

- [x] 配置 `.env` 中的豆包 API Key
- [x] 启动 Milvus（可用 Docker: `docker run -d -p 19530:19530 milvusdb/milvus`）
- [x] 修改 `app/agent/tools/_http.py`，对接真实的设备 API
- [x] 在 `knowledge/` 目录下添加更多知识库文档
- [x] 编写tools
- [x] 安全护栏：提示词注入
- [ ] 可视化展示agent调用链，token，耗时等
- [x] 设备重启，固件升级，通过human-in-the-loop实现
- [x] 播放视频tool
- [x] 创建定时任务，每日简报，报警监控等
- [x] 历史会话可折叠
- [ ] 接收报警消息，实现报警联动
- [x] 会话记录存入sqlite
- [ ] 登录认证
