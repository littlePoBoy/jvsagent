from __future__ import annotations

import logging
from collections.abc import AsyncGenerator
from typing import Any

from langchain_core.messages import AIMessageChunk, SystemMessage, ToolMessage
from langchain_core.runnables import RunnableConfig
from langchain_openai import ChatOpenAI
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.prebuilt import ToolNode
from langgraph.types import Command
from opentelemetry.trace import get_current_span

from app.agent.approvals import approval_store
from app.agent.prompts import SYSTEM_PROMPT, render_system_prompt
from app.agent.state import AgentState
from app.agent.tools import all_tools
from app.config import settings
from app.observability.attributes import (
    INPUT_MIME_TYPE,
    INPUT_VALUE,
    JVS_APPROVAL_ID,
    JVS_MODEL_PROVIDER,
    JVS_TOOL_CALL_ID,
    LLM_MODEL_NAME,
    OUTPUT_MIME_TYPE,
    OUTPUT_VALUE,
    SPAN_KIND_CHAIN,
    SPAN_KIND_GUARDRAIL,
    SPAN_KIND_TOOL,
    TOOL_NAME,
    TOOL_PARAMETERS,
    set_span_kind,
)
from app.observability.context import current_run_context
from app.observability.prompt import prompt_metadata
from app.observability.redaction import redact
from app.observability.tracing import (
    get_tracer,
    langchain_parent_context,
    mark_span_ok,
    record_span_error,
)
from app.rag.retriever import get_retriever_tool

logger = logging.getLogger(__name__)

SENSITIVE_TOOLS = {"reboot_device"}


class DoubaoChatOpenAI(ChatOpenAI):
    """保留豆包 OpenAI 兼容接口返回的 reasoning_content。"""

    def _convert_chunk_to_generation_chunk(
        self, chunk: dict, default_chunk_class: type, base_generation_info: dict | None
    ):
        generation_chunk = super()._convert_chunk_to_generation_chunk(
            chunk, default_chunk_class, base_generation_info
        )
        choices = chunk.get("choices", [])
        delta = (choices[0].get("delta") or {}) if choices else {}
        reasoning_content = delta.get("reasoning_content")
        if generation_chunk and isinstance(reasoning_content, str):
            generation_chunk.message.additional_kwargs["reasoning_content"] = reasoning_content
        usage = chunk.get("usage")
        if generation_chunk and isinstance(usage, dict):
            generation_chunk.message.additional_kwargs["usage"] = usage
        return generation_chunk


def create_llm():
    """创建豆包 LLM 实例（OpenAI 兼容格式）。"""
    return DoubaoChatOpenAI(
        api_key=settings.doubao_api_key,
        base_url=settings.doubao_base_url,
        model=settings.doubao_model,
        temperature=0.3,
        extra_body={"thinking": {"type": "enabled"}},
    )


def route_tool_calls(state: AgentState) -> str:
    """判断是否需要调用工具，并阻止一批次中的多个敏感操作。"""
    last_message = state["messages"][-1]
    tool_calls = getattr(last_message, "tool_calls", []) or []
    if not tool_calls:
        return END
    if sum(tc["name"] in SENSITIVE_TOOLS for tc in tool_calls) > 1:
        return "reject_sensitive_batch"
    return "tools"


def reject_sensitive_tool_calls(state: AgentState) -> dict:
    """拒绝同一批次中的多个敏感操作，避免工具重放造成重复执行。"""
    last_message = state["messages"][-1]
    return {
        "messages": [
            ToolMessage(
                content="安全限制: 每次只能请求一个敏感操作，请分开并逐项确认。",
                name=tool_call["name"],
                tool_call_id=tool_call["id"],
            )
            for tool_call in last_message.tool_calls
        ]
    }


def _start_tool_span(tool_call: dict[str, Any]):
    tracer = get_tracer("jvs.tools")
    span = tracer.start_span(
        f"tool.{tool_call['name']}",
        context=langchain_parent_context(),
    )
    set_span_kind(span, SPAN_KIND_TOOL)
    span.set_attribute(TOOL_NAME, str(tool_call["name"]))
    span.set_attribute(
        TOOL_PARAMETERS,
        str(redact(tool_call.get("args", {}))),
    )
    span.set_attribute(JVS_TOOL_CALL_ID, str(tool_call.get("id", "")))
    return span


