from pathlib import Path

import pymupdf
import pytest

from app.rag.document_loader import load_document


def test_load_text_document_without_page_number(tmp_path: Path):
    document_path = tmp_path / "hr_leave_policy.txt"
    document_path.write_text("Annual leave is requested in the portal.", encoding="utf-8")

    pages = load_document(document_path)

    assert len(pages) == 1
    assert pages[0].text == "Annual leave is requested in the portal."
    assert pages[0].page_number is None


def test_load_pdf_text_and_preserve_page_numbers(tmp_path: Path):
    document_path = tmp_path / "it_security_policy.pdf"
    with pymupdf.open() as document:
        first_page = document.new_page()
        first_page.insert_text((72, 72), "Use a unique password.")
        second_page = document.new_page()
        second_page.insert_text((72, 72), "Enable multi-factor authentication.")
        document.save(document_path)

    pages = load_document(document_path)

    assert [page.page_number for page in pages] == [1, 2]
    assert "unique password" in pages[0].text
    assert "multi-factor authentication" in pages[1].text


def test_empty_text_document_returns_no_pages(tmp_path: Path):
    document_path = tmp_path / "hr_empty.txt"
    document_path.write_text(" \n ", encoding="utf-8")

    assert load_document(document_path) == []


def test_unsupported_document_type_is_rejected(tmp_path: Path):
    document_path = tmp_path / "policy.docx"
    document_path.write_text("not supported", encoding="utf-8")

    with pytest.raises(ValueError, match="Unsupported policy document type"):
        load_document(document_path)
