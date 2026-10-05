"""Lightweight, in-memory PDF text ingestion.

Uploaded bytes are read with ``io.BytesIO`` and parsed by pypdf — nothing is
written to disk. Each page is normalised to single-spaced text and exposed both
per-page and as one combined string that can be attached to a task context.
"""

from __future__ import annotations

import io
import re
from dataclasses import dataclass
from typing import Any

from pypdf import PdfReader
from pypdf.errors import PdfReadError

from app.core.exceptions import PDFIngestError

MAX_PDF_BYTES = 10 * 1024 * 1024  # keep uploads lightweight
_WHITESPACE = re.compile(r"\s+")


@dataclass(frozen=True)
class ExtractedPDF:
    """Result of ingesting one uploaded PDF."""

    filename: str
    page_count: int
    pages: tuple[str, ...]
    text: str

    def to_dict(self) -> dict[str, Any]:
        """JSON-safe description stored alongside the task."""

        return {
            "filename": self.filename,
            "page_count": self.page_count,
            "char_count": len(self.text),
            "pages": list(self.pages),
        }


def normalize_whitespace(value: str) -> str:
    """Collapse runs of whitespace while preserving readable page breaks."""

    return _WHITESPACE.sub(" ", value or "").strip()


def _brief(exc: BaseException) -> str:
    return str(exc).strip()[:200] or exc.__class__.__name__


def extract_pdf_text(
    content: bytes,
    *,
    filename: str = "document.pdf",
    password: str | None = None,
) -> ExtractedPDF:
    """Extract normalised text from PDF bytes.

    Raises ``PDFIngestError`` with a client-facing message for empty uploads,
    non-PDF data, password-protected files and image-only PDFs.
    """

    if not content:
        raise PDFIngestError("The uploaded file is empty.")
    if len(content) > MAX_PDF_BYTES:
        raise PDFIngestError(
            f"PDF is too large ({len(content) // 1024} KiB); the limit is "
            f"{MAX_PDF_BYTES // 1024} KiB."
        )
    if not content.lstrip().startswith(b"%PDF"):
        raise PDFIngestError("The uploaded file is not a PDF (missing %PDF header).")

    try:
        reader = PdfReader(io.BytesIO(content))
    except (PdfReadError, ValueError, OSError) as exc:
        raise PDFIngestError(f"Could not read this PDF: {_brief(exc)}") from exc

    if reader.is_encrypted:
        try:
            unlocked = bool(reader.decrypt(password or ""))
        except (PdfReadError, ValueError, TypeError) as exc:
            unlocked = False
            detail = _brief(exc)
        else:
            detail = ""
        if not unlocked:
            raise PDFIngestError(
                "This PDF is password-protected. Upload an unprotected copy or "
                "provide the correct password."
                + (f" Reader said: {detail}" if detail else "")
            )

    try:
        page_count = len(reader.pages)
    except (PdfReadError, ValueError) as exc:
        raise PDFIngestError(f"Could not read the pages of this PDF: {_brief(exc)}") from exc
    if page_count == 0:
        raise PDFIngestError("This PDF has no pages.")

    pages: list[str] = []
    for number, page in enumerate(reader.pages, start=1):
        try:
            raw = page.extract_text() or ""
        except (PdfReadError, ValueError, TypeError) as exc:
            raise PDFIngestError(
                f"Could not extract text from page {number}: {_brief(exc)}"
            ) from exc
        pages.append(normalize_whitespace(raw))

    if not any(pages):
        raise PDFIngestError(
            "No extractable text found. Scanned or image-only PDFs need OCR "
            "before AgentX can analyse them."
        )

    text = "\n\n".join(page for page in pages if page)
    return ExtractedPDF(
        filename=filename or "document.pdf",
        page_count=page_count,
        pages=tuple(pages),
        text=text,
    )
