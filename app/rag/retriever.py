from __future__ import annotations

import logging
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

import httpx
from langchain_core.embeddings import Embeddings
from langchain_core.tools import tool
from langchain_milvus import Milvus

from app.config import settings
from app.observability.attributes import (
    EMBEDDING_MODEL_NAME_ATTR,
    INPUT_MIME_TYPE,
    INPUT_VALUE,
    JVS_USAGE_AVAILABLE,
    OUTPUT_VALUE,
    SPAN_KIND_CHAIN,
    SPAN_KIND_EMBEDDING,
    SPAN_KIND_RETRIEVER,
    set_current_run_attributes,
)
from app.observability.errors import classify_error_or
from app.observability.redaction import redact
from app.observability.tracing import (
    get_tracer,
    langchain_parent_context,
    mark_span_ok,
    record_span_error,
)
from app.rag.loader import load_documents
from app.rag.splitter import split_documents

"""Milvus 向量检索器，同时作为 LangChain Tool 暴露给 Agent。"""

logger = logging.getLogger(__name__)

_vector_store: Milvus | None = None


class DoubaoEmbeddings(Embeddings):
    """适配豆包多模态 embedding 模型。

    豆包 vision embedding 使用 /embeddings/multimodal 端点，
    输入格式为 [{"type": "text", "text": "..."}]，与 OpenAI 标准不同，
    需要直接调用 HTTP API。该端点一次只返回一个向量，因此用并发加速。
    """

    def __init__(
        self,
        model: str,
        api_key: str,
        base_url: str,
        concurrency: int = 8,
        dimensions: int = 1024,
    ):
        self._model = model
        self._api_key = api_key
        self._url = f"{base_url.rstrip('/')}/embeddings/multimodal"
        self._concurrency = max(1, concurrency)
        self._dimensions = dimensions
        self._headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self._api_key}",
        }
        logger.info(
            "初始化 embedding: model=%s url=%s concurrency=%d dimensions=%d api_key_set=%s",
            self._model,
            self._url,
            self._concurrency,
            self._dimensions,
            bool(self._api_key),
        )

    def _embed_one(
        self,
        client: httpx.Client,
        index: int,
        text: str,
        total: int,
    ) -> list[float]:
        start = time.perf_counter()
        logger.debug("embedding 请求 [%d/%d] chars=%d", index, total, len(text))
        try:
            resp = client.post(
                self._url,
                headers=self._headers,
                json={
                    "model": self._model,
                    "input": [{"type": "text", "text": text}],
                    "dimensions": self._dimensions,
                },
            )
            elapsed = time.perf_counter() - start
            logger.debug(
                "embedding 响应 [%d/%d] status=%s elapsed=%.2fs",
                index,
                total,
                resp.status_code,
                elapsed,
            )
            if resp.is_error:
                logger.error(
                    "embedding 失败 [%d/%d] body=%s",
                    index,
                    total,
                    resp.text[:500],
                )
            resp.raise_for_status()
            return resp.json()["data"]["embedding"]
        except Exception:
            elapsed = time.perf_counter() - start
            logger.exception(
                "embedding 异常 [%d/%d] elapsed=%.2fs",
                index,
                total,
                elapsed,
            )
            raise

    def _call(self, texts: list[str]) -> list[list[float]]:
        """并发逐条调用；豆包 multimodal API 每次只返回一个 embedding。"""
        total = len(texts)
        if total == 0:
            return []

        tracer = get_tracer("jvs.embedding")
        with tracer.start_as_current_span(
            "jvs.embedding.batch",
            context=langchain_parent_context(),
        ) as span:
            span.set_attribute("openinference.span.kind", SPAN_KIND_EMBEDDING)
            set_current_run_attributes(span)
            span.set_attribute(EMBEDDING_MODEL_NAME_ATTR, self._model)
            span.set_attribute("embedding.text_count", total)
            span.set_attribute(JVS_USAGE_AVAILABLE, False)
            workers = min(self._concurrency, total)
            logger.info(
                "开始 embedding: count=%d concurrency=%d url=%s",
                total,
                workers,
                redact(self._url),
            )
            vectors: list[list[float] | None] = [None] * total
            done = 0
            try:
                with httpx.Client(timeout=60) as client:
                    with ThreadPoolExecutor(max_workers=workers) as pool:
                        futures = {
                            pool.submit(self._embed_one, client, i + 1, text, total): i
                            for i, text in enumerate(texts)
                        }
                        for future in as_completed(futures):
                            index = futures[future]
                            vectors[index] = future.result()
                            done += 1
                            if done == 1 or done == total or done % 50 == 0:
                                logger.info("embedding 进度 %d/%d", done, total)
            except Exception as exc:
                record_span_error(span, exc, error_code="EMBEDDING_FAILED")
                raise
            logger.info("embedding 完成: count=%d", total)
            mark_span_ok(span)
            return [vector for vector in vectors if vector is not None]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        logger.info("embed_documents: count=%d", len(texts))
        return self._call(texts)

    def embed_query(self, text: str) -> list[float]:
        logger.info("embed_query: chars=%d", len(text))
        return self._call([text])[0]


