from __future__ import annotations

import json
import logging
import tempfile
import time
from collections.abc import AsyncGenerator
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Query, Request, Response, UploadFile
from fastapi import Path as PathParam
from fastapi.responses import StreamingResponse
from langgraph.types import Command
from opentelemetry import propagate, trace
from opentelemetry.trace import NonRecordingSpan, SpanContext, TraceFlags

from app.agent.approvals import ApprovalStateError, approval_store
from app.agent.graph import (
    get_agent,
    register_approval_interrupts,
    stream_agent_events,
)
from app.agent.tools._http import cloudsee_api_request
from app.api.schemas import (
    ApprovalDecisionRequest,
    ApprovalRequest,
    ChatRequest,
    ChatResponse,
    ChatStreamEvent,
    ConversationHistoryResponse,
    ConversationListResponse,
    DeviceDetailResponse,
    DeviceListResponse,
    KnowledgeUploadResponse,
)
from app.config import settings
from app.memory.conversation import conversation_store
from app.observability.attributes import (
    INPUT_MIME_TYPE,
    INPUT_VALUE,
    JVS_APPROVAL_ID,
    OUTPUT_MIME_TYPE,
    OUTPUT_VALUE,
    SPAN_KIND_AGENT,
    SPAN_KIND_GUARDRAIL,
    set_run_attributes,
    set_span_kind,
)
from app.observability.callbacks import ObservabilityCallbackHandler
from app.observability.context import RunContext, bind_run_context
from app.observability.redaction import redact
from app.observability.tracing import get_tracer, record_span_error
from app.rag.retriever import ingest_documents

logger = logging.getLogger(__name__)

router = APIRouter()


def new_run_config() -> dict:
    """为每次 Agent 运行创建独立的 LangGraph thread_id。"""
    return {
        "configurable": {"thread_id": str(uuid4())},
        "callbacks": [ObservabilityCallbackHandler()],
    }


def _trace_id(span: trace.Span) -> str:
    context = span.get_span_context()
    return format(context.trace_id, "032x") if context.is_valid else ""


def _span_id(span: trace.Span) -> str:
    context = span.get_span_context()
    return format(context.span_id, "016x") if context.is_valid else ""


def _event_context(
    run_context: RunContext,
    span: trace.Span,
) -> dict[str, str | None]:
    return {
        "run_id": run_context.run_id,
        "trace_id": _trace_id(span) or None,
        "span_id": _span_id(span) or None,
    }


def to_approval_request(event: dict[str, object]) -> ApprovalRequest:
    """将 interrupt 事件转换为 API 模型。"""
    return ApprovalRequest(
        approval_id=str(event["approval_id"]),
        action=str(event["action"]),
        tool_name=str(event["tool_name"]),
        tool_call_id=str(event["tool_call_id"]),
        device_sn=str(event["device_sn"]),
        risk_level=str(event.get("risk_level", "high")),
        summary=str(event.get("summary", "敏感操作")),
        expires_at=str(event["expires_at"]),
        run_id=str(event.get("run_id") or "") or None,
        trace_id=str(event.get("trace_id") or "") or None,
    )


def format_sse_event(event: ChatStreamEvent) -> str:
    """将聊天事件编码为 SSE 帧。"""
    data = event.model_dump(exclude_none=True)
    event_name = data.pop("event")
    return f"event: {event_name}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


@router.get("/devices", response_model=DeviceListResponse)
async def list_devices(
    page_start: int = Query(1, ge=1, description="分页起始页，从 1 开始"),
    page_size: int = Query(10, ge=1, le=500, description="每页设备数量"),
):
    """查询慧视云平台设备列表。"""
    result = cloudsee_api_request(
        "/v1/api/device/get_list",
        json={"pageStart": page_start, "pageSize": page_size},
    )
    if "error" in result:
        raise HTTPException(status_code=502, detail=result["error"])
    if result.get("code") != 1000:
        raise HTTPException(
            status_code=502,
            detail=f"设备列表查询失败: code={result.get('code')}, msg={result.get('msg')}",
        )

    data = result.get("data", {})
    page = data.get("page", {})
    return DeviceListResponse(
        total=page.get("total", 0),
        page=page.get("curPage", page_start),
        items=data.get("items", []),
    )


