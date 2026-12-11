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
# 查询参数名统一按小写、连字符形式比较。
_SENSITIVE_QUERY_KEYS = {
    # 统一使用连字符形式，_is_sensitive_query_key 会把下划线转成连字符再比较。
    "access-token",
    "api-key",
    "auth",
    "key",
    "key-pair-id",
    "policy",
    "session-token",
    "sessiontoken",
    "sign",
    "signature",
    "sig",
    "token",
    "x-amz-credential",
    "x-amz-security-token",
    "x-amz-signature",
    "x-goog-credential",
    "x-goog-signature",
}
_SENSITIVE_QUERY_PREFIXES = ("x-amz-", "x-goog-")
_HASHED_URL_KEY_PARTS = ("image_url", "play_url", "snapshot_url", "stream_url", "wss_url")
_URL_SCHEMES = {"http", "https", "ws", "wss"}
_URL_PATTERN = re.compile(r"(?i)\b(?:https?|wss?)://[^\s'\"<>]+")
_BEARER_PATTERN = re.compile(r"(?i)(bearer\s+)[a-z0-9._~+/-]+=*")
_JWT_PATTERN = re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b")
_PHONE_PATTERN = re.compile(r"\b1[3-9]\d{9}\b")
_ID_CARD_PATTERN = re.compile(r"\b\d{17}[\dXx]\b")
_SENSITIVE_ASSIGNMENT_KEYS = (
    r"x-amz-security-token|x-amz-credential|x-amz-signature|"
    r"x-goog-credential|x-goog-signature|"
    r"access[_-]?token|api[_-]?key|app[_-]?secret|key[_-]?pair[_-]?id|"
    r"session[_-]?token|password|secret|signature|sign|token|sig|auth|policy|key"
)
# 键和值都可能带单/双引号，例如 token='...'、'api_key': "..."。
_ASSIGNMENT_PATTERN = re.compile(
    rf"(?i)([\"']?)\b({_SENSITIVE_ASSIGNMENT_KEYS})\1(\s*[:=]\s*)"
    rf"(?:\"([^\"]*)\"(?=\s*(?:[,;&}}]|$))|'([^']*)'(?=\s*(?:[,;&}}]|$))|([^\s,;&]+))"
)


def _is_sensitive_key(key: str) -> bool:
    normalized = key.lower().replace("-", "_")
    return any(part in normalized for part in _SENSITIVE_KEY_PARTS)


def _is_hashed_url_key(key: str) -> bool:
    normalized = key.lower().replace("-", "_")
    return any(part in normalized for part in _HASHED_URL_KEY_PARTS)


def _is_sensitive_query_key(key: str) -> bool:
    normalized = key.lower().replace("_", "-")
    if normalized in _SENSITIVE_QUERY_KEYS:
        return True
    if normalized.startswith(_SENSITIVE_QUERY_PREFIXES):
        return any(
            part in normalized for part in ("credential", "signature", "security-token", "token")
        )
    return False


def _redact_assignment(match: re.Match[str]) -> str:
    quote = match.group(1)
    if match.group(4) is not None:
        replacement = f'"{REDACTED}"'
    elif match.group(5) is not None:
        replacement = f"'{REDACTED}'"
    else:
        replacement = REDACTED
    return f"{quote}{match.group(2)}{quote}{match.group(3)}{replacement}"


def _redact_text_patterns(value: str) -> str:
    value = _BEARER_PATTERN.sub(lambda match: f"{match.group(1)}{REDACTED}", value)
    value = _JWT_PATTERN.sub(REDACTED, value)
    value = _ASSIGNMENT_PATTERN.sub(_redact_assignment, value)
    value = _PHONE_PATTERN.sub(
        lambda match: f"{match.group(0)[:3]}********{match.group(0)[-2:]}", value
    )
    value = _ID_CARD_PATTERN.sub(
        lambda match: f"{match.group(0)[:4]}**********{match.group(0)[-2:]}", value
    )
    return value


def _redact_text(value: str) -> str:
    # 字符串里常出现 str(dict) / JSON 片段，先找出其中的完整 URL，再处理普通文本规则。
    value = _URL_PATTERN.sub(lambda match: _redact_url(match.group(0)), value)
    return _redact_text_patterns(value)


def _redact_url(value: str) -> str:
    try:
        parts = urlsplit(value)
    except ValueError:
        return _redact_text_patterns(value)
    if parts.scheme.lower() not in _URL_SCHEMES:
        return _redact_text_patterns(value)
    query = [
        (key, REDACTED if _is_sensitive_query_key(key) else val)
        for key, val in parse_qsl(parts.query, keep_blank_values=True)
    ]
    # 不保留 fragment，避免 token 放在 # 后面绕过查询参数脱敏。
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
        if value.lower().startswith(tuple(f"{scheme}://" for scheme in _URL_SCHEMES)):
            return _redact_url(value)
        return _redact_text(value)
    if is_dataclass(value) and not isinstance(value, type):
        return redact(asdict(value))
    if hasattr(value, "model_dump"):
        return redact(value.model_dump(mode="json"))
    if hasattr(value, "dict"):
        return redact(value.dict())
    return value


def truncate_for_trace(value: Any, max_chars: int = 8000) -> str:
    """脱敏并限制写入 Trace 的字符串长度，避免大响应体拖垮存储。"""
    text = str(redact(value))
    if len(text) <= max_chars:
        return text
    return f"{text[:max_chars]}...[truncated {len(text) - max_chars} chars]"
