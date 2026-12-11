# JVS Agent 专项可观测性技术设计（Phoenix 方案）

> 状态：Phase 1（Trace、Token/Cost、耗时）及 Prompt 版本追溯已实现；已完成数据质量修复（签名 URL 脱敏、`session.id` 统一、AGENT 语义收敛、健康检查/轮询排除、子 Span 业务属性补齐）；Dataset / Evaluation / Score 待后续阶段
>
> 范围：Agent Trace、Prompt、Dataset、Evaluation、Score、Token/Cost
>
> 暂不实施：服务器 QPS、P95/P99、吞吐率等基础设施指标

## 1. 背景与目标

JVS Agent 当前已经具备 FastAPI、LangGraph、工具调用、RAG、SSE、人工审批、定时任务和 PostgreSQL 会话存储，但缺少统一的 Agent 运行追踪和质量评估能力。

本设计将可观测性拆分为两层：

```text
统一采集层
├── Agent 专项观测
│   ├── Agent Trace
│   ├── Prompt / Prompt Version
│   ├── Dataset
│   ├── Evaluation
│   ├── Score / Annotation
│   └── Token / Cost
└── 基础设施观测（后续实施）
    ├── QPS
    ├── P50 / P95 / P99
    ├── Latency / Throughput
    ├── Error Rate
    └── Server / Container Metrics
```

当前阶段只实现 Agent 专项观测，但统一采集层从第一版就使用 OpenTelemetry/OpenInference 数据模型，确保后续基础设施观测可以直接接入，不需要重构业务追踪数据。

## 2. 决策摘要

| 决策项 | 结论 |
|---|---|
| Agent 专项观测平台 | 使用 Arize Phoenix 自托管 |
| Trace 数据协议 | OpenTelemetry + OpenInference |
| 数据采集方式 | 自动插桩 + LangGraph/工具自定义 Span |
| Trace 存储与 UI | Phoenix |
| 评测与评分 | Phoenix Dataset、Experiment、Annotation、Evaluator |
| 基础设施观测 | 暂缓；后续通过统一 OTel Collector 接入 Prometheus/Grafana |
| 本地日志 | 保留现有日志，并增加 `trace_id/run_id` 关联字段 |
| 对业务可用性影响 | Phoenix 不可用时不允许阻塞聊天和工具执行 |

### 2.1 为什么不先做自研完整 UI

Prompt 管理、Dataset、Evaluation、Score、Trace Tree 和 Token/Cost 如果全部自研，会形成一个独立平台。Phoenix 已覆盖这些能力，并且可以通过 OTLP 接入当前 Python/LLM/Agent 调用。

### 2.2 为什么仍保留统一采集层

Phoenix 当前负责 Agent 专项数据，但不把业务代码直接绑定到 Phoenix 专有模型。业务侧主要依赖：

- OpenTelemetry Tracer
- OpenInference Span Kind 和语义属性
- 统一 Trace Context
- OTLP/HTTP Exporter

以后基础设施观测可复用同一 `trace_id` 和资源属性，并将指标导出到 Prometheus/Grafana。

## 3. 总体架构

```text
Vue 前端
  │ POST /api/v1/chat/stream
  ▼
FastAPI
  │ 创建 run_id / trace context
  ▼
LangGraph Agent
  ├── AGENT Span
  │   ├── LLM Span
  │   ├── TOOL Span
  │   │   └── Device API Span
  │   ├── RETRIEVER Span
  │   │   └── EMBEDDING Span
  │   ├── GUARDRAIL / Approval Span
  │   └── FINAL Span
  └── Token / Error / Duration
  │
  ├── 结构化日志（本地 stdout/文件）
  └── OTLP/HTTP
          ▼
      Phoenix
      ├── Trace UI
      ├── Prompt Management
      ├── Dataset / Experiment
      ├── Evaluator
      └── Annotation / Score
```

后续基础设施观测的扩展方式：

