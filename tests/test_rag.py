import io

import pytest
from pypdf import PdfWriter

from app.services import rag


def _pdf(text: str) -> bytes:
    pytest.importorskip("reportlab")
    from reportlab.pdfgen import canvas

    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    c.drawString(72, 750, text)
    c.save()
    return buf.getvalue()


def test_split_text_overlaps_and_skips_tiny() -> None:
    chunks = rag.split_text("word " * 600)
    assert len(chunks) >= 3 and all(len(c) <= rag.CHUNK for c in chunks)
    assert rag.split_text("tiny") == []


def test_non_pdf_is_rejected() -> None:
    with pytest.raises(rag.PdfError):
        rag.ingest_pdf("session12345", "a.pdf", b"hello")


def test_blank_pdf_has_no_text() -> None:
    buf = io.BytesIO()
    w = PdfWriter()
    w.add_blank_page(200, 200)
    w.write(buf)
    with pytest.raises(rag.PdfError):
        rag.ingest_pdf("session12345", "blank.pdf", buf.getvalue())


def test_no_documents_message() -> None:
    assert rag.ask("brand-new-session", "anything?")["error"] == "no_documents"
