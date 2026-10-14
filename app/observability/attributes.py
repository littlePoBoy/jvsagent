from __future__ import annotations

from typing import Any

from openinference.semconv.trace import OpenInferenceSpanKindValues, SpanAttributes
from opentelemetry.trace import Span

from app.observability.context import RunContext

OPENINFERENCE_SPAN_KIND = SpanAttributes.OPENINFERENCE_SPAN_KIND
SESSION_ID = SpanAttributes.SESSION_ID
USER_ID = SpanAttributes.USER_ID
INPUT_VALUE = SpanAttributes.INPUT_VALUE
INPUT_MIME_TYPE = SpanAttributes.INPUT_MIME_TYPE
OUTPUT_VALUE = SpanAttributes.OUTPUT_VALUE
OUTPUT_MIME_TYPE = SpanAttributes.OUTPUT_MIME_TYPE
LLM_MODEL_NAME = SpanAttributes.LLM_MODEL_NAME
LLM_PROVIDER = SpanAttributes.LLM_PROVIDER
LLM_TOKEN_COUNT_PROMPT = SpanAttributes.LLM_TOKEN_COUNT_PROMPT
LLM_TOKEN_COUNT_COMPLETION = SpanAttributes.LLM_TOKEN_COUNT_COMPLETION
LLM_TOKEN_COUNT_TOTAL = SpanAttributes.LLM_TOKEN_COUNT_TOTAL
LLM_COST_PROMPT = SpanAttributes.LLM_COST_PROMPT
LLM_COST_COMPLETION = SpanAttributes.LLM_COST_COMPLETION
LLM_COST_TOTAL = SpanAttributes.LLM_COST_TOTAL
TOOL_NAME = SpanAttributes.TOOL_NAME
TOOL_PARAMETERS = SpanAttributes.TOOL_PARAMETERS
EMBEDDING_MODEL_NAME_ATTR = SpanAttributes.EMBEDDING_MODEL_NAME

SPAN_KIND_AGENT = OpenInferenceSpanKindValues.AGENT.value
SPAN_KIND_CHAIN = OpenInferenceSpanKindValues.CHAIN.value
SPAN_KIND_EMBEDDING = OpenInferenceSpanKindValues.EMBEDDING.value
SPAN_KIND_GUARDRAIL = OpenInferenceSpanKindValues.GUARDRAIL.value
SPAN_KIND_LLM = OpenInferenceSpanKindValues.LLM.value
SPAN_KIND_RETRIEVER = OpenInferenceSpanKindValues.RETRIEVER.value
SPAN_KIND_TOOL = OpenInferenceSpanKindValues.TOOL.value

JVS_RUN_ID = "jvs.agent.run_id"
JVS_TRIGGER = "jvs.agent.trigger"
JVS_THREAD_ID = "jvs.langgraph.thread_id"
JVS_TASK_ID = "jvs.scheduled_task.id"
JVS_APPROVAL_ID = "jvs.approval.id"
JVS_TOOL_CALL_ID = "jvs.tool.call_id"
JVS_PROMPT_ID = "jvs.prompt.id"
JVS_PROMPT_VERSION = "jvs.prompt.version"
JVS_PROMPT_HASH = "jvs.prompt.template_hash"
JVS_MODEL_PROVIDER = "jvs.model.provider"
JVS_ERROR_CODE = "jvs.error.code"
JVS_USAGE_AVAILABLE = "jvs.usage.available"
JVS_COST_ESTIMATED = "jvs.cost.estimated"
JVS_COST_CURRENCY = "jvs.cost.currency"
JVS_COST_TOTAL = "jvs.cost.total"
JVS_COST_ESTIMATED_CNY = "jvs.cost.estimated_cny"
JVS_COST_PRICE_VERSION = "jvs.cost.price_version"
HTTP_METHOD = "http.request.method"
HTTP_STATUS_CODE = "http.response.status_code"


def set_span_kind(span: Span, kind: str) -> None:
    span.set_attribute(OPENINFERENCE_SPAN_KIND, kind)


def set_run_attributes(span: Span, context: RunContext) -> None:
    span.set_attribute(JVS_RUN_ID, context.run_id)
    span.set_attribute(JVS_TRIGGER, context.trigger)
    span.set_attribute(JVS_THREAD_ID, context.thread_id)
    span.set_attribute(SESSION_ID, context.conversation_id)
    span.set_attribute(USER_ID, context.user_id)
    if context.task_id:
        span.set_attribute(JVS_TASK_ID, context.task_id)
    if context.approval_id:
        span.set_attribute(JVS_APPROVAL_ID, context.approval_id)


def set_attributes(span: Span, attributes: dict[str, Any]) -> None:
    for name, value in attributes.items():
        if value is not None:
            span.set_attribute(name, value)