def _get_embeddings():
    """创建 Embedding 模型实例（直接调用豆包 multimodal API）。"""
    return DoubaoEmbeddings(
        model=settings.embedding_model,
        api_key=settings.doubao_api_key,
        base_url=settings.embedding_base_url,
        concurrency=settings.embedding_concurrency,
        dimensions=settings.embedding_dimensions,
    )


def get_vector_store() -> Milvus:
    """获取或创建 Milvus 向量存储实例。"""
    global _vector_store
    if _vector_store is None:
        connection_args: dict = {"uri": settings.milvus_uri}
        if settings.milvus_user:
            connection_args["user"] = settings.milvus_user
        if settings.milvus_password:
            connection_args["password"] = settings.milvus_password
        if settings.milvus_db:
            connection_args["db_name"] = settings.milvus_db
        logger.info(
            "连接 Milvus: uri=%s db=%s collection=%s user=%s",
            settings.milvus_uri,
            settings.milvus_db or "default",
            settings.milvus_collection,
            settings.milvus_user or "(none)",
        )
        _vector_store = Milvus(
            embedding_function=_get_embeddings(),
            connection_args=connection_args,
            collection_name=settings.milvus_collection,
            auto_id=True,
        )
        logger.info("Milvus 向量存储已创建: collection=%s", settings.milvus_collection)
    return _vector_store


def ingest_documents(source_dir: str = "knowledge") -> int:
    """加载文档 → 分块 → 写入 Milvus。

    Args:
        source_dir: 文档目录路径

    Returns:
        写入的文档块数量
    """
    tracer = get_tracer("jvs.rag")
    with tracer.start_as_current_span("jvs.rag.ingest") as span:
        span.set_attribute("openinference.span.kind", SPAN_KIND_CHAIN)
        set_current_run_attributes(span)
        span.set_attribute("jvs.rag.source_dir", source_dir)
        logger.info("开始导入知识库: source_dir=%s", source_dir)
        docs = load_documents(source_dir)
        if not docs:
            logger.warning("未加载到文档: source_dir=%s", source_dir)
            mark_span_ok(span)
            return 0

        chunks = split_documents(docs)
        if not chunks:
            logger.warning("分块结果为空: docs=%d", len(docs))
            mark_span_ok(span)
            return 0

        logger.info("准备写入 Milvus: docs=%d chunks=%d", len(docs), len(chunks))
        start = time.perf_counter()
        store = get_vector_store()
        try:
            ids = store.add_documents(chunks)
        except Exception as exc:
            record_span_error(span, exc, error_code="RAG_INGEST_FAILED")
            raise
        elapsed = time.perf_counter() - start
        span.set_attribute("jvs.rag.chunk_count", len(chunks))
        logger.info(
            "写入 Milvus 完成: chunks=%d ids=%d elapsed=%.2fs",
            len(chunks),
            len(ids) if ids is not None else 0,
            elapsed,
        )
        mark_span_ok(span)
        return len(chunks)


def get_retriever_tool():
    """返回知识库检索工具，供 Agent 绑定。"""

    @tool
    def search_knowledge_base(query: str) -> str:
        """检索平台知识库，查找与设备管理、API 集成、报警消息对接，视频播放相关的文档。

        当用户询问如何集成平台、如何使用 API、设备配置方法等问题时使用此工具。

        Args:
            query: 检索关键词或问题
        """
        tracer = get_tracer("jvs.rag")
        with tracer.start_as_current_span(
            "jvs.rag.search",
            context=langchain_parent_context(),
        ) as span:
            span.set_attribute("openinference.span.kind", SPAN_KIND_RETRIEVER)
            set_current_run_attributes(span)
            span.set_attribute(INPUT_VALUE, str(redact(query)))
            span.set_attribute(INPUT_MIME_TYPE, "text/plain")
            logger.info("检索知识库: query=%s", redact(query[:80]))
            store = get_vector_store()
            try:
                results = store.similarity_search(query, k=3)
            except Exception as exc:
                record_span_error(
                    span, exc, error_code=classify_error_or(exc, "KNOWLEDGE_BASE_UNAVAILABLE")
                )
                raise
            span.set_attribute("retrieval.document_count", len(results))
            if not results:
                logger.info("检索无结果: query=%s", redact(query[:80]))
                mark_span_ok(span)
                return "未找到相关文档"

            logger.info("检索命中: count=%d", len(results))
            lines = [f"找到 {len(results)} 条相关结果:\n"]
            for i, doc in enumerate(results, 1):
                source = doc.metadata.get("source", "未知来源")
                lines.append(f"--- 结果 {i} (来源: {source}) ---")
                lines.append(doc.page_content)
                lines.append("")
            result = "\n".join(lines)
            span.set_attribute(OUTPUT_VALUE, str(redact(result)))
            mark_span_ok(span)
            return result

    return search_knowledge_base
