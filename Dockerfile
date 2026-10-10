# syntax=docker/dockerfile:1.7

ARG PYTHON_VERSION=3.10.15
ARG NODE_VERSION=22.14.0

FROM node:${NODE_VERSION}-bookworm-slim AS frontend-builder

WORKDIR /build

COPY frontend/package.json frontend/package-lock.json ./
RUN --mount=type=cache,target=/root/.npm \
    npm ci

COPY frontend/ ./

# 空的 API 地址让前端使用相对路径，由 Nginx 将请求代理到 FastAPI。
ARG VITE_API_BASE_URL=
ENV VITE_API_BASE_URL=${VITE_API_BASE_URL}
RUN --mount=type=cache,target=/build/node_modules/.vite \
    npm run build

FROM ghcr.io/astral-sh/uv:0.12.10 AS uv

FROM python:${PYTHON_VERSION}-slim-bookworm AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PATH="/app/.venv/bin:$PATH"

WORKDIR /app

COPY --from=uv /uv /uvx /bin/

# 先复制依赖描述文件，复用 uv 的下载缓存和 Docker 层缓存。
COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --no-install-project

COPY app ./app

# 安装当前项目本身，并验证生产依赖与锁文件一致。
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev

COPY --from=frontend-builder /build/dist ./frontend/dist

RUN apt-get update \
    && apt-get install --no-install-recommends --yes nginx supervisor \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 10001 appuser \
    && mkdir -p /app/data /tmp/nginx-client-body /tmp/nginx-proxy \
        /tmp/nginx-fastcgi /tmp/nginx-uwsgi /tmp/nginx-scgi \
    && chown -R appuser:appuser /app /tmp/nginx-client-body /tmp/nginx-proxy \
        /tmp/nginx-fastcgi /tmp/nginx-uwsgi /tmp/nginx-scgi

COPY docker/nginx.conf /etc/nginx/nginx.conf
COPY docker/supervisord.conf /etc/supervisor/supervisord.conf

USER appuser

EXPOSE 8080

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/health')"

CMD ["supervisord", "-c", "/etc/supervisor/supervisord.conf"]