def trace_sensitive_tool_call(request: Any, execute: Any) -> Any:
    """为会被 interrupt 打断的敏感工具提供可结束的自定义 Span。"""
    tool_call = request.tool_call
    if tool_call.get("name") not in SENSITIVE_TOOLS:
        return execute(request)
    span = _start_tool_span(tool_call)
    try:
        result = execute(request)
    except BaseException as exc:
        if exc.__class__.__name__ in {"GraphInterrupt", "GraphBubbleUp"}:
            span.set_attribute("jvs.tool.interrupted", True)
            mark_span_ok(span)
        else:
            record_span_error(span, exc)
        raise
    else:
        mark_span_ok(span)
        return result
    finally:
        span.end()


async def trace_sensitive_tool_call_async(request: Any, execute: Any) -> Any:
    tool_call = request.tool_call
    if tool_call.get("name") not in SENSITIVE_TOOLS:
        return await execute(request)
    span = _start_tool_span(tool_call)
    try:
        result = await execute(request)
    except BaseException as exc:
        if exc.__class__.__name__ in {"GraphInterrupt", "GraphBubbleUp"}:
            span.set_attribute("jvs.tool.interrupted", True)
            mark_span_ok(span)
        else:
            record_span_error(span, exc)
        raise
    else:
        mark_span_ok(span)
        return result
    finally:
        span.end()


async def stream_llm_response(
    llm: Any, messages: list[Any], config: RunnableConfig | None = None
) -> AIMessageChunk:
    """流式调用模型并合并 chunk，供图节点继续处理工具调用。"""
    response = AIMessageChunk(content="")
    stream_kwargs = {"config": config} if config is not None else {}
    async for chunk in llm.astream(messages, **stream_kwargs):
        response += chunk
    return response


def extract_chunk_content(chunk: Any) -> tuple[str, str]:
    """提取模型 chunk 中的回答文本和思考文本。"""
    content = getattr(chunk, "content", "")
    text_parts: list[str] = []
    reasoning_parts: list[str] = []

    if isinstance(content, str):
        text_parts.append(content)
    elif isinstance(content, list):
        for block in content:
            if not isinstance(block, dict):
                continue
            block_type = block.get("type")
            block_text = block.get("text", "")
            block_reasoning = (
                block.get("reasoning_content") or block.get("reasoning") or block.get("thinking")
            )
            if block_type in ("reasoning", "thinking") or block_reasoning:
                reasoning_text = block_reasoning or block_text
                if isinstance(reasoning_text, str) and reasoning_text:
                    reasoning_parts.append(reasoning_text)
            elif isinstance(block_text, str):
                text_parts.append(block_text)

    additional_kwargs = getattr(chunk, "additional_kwargs", {})
    reasoning_content = additional_kwargs.get("reasoning_content", "")
    if isinstance(reasoning_content, str) and reasoning_content and not reasoning_parts:
        reasoning_parts.append(reasoning_content)

    return "".join(text_parts), "".join(reasoning_parts)


SCHEDULED_TASK_PROMPT = (
    SYSTEM_PROMPT
    + """

你现在执行的是无人值守的定时任务。只能查询、汇总和分析信息，不得重启设备、修改设备配置或执行其他写操作。
请直接给出适合保存为任务运行摘要的最终结果。"""
)