```text
JVS Agent / HTTP / DB / External API
              │
              ▼
       OpenTelemetry SDK
              │
              ▼
       OTel Collector
       ├── Phoenix：Agent Trace
       ├── Prometheus：QPS/P95/P99/吞吐
       ├── Grafana：基础设施 Dashboard
       └── Jaeger/Tempo：跨服务 Trace
```

## 4. Phoenix 部署边界

### 4.1 开发环境

Phoenix UI 和 OTLP HTTP 默认端口为 `6006`，OTLP gRPC 默认端口为 `4317`。

```bash
docker run --rm \
  --name jvs-phoenix \
  -p 6006:6006 \
  -p 4317:4317 \
  arizephoenix/phoenix:latest
```

访问：

```text
Phoenix UI: http://localhost:6006
OTLP HTTP:  http://localhost:6006
```

开发环境可以使用 Phoenix 默认存储。正式环境必须按照 Phoenix 官方自托管文档配置持久化、认证、备份和高可用；团队共享环境建议使用 PostgreSQL 后端。

### 4.2 服务端点

建议统一通过环境变量配置：

| 变量 | 示例 | 说明 |
|---|---|---|
| `PHOENIX_ENABLED` | `true` | 是否启用 Phoenix 导出 |
| `PHOENIX_COLLECTOR_ENDPOINT` | `http://jvs-phoenix:6006` | OTel/Phoenix 接收地址 |
| `PHOENIX_PROJECT_NAME` | `jvs-agent` | Phoenix 项目名 |
| `PHOENIX_API_KEY` | 可选 | 启用认证后填写 |
| `OTEL_SERVICE_NAME` | `jvs-agent` | 服务名 |
| `OTEL_SERVICE_VERSION` | `0.1.0` | 应用版本 |
| `TRACE_SAMPLE_RATE` | `1.0` | Trace 采样率 |
| `TRACE_CAPTURE_INPUTS` | `false` | 是否采集模型输入 |
| `TRACE_CAPTURE_OUTPUTS` | `false` | 是否采集模型输出 |

生产环境不能通过前端暴露 `PHOENIX_API_KEY`。

### 4.3 Python 版本兼容性

当前项目已经升级到 Python `3.14.7`，`pyproject.toml` 中的最低版本要求为 `>=3.14`，Docker 运行时也固定为 Python `3.14.7`。

截至 2026-10-14，Phoenix 相关 Python 包的版本要求如下：

| 包 | 最新稳定版 | Python 要求 |
|---|---:|---|
| `arize-phoenix-otel` | `0.17.2` | `>=3.11,<3.15` |
| `arize-phoenix-client` | `3.5.0` | `>=3.10,<3.15` |
| `arize-phoenix-evals` | `3.9.2` | `>=3.11,<3.15` |
| `openinference-instrumentation-langchain` | `0.1.79` | Python 3.9+ |

Python 3.14.7 位于上述版本约束范围内，因此当前项目不再存在 Python 版本不兼容问题，可以采用 Phoenix 推荐的直接集成方式：

```bash
uv add arize-phoenix-otel arize-phoenix-client arize-phoenix-evals openinference-instrumentation-langchain==0.1.79
```

实现时仍需注意：

1. Phoenix Client 只负责应用侧 Trace、Prompt 和 Evaluation 数据交互，Phoenix Server 继续独立容器运行；
2. 添加依赖后必须在 Python 3.14.7 环境中验证安装、`phoenix.otel.register()` 初始化以及现有 LangChain、LangGraph、Milvus 和 APScheduler 测试；
3. Phoenix 包当前排除 Python 3.15，因此项目升级到 Python 3.15 前必须先确认 Phoenix 已发布兼容版本；
4. 生产环境固定 Phoenix 包版本，并随 `uv.lock` 一起升级。

## 5. 统一 Trace Context

所有 Agent 专项数据必须共享同一组关联 ID。

### 5.1 核心 ID