@router.get(
    "/devices/{device_sn}",
    response_model=DeviceDetailResponse,
)
async def get_device_details(
    device_sn: str = PathParam(..., min_length=1, description="设备序列号"),
):
    """查询指定设备的详细信息。"""
    result = cloudsee_api_request(
        "/v1/api/device/get_device_details",
        json={"deviceSn": device_sn},
    )
    if "error" in result:
        raise HTTPException(status_code=502, detail=result["error"])
    if result.get("code") != 1000:
        raise HTTPException(
            status_code=502,
            detail=f"设备详情查询失败: code={result.get('code')}, msg={result.get('msg')}",
        )

    return DeviceDetailResponse(data=result.get("data", {}))


@router.post("/chat", response_model=ChatResponse)
async def chat(request: Request, response: Response, body: ChatRequest):
    """发送消息给 Agent，返回回复。"""
    conv = conversation_store.get_or_create(body.conversation_id)
    run_id = str(uuid4())
    run_config = new_run_config()
    thread_id = str(run_config["configurable"]["thread_id"])
    run_context = RunContext(
        run_id=run_id,
        conversation_id=conv.id,
        thread_id=thread_id,
        trigger="interactive",
    )
    parent_context = propagate.extract(carrier=dict(request.headers))
    root_span = get_tracer("jvs.api").start_span("jvs.chat", context=parent_context)
    set_span_kind(root_span, SPAN_KIND_AGENT)
    set_run_attributes(root_span, run_context)
    if request.headers.get("x-run-id"):
        root_span.set_attribute("jvs.agent.client_run_id", request.headers["x-run-id"])
    started_at = time.perf_counter()
    response.headers["X-Run-ID"] = run_id
    response.headers["X-Trace-ID"] = _trace_id(root_span)
    logger.info("收到聊天请求 conversation_id=%s chars=%d", conv.id, len(body.message))

    with trace.use_span(root_span, end_on_exit=True), bind_run_context(run_context):
        try:
            conversation_store.add_message(conv.id, "user", body.message)
            if settings.trace_capture_inputs:
                root_span.set_attribute(INPUT_VALUE, str(redact(body.message)))
                root_span.set_attribute(INPUT_MIME_TYPE, "text/plain")

            history = conversation_store.get_langchain_messages(conv.id)

            agent = get_agent()
            result = await agent.ainvoke(
                {
                    "messages": history,
                    "conversation_id": conv.id,
                    "device_context": conv.device_context,
                },
                config=run_config,
            )
        except Exception as exc:
            record_span_error(root_span, exc, error_code="AGENT_EXECUTION_FAILED")
            raise

        approval_events = register_approval_interrupts(
            result.get("__interrupt__", []),
            thread_id=thread_id,
            conversation_id=conv.id,
        )
        if approval_events:
            approval = to_approval_request(approval_events[0])
            conversation_store.add_message(conv.id, "assistant", "等待用户确认敏感操作")
            return ChatResponse(
                reply="等待用户确认敏感操作",
                conversation_id=conv.id,
                tool_calls=[approval.tool_name],
                approval_required=approval,
                run_id=run_id,
                trace_id=_trace_id(root_span),
                duration_ms=round((time.perf_counter() - started_at) * 1000),
            )

        last_msg = result["messages"][-1]
        reply = last_msg.content if hasattr(last_msg, "content") else str(last_msg)

        tool_names = []
        for msg in result["messages"]:
            if hasattr(msg, "tool_calls") and msg.tool_calls:
                tool_names.extend(tc["name"] for tc in msg.tool_calls)

        conversation_store.add_message(conv.id, "assistant", reply)
        if settings.trace_capture_outputs:
            root_span.set_attribute(OUTPUT_VALUE, str(redact(reply)))
            root_span.set_attribute(OUTPUT_MIME_TYPE, "text/plain")
        logger.info(
            "聊天完成 conversation_id=%s tools=%s reply_chars=%d",
            conv.id,
            tool_names,
            len(reply) if isinstance(reply, str) else 0,
        )

        duration_ms = round((time.perf_counter() - started_at) * 1000)
        return ChatResponse(
            reply=reply,
            conversation_id=conv.id,
            tool_calls=tool_names,
            run_id=run_id,
            trace_id=_trace_id(root_span),
            duration_ms=duration_ms,
        )