def build_graph(*, tool_names: set[str] | None = None, system_prompt: str = SYSTEM_PROMPT):
    """构建 Agent 状态图。

    流程: START → agent_node → (tool_node | END)
                tool_node → agent_node
    """
    registered_tools = all_tools()
    if tool_names is not None:
        registered_tools = [tool for tool in registered_tools if tool.name in tool_names]
    tools = registered_tools + [get_retriever_tool()]
    llm = create_llm().bind_tools(tools)

    tool_node = ToolNode(
        tools,
        handle_tool_errors=True,
        wrap_tool_call=trace_sensitive_tool_call,
        awrap_tool_call=trace_sensitive_tool_call_async,
    )

    async def agent_node(state: AgentState, config: RunnableConfig):
        """Agent 节点：调用 LLM 决定下一步动作。"""
        messages = [SystemMessage(content=render_system_prompt(system_prompt))] + state["messages"]
        logger.info("Agent 调用 LLM: messages=%d", len(messages))
        tracer = get_tracer("jvs.agent")
        with tracer.start_as_current_span(
            "jvs.langgraph.agent",
            context=langchain_parent_context(),
        ) as span:
            set_span_kind(span, SPAN_KIND_CHAIN)
            span.set_attribute(LLM_MODEL_NAME, settings.doubao_model)
            span.set_attribute(JVS_MODEL_PROVIDER, "doubao")
            try:
                span.set_attribute(
                    INPUT_VALUE,
                    str(redact([message.model_dump() for message in messages])),
                )
                span.set_attribute(INPUT_MIME_TYPE, "application/json")
                prompt_id = (
                    "system-device-agent"
                    if system_prompt == SYSTEM_PROMPT
                    else "scheduled-task-agent"
                )
                llm_config = {
                    **config,
                    "metadata": {
                        **(config.get("metadata") or {}),
                        **prompt_metadata(system_prompt, prompt_id),
                    },
                }
                response = await stream_llm_response(llm, messages, llm_config)
                span.set_attribute(OUTPUT_VALUE, str(redact(response.model_dump())))
                span.set_attribute(OUTPUT_MIME_TYPE, "application/json")
                mark_span_ok(span)
            except Exception as exc:
                record_span_error(span, exc)
                raise
        tool_calls = getattr(response, "tool_calls", None) or []
        if tool_calls:
            names = [tc["name"] for tc in tool_calls]
            logger.info("Agent 决定调用工具: %s", names)
        else:
            logger.info("Agent 直接回复")
        return {"messages": [response]}

    graph = StateGraph(AgentState)
    graph.add_node("agent", agent_node)
    graph.add_node("tools", tool_node)
    graph.add_node("reject_sensitive_batch", reject_sensitive_tool_calls)

    graph.add_edge(START, "agent")
    graph.add_conditional_edges(
        "agent",
        route_tool_calls,
        {
            "tools": "tools",
            "reject_sensitive_batch": "reject_sensitive_batch",
            END: END,
        },
    )
    graph.add_edge("tools", "agent")
    graph.add_edge("reject_sensitive_batch", "agent")

    return graph.compile(checkpointer=InMemorySaver())


# 全局 agent 实例
agent = None
scheduled_agent = None


def get_agent():
    """获取或创建全局 agent 实例。"""
    global agent
    if agent is None:
        logger.info(
            "创建 Agent: model=%s base_url=%s",
            settings.doubao_model,
            settings.doubao_base_url,
        )
        agent = build_graph()
    return agent


def get_scheduled_agent():
    """获取只允许只读工具的定时任务 Agent。"""
    global scheduled_agent
    if scheduled_agent is None:
        logger.info("创建定时任务 Agent: model=%s", settings.doubao_model)
        scheduled_agent = build_graph(
            tool_names={
                "list_devices",
                "get_device_details",
                "inspect_device_scene",
            },
            system_prompt=SCHEDULED_TASK_PROMPT,
        )
    return scheduled_agent