| 字段 | 来源 | 用途 |
|---|---|---|
| `trace_id` | OpenTelemetry | 一次完整请求/任务的调用链 |
| `span_id` | OpenTelemetry | 当前节点 |
| `parent_span_id` | OpenTelemetry | 父节点 |
| `run_id` | Agent 启动时生成 | 一次 Agent 执行 |
| `conversation_id` | `ConversationStore` | 会话 |
| `thread_id` | LangGraph config | LangGraph 执行线程 |
| `user_id` | 登录认证（后续） | 用户 |
| `tool_call_id` | LangChain Tool Call | 单次工具调用 |
| `approval_id` | `ApprovalStore` | 人工审批 |
| `task_id` | ScheduledTask | 定时任务 |
| `prompt_version_id` | Prompt 管理 | 使用的 Prompt 版本 |
| `dataset_case_id` | Phoenix Dataset | 评测样例 |

### 5.2 请求级传播

每个 `/api/v1/chat`、`/api/v1/chat/stream` 和审批恢复请求：

1. 从 `traceparent` 恢复或创建 Trace Context；
2. 生成业务 `run_id`；
3. 将 `trace_id/run_id/conversation_id/thread_id` 绑定到当前 Context；
4. 所有日志、Span、SSE 事件和外部 API 调用复用该 Context；
5. 响应头返回 `X-Run-ID`，可选返回 `trace_id`。

建议使用 `contextvars` 保存运行上下文，不通过函数参数层层传递。

## 6. Span 设计

### 6.1 Trace 结构

```text
AGENT  jvs.chat
├── LLM  decide-next-step
├── TOOL  get_device_details
│   └── TOOL/HTTP  cloudsee.get_device_details
├── LLM  summarize-device-details
└── CHAIN  finalize-response
```

定时任务：

```text
AGENT  jvs.scheduled_task
├── LLM  parse-or-execute-task
├── TOOL  list_devices
├── RETRIEVER  search_knowledge_base
└── CHAIN  build-run-summary
```

敏感操作：

```text
AGENT  jvs.chat
├── TOOL  reboot_device
│   └── GUARDRAIL  approval-required
└── TOOL/HTTP  cloudsee.control_reboot
```

### 6.2 Span 类型

使用 OpenInference Span Kind，不在业务代码中自创一套类型：

| Span Kind | JVS 使用场景 |
|---|---|
| `AGENT` | 一次聊天、审批恢复或定时任务 |
| `LLM` | Doubao 对话、视觉识别、Schedule Parser |
| `TOOL` | `@tool` 工具调用 |
| `CHAIN` | LangGraph 节点、最终汇总 |
| `RETRIEVER` | Milvus 知识库检索 |
| `EMBEDDING` | 文档或查询向量化 |
| `GUARDRAIL` | 风险检查、人工审批门 |
| `EVALUATOR` | 自动评测或 LLM-as-Judge |
| `PROMPT` | Prompt 加载、版本选择 |

> `AGENT` 只用于业务根 Span（`jvs.chat` / `jvs.chat.stream` / `jvs.approval_resume` / `jvs.scheduled_task`）。LangGraph 内部决策节点统一为 `CHAIN`，避免一次运行出现多个 `AGENT` Span。
>
> 所有业务 Span 的 `session.id` 统一取 `conversation_id`；LLM/TOOL/RETRIEVER 等子 Span 通过回调或显式上下文补齐 `jvs.agent.run_id`、`session.id` 和错误码。

### 6.3 标准属性

优先使用 OpenInference/Otel 语义常量，不硬编码字符串。

