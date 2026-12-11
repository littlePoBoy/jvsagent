"""Agent 可观测性基础模块测试。"""

from __future__ import annotations

from types import SimpleNamespace

from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from app.observability.attributes import JVS_RUN_ID, JVS_TRIGGER, OPENINFERENCE_SPAN_KIND
from app.observability.config import ObservabilityConfig
from app.observability.context import RunContext, bind_run_context, current_run_context
from app.observability.filters import should_exclude_from_telemetry
from app.observability.prompt import prompt_metadata
from app.observability.redaction import redact, truncate_for_trace
from app.observability.tracing import configure_tracing_for_tests, get_tracer, record_span_error
from app.observability.usage import TokenUsage, extract_token_usage


def test_redact_removes_secrets_tokens_and_signed_query_values():
    value = {
        "api_key": "secret-value",
        "Authorization": "Bearer access-token",
        "message": "联系 13812345678",
        "play_url": "https://video.example.com/play?token=signed-value&channel=1",
        "nested": [{"password": "hidden", "device_sn": "camera-001"}],
    }

    result = redact(value)

    assert result["api_key"] == "[REDACTED]"
    assert result["Authorization"] == "[REDACTED]"
    assert "13812345678" not in result["message"]
    assert "signed-value" not in result["play_url"]
    assert result["play_url"].startswith("[URL:video.example.com:")
    assert result["nested"][0]["password"] == "[REDACTED]"
    assert result["nested"][0]["device_sn"] == "camera-001"


def test_redact_masks_signed_url_params_embedded_in_text_and_wss():
    snapshot = (
        "{'code': 1000, 'data': {'url': "
        "'https://bucket.example.com/a.jpg?X-Amz-Credential=AKLTODUz"
        "&X-Amz-Signature=abcdef123456&channel=1'}}"
    )
    live = "wss://media.example.com:20380/live/123?token=abcdef123456"

    redacted_snapshot = redact(snapshot)
    redacted_live = redact(live)

    assert "AKLTODUz" not in redacted_snapshot
    assert "abcdef123456" not in redacted_snapshot
    assert "channel=1" in redacted_snapshot
    assert "abcdef123456" not in redacted_live
    assert redacted_live.startswith("wss://media.example.com:20380/live/123?")


def test_redact_masks_underscore_query_keys():
    result = redact(
        "https://example.com/a?access_token=access-secret"
        "&api_key=api-secret&sign=sign-secret"
        "&session_token=session-secret&channel=1"
    )

    assert "access-secret" not in result
    assert "api-secret" not in result
    assert "sign-secret" not in result
    assert "session-secret" not in result
    assert "channel=1" in result


def test_redact_masks_quoted_assignment_values():
    samples = [
        "token='single-quoted-secret'",
        "token='secret with spaces'",
        "password=P@ss'w0rd",
        "token='unclosed-secret",
        'password="double-quoted-secret"',
        "'api_key': 'dict-single-secret'",
        '{"session_token": "json-secret", "channel": 1}',
    ]

    for sample in samples:
        result = redact(sample)
        assert "single-quoted-secret" not in result
        assert "secret with spaces" not in result
        assert "P@ss'w0rd" not in result
        assert "unclosed-secret" not in result
        assert "double-quoted-secret" not in result
        assert "dict-single-secret" not in result
        assert "json-secret" not in result


def test_redact_masks_quoted_values_followed_by_text():
    samples = [
        'password="my secret pass" attempt=2',
        'login(password="My P@ss word")',
        'login(password="Rex\'s toy, ball")',
    ]

    for sample in samples:
        result = redact(sample)
        assert "secret pass" not in result
        assert "P@ss word" not in result
        assert "Rex's toy, ball" not in result


def test_redact_masks_multiline_quoted_values():
    sample = (
        'app_secret="-----BEGIN PRIVATE KEY-----\n'
        "MIIEvQIBADANBgkqhkiG9w0BAQEFAASCBKcwggSjAgEAAoIBAQ\n"
        '-----END PRIVATE KEY-----"'
    )

    result = redact(sample)

    assert "MIIEvQIBADANBgkqhkiG9w0BAQEFAASCBKcwggSjAgEAAoIBAQ" not in result
    assert "END PRIVATE KEY" not in result
    assert result.startswith("app_secret=")


def test_redact_does_not_pair_unclosed_quote_with_next_assignment():
    result = redact("request: token='hacked password='realpass'")

    assert "hacked" not in result
    assert "realpass" not in result


