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
    JVS_COST_CURRENCY,
    JVS_COST_ESTIMATED,
    JVS_COST_ESTIMATED_CNY,
    JVS_COST_PRICE_VERSION,
    JVS_COST_TOTAL,
    JVS_MODEL_PROVIDER,
    JVS_PROMPT_HASH,
    JVS_PROMPT_ID,
    JVS_PROMPT_VERSION,
    JVS_TOOL_CALL_ID,
    JVS_USAGE_AVAILABLE,
    LLM_COST_COMPLETION,
    LLM_COST_PROMPT,
    LLM_COST_TOTAL,
    LLM_MODEL_NAME,
    LLM_PROVIDER,
    LLM_TOKEN_COUNT_COMPLETION,
    LLM_TOKEN_COUNT_PROMPT,
    LLM_TOKEN_COUNT_TOTAL,
    OUTPUT_MIME_TYPE,
    OUTPUT_VALUE,
    TOOL_NAME,
    TOOL_PARAMETERS,
)
from app.observability.redaction import redact
from app.observability.tracing import record_span_error
from app.observability.usage import estimated_cost, extract_token_usage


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
            LLM_PROVIDER: "doubao",
            JVS_MODEL_PROVIDER: "doubao",
        }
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
        cost = estimated_cost(
            usage,
            input_per_million=settings.doubao_input_cost_per_million,
            output_per_million=settings.doubao_output_cost_per_million,
        )
        prompt_cost = usage.prompt * settings.doubao_input_cost_per_million / 1_000_000
        completion_cost = usage.completion * settings.doubao_output_cost_per_million / 1_000_000
        attributes: dict[str, Any] = {
            LLM_TOKEN_COUNT_PROMPT: usage.prompt,
            LLM_TOKEN_COUNT_COMPLETION: usage.completion,
            LLM_TOKEN_COUNT_TOTAL: usage.total,
            JVS_USAGE_AVAILABLE: usage.available,
            LLM_COST_PROMPT: prompt_cost,
            LLM_COST_COMPLETION: completion_cost,
            LLM_COST_TOTAL: cost,
            JVS_COST_TOTAL: cost,
            JVS_COST_ESTIMATED: True,
            JVS_COST_CURRENCY: settings.cost_currency,
            JVS_COST_PRICE_VERSION: settings.cost_price_version,
        }
        if settings.cost_currency.upper() == "CNY":
            attributes[JVS_COST_ESTIMATED_CNY] = cost
        if settings.trace_capture_outputs:
            output = "\n".join(
                str(generation.message.content)
                for generation_list in response.generations
                for generation in generation_list
                if getattr(generation, "message", None) is not None
            )
            attributes[OUTPUT_VALUE] = str(redact(output))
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
            record_span_error(span, error)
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
                OUTPUT_VALUE: str(redact(output)) if settings.trace_capture_outputs else None,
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
            record_span_error(span, error)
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
            record_span_error(span, error)
        self._pending.pop(run_id, None)