def register_approval_interrupts(
    interrupts: Any,
    *,
    thread_id: str,
    conversation_id: str,
) -> list[dict[str, object]]:
    """将 LangGraph interrupt 转换为前端审批事件并登记待审批状态。"""
    events: list[dict[str, object]] = []
    if not isinstance(interrupts, (list, tuple)):
        interrupts = [interrupts]

    for item in interrupts:
        value = getattr(item, "value", None)
        if not isinstance(value, dict) or not value.get("action"):
            continue
        tracer = get_tracer("jvs.approval")
        with tracer.start_as_current_span(
            "jvs.approval.required",
            context=langchain_parent_context(),
        ) as span:
            set_span_kind(span, SPAN_KIND_GUARDRAIL)
            run_context = current_run_context()
            span_context = get_current_span().get_span_context()
            record = approval_store.register(
                thread_id=thread_id,
                conversation_id=conversation_id,
                value=value,
                run_id=run_context.run_id if run_context else "",
                trace_id=format(span_context.trace_id, "032x") if span_context.is_valid else "",
                root_span_id=format(span_context.span_id, "016x") if span_context.is_valid else "",
            )
            span.set_attribute(JVS_APPROVAL_ID, record.approval_id)
            span.set_attribute("jvs.approval.status", "pending")
            span.set_attribute("jvs.approval.risk_level", str(value.get("risk_level", "high")))
            mark_span_ok(span)
        events.append(
            {
                "event": "approval_required",
                "approval_id": record.approval_id,
                "action": record.action,
                "tool_name": record.tool_name,
                "tool_call_id": record.tool_call_id,
                "device_sn": record.device_sn,
                "risk_level": value.get("risk_level", "high"),
                "summary": value.get("summary", "敏感操作"),
                "expires_at": record.expires_at.isoformat(),
                "run_id": record.run_id,
                "trace_id": record.trace_id,
            }
        )
    return events


async def stream_agent_events(
    agent: Any,
    state: AgentState | Command,
    *,
    conversation_id: str | None = None,
    config: RunnableConfig | None = None,
) -> AsyncGenerator[dict[str, object], None]:
    """将 LangGraph 流转换为前端所需的文本与工具生命周期事件。"""
    stream_kwargs = {"config": config} if config is not None else {}
    stream = agent.astream(state, stream_mode=["messages", "updates"], **stream_kwargs)
    resolved_conversation_id = conversation_id or (
        state.get("conversation_id", "") if isinstance(state, dict) else ""
    )
    thread_id = (
        str(config.get("configurable", {}).get("thread_id", "")) if config is not None else ""
    )
    try:
        async for mode, data in stream:
            if mode == "messages":
                chunk, metadata = data
                if metadata.get("langgraph_node") == "agent":
                    content, reasoning_content = extract_chunk_content(chunk)
                    if content:
                        yield {"event": "text", "content": content}
                    if reasoning_content:
                        yield {
                            "event": "reasoning",
                            "reasoning_content": reasoning_content,
                        }
                continue

            if mode != "updates":
                continue

            for node_name, update in data.items():
                if node_name == "__interrupt__":
                    for event in register_approval_interrupts(
                        update,
                        thread_id=thread_id,
                        conversation_id=resolved_conversation_id,
                    ):
                        yield event
                    continue

                messages = update.get("messages", [])
                if node_name == "agent":
                    for message in messages:
                        for tool_call in getattr(message, "tool_calls", []) or []:
                            yield {
                                "event": "tool_start",
                                "tool_name": tool_call["name"],
                                "tool_call_id": tool_call["id"],
                            }
                elif node_name == "tools":
                    for message in messages:
                        if isinstance(message, ToolMessage):
                            artifact = getattr(message, "artifact", None)
                            if isinstance(artifact, dict):
                                if artifact.get("image_url"):
                                    yield {
                                        "event": "snapshot",
                                        "tool_name": message.name or "",
                                        "tool_call_id": message.tool_call_id,
                                        "device_sn": str(artifact.get("device_sn", "")),
                                        "image_url": str(artifact["image_url"]),
                                    }
                                if artifact.get("play_url"):
                                    yield {
                                        "event": "video",
                                        "tool_name": message.name or "",
                                        "tool_call_id": message.tool_call_id,
                                        "device_sn": str(artifact.get("device_sn", "")),
                                        "mode": str(artifact.get("mode", "")),
                                        "channel_id": artifact.get("channel_id"),
                                        "play_url": str(artifact["play_url"]),
                                        "start_time": artifact.get("start_time"),
                                        "end_time": artifact.get("end_time"),
                                    }
                            yield {
                                "event": "tool_complete",
                                "tool_name": message.name or "",
                                "tool_call_id": message.tool_call_id,
                                "content": str(message.content),
                            }
    finally:
        aclose = getattr(stream, "aclose", None)
        if aclose:
            await aclose()
