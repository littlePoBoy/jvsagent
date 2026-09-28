from __future__ import annotations

import logging
from collections.abc import AsyncGenerator
from typing import Any

from langchain_core.messages import AIMessageChunk, SystemMessage, ToolMessage
from langchain_core.runnables import RunnableConfig
from langchain_openai import ChatOpenAI
from langgraph.graph import END, START, StateGraph
from langgraph.prebuilt import ToolNode

from app.agent.prompts import SYSTEM_PROMPT
from app.agent.state import AgentState
from app.agent.tools import all_tools
from app.config import settings
from app.rag.retriever import get_retriever_tool

logger = logging.getLogger(__name__)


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


def build_graph():
    """构建 Agent 状态图。

    流程: START → agent_node → (tool_node | END)
                tool_node → agent_node
    """
    tools = all_tools() + [get_retriever_tool()]
    llm = create_llm().bind_tools(tools)

    tool_node = ToolNode(tools)

    async def agent_node(state: AgentState, config: RunnableConfig):
        """Agent 节点：调用 LLM 决定下一步动作。"""
        messages = [SystemMessage(content=SYSTEM_PROMPT)] + state["messages"]
        logger.info("Agent 调用 LLM: messages=%d", len(messages))
        response = await stream_llm_response(llm, messages, config)
        tool_calls = getattr(response, "tool_calls", None) or []
        if tool_calls:
            names = [tc["name"] for tc in tool_calls]
            logger.info("Agent 决定调用工具: %s", names)
        else:
            logger.info("Agent 直接回复")
        return {"messages": [response]}

    def should_continue(state: AgentState) -> str:
        """判断是否需要调用工具。"""
        last_message = state["messages"][-1]
        if last_message.tool_calls:
            return "tools"
        return END

    graph = StateGraph(AgentState)
    graph.add_node("agent", agent_node)
    graph.add_node("tools", tool_node)

    graph.add_edge(START, "agent")
    graph.add_conditional_edges("agent", should_continue, {"tools": "tools", END: END})
    graph.add_edge("tools", "agent")

    return graph.compile()


# 全局 agent 实例
agent = None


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


async def stream_agent_events(
    agent: Any, state: AgentState
) -> AsyncGenerator[dict[str, str], None]:
    """将 LangGraph 流转换为前端所需的文本与工具生命周期事件。"""
    stream = agent.astream(state, stream_mode=["messages", "updates"])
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