@router.get("/conversations", response_model=ConversationListResponse)
async def list_conversations():
    """获取会话列表。"""
    return ConversationListResponse(
        conversations=conversation_store.list_conversations(),
    )


@router.post("/chat/stream")
async def chat_stream(request: Request, body: ChatRequest) -> StreamingResponse:
    """发送消息给 Agent，并以 SSE 实时返回文本和工具调用状态。"""
    conv = conversation_store.get_or_create(body.conversation_id)
    logger.info("收到流式聊天请求 conversation_id=%s chars=%d", conv.id, len(body.message))
    conversation_store.add_message(conv.id, "user", body.message)
    history = conversation_store.get_langchain_messages(conv.id)
    agent = get_agent()
    run_config = new_run_config()
    thread_id = str(run_config["configurable"]["thread_id"])
    run_context = RunContext(
        run_id=str(uuid4()),
        conversation_id=conv.id,
        thread_id=thread_id,
        trigger="interactive",
    )
    parent_context = propagate.extract(carrier=dict(request.headers))
    root_span = get_tracer("jvs.api").start_span("jvs.chat.stream", context=parent_context)
    set_span_kind(root_span, SPAN_KIND_AGENT)
    set_run_attributes(root_span, run_context)
    if settings.trace_capture_inputs:
        root_span.set_attribute(INPUT_VALUE, str(redact(body.message)))
        root_span.set_attribute(INPUT_MIME_TYPE, "text/plain")
    event_context = _event_context(run_context, root_span)
    started_at = time.perf_counter()

    async def generate() -> AsyncGenerator[str, None]:
        reply_parts: list[str] = []
        tool_names: list[str] = []
        pending_tools: dict[str, str] = {}
        approval_seen = False
        stream = stream_agent_events(
            agent,
            {
                "messages": history,
                "conversation_id": conv.id,
                "device_context": conv.device_context,
            },
            conversation_id=conv.id,
            config={**run_config, "metadata": {"run_id": run_context.run_id}},
        )
        with trace.use_span(root_span, end_on_exit=True), bind_run_context(run_context):
            try:
                async for raw_event in stream:
                    if await request.is_disconnected():
                        logger.info("流式聊天客户端已断开 conversation_id=%s", conv.id)
                        root_span.set_attribute("jvs.agent.cancelled", True)
                        conversation_store.add_message(
                            conv.id, "assistant", "".join(reply_parts) or "请求已取消"
                        )
                        return

                    event_type = raw_event["event"]
                    if event_type == "text":
                        reply_parts.append(raw_event["content"])
                    elif event_type == "tool_start":
                        tool_names.append(raw_event["tool_name"])
                        pending_tools[raw_event["tool_call_id"]] = raw_event["tool_name"]
                    elif event_type == "tool_complete":
                        pending_tools.pop(raw_event["tool_call_id"], None)
                    elif event_type == "approval_required":
                        approval_seen = True

                    yield format_sse_event(
                        ChatStreamEvent(
                            conversation_id=conv.id,
                            **{**raw_event, **event_context},
                        )
                    )

                if approval_seen:
                    conversation_store.add_message(conv.id, "assistant", "等待用户确认敏感操作")
                    return

                reply = "".join(reply_parts)
                conversation_store.add_message(conv.id, "assistant", reply)
                if settings.trace_capture_outputs:
                    root_span.set_attribute(OUTPUT_VALUE, str(redact(reply)))
                    root_span.set_attribute(OUTPUT_MIME_TYPE, "text/plain")
                yield format_sse_event(
                    ChatStreamEvent(
                        event="done",
                        conversation_id=conv.id,
                        reply=reply,
                        tool_calls=tool_names,
                        duration_ms=round((time.perf_counter() - started_at) * 1000),
                        **event_context,
                    )
                )
            except Exception as exc:
                record_span_error(root_span, exc, error_code="AGENT_EXECUTION_FAILED")
                logger.exception("流式聊天失败 conversation_id=%s", conv.id)
                for tool_call_id, tool_name in pending_tools.items():
                    yield format_sse_event(
                        ChatStreamEvent(
                            event="tool_error",
                            conversation_id=conv.id,
                            tool_name=tool_name,
                            tool_call_id=tool_call_id,
                            error="工具调用失败",
                            **event_context,
                        )
                    )
                yield format_sse_event(
                    ChatStreamEvent(
                        event="error",
                        conversation_id=conv.id,
                        error="Agent 执行失败，请稍后重试",
                        **event_context,
                    )
                )
            finally:
                await stream.aclose()

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
            "X-Run-ID": run_context.run_id,
            "X-Trace-ID": _trace_id(root_span),
        },
    )


