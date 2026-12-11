from __future__ import annotations

import logging
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from openinference.instrumentation import TraceConfig
from openinference.instrumentation.langchain import LangChainInstrumentor
from opentelemetry import trace
from opentelemetry.sdk.resources import SERVICE_NAME, SERVICE_VERSION, Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.sampling import ParentBasedTraceIdRatio
from opentelemetry.trace import Span, Tracer
from phoenix.otel import register

from app.config import settings
from app.observability.config import ObservabilityConfig
from app.observability.redaction import redact

logger = logging.getLogger(__name__)

_provider: TracerProvider | None = None


def configure_tracing_for_tests(provider: TracerProvider) -> None:
    """安装测试专用 Provider，不连接 Phoenix。"""
    global _provider
    _provider = provider
    _instrument_langchain(provider, ObservabilityConfig.from_settings(settings))


def _trace_config(config: ObservabilityConfig) -> TraceConfig:
    return TraceConfig(
        hide_inputs=True,
        hide_outputs=True,
        hide_input_messages=True,
        hide_output_messages=True,
        hide_input_images=not config.capture_images,
        hide_embeddings_text=True,
        hide_embeddings_vectors=True,
        hide_llm_tools=not config.capture_tool_definitions,
        hide_prompts=not config.capture_prompts,
        hide_retrieval_documents=True,
    )


def _instrument_langchain(
    provider: TracerProvider,
    config: ObservabilityConfig,
) -> None:
    instrumentor = LangChainInstrumentor()
    try:
        if instrumentor.is_instrumented_by_opentelemetry:
            instrumentor.uninstrument()
        instrumentor.instrument(tracer_provider=provider, config=_trace_config(config))
    except Exception:
        logger.exception("LangChain OpenInference 插桩失败，将保留自定义 Span")


def init_tracing(config: ObservabilityConfig | None = None) -> TracerProvider | None:
    global _provider
    resolved = config or ObservabilityConfig.from_settings(settings)
    if not resolved.enabled:
        logger.info("Phoenix Trace 导出已禁用")
        return None
    try:
        resource = Resource.create(
            {
                SERVICE_NAME: resolved.service_name,
                SERVICE_VERSION: resolved.service_version,
            }
        )
        _provider = register(
            endpoint=resolved.trace_endpoint,
            project_name=resolved.project_name,
            api_key=resolved.api_key or None,
            protocol="http/protobuf",
            batch=True,
            auto_instrument=False,
            verbose=False,
            resource=resource,
            sampler=ParentBasedTraceIdRatio(resolved.sample_rate),
        )
        _instrument_langchain(_provider, resolved)
        logger.info(
            "Phoenix Trace 已初始化 project=%s endpoint=%s",
            resolved.project_name,
            resolved.collector_endpoint,
        )
        return _provider
    except Exception:
        logger.exception("Phoenix Trace 初始化失败，Agent 将继续以无导出模式运行")
        _provider = None
        return None


def get_tracer(name: str) -> Tracer:
    if _provider is not None:
        return _provider.get_tracer(name)
    return trace.get_tracer(name)


def langchain_parent_context():
    try:
        from openinference.instrumentation.langchain import LangChainInstrumentor, get_current_span

        if not LangChainInstrumentor().is_instrumented_by_opentelemetry:
            return None
        span = get_current_span()
        return trace.set_span_in_context(span) if span is not None else None
    except Exception:
        return None


@contextmanager
def use_langchain_parent_span() -> Iterator[None]:
    """让工具内部再发起的 LLM 调用挂到当前 LangChain Tool Span 下。

    LangChain 的同步 LLM 调用可能运行在独立执行上下文里，自动插桩只会
    捕获到请求级根 Span。这里显式切到 ``langchain_parent_context()`` 返回
    的工具 Span，避免视觉模型等嵌套调用“漂”到根节点。
    """
    parent_context = langchain_parent_context()
    if parent_context is None:
        yield
        return
    parent_span = trace.get_current_span(parent_context)
    if not parent_span.get_span_context().is_valid:
        yield
        return
    with trace.use_span(parent_span, end_on_exit=False):
        yield


def shutdown_tracing(timeout_millis: int = 5_000) -> None:
    global _provider
    if _provider is None:
        return
    try:
        LangChainInstrumentor().uninstrument()
        _provider.force_flush(timeout_millis)
        _provider.shutdown()
    except Exception:
        logger.exception("Phoenix Trace 刷新失败")
    finally:
        _provider = None


def mark_span_ok(span: Span) -> None:
    span.set_status(trace.Status(trace.StatusCode.OK))


def record_span_error(span: Span, error: BaseException, *, error_code: str | None = None) -> None:
    message = str(redact(str(error)))[:500]
    span.add_event(
        "exception",
        {
            "exception.type": type(error).__name__,
            "exception.message": message,
        },
    )
    span.set_status(trace.Status(trace.StatusCode.ERROR, message))
    if error_code:
        span.set_attribute("jvs.error.code", error_code)


def span_attributes(span: Span, **attributes: Any) -> None:
    for name, value in attributes.items():
        if value is not None:
            span.set_attribute(name, value)
