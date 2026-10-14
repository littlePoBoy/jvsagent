"""文档加载器测试。"""

from pathlib import Path

from pypdf import PdfWriter

from app.rag.loader import load_documents


def test_load_markdown_and_text_files(tmp_path: Path):
    nested_dir = tmp_path / "nested"
    nested_dir.mkdir()
    (tmp_path / "guide.md").write_text("# 设备指南\n", encoding="utf-8")
    (nested_dir / "notes.txt").write_text("视频流接入说明\n", encoding="utf-8")

    documents = load_documents(str(tmp_path))

    assert [document.page_content for document in documents] == [
        "# 设备指南\n",
        "视频流接入说明\n",
    ]
    assert {document.metadata["source"] for document in documents} == {
        str(tmp_path / "guide.md"),
        str(nested_dir / "notes.txt"),
    }


def test_load_pdf_by_page(tmp_path: Path):
    pdf_path = tmp_path / "manual.pdf"
    writer = PdfWriter()
    writer.add_blank_page(width=72, height=72)
    writer.add_blank_page(width=72, height=72)
    with pdf_path.open("wb") as file:
        writer.write(file)

    documents = load_documents(str(tmp_path))

    assert len(documents) == 2
    assert [document.metadata["page"] for document in documents] == [0, 1]
    assert [document.metadata["page_label"] for document in documents] == ["1", "2"]
    assert {document.metadata["total_pages"] for document in documents} == {2}
    assert {document.metadata["source"] for document in documents} == {str(pdf_path)}


def test_missing_directory_returns_empty_documents(tmp_path: Path):
    assert load_documents(str(tmp_path / "missing")) == []
