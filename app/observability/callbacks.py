from __future__ import annotations

import json
from typing import Any
from uuid import UUID

from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.documents import Document
from langchain_core.outputs import LLMResult
from opentelemetry.trace import Span

from app.config import settings
from app.observability.attributes import (
    INPUT_MIME_TYPE,
    INPUT_VALUE,
    JVS_ERROR_CODE,
    JVS_MODEL_PROVIDER,
    JVS_PROMPT_HASH,
    JVS_PROMPT_ID,
    JVS_PROMPT_VERSION,
    JVS_RUN_ID,
    JVS_TASK_ID,
    JVS_THREAD_ID,
    JVS_TOOL_CALL_ID,
    JVS_TRIGGER,
    JVS_USAGE_AVAILABLE,
    LLM_MODEL_NAME,
    LLM_TOKEN_COUNT_COMPLETION,
    LLM_TOKEN_COUNT_PROMPT,
    LLM_TOKEN_COUNT_TOTAL,
    OUTPUT_MIME_TYPE,
    OUTPUT_VALUE,
    SESSION_ID,
    TOOL_NAME,
    TOOL_PARAMETERS,
    USER_ID,
)
from app.observability.context import current_run_context
from app.observability.errors import classify_error_or
from app.observability.redaction import redact, truncate_for_trace
from app.observability.tracing import record_span_error
from app.observability.usage import extract_token_usage


