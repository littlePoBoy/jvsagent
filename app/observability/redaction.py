from __future__ import annotations

import hashlib
import re
from dataclasses import asdict, is_dataclass
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

REDACTED = "[REDACTED]"
_SENSITIVE_KEY_PARTS = (
    "api_key",
    "apikey",
    "app_secret",
    "authorization",
    "cookie",
    "password",
    "secret",
    "token",
    "x_token",
)
_SENSITIVE_QUERY_KEYS = {"access_token", "api_key", "auth", "key", "signature", "sign", "token"}
_HASHED_URL_KEY_PARTS = ("image_url", "play_url", "snapshot_url", "stream_url", "wss_url")
_BEARER_PATTERN = re.compile(r"(?i)(bearer\s+)[a-z0-9._~+/-]+=*")
_JWT_PATTERN = re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b")
_PHONE_PATTERN = re.compile(r"\b1[3-9]\d{9}\b")
_ID_CARD_PATTERN = re.compile(r"\b\d{17}[\dXx]\b")
_ASSIGNMENT_PATTERN = re.compile(
    r"(?i)\b(api[_-]?key|app[_-]?secret|password|secret|token)(\s*[:=]\s*)([^\s,;]+)"
)


def _is_sensitive_key(key: str) -> bool:
    normalized = key.lower().replace("-", "_")
    return any(part in normalized for part in _SENSITIVE_KEY_PARTS)


def _is_hashed_url_key(key: str) -> bool:
    normalized = key.lower().replace("-", "_")
    return any(part in normalized for part in _HASHED_URL_KEY_PARTS)


def _redact_text(value: str) -> str:
    value = _BEARER_PATTERN.sub(lambda match: f"{match.group(1)}{REDACTED}", value)
    value = _JWT_PATTERN.sub(REDACTED, value)
    value = _ASSIGNMENT_PATTERN.sub(
        lambda match: f"{match.group(1)}{match.group(2)}{REDACTED}", value
    )
    value = _PHONE_PATTERN.sub(
        lambda match: f"{match.group(0)[:3]}********{match.group(0)[-2:]}", value
    )
    value = _ID_CARD_PATTERN.sub(
        lambda match: f"{match.group(0)[:4]}**********{match.group(0)[-2:]}", value
    )
    return value


def _redact_url(value: str) -> str:
    if not value.startswith(("http://", "https://")):
        return _redact_text(value)
    try:
        parts = urlsplit(value)
    except ValueError:
        return _redact_text(value)
    query = [
        (key, REDACTED if key.lower() in _SENSITIVE_QUERY_KEYS else val)
        for key, val in parse_qsl(parts.query, keep_blank_values=True)
    ]
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query), ""))


def _hash_url(value: str) -> str:
    digest = hashlib.sha256(value.encode("utf-8")).hexdigest()[:12]
    try:
        source = urlsplit(value).netloc
    except ValueError:
        source = "unknown"
    return f"[URL:{source}:{digest}]"


def redact(value: Any) -> Any:
    """递归脱敏 Trace、日志和后续 Dataset 导出使用的数据。"""
    if isinstance(value, dict):
        redacted: dict[Any, Any] = {}
        for key, item in value.items():
            if isinstance(key, str) and _is_sensitive_key(key):
                redacted[key] = REDACTED
            elif isinstance(key, str) and _is_hashed_url_key(key) and isinstance(item, str):
                redacted[key] = _hash_url(item)
            else:
                redacted[key] = redact(item)
        return redacted
    if isinstance(value, (list, tuple, set)):
        return [redact(item) for item in value]
    if isinstance(value, str):
        return _redact_url(value)
    if is_dataclass(value) and not isinstance(value, type):
        return redact(asdict(value))
    if hasattr(value, "model_dump"):
        return redact(value.model_dump(mode="json"))
    if hasattr(value, "dict"):
        return redact(value.dict())
    return value
