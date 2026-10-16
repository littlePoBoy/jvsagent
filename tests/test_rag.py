"""RAG 知识库测试。"""

import time
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from langchain_core.documents import Document
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.trace import StatusCode

from app.main import app
from app.observability.tracing import configure_tracing_for_tests
from app.rag import retriever as rag_retriever
from app.rag.retriever import DoubaoEmbeddings, ingest_documents
from app.rag.splitter import split_documents


def _embedding_response(vector: list[float]) -> MagicMock:
    resp = MagicMock()
    resp.status_code = 200
    resp.is_error = False
    resp.text = ""
    resp.json.return_value = {"data": {"embedding": vector}}
    return resp


client = TestClient(app)


class TestSplitter:
    def test_empty_documents(self):
        result = split_documents([])
        assert result == []

    def test_split_short_document(self):
        docs = [Document(page_content="这是一段短文本。", metadata={"source": "test.md"})]
        result = split_documents(docs, chunk_size=100, chunk_overlap=10)
        assert len(result) >= 1
        assert result[0].metadata["source"] == "test.md"

    def test_split_long_document(self):
        long_text = "这是一段测试文本。" * 100
        docs = [Document(page_content=long_text, metadata={"source": "test.md"})]
        result = split_documents(docs, chunk_size=200, chunk_overlap=20)
        assert len(result) > 1
        # 每块不应超过 chunk_size 太多
        for doc in result:
            assert len(doc.page_content) <= 300  # 允许一定弹性


class TestKnowledgeIngest:
    @patch("app.api.routes.ingest_documents")
    def test_ingest_knowledge_directory(self, mock_ingest):
        mock_ingest.return_value = 12
        resp = client.post("/api/v1/knowledge/ingest")
        assert resp.status_code == 200
        body = resp.json()
        assert body["chunks"] == 12
        assert "12" in body["message"]
        mock_ingest.assert_called_once_with("knowledge")

    @patch("app.api.routes.ingest_documents")
    def test_ingest_empty_directory(self, mock_ingest):
        mock_ingest.return_value = 0
        resp = client.post("/api/v1/knowledge/ingest")
        assert resp.status_code == 200
        body = resp.json()
        assert body["chunks"] == 0
        assert body["message"] == "knowledge/ 目录下没有可导入的文档"
        mock_ingest.assert_called_once_with("knowledge")

    @patch("app.api.routes.ingest_documents")
    def test_ingest_external_failure(self, mock_ingest):
        mock_ingest.side_effect = ConnectionError("milvus unreachable")
        resp = client.post("/api/v1/knowledge/ingest")
        assert resp.status_code == 500
        assert "导入失败" in resp.json()["detail"]


class TestMilvusConnection:
    def setup_method(self):
        rag_retriever._vector_store = None

    def teardown_method(self):
        rag_retriever._vector_store = None

    @patch("app.rag.retriever.Milvus")
    @patch("app.rag.retriever._get_embeddings")
    def test_uses_configured_database(self, _mock_emb, mock_milvus):
        with patch.object(rag_retriever.settings, "milvus_db", "zfx"):
            rag_retriever.get_vector_store()
        args = mock_milvus.call_args.kwargs["connection_args"]
        assert args["db_name"] == "zfx"

    @patch("app.rag.retriever.Milvus")
    @patch("app.rag.retriever._get_embeddings")
    def test_omits_db_name_when_empty(self, _mock_emb, mock_milvus):
        with patch.object(rag_retriever.settings, "milvus_db", ""):
            rag_retriever.get_vector_store()
        args = mock_milvus.call_args.kwargs["connection_args"]
        assert "db_name" not in args


class TestDoubaoEmbeddings:
    def _embeddings(self, concurrency: int = 4) -> DoubaoEmbeddings:
        return DoubaoEmbeddings(
            model="doubao-embedding-vision",
            api_key="test-key",
            base_url="https://example.com/api/v3",
            concurrency=concurrency,
        )

    def test_embed_documents_preserves_order_under_concurrency(self):
        exporter = InMemorySpanExporter()
        provider = TracerProvider()
        provider.add_span_processor(SimpleSpanProcessor(exporter))
        configure_tracing_for_tests(provider)
        delays = {"slow": 0.05, "fast": 0.01, "mid": 0.02}

        values = {"slow": 1.0, "fast": 2.0, "mid": 3.0}

        def fake_post(_url, json=None, **_kwargs):
            text = json["input"][0]["text"]
            time.sleep(delays[text])
            return _embedding_response([values[text]])

        emb = self._embeddings(concurrency=3)
        with patch("app.rag.retriever.httpx.Client") as mock_client_cls:
            client = mock_client_cls.return_value.__enter__.return_value
            client.post.side_effect = fake_post
            vectors = emb.embed_documents(["slow", "fast", "mid"])

        assert vectors == [[1.0], [2.0], [3.0]]
        assert client.post.call_count == 3
        span = next(
            span for span in exporter.get_finished_spans() if span.name == "jvs.embedding.batch"
        )
        assert span.status.status_code == StatusCode.OK

    def test_embed_documents_empty(self):
        emb = self._embeddings()
        with patch("app.rag.retriever.httpx.Client") as mock_client_cls:
            assert emb.embed_documents([]) == []
            mock_client_cls.assert_not_called()

    def test_embed_query_returns_single_vector(self):
        emb = self._embeddings(concurrency=2)
        with patch("app.rag.retriever.httpx.Client") as mock_client_cls:
            client = mock_client_cls.return_value.__enter__.return_value
            client.post.return_value = _embedding_response([0.1, 0.2])
            vector = emb.embed_query("hello")
        assert vector == [0.1, 0.2]

    def test_embed_request_sends_dimensions_1024(self):
        emb = self._embeddings()
        with patch("app.rag.retriever.httpx.Client") as mock_client_cls:
            client = mock_client_cls.return_value.__enter__.return_value
            client.post.return_value = _embedding_response([0.1] * 1024)
            emb.embed_query("hello")
        payload = client.post.call_args.kwargs["json"]
        assert payload["dimensions"] == 1024
        assert payload["model"] == "doubao-embedding-vision"

    def test_embed_documents_raises_on_http_error(self):
        fail = MagicMock()
        fail.status_code = 500
        fail.is_error = True
        fail.text = "boom"
        fail.raise_for_status.side_effect = Exception("server error")

        emb = self._embeddings(concurrency=2)
        with patch("app.rag.retriever.httpx.Client") as mock_client_cls:
            client = mock_client_cls.return_value.__enter__.return_value
            client.post.return_value = fail
            with pytest.raises(Exception, match="server error"):
                emb.embed_documents(["a", "b"])


class TestSpanStatus:
    @patch("app.rag.retriever.get_vector_store")
    @patch("app.rag.retriever.split_documents")
    @patch("app.rag.retriever.load_documents")
    def test_ingest_documents_marks_span_ok(
        self,
        mock_load,
        mock_split,
        mock_get_store,
    ):
        exporter = InMemorySpanExporter()
        provider = TracerProvider()
        provider.add_span_processor(SimpleSpanProcessor(exporter))
        configure_tracing_for_tests(provider)
        chunk = Document(page_content="知识", metadata={"source": "test.md"})
        mock_load.return_value = [chunk]
        mock_split.return_value = [chunk]
        mock_get_store.return_value.add_documents.return_value = ["id-1"]

        count = ingest_documents("knowledge")

        assert count == 1
        span = next(
            span for span in exporter.get_finished_spans() if span.name == "jvs.rag.ingest"
        )
        assert span.status.status_code == StatusCode.OK
