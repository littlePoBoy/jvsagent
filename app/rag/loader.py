from __future__ import annotations

"""文档加载器，支持 Markdown 和 PDF。"""

import logging
from pathlib import Path

from langchain_community.document_loaders import DirectoryLoader, PyPDFLoader, TextLoader
from langchain_core.documents import Document

logger = logging.getLogger(__name__)


def load_documents(source_dir: str = "knowledge") -> list[Document]:
    """从目录加载所有文档。

    Args:
        source_dir: 文档目录路径

    Returns:
        Document 列表
    """
    path = Path(source_dir).resolve()
    logger.info("加载文档目录: path=%s exists=%s", path, path.exists())
    if not path.exists():
        logger.warning("文档目录不存在: %s", path)
        return []

    md_count = len(list(path.rglob("*.md")))
    pdf_count = len(list(path.rglob("*.pdf")))
    logger.info("发现文件: md=%d pdf=%d", md_count, pdf_count)

    documents = []

    # 加载 Markdown 文件
    md_loader = DirectoryLoader(
        source_dir,
        glob="**/*.md",
        loader_cls=TextLoader,
        loader_kwargs={"encoding": "utf-8"},
        show_progress=False,
    )
    documents.extend(md_loader.load())

    # 加载 PDF 文件
    pdf_loader = DirectoryLoader(
        source_dir,
        glob="**/*.pdf",
        loader_cls=PyPDFLoader,
        show_progress=False,
    )
    documents.extend(pdf_loader.load())

    logger.info("文档加载完成: count=%d", len(documents))
    for doc in documents:
        source = doc.metadata.get("source", "unknown")
        logger.debug("已加载: source=%s chars=%d", source, len(doc.page_content))
    return documents