def test_redact_handles_nested_url_values():
    result = redact(
        {"data": {"url": "https://bucket.example.com/a.jpg?X-Amz-Signature=abcdef123456"}}
    )

    assert "abcdef123456" not in result["data"]["url"]
    assert result["data"]["url"].startswith("https://bucket.example.com/a.jpg?")


def test_redact_malformed_url_still_masks_sensitive_query_values():
    result = redact("https://[::1/bad?X-Amz-Signature=abcdef123456&token=secret-token")

    assert "abcdef123456" not in result
    assert "secret-token" not in result


def test_truncate_for_trace_redacts_and_limits_length():
    text = truncate_for_trace("token=secret " + "x" * 200, max_chars=50)

    assert "secret" not in text
    assert len(text) > 50
    assert "truncated" in text


def test_trace_exclude_paths_only_skip_get_and_health(monkeypatch):
    monkeypatch.setattr(
        "app.observability.filters.settings.trace_exclude_paths",
        "/health,/api/v1/scheduled-tasks",
    )
    scope = {"type": "http", "path": "/health", "method": "POST"}
    assert should_exclude_from_telemetry(scope) is True

    scope = {"type": "http", "path": "/api/v1/scheduled-tasks", "method": "GET"}
    assert should_exclude_from_telemetry(scope) is True

    scope = {"type": "http", "path": "/api/v1/scheduled-tasks", "method": "POST"}
    assert should_exclude_from_telemetry(scope) is False


def test_extract_token_usage():
    chunk = SimpleNamespace(
        usage_metadata={"input_tokens": 100, "output_tokens": 20, "total_tokens": 120}
    )

    usage = extract_token_usage([chunk])

    assert usage == TokenUsage(prompt=100, completion=20, total=120, available=True)


def test_extract_token_usage_prefers_nonzero_doubao_payload():
    chunk = SimpleNamespace(
        usage_metadata={"input_tokens": 0, "output_tokens": 0, "total_tokens": 0},
        additional_kwargs={
            "usage": {"prompt_tokens": 10, "completion_tokens": 2, "total_tokens": 12}
        },
    )

    assert extract_token_usage([chunk]) == TokenUsage(
        prompt=10,
        completion=2,
        total=12,
        available=True,
    )


def test_run_context_is_available_and_resets():
    assert current_run_context() is None


def test_prompt_metadata_hash_is_stable():
    first = prompt_metadata("系统提示词", "system-device-agent")
    second = prompt_metadata("系统提示词", "system-device-agent")

    assert first == second
    assert len(first["prompt_hash"]) == 64


def test_observability_config_appends_otlp_trace_path():
    config = ObservabilityConfig.from_settings(
        SimpleNamespace(
            phoenix_enabled=True,
            phoenix_collector_endpoint="http://phoenix:6006/",
            phoenix_project_name="jvs-agent",
            phoenix_api_key="",
            otel_service_name="jvs-agent",
            otel_service_version="0.1.0",
            trace_sample_rate=1.0,
            trace_flush_timeout_seconds=5,
            trace_capture_inputs=True,
            trace_capture_outputs=True,
            trace_capture_prompts=True,
            trace_capture_tool_definitions=False,
            trace_capture_images=False,
        )
    )

    assert config.trace_endpoint == "http://phoenix:6006/v1/traces"
    context = RunContext(run_id="run-1", conversation_id="conversation-1", thread_id="thread-1")

    with bind_run_context(context):
        assert current_run_context() == context

    assert current_run_context() is None


def test_tracing_writes_agent_attributes_and_child_parent_relationship():
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    configure_tracing_for_tests(provider)
    tracer = get_tracer("tests")

    with tracer.start_as_current_span("jvs.chat") as root:
        root.set_attribute(OPENINFERENCE_SPAN_KIND, "AGENT")
        root.set_attribute(JVS_RUN_ID, "run-1")
        root.set_attribute(JVS_TRIGGER, "interactive")
        with tracer.start_as_current_span("jvs.llm"):
            pass

    spans = exporter.get_finished_spans()
    assert [span.name for span in spans] == ["jvs.llm", "jvs.chat"]
    assert spans[1].attributes[JVS_RUN_ID] == "run-1"
    assert spans[0].parent.span_id == spans[1].context.span_id


def test_record_span_error_redacts_exception_message():
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    configure_tracing_for_tests(provider)

    with get_tracer("tests").start_as_current_span("jvs.error") as span:
        record_span_error(span, RuntimeError("token=secret-value"))

    event = exporter.get_finished_spans()[0].events[0]
    assert event.attributes["exception.message"] == "token=[REDACTED]"
