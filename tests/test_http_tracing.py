"""外部 HTTP 请求 Span 状态测试。"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.trace import StatusCode

from app.agent.tools._http import cloudsee_api_request
from app.observability.tracing import configure_tracing_for_tests


def test_cloudsee_success_span_marks_ok():
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    configure_tracing_for_tests(provider)
    response = MagicMock()
    response.status_code = 200
    response.json.return_value = {"code": 1000, "data": {}}

    with (
        patch(
            "app.agent.tools._http._token_manager.get_token",
            return_value="test-token",
        ),
        patch("app.agent.tools._http.httpx.Client") as client_cls,
    ):
        client_cls.return_value.__enter__.return_value.post.return_value = response
        result = cloudsee_api_request(
            "/v1/api/device/get_list",
            json={"pageStart": 1, "pageSize": 10},
        )

    assert result == {"code": 1000, "data": {}}
    span = exporter.get_finished_spans()[0]
    assert span.name == "cloudsee.get_list"
    assert span.status.status_code == StatusCode.OK


def test_cloudsee_span_honors_trace_max_value_chars(monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "trace_max_value_chars", 40)
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    configure_tracing_for_tests(provider)
    response = MagicMock()
    response.status_code = 200
    response.json.return_value = {"code": 1000, "data": {"items": ["x" * 200]}}

    with (
        patch("app.agent.tools._http._token_manager.get_token", return_value="test-token"),
        patch("app.agent.tools._http.httpx.Client") as client_cls,
    ):
        client_cls.return_value.__enter__.return_value.post.return_value = response
        cloudsee_api_request("/v1/api/device/get_list", json={"pageStart": 1})

    span = exporter.get_finished_spans()[0]
    assert "truncated" in span.attributes["output.value"]


def test_cloudsee_span_redacts_signed_url_in_output():
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    configure_tracing_for_tests(provider)
    response = MagicMock()
    response.status_code = 200
    response.json.return_value = {
        "code": 1000,
        "data": {
            "url": (
                "https://bucket.example.com/a.jpg?X-Amz-Credential=AKLTODUz"
                "&X-Amz-Signature=abcdef123456&channel=1"
            )
        },
    }

    with (
        patch(
            "app.agent.tools._http._token_manager.get_token",
            return_value="test-token",
        ),
        patch("app.agent.tools._http.httpx.Client") as client_cls,
    ):
        client_cls.return_value.__enter__.return_value.post.return_value = response
        cloudsee_api_request(
            "/v1/api/device/control_stream_snapshot",
            json={"deviceSn": "camera-001"},
        )

    span = exporter.get_finished_spans()[0]
    output = span.attributes["output.value"]
    assert "AKLTODUz" not in output
    assert "abcdef123456" not in output
    assert "channel=1" in output
