from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


class ObservabilitySettingsSource(Protocol):
    phoenix_enabled: bool
    phoenix_collector_endpoint: str
    phoenix_project_name: str
    phoenix_api_key: str
    otel_service_name: str
    otel_service_version: str
    trace_sample_rate: float
    trace_flush_timeout_seconds: int
    trace_capture_inputs: bool
    trace_capture_outputs: bool
    trace_capture_prompts: bool
    trace_capture_tool_definitions: bool
    trace_capture_images: bool
    doubao_input_cost_per_million: float
    doubao_output_cost_per_million: float
    embedding_input_cost_per_million: float
    cost_currency: str
    cost_price_version: str


@dataclass(frozen=True)
class ObservabilityConfig:
    enabled: bool
    collector_endpoint: str
    project_name: str
    api_key: str
    service_name: str
    service_version: str
    sample_rate: float
    flush_timeout_seconds: int
    capture_inputs: bool
    capture_outputs: bool
    capture_prompts: bool
    capture_tool_definitions: bool
    capture_images: bool
    doubao_input_cost_per_million: float
    doubao_output_cost_per_million: float
    embedding_input_cost_per_million: float
    cost_currency: str
    cost_price_version: str

    @property
    def trace_endpoint(self) -> str:
        endpoint = self.collector_endpoint.rstrip("/")
        return endpoint if endpoint.endswith("/v1/traces") else f"{endpoint}/v1/traces"

    @classmethod
    def from_settings(cls, source: ObservabilitySettingsSource) -> ObservabilityConfig:
        return cls(
            enabled=source.phoenix_enabled,
            collector_endpoint=source.phoenix_collector_endpoint.rstrip("/"),
            project_name=source.phoenix_project_name,
            api_key=source.phoenix_api_key,
            service_name=source.otel_service_name,
            service_version=source.otel_service_version,
            sample_rate=source.trace_sample_rate,
            flush_timeout_seconds=source.trace_flush_timeout_seconds,
            capture_inputs=source.trace_capture_inputs,
            capture_outputs=source.trace_capture_outputs,
            capture_prompts=source.trace_capture_prompts,
            capture_tool_definitions=source.trace_capture_tool_definitions,
            capture_images=source.trace_capture_images,
            doubao_input_cost_per_million=source.doubao_input_cost_per_million,
            doubao_output_cost_per_million=source.doubao_output_cost_per_million,
            embedding_input_cost_per_million=source.embedding_input_cost_per_million,
            cost_currency=source.cost_currency,
            cost_price_version=source.cost_price_version,
        )