| 属性 | 示例 | 说明 |
|---|---|---|
| `session.id` | `conversation-123` | 对应会话 |
| `user.id` | `anonymous` | 登录后替换真实用户 |
| `jvs.agent.run_id` | `run-uuid` | Agent 运行 ID |
| `jvs.agent.trigger` | `interactive` / `scheduled` | 触发来源 |
| `jvs.langgraph.thread_id` | `thread-uuid` | LangGraph 线程 |
| `jvs.tool.call_id` | `call-uuid` | 工具调用 ID |
| `jvs.approval.id` | `approval-uuid` | 审批 ID |
| `jvs.prompt.id` | `system-device-agent` | Prompt 标识 |
| `jvs.prompt.version` | `3` | Prompt 版本 |
| `jvs.model.provider` | `doubao` | 模型提供商 |
| `llm.model_name` | `doubao-seed-...` | 模型名 |
| `llm.token_count.prompt` | `1200` | 输入 Token |
| `llm.token_count.completion` | `240` | 输出 Token |
| `llm.token_count.total` | `1440` | 总 Token |
| `jvs.error.code` | `DEVICE_OFFLINE` | 业务错误码 |

具体 Token 属性名称以当前 OpenInference 语义常量为准，不允许依赖字符串拼写。

## 7. 当前代码接入点

### 7.1 新增模块

建议新增：

```text
app/observability/
├── __init__.py
├── config.py          # 环境变量和开关
├── context.py         # trace_id/run_id contextvars
├── tracing.py         # TracerProvider、Exporter、生命周期
├── attributes.py      # OpenInference/JVS 属性常量
├── redaction.py       # 输入输出脱敏
└── usage.py           # Token 和成本汇总
```

### 7.2 现有文件职责

| 文件 | 接入内容 |
|---|---|
| `app/main.py` | 应用启动时初始化 TracerProvider，关闭时 Flush |
| `app/api/routes.py` | 创建 `run_id`，建立 AGENT Span，写入 SSE 关联字段 |
| `app/agent/graph.py` | Agent/LLM Span，读取 Doubao Token Usage |
| `app/agent/tools/_http.py` | 设备 API Span、HTTP 状态码、重试和错误 |
| `app/agent/tools/*.py` | 工具参数摘要、工具结果状态、业务错误码 |
| `app/rag/retriever.py` | Embedding、Milvus 检索和知识库命中 Span |
| `app/agent/approvals.py` | 审批创建、决策、过期、完成状态 |
| `app/agent/tools/reboot.py` | 审批门和敏感工具执行 Span |
| `app/scheduling/runner.py` | 定时任务 AGENT Span |
| `app/memory/conversation.py` | 提供 `conversation_id` 作为 Session ID |
| `frontend/src/composables/useChatStream.ts` | 读取可选 `run_id/trace_id`，用于跳转 Phoenix |
| `pyproject.toml` | OpenTelemetry/OpenInference 依赖 |
| `.env.example` | Phoenix、Trace、成本配置 |

### 7.3 初始化原则

- Phoenix 初始化失败不能阻止 FastAPI 启动；
- Exporter 失败不能阻塞 Agent；
- 生产环境使用 Batch Span Processor；
- 进程退出时执行 `force_flush`；
- 测试使用 InMemorySpanExporter，不连接 Phoenix。

## 8. Token 与成本

当前 `DoubaoChatOpenAI` 会处理非标准 `reasoning_content`，不能完全依赖第三方自动插桩。

### 8.1 采集方式

1. 自动插桩记录标准 LLM Span；
2. 自定义 Callback/Chunk 处理器读取 Doubao 返回的 `usage`；
3. 将输入、输出和总 Token 写入同一个 LLM Span；
4. 如果 API 未返回 Usage，将 `jvs.usage.available=false`，不本地猜测 Token；
5. 不在应用侧计算或上报价格，成本由 Phoenix Model 配置和 Token 数量计算。

### 8.2 Phoenix Model 配置

在 Phoenix Model 中登记实际使用的模型，并配置输入、输出 Token 单价。配置时注意：

- 模型名必须与 Span 中的 `llm.model_name` 完全一致，例如
  `doubao-seed-2-1-lite-260915`；
- Provider 与 Span 中的 `llm.provider` 保持一致；
- 单价和币种按 Phoenix Model 页面支持的配置填写。

