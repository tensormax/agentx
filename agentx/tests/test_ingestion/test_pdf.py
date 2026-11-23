"""In-memory PDF ingestion: extraction, normalisation and clear failures."""

from __future__ import annotations

import pytest

from app.core.exceptions import PDFIngestError
from app.ingestion.pdf import MAX_PDF_BYTES, extract_pdf_text, normalize_whitespace


def test_extracts_each_page_and_normalises_whitespace(make_pdf):
    content = make_pdf(["Unlimited   liability\n clause", "Second  page text"])
    document = extract_pdf_text(content, filename="contract.pdf")

    assert document.filename == "contract.pdf"
    assert document.page_count == 2
    assert document.pages == ("Unlimited liability clause", "Second page text")
    assert document.text == "Unlimited liability clause\n\nSecond page text"

    info = document.to_dict()
    assert info["filename"] == "contract.pdf"
    assert info["page_count"] == 2
    assert info["char_count"] == len(document.text)
    assert info["pages"] == list(document.pages)


def test_whitespace_normaliser_handles_empty_input():
    assert normalize_whitespace("  a\t\n  b  ") == "a b"
    assert normalize_whitespace("") == ""


def test_encrypted_pdf_gives_clear_error_and_can_be_unlocked(make_pdf):
    content = make_pdf(["Confidential indemnity clause"], password="letmein")

    with pytest.raises(PDFIngestError, match="password-protected"):
        extract_pdf_text(content)

    unlocked = extract_pdf_text(content, password="letmein")
    assert "indemnity clause" in unlocked.text


def test_pdf_without_extractable_text_gives_ocr_hint(make_pdf):
    with pytest.raises(PDFIngestError, match="No extractable text.*OCR"):
        extract_pdf_text(make_pdf([""]))


@pytest.mark.parametrize(
    ("content", "message"),
    [
        (b"", "empty"),
        (b"not a pdf at all", "not a PDF"),
        (b"%PDF-broken", "Could not read this PDF"),
    ],
)
def test_invalid_uploads_are_rejected(content, message):
    with pytest.raises(PDFIngestError, match=message):
        extract_pdf_text(content)


def test_oversized_pdf_is_rejected():
    with pytest.raises(PDFIngestError, match="too large"):
        extract_pdf_text(b"%PDF" + b"0" * (MAX_PDF_BYTES + 1))