class ObservabilityCallbackHandler(BaseCallbackHandler):
    """补充 OpenInference LangChain Span 的业务属性、Token 和脱敏输入输出。"""

    def __init__(self) -> None:
        self._pending: dict[UUID, dict[str, Any]] = {}

    @staticmethod
    def _span(run_id: UUID) -> Span | None:
        try:
            from openinference.instrumentation.langchain import LangChainInstrumentor

            instrumentor = LangChainInstrumentor()
            if not instrumentor.is_instrumented_by_opentelemetry:
                return None
            return instrumentor.get_span(run_id)
        except Exception:
            return None

    def _set(self, run_id: UUID, **attributes: Any) -> None:
        span = self._span(run_id)
        if span is None:
            self._pending.setdefault(run_id, {}).update(attributes)
            return
        pending = self._pending.pop(run_id, {})
        for name, value in {**pending, **attributes}.items():
            if value is not None:
                span.set_attribute(name, value)

    @staticmethod
    def _run_attributes(metadata: dict[str, Any] | None = None) -> dict[str, Any]:
        """从当前 RunContext 和 LangChain metadata 提取统一业务属性。"""
        context = current_run_context()
        attributes: dict[str, Any] = {}
        if context is not None:
            attributes.update(
                {
                    JVS_RUN_ID: context.run_id,
                    SESSION_ID: context.conversation_id,
                    USER_ID: context.user_id,
                    JVS_TRIGGER: context.trigger,
                    JVS_THREAD_ID: context.thread_id,
                }
            )
            if context.task_id:
                attributes[JVS_TASK_ID] = context.task_id
        # metadata 优先级更高：嵌套调用可能在另一个 context 中执行。
        for source_key, target_key in (
            ("run_id", JVS_RUN_ID),
            ("session_id", SESSION_ID),
            ("thread_id", JVS_THREAD_ID),
            ("task_id", JVS_TASK_ID),
        ):
            if metadata and metadata.get(source_key):
                attributes[target_key] = str(metadata[source_key])
        return attributes

    @staticmethod
    def _model_name(serialized: dict[str, Any], kwargs: dict[str, Any]) -> str:
        invocation_params = kwargs.get("invocation_params", {})
        return str(
            invocation_params.get("model_name")
            or invocation_params.get("model")
            or serialized.get("kwargs", {}).get("model_name")
            or serialized.get("name")
            or settings.doubao_model
        )

    def on_llm_start(
        self,
        serialized: dict[str, Any],
        prompts: list[str],
        *,
        run_id: UUID,
        parent_run_id: UUID | None = None,
        tags: list[str] | None = None,
        metadata: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> Any:
        model_name = self._model_name(serialized, kwargs)
        attributes: dict[str, Any] = {
            LLM_MODEL_NAME: model_name,
            # llm.provider 由 OpenInference 按 API 协议写入（如 openai）；
            # 厂商维度单独放在 jvs.model.provider，避免两者语义混用。
            JVS_MODEL_PROVIDER: settings.model_provider,
            # 先写 false；on_llm_end 拿到真实 usage 后再覆盖。
            JVS_USAGE_AVAILABLE: False,
        }
        attributes.update(self._run_attributes(metadata))
        if settings.trace_capture_prompts:
            attributes[INPUT_VALUE] = str(redact("\n".join(prompts)))
            attributes[INPUT_MIME_TYPE] = "text/plain"
        prompt_metadata = metadata or {}
        attributes[JVS_PROMPT_ID] = str(prompt_metadata.get("prompt_id", "system-device-agent"))
        attributes[JVS_PROMPT_VERSION] = str(prompt_metadata.get("prompt_version", "1"))
        if prompt_metadata.get("prompt_hash"):
            attributes[JVS_PROMPT_HASH] = str(prompt_metadata["prompt_hash"])
        self._set(run_id, **attributes)

    def on_llm_end(
        self,
        response: LLMResult,
        *,
        run_id: UUID,
        parent_run_id: UUID | None = None,
        tags: list[str] | None = None,
        **kwargs: Any,
    ) -> Any:
        usage = extract_token_usage([response])
        attributes: dict[str, Any] = {
            LLM_TOKEN_COUNT_PROMPT: usage.prompt,
            LLM_TOKEN_COUNT_COMPLETION: usage.completion,
            LLM_TOKEN_COUNT_TOTAL: usage.total,
            JVS_USAGE_AVAILABLE: usage.available,
        }
        if settings.trace_capture_outputs:
            output = "\n".join(
                str(generation.message.content)
                for generation_list in response.generations
                for generation in generation_list
                if getattr(generation, "message", None) is not None
            )
            attributes[OUTPUT_VALUE] = truncate_for_trace(output, settings.trace_max_value_chars)
            attributes[OUTPUT_MIME_TYPE] = "text/plain"
        self._set(run_id, **attributes)

    def on_llm_error(
        self,
        error: BaseException,
        *,
        run_id: UUID,
        parent_run_id: UUID | None = None,
        tags: list[str] | None = None,
        **kwargs: Any,
    ) -> Any:
        span = self._span(run_id)
        if span is not None:
            code = classify_error_or(error, "LLM_EXECUTION_FAILED")
            span.set_attribute(JVS_ERROR_CODE, code)
            record_span_error(span, error, error_code=code)
        self._pending.pop(run_id, None)

    def on_tool_start(
        self,
        serialized: dict[str, Any],
        input_str: str,
        *,
        run_id: UUID,
        parent_run_id: UUID | None = None,
        tags: list[str] | None = None,
        metadata: dict[str, Any] | None = None,
        inputs: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> Any:
        tool_name = str(serialized.get("name") or serialized.get("id") or "tool")
        tool_inputs = inputs if inputs is not None else input_str
        tool_call_id = (
            (metadata or {}).get("tool_call_id")
            or (inputs or {}).get("tool_call_id")
            or kwargs.get("tool_call_id")
        )
        self._set(
            run_id,
            **{
                TOOL_NAME: tool_name,
                TOOL_PARAMETERS: json.dumps(redact(tool_inputs), ensure_ascii=False),
                JVS_TOOL_CALL_ID: str(tool_call_id) if tool_call_id else None,
                **self._run_attributes(metadata),
            },
        )

    def on_tool_end(
        self,
        output: Any,
        *,
        run_id: UUID,
        parent_run_id: UUID | None = None,
        **kwargs: Any,
    ) -> Any:
        self._set(
            run_id,
            **{
                OUTPUT_VALUE: (
                    truncate_for_trace(output, settings.trace_max_value_chars)
                    if settings.trace_capture_outputs
                    else None
                ),
                OUTPUT_MIME_TYPE: "text/plain" if settings.trace_capture_outputs else None,
            },
        )

    def on_tool_error(
        self,
        error: BaseException,
        *,
        run_id: UUID,
        parent_run_id: UUID | None = None,
        **kwargs: Any,
    ) -> Any:
        span = self._span(run_id)
        if span is not None:
            code = classify_error_or(error, "TOOL_EXECUTION_FAILED")
            span.set_attribute(JVS_ERROR_CODE, code)
            record_span_error(span, error, error_code=code)
        self._pending.pop(run_id, None)

    def on_retriever_start(
        self,
        serialized: dict[str, Any],
        query: str,
        *,
        run_id: UUID,
        parent_run_id: UUID | None = None,
        tags: list[str] | None = None,
        metadata: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> Any:
        self._set(
            run_id,
            **{
                INPUT_VALUE: str(redact(query)),
                INPUT_MIME_TYPE: "text/plain",
                **self._run_attributes(metadata),
            },
        )

    def on_retriever_end(
        self,
        documents: list[Document],
        *,
        run_id: UUID,
        parent_run_id: UUID | None = None,
        **kwargs: Any,
    ) -> Any:
        values = [
            {
                "document.content": str(redact(document.page_content)),
                "document.metadata": redact(document.metadata),
            }
            for document in documents
        ]
        self._set(
            run_id,
            **{
                "retrieval.document_count": len(documents),
                "retrieval.documents": json.dumps(values, ensure_ascii=False),
            },
        )

    def on_retriever_error(
        self,
        error: BaseException,
        *,
        run_id: UUID,
        parent_run_id: UUID | None = None,
        **kwargs: Any,
    ) -> Any:
        span = self._span(run_id)
        if span is not None:
            code = classify_error_or(error, "KNOWLEDGE_BASE_UNAVAILABLE")
            span.set_attribute(JVS_ERROR_CODE, code)
            record_span_error(span, error, error_code=code)
        self._pending.pop(run_id, None)