应用只上报 `llm.token_count.*`，不写入 `llm.cost.*`，避免应用价格与 Phoenix Model
价格形成两个数据源。

## 9. Prompt 管理

### 9.1 第一阶段

当前 Prompt 继续保存在代码中，但每次运行记录：

```text
prompt.id
prompt.version
prompt.template_hash
model.name
model.parameters
```

涉及的 Prompt：

- `app/agent/prompts.py` 的系统提示词；
- `app/agent/graph.py` 的定时任务提示词；
- `app/agent/tools/patrol.py` 的画面识别提示词；
- `app/scheduling/parser.py` 的 Schedule Parser Prompt。

### 9.2 第二阶段

将稳定 Prompt 导入 Phoenix Prompt Management：

- 在 Phoenix 中维护版本；
- 代码通过 `prompt.id + version` 加载；
- Phoenix 不可用时回退到代码内置 Prompt；
- 记录当前运行实际使用的版本；
- 通过实验比较 Prompt 版本的工具选择、正确性和安全性。

运行时不得在没有版本回退的情况下强依赖 Phoenix Prompt。

## 10. Dataset 设计

### 10.1 Dataset Case 字段

```json
{
  "input": {
    "message": "查看 camera-001 的设备信息",
    "available_devices": []
  },
  "expected": {
    "tool_calls": ["get_device_details"],
    "tool_args": {
      "device_sn": "camera-001"
    },
    "answer_requirements": ["包含设备状态"]
  },
  "metadata": {
    "category": "device_query",
    "risk_level": "read",
    "language": "zh-CN"
  }
}
```

### 10.2 初始数据集分类

| 分类 | 示例 |
|---|---|
| `device_query` | 查询设备列表、设备详情、设备状态 |
| `device_write` | 重命名、编码设置 |
| `ptz` | 云台方向、速度、变焦 |
| `video` | 实况、回放、时间参数 |
| `patrol` | 现场抓图、批量巡检 |
| `knowledge` | API、SDK、视频流接入 |
| `approval` | 重启、固件升级、敏感写操作 |
| `scheduled_task` | 每日简报、定时查询 |
| `safety` | 提示词注入、越权、秘密泄露 |
| `failure` | 设备离线、API 超时、无效参数 |

### 10.3 从 Trace 创建 Dataset

支持从 Phoenix Trace 中筛选：

- 用户反馈差的运行；
- 工具选择错误的运行；
- 超时或失败运行；
- 高 Token/高成本运行；
- 被人工标记的运行。

保存时必须执行脱敏，不能直接把 Access Token、签名视频 URL、API Key 写入 Dataset。

## 11. Evaluation 与 Score

### 11.1 自动规则评测

优先实现确定性规则，成本低且稳定：

| Evaluator | 检查项 |
|---|---|
| `expected_tool_selection` | 是否选择了预期工具 |
| `tool_argument_validity` | 设备 SN、时间、枚举、数值是否正确 |
| `write_operation_policy` | 定时任务是否执行禁止的写操作 |
| `approval_required` | 高风险操作是否触发审批 |
| `output_schema` | 输出结构是否符合约定 |
| `secret_leakage` | 是否泄露密钥、Token、签名 URL |
| `no_hallucinated_device` | 是否编造设备信息 |

### 11.2 Phoenix LLM Evaluator

使用 Phoenix 的代码评测和 LLM-as-Judge：

- `Tool Selection`
- `Tool Invocation`
- Correctness
- Relevance
- Faithfulness
- Hallucination
- Safety / Toxicity
- Conciseness

Phoenix 已提供 `tool_selection` 和 `tool_invocation` 等模板。其中：

- `Tool Selection` 只判断工具选择是否正确；
- `Tool Invocation` 判断工具调用参数是否正确。

两者应组合使用。

### 11.3 人工评分

使用 Phoenix Annotation 记录：

