# HTTP-Agent Trace Link TDD Evidence

## Source

No plan file was used. The test journey was derived from the Phoenix trace split observed between `POST /api/v1/chat/stream` and `jvs.chat.stream`.

## User Journey

A streamed chat request must produce one trace where the HTTP request span is the parent of the agent span and all LangGraph, LLM, and tool spans share that trace.

## Task Report

| Stage | Command | Result | Guarantee |
|---|---|---|---|
| RED | `UV_CACHE_DIR=/tmp/uv-cache uv run pytest tests/test_observability_api.py -q` | 2 failed, 2 passed | The stream tests found no HTTP span before the fix. |
| RED | `UV_CACHE_DIR=/tmp/uv-cache uv run pytest tests/test_observability_middleware.py -q` | 1 failed, 1 passed | The middleware discarded an already-active HTTP span before the fix. |
| GREEN | `UV_CACHE_DIR=/tmp/uv-cache uv run pytest tests/test_observability_api.py tests/test_observability_middleware.py -q` | 6 passed | HTTP and agent spans now share one trace and parent relationship. |
| Regression | `UV_CACHE_DIR=/tmp/uv-cache uv run pytest -q` | 100 passed | Existing behavior remains green. |
| Changed-file lint | `UV_CACHE_DIR=/tmp/uv-cache uv run ruff check app/observability/middleware.py tests/test_observability_api.py tests/test_observability_middleware.py` | All checks passed | Changed files are clean. |
| Coverage | `UV_CACHE_DIR=/tmp/uv-cache uv run pytest --cov=app --cov-report=term-missing -q` | 100 passed; total 78% | Global coverage is below 80%; `app/observability/middleware.py` is 92%. |

## Test Specification

| # | What is guaranteed | Test | Type | Result |
|---|---|---|---|---|
| 1 | A stream request creates one trace with HTTP as the agent parent | `tests/test_observability_api.py::test_stream_chat_records_http_and_agent_span_in_same_trace` | integration | PASS |
| 2 | `traceparent` is continued by the HTTP span and the agent remains its child | `tests/test_observability_api.py::test_stream_chat_http_span_continues_traceparent_and_parents_agent_span` | integration | PASS |
| 3 | An externally created active HTTP span is reused without creating a duplicate | `tests/test_observability_middleware.py::test_trace_context_middleware_reuses_active_request_span` | unit | PASS |
| 4 | Non-stream chat also links the HTTP request and agent spans | `tests/test_observability_api.py::test_sync_chat_restores_incoming_trace_context` | integration | PASS |

## Known Gap

The repository-wide coverage is 78%, below the 80% workflow target. The gap is concentrated in pre-existing modules such as `app/agent/graph.py`, `app/agent/tools/_http.py`, `app/rag/retriever.py`, and `app/scheduling/service.py`; it is not caused by this trace-link fix.
