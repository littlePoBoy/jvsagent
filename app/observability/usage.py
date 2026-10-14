from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class TokenUsage:
    prompt: int = 0
    completion: int = 0
    total: int = 0
    available: bool = False


def _usage_payload(value: Any) -> dict[str, Any] | None:
    if isinstance(value, dict):
        if "usage" in value and isinstance(value["usage"], dict):
            return value["usage"]
        if any(key in value for key in ("input_tokens", "prompt_tokens", "total_tokens")):
            return value
        return None

    for attribute in ("usage_metadata",):
        payload = getattr(value, attribute, None)
        if isinstance(payload, dict) and any(
            int(payload.get(key) or 0)
            for key in (
                "input_tokens",
                "prompt_tokens",
                "output_tokens",
                "completion_tokens",
                "total_tokens",
            )
        ):
            return payload

    response_metadata = getattr(value, "response_metadata", None)
    if isinstance(response_metadata, dict):
        payload = response_metadata.get("token_usage")
        if isinstance(payload, dict):
            return payload

    llm_output = getattr(value, "llm_output", None)
    if isinstance(llm_output, dict):
        for key in ("usage", "token_usage"):
            payload = llm_output.get(key)
            if isinstance(payload, dict):
                return payload

    for generation_list in getattr(value, "generations", []) or []:
        for generation in generation_list or []:
            payload = _usage_payload(generation)
            if payload is not None and _from_payload(payload).available:
                return payload

    message = getattr(value, "message", None)
    if message is not None:
        payload = _usage_payload(message)
        if payload is not None and _from_payload(payload).available:
            return payload

    for attribute in ("additional_kwargs", "generation_info"):
        container = getattr(value, attribute, None)
        if isinstance(container, dict) and isinstance(container.get("usage"), dict):
            return container["usage"]
    return None


def _from_payload(payload: dict[str, Any]) -> TokenUsage:
    prompt = int(payload.get("input_tokens", payload.get("prompt_tokens", 0)) or 0)
    completion = int(payload.get("output_tokens", payload.get("completion_tokens", 0)) or 0)
    total = int(payload.get("total_tokens", prompt + completion) or 0)
    return TokenUsage(
        prompt=prompt,
        completion=completion,
        total=total or prompt + completion,
        available=any((prompt, completion, total)),
    )


def merge_usage(usages: Iterable[TokenUsage]) -> TokenUsage:
    values = [usage for usage in usages if usage.available]
    if not values:
        return TokenUsage()
    return TokenUsage(
        prompt=sum(usage.prompt for usage in values),
        completion=sum(usage.completion for usage in values),
        total=sum(usage.total for usage in values),
        available=True,
    )


def extract_token_usage(values: Iterable[Any]) -> TokenUsage:
    payloads = [payload for value in values if (payload := _usage_payload(value)) is not None]
    return merge_usage(_from_payload(payload) for payload in payloads)


def estimated_cost(
    usage: TokenUsage,
    *,
    input_per_million: float,
    output_per_million: float,
) -> float:
    return (
        usage.prompt * input_per_million + usage.completion * output_per_million
    ) / 1_000_000