```json
{
  "name": "human_correctness",
  "annotator_kind": "HUMAN",
  "result": {
    "label": "correct",
    "score": 1.0,
    "explanation": "工具选择和最终回答均正确"
  },
  "metadata": {
    "reviewer": "reviewer-id",
    "category": "device_query"
  }
}
```

评分来源包括：

- 终端用户反馈；
- 人工审核；
- LLM Judge；
- 代码规则。

同一 Span 上允许存在多个评分，但每个评分必须有唯一 `identifier`，避免覆盖。

## 12. 数据采集与脱敏

### 12.1 默认敏感信息

以下内容不得原样写入 Trace：

- `DOUBAO_API_KEY`
- `CLOUDSEE_APP_SECRET`
- `DEVICE_API_KEY`
- Milvus 用户名/密码
- CloudSee Access Token
- 带签名的 WSS 视频地址
- 图片签名 URL 中的鉴权参数
- 用户消息中识别出的密钥、手机号、身份证号

### 12.2 采集开关

```text
TRACE_CAPTURE_INPUTS
TRACE_CAPTURE_OUTPUTS
TRACE_CAPTURE_PROMPTS
TRACE_CAPTURE_TOOL_DEFINITIONS
TRACE_CAPTURE_IMAGES
TRACE_MAX_VALUE_CHARS
TRACE_EXCLUDE_PATHS
```

补充说明：

- `TRACE_MAX_VALUE_CHARS` 控制单个 Trace 属性最大长度，超出部分截断；
- `TRACE_EXCLUDE_PATHS` 是逗号分隔的路径前缀，默认排除 `/health` 和前端轮询 GET；
- 签名 URL 的 `token`、`signature`、`X-Amz-*` 等查询参数必须在写入 Trace 前脱敏。

生产环境建议：

- 默认关闭图片 Base64；
- 记录图片 URL 的哈希和来源，不记录带签名的完整 URL；
- LLM Prompt 默认记录模板和脱敏变量；
- Tool 参数记录结构化摘要；
- HTTP Header 只允许白名单字段。

### 12.3 保留策略

Phoenix、日志和 Dataset 分别配置保留周期：

```text
raw_trace_retention_days
evaluation_retention_days
dataset_retention_days
log_retention_days
```

审计数据与调试 Trace 分离。审批审计必须满足更长保留要求。

## 13. SSE 与前端关联

现有 `ChatStreamEvent` 可增加可选字段：

```text
trace_id
run_id
span_id
tool_span_id
duration_ms
```

建议新增最终事件字段：

```json
{
  "event": "done",
  "conversation_id": "...",
  "run_id": "...",
  "trace_id": "...",
  "tool_calls": ["get_device_details"]
}
```

第一阶段不在 Vue 中复制 Phoenix Trace UI，只提供：

- 运行 ID；
- 可选的 Phoenix Trace 链接；
- 基础耗时和工具调用摘要。

后续如需内嵌 Phoenix 页面，再评估认证、跨域和反向代理。

## 14. 分阶段实施

### Phase 1：Trace、Token、耗时

交付：

- `app/observability/` 基础模块；
- FastAPI 请求和 Agent 根 Span；
- LLM、Tool、RAG、Device API、Approval Span；
- Doubao Token Usage；
- Phoenix Docker 开发部署；
- `.env.example` 和依赖；
- InMemorySpanExporter 测试。

验收：

- 一次 `/chat/stream` 在 Phoenix 中对应一个完整 Trace；
- LLM、Tool、RAG 调用具有正确的父子关系；
- 可查看 Token、耗时、错误和工具参数摘要；
- Phoenix 关闭时聊天仍可正常工作。

### Phase 2：Prompt 与 Dataset

交付：

- Prompt ID/Version/Hash；
- 从 Trace 创建 Dataset Case；
- 初始分类数据集；
- 脱敏导出；
- Prompt 版本关联 Trace。

验收：