@router.post("/approvals/{approval_id}/decision")
async def decide_approval(
    approval_id: str,
    body: ApprovalDecisionRequest,
) -> StreamingResponse:
    """确认或取消敏感操作，并从 LangGraph interrupt 恢复执行。"""
    approval_span = get_tracer("jvs.approval").start_span("jvs.approval.decision")
    set_span_kind(approval_span, SPAN_KIND_GUARDRAIL)
    approval_span.set_attribute(JVS_APPROVAL_ID, approval_id)
    approval_span.set_attribute("jvs.approval.decision", body.decision)
    try:
        record = approval_store.decide(approval_id, body.decision, body.device_sn)
        approval_span.set_attribute("jvs.approval.status", "executing")
    except ApprovalStateError as exc:
        record_span_error(approval_span, exc, error_code="APPROVAL_STATE_INVALID")
        status_code = 404 if "不存在" in str(exc) else 409
        raise HTTPException(status_code=status_code, detail=str(exc)) from exc
    finally:
        approval_span.end()
    logger.info(
        "敏感操作审批 approval_id=%s decision=%s device_sn=%s",
        approval_id,
        body.decision,
        body.device_sn,
    )

    agent = get_agent()
    run_config = {"configurable": {"thread_id": record.thread_id}}
    resume = Command(
        resume={"approved": body.decision == "approve"}
    )
    parent_context = None
    if record.trace_id and record.root_span_id:
        try:
            parent_context = trace.set_span_in_context(
                NonRecordingSpan(
                    SpanContext(
                        trace_id=int(record.trace_id, 16),
                        span_id=int(record.root_span_id, 16),
                        is_remote=True,
                        trace_flags=TraceFlags(TraceFlags.SAMPLED),
                    )
                )
            )
        except ValueError:
            parent_context = None
    run_context = RunContext(
        run_id=record.run_id or str(uuid4()),
        conversation_id=record.conversation_id,
        thread_id=record.thread_id,
        trigger="approval",
        approval_id=record.approval_id,
    )
    root_span = get_tracer("jvs.api").start_span(
        "jvs.approval_resume",
        context=parent_context,
    )
    set_span_kind(root_span, SPAN_KIND_AGENT)
    set_run_attributes(root_span, run_context)
    root_span.set_attribute("jvs.approval.decision", body.decision)
    event_context = _event_context(run_context, root_span)
    started_at = time.perf_counter()

    async def generate() -> AsyncGenerator[str, None]:
        reply_parts: list[str] = []
        failed = False
        next_approval_seen = False
        stream = stream_agent_events(
            agent,
            resume,
            conversation_id=record.conversation_id,
            config={**run_config, "metadata": {"run_id": run_context.run_id}},
        )
        with trace.use_span(root_span, end_on_exit=True), bind_run_context(run_context):
            try:
                async for raw_event in stream:
                    if raw_event["event"] == "text":
                        reply_parts.append(str(raw_event.get("content", "")))
                    elif raw_event["event"] == "approval_required":
                        next_approval_seen = True
                    yield format_sse_event(
                        ChatStreamEvent(
                            conversation_id=record.conversation_id,
                            **{**raw_event, **event_context},
                        )
                    )

                if next_approval_seen:
                    conversation_store.add_message(
                        record.conversation_id,
                        "assistant",
                        "等待用户确认敏感操作",
                    )
                    return

                if body.decision == "reject":
                    reply = "".join(reply_parts) or "用户取消了设备重启，未执行任何操作。"
                else:
                    reply = "".join(reply_parts) or "设备重启指令已下发。"
                conversation_store.add_message(record.conversation_id, "assistant", reply)
                yield format_sse_event(
                    ChatStreamEvent(
                        event="done",
                        conversation_id=record.conversation_id,
                        reply=reply,
                        tool_calls=[record.tool_name],
                        duration_ms=round((time.perf_counter() - started_at) * 1000),
                        **event_context,
                    )
                )
            except Exception as exc:
                failed = True
                record_span_error(root_span, exc, error_code="APPROVAL_RESUME_FAILED")
                logger.exception("恢复敏感工具失败 approval_id=%s", approval_id)
                yield format_sse_event(
                    ChatStreamEvent(
                        event="error",
                        conversation_id=record.conversation_id,
                        error="敏感操作执行失败，请稍后重试",
                        **event_context,
                    )
                )
            finally:
                approval_store.finish(approval_id, failed=failed)
                await stream.aclose()

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
            "X-Run-ID": run_context.run_id,
            "X-Trace-ID": _trace_id(root_span),
        },
    )


