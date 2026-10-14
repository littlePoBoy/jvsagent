from __future__ import annotations

import logging
from pathlib import Path

from langchain_core.documents import Document
from pypdf import PdfReader

"""文档加载器，支持 Markdown、TXT 和 PDF。"""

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

    for pattern in ("**/*.md", "**/*.txt"):
        for file_path in sorted(path.glob(pattern)):
            documents.append(_load_text_file(file_path))

    for file_path in sorted(path.glob("**/*.pdf")):
        documents.extend(_load_pdf_file(file_path))

    logger.info("文档加载完成: count=%d", len(documents))
    for doc in documents:
        source = doc.metadata.get("source", "unknown")
        logger.debug("已加载: source=%s chars=%d", source, len(doc.page_content))
    return documents


def _load_text_file(file_path: Path) -> Document:
    """加载 UTF-8 文本文件。"""
    return Document(
        page_content=file_path.read_text(encoding="utf-8"),
        metadata={"source": str(file_path)},
    )


def _load_pdf_file(file_path: Path) -> list[Document]:
    """使用 pypdf 按页加载 PDF 文件。"""
    reader = PdfReader(file_path)
    total_pages = len(reader.pages)
    documents = []

    for page_index, page in enumerate(reader.pages):
        documents.append(
            Document(
                page_content=(page.extract_text() or "").strip(),
                metadata={
                    "source": str(file_path),
                    "page": page_index,
                    "page_label": reader.page_labels[page_index],
                    "total_pages": total_pages,
                },
            )
        )

    return documents