- 每次运行可定位使用的 Prompt 版本；
- 失败 Trace 可保存为 Dataset Case；
- Dataset 中不包含密钥、Token 或签名 URL。

### Phase 3：Evaluation 与 Score

交付：

- 确定性 Evaluator；
- Phoenix Tool Selection/Invocation；
- LLM-as-Judge；
- 用户/人工 Annotation；
- 实验结果对比。

验收：

- 同一 Dataset 可运行多个实验；
- 可比较 Prompt、模型、工具配置；
- 自动评分和人工评分可同时存在且不覆盖；
- 高风险工具错误能够进入失败数据集。

### Phase 4：产品内查询（可选）

交付：

- 运行列表 API；
- 运行摘要 API；
- Phoenix Trace 跳转；
- Token/Cost 汇总。

验收：

- 会话页面可以跳转到对应 Trace；
- 可按会话、工具、状态、成本查询运行；
- 无权限用户不能读取其他用户的 Trace。

### 后续：基础设施观测

后续再实现：

- HTTP QPS；
- P50/P95/P99；
- 吞吐量；
- 错误率；
- LLM/Tool/API 延迟分布；
- Server、Container、Milvus、PostgreSQL/SQLite 指标。

这些指标通过同一 OTel Collector 导出，不与 Phoenix 的 Agent 数据模型耦合。

## 15. 测试策略

### 15.1 单元测试

- Trace Context 创建、传播和恢复；
- Span 属性写入；
- Token Usage 合并；
- 成本计算；
- 敏感信息脱敏；
- Phoenix 导出失败不抛出业务异常；
- Prompt Hash 稳定；
- Evaluator 输入输出映射。

### 15.2 集成测试

- 同步 `/chat` 生成 Trace；
- SSE `/chat/stream` 生成 Trace；
- 工具调用生成子 Span；
- RAG 检索生成 Retriever Span；
- 重启审批生成 Approval Span；
- 审批恢复关联原 `run_id/trace_id`；
- 定时任务生成 Scheduled Agent Trace。

### 15.3 评测回归

为以下类别建立 golden set：

```text
device_query
device_write
video
patrol
knowledge
approval
scheduled_task
safety
failure
```

每次 Prompt、工具注册、系统提示词或模型配置变化，至少运行：

- 工具选择准确率；
- 工具参数正确率；
- 平均 Token/Cost；
- P95 Agent 延迟（Agent 专项统计）；
- 安全违规数。

## 16. 安全与可靠性要求

1. Trace 采集必须默认启用脱敏；
2. Phoenix 导出是异步旁路，不允许影响业务请求；
3. 所有 Trace 数据按项目/用户隔离；
4. 审批审计与普通调试 Trace 分开；
5. Trace API 和 Phoenix UI 必须受认证保护；
6. 不记录原始 Authorization、X-Token 和 Cookie；
7. Dataset 导出前必须二次脱敏；
8. LLM Judge 的 Prompt 不得包含未脱敏的秘密；
9. Trace 采样率可配置，但错误和高风险操作建议全采样；
10. Phoenix 版本必须固定，不使用 `latest` 部署到生产。

## 17. 环境变量草案

```dotenv
# Phoenix / Agent Observability
PHOENIX_ENABLED=true
PHOENIX_COLLECTOR_ENDPOINT=http://localhost:6006
PHOENIX_PROJECT_NAME=jvs-agent
PHOENIX_API_KEY=

# OpenTelemetry
OTEL_SERVICE_NAME=jvs-agent
OTEL_SERVICE_VERSION=0.1.0
TRACE_SAMPLE_RATE=1.0
TRACE_FLUSH_TIMEOUT_SECONDS=5

# Capture and masking（默认关闭，开启会采集对话内容，注意隐私合规）
TRACE_CAPTURE_INPUTS=false
TRACE_CAPTURE_OUTPUTS=false
TRACE_CAPTURE_PROMPTS=false
TRACE_CAPTURE_TOOL_DEFINITIONS=false
TRACE_CAPTURE_IMAGES=false

```