@router.get("/conversations/{conversation_id}/history", response_model=ConversationHistoryResponse)
async def get_history(conversation_id: str):
    """获取对话历史。"""
    history = conversation_store.get_history(conversation_id)
    if not history:
        raise HTTPException(status_code=404, detail="会话不存在")
    return ConversationHistoryResponse(
        conversation_id=conversation_id,
        messages=history,
    )


@router.post("/knowledge/ingest", response_model=KnowledgeUploadResponse)
async def ingest_knowledge() -> KnowledgeUploadResponse:
    """将 knowledge/ 目录下的全部文档 embedding 写入 Milvus。"""
    logger.info("收到知识库导入请求")
    try:
        chunks = ingest_documents("knowledge")
    except Exception as exc:
        logger.exception("知识库导入失败")
        raise HTTPException(status_code=500, detail=f"导入失败: {exc}") from exc
    logger.info("知识库导入结束: chunks=%d", chunks)
    if chunks == 0:
        return KnowledgeUploadResponse(
            chunks=0,
            message="knowledge/ 目录下没有可导入的文档",
        )
    return KnowledgeUploadResponse(
        chunks=chunks,
        message=f"已导入 {chunks} 个文档块",
    )


@router.post("/knowledge/upload", response_model=KnowledgeUploadResponse)
async def upload_knowledge(file: UploadFile):
    """上传文档到 RAG 知识库。"""
    logger.info("收到知识库上传: filename=%s", file.filename)
    if not file.filename:
        raise HTTPException(status_code=400, detail="文件名为空")

    suffix = Path(file.filename).suffix.lower()
    if suffix not in (".md", ".txt", ".pdf"):
        raise HTTPException(status_code=400, detail="仅支持 .md, .txt, .pdf 格式")

    # 保存到临时目录并导入
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_path = Path(tmpdir) / file.filename
        content = await file.read()
        tmp_path.write_bytes(content)

        chunks = ingest_documents(tmpdir)

    logger.info("知识库上传完成: filename=%s chunks=%d", file.filename, chunks)
    return KnowledgeUploadResponse(
        chunks=chunks,
        message=f"已导入 {chunks} 个文档块",
    )
