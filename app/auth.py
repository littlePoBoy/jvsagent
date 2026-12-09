from __future__ import annotations

import hashlib
import hmac
import logging
import secrets
import threading
import time
from collections import deque
from http.cookies import SimpleCookie
from typing import Any

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field
from starlette.responses import JSONResponse

from app.config import settings

logger = logging.getLogger(__name__)

SESSION_COOKIE_NAME = "jvs_session"

# 外部平台回调、健康检查和登录相关接口无需登录。
PUBLIC_API_PATHS = {
    "/api/v1/auth/login",
    "/api/v1/auth/logout",
    "/api/v1/auth/status",
    "/api/v1/messages/callback",
}

router = APIRouter(prefix="/auth", tags=["认证"])


class LoginRequest(BaseModel):
    password: str = Field(min_length=1, max_length=256)


def auth_enabled() -> bool:
    """未配置访问密码时关闭鉴权，便于本地开发和测试。"""
    return bool(settings.access_password)


def _session_key() -> bytes:
    secret = settings.session_secret.strip()
    if secret:
        return secret.encode("utf-8")
    # 未单独配置 SESSION_SECRET 时由访问密码派生，修改密码会使旧会话失效。
    return hashlib.sha256(f"jvs-agent-session:{settings.access_password}".encode()).digest()


def _create_session_token(now: float | None = None) -> str:
    expires_at = int((now if now is not None else time.time()) + settings.session_ttl_seconds)
    payload = str(expires_at)
    signature = hmac.new(_session_key(), payload.encode(), hashlib.sha256).hexdigest()
    return f"{payload}.{signature}"


def _session_token_valid(token: str) -> bool:
    try:
        expires_text, signature = token.split(".", 1)
        expires_at = int(expires_text)
    except (AttributeError, ValueError):
        return False
    if expires_at < int(time.time()):
        return False
    expected = hmac.new(_session_key(), expires_text.encode(), hashlib.sha256).hexdigest()
    return secrets.compare_digest(signature, expected)


def _read_session_token(request: Request) -> str:
    cookie = SimpleCookie()
    try:
        cookie.load(request.headers.get("cookie", ""))
    except Exception:  # malformed Cookie header
        return ""
    morsel = cookie.get(SESSION_COOKIE_NAME)
    return morsel.value if morsel is not None else ""


def is_authenticated(request: Request) -> bool:
    if not auth_enabled():
        return True
    token = _read_session_token(request)
    return bool(token) and _session_token_valid(token)


def _client_ip(request: Request) -> str:
    host = request.client.host if request.client else "unknown"
    # 只有来自本机 nginx 的请求才信任 X-Real-IP，避免直连时伪造。
    if host in {"127.0.0.1", "::1"}:
        forwarded = request.headers.get("x-real-ip", "").strip()
        if forwarded:
            return forwarded
    return host


_login_attempts: dict[str, deque[float]] = {}
_login_attempts_lock = threading.Lock()


def _trim_attempts(ip: str, now: float) -> deque[float]:
    attempts = _login_attempts.setdefault(ip, deque())
    window = settings.login_window_seconds
    while attempts and now - attempts[0] > window:
        attempts.popleft()
    return attempts


def _check_login_rate_limit(ip: str) -> None:
    now = time.time()
    with _login_attempts_lock:
        attempts = _trim_attempts(ip, now)
        if len(attempts) >= settings.login_max_attempts:
            raise HTTPException(status_code=429, detail="尝试次数过多，请稍后再试")


def _record_login_failure(ip: str) -> None:
    now = time.time()
    with _login_attempts_lock:
        _trim_attempts(ip, now).append(now)


def _clear_login_failures(ip: str) -> None:
    with _login_attempts_lock:
        _login_attempts.pop(ip, None)


@router.get("/status")
def auth_status(request: Request) -> dict[str, Any]:
    return {
        "authenticated": is_authenticated(request),
        "enabled": auth_enabled(),
    }


@router.post("/login")
def login(payload: LoginRequest, request: Request, response: Response) -> dict[str, bool]:
    if not auth_enabled():
        return {"authenticated": True}

    ip = _client_ip(request)
    _check_login_rate_limit(ip)

    expected = settings.access_password.encode("utf-8")
    if not secrets.compare_digest(payload.password.encode("utf-8"), expected):
        _record_login_failure(ip)
        logger.warning("访问密码错误 ip=%s", ip)
        raise HTTPException(status_code=401, detail="密码错误")

    _clear_login_failures(ip)
    response.set_cookie(
        SESSION_COOKIE_NAME,
        _create_session_token(),
        max_age=settings.session_ttl_seconds,
        httponly=True,
        samesite="lax",
        secure=settings.session_cookie_secure,
        path="/",
    )
    logger.info("登录成功 ip=%s", ip)
    return {"authenticated": True}


@router.post("/logout")
def logout(response: Response) -> dict[str, bool]:
    response.delete_cookie(SESSION_COOKIE_NAME, path="/")
    return {"authenticated": False}


class AuthMiddleware:
    """保护除登录、健康检查和平台回调之外的 API。"""

    def __init__(self, app: Any) -> None:
        self.app = app

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return

        path = str(scope.get("path", "")).rstrip("/") or "/"
        method = str(scope.get("method", "GET")).upper()
        public = path in PUBLIC_API_PATHS

        if (
            not auth_enabled()
            or method == "OPTIONS"
            or not path.startswith("/api/")
            or public
            or is_authenticated(Request(scope))
        ):
            await self.app(scope, receive, send)
            return

        response = JSONResponse({"detail": "请先登录"}, status_code=401)
        await response(scope, receive, send)