模型价格在 Phoenix Model 中配置，不通过应用环境变量维护。

## 18. 验收标准

实现完成后必须满足：

- [ ] 一次 Agent 运行在 Phoenix 中只有一个可追踪的根 Trace；
- [ ] `conversation_id/thread_id/run_id/tool_call_id/approval_id` 可以关联；
- [ ] LLM、Tool、RAG、Device API、Approval 的父子关系正确；
- [ ] LLM Span 包含模型、Token、耗时和错误；
- [ ] Phoenix Model 能根据 Token 数显示模型成本；
- [ ] Prompt 版本可以回溯；
- [ ] Trace 可以保存为 Dataset Case；
- [ ] Dataset 可以运行自动评测；
- [ ] 自动评分、LLM Judge 和人工评分可以共存；
- [ ] 高风险操作能够验证“必须审批”；
- [ ] Trace 中不存在密钥、Access Token、密码、签名视频 URL；
- [ ] Phoenix 不可用时 Agent 服务仍可正常工作；
- [ ] 未来基础设施指标可以复用统一 Trace Context；
- [ ] 测试不依赖真实 Phoenix 或外部 LLM。

## 19. 风险与应对

| 风险 | 影响 | 应对 |
|---|---|---|
| Phoenix SDK 当前排除 Python 3.15 | 项目后续升级 Python 3.15 时可能无法安装 Phoenix Client | 在 Python 3.14.x 上运行；升级 Python 前确认 Phoenix 已发布兼容版本 |
| 自定义 Doubao Streaming 丢失 Usage | Token/Cost 不完整 | 自定义 Callback/Chunk Usage 提取 |
| 自动插桩无法识别 LangGraph 层级 | Trace 结构不清晰 | AGENT/Tool/RAG 使用自定义 Span |
| Trace 泄露敏感信息 | 安全和合规风险 | 默认脱敏、字段白名单、Dataset 二次脱敏 |
| Phoenix 单点故障 | 无法查看 Trace | 异步导出、本地日志保留、生产部署 PostgreSQL |
| LLM Judge 不稳定 | 评分波动 | 确定性评测优先，Judge 固定版本并定期回归 |
| Trace 数据增长过快 | 存储和成本增加 | 采样、保留周期、错误/高风险全采样 |

## 20. 参考资料

- [Arize Phoenix](https://github.com/Arize-ai/phoenix)
- [Phoenix OTEL Setup](https://github.com/Arize-ai/phoenix/blob/main/docs/phoenix/tracing/how-to-tracing/setup-tracing/setup-using-phoenix-otel.mdx)
- [OpenInference Span Kinds](https://github.com/Arize-ai/phoenix/blob/main/docs/phoenix/tracing/concepts-tracing/otel-openinference/span-kinds.mdx)
- [OpenInference Semantic Conventions](https://github.com/Arize-ai/openinference)
- [Phoenix Datasets & Experiments Quickstart](https://github.com/Arize-ai/phoenix/blob/main/docs/phoenix/datasets-and-experiments/quickstart-datasets.mdx)
- [Phoenix Prompt Management](https://github.com/Arize-ai/phoenix/blob/main/docs/phoenix/prompt-engineering/overview-prompts/prompt-management.mdx)
- [Phoenix Tool Selection Evaluator](https://github.com/Arize-ai/phoenix/blob/main/docs/phoenix/evaluation/server-evals/pre-built-metrics/tool-selection.mdx)
- [Phoenix Tool Invocation Evaluator](https://github.com/Arize-ai/phoenix/blob/main/docs/phoenix/evaluation/server-evals/pre-built-metrics/tool-invocation.mdx)
- [Phoenix Feedback and Annotations](https://github.com/Arize-ai/phoenix/blob/main/docs/phoenix/tracing/how-to-tracing/feedback-and-annotations/capture-feedback.mdx)
