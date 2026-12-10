import os

import pytest
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)
needs_pg = pytest.mark.skipif(not os.environ.get("DATABASE_URL", "").startswith("postgresql"), reason="needs Postgres")


def test_health_and_docs() -> None:
    assert client.get("/health").json() == {"status": "ok"}
    assert "/api/v1/prescriptions/analyze" in client.get("/openapi.json").json()["paths"]


def test_dose_parse_endpoint() -> None:
    d = client.post("/api/v1/dose/parse", json={"text": "1-0-1 x 5 days after food"}).json()
    assert d["morning"] == 1 and d["night"] == 1 and d["duration_days"] == 5 and d["timing"] == "after food"


def test_analyze_rejects_non_image() -> None:
    r = client.post("/api/v1/prescriptions/analyze", files={"file": ("x.txt", b"hello", "text/plain")})
    assert r.status_code == 415


def test_analyze_reports_unreadable_image() -> None:
    r = client.post("/api/v1/prescriptions/analyze", files={"file": ("x.png", b"not really a png", "image/png")})
    assert r.status_code == 422


def test_quality_check_flags_blurry_sample() -> None:
    data = open("app/ui/static/samples/blurry.jpg", "rb").read()
    d = client.post("/api/v1/quality-check", files={"file": ("b.jpg", data, "image/jpeg")}).json()
    assert d["ok"] is False and d["issues"]


def test_confirm_validates_lines() -> None:
    assert client.post("/api/v1/prescriptions", json={"session_id": "abcdefgh12", "lines": []}).status_code == 422


def test_pages_render() -> None:
    for path in ("/", "/scan", "/documents", "/pharmacies", "/accuracy"):
        assert client.get(path).status_code == 200


@needs_pg
def test_save_and_list_roundtrip() -> None:
    body = {
        "session_id": "pytestsession01",
        "doctor": "Dr. Test",
        "date": "01/01/2026",
        "lines": [
            {
                "raw_text": "Tab. Dolo 650 TDS",
                "model_guess": "Dolo",
                "medicine": "Dolo",
                "strength": "650",
                "morning": 1,
                "afternoon": 1,
                "night": 1,
                "duration_days": 3,
                "confidence": 0.9,
            }
        ],
    }
    assert client.post("/api/v1/prescriptions", json=body).status_code == 201
    got = client.get("/api/v1/prescriptions", params={"session_id": "pytestsession01"}).json()
    assert got and got[0]["lines"][0]["medicine"] == "Dolo"


def test_oversized_image_is_refused_without_reading_it_all() -> None:
    big = b"\xff\xd8" + b"0" * (6 * 1024 * 1024)
    r = client.post("/api/v1/prescriptions/analyze", files={"file": ("big.jpg", big, "image/jpeg")})
    assert r.status_code == 413


def test_oversized_pdf_is_refused() -> None:
    big = b"%PDF-1.4" + b"0" * (6 * 1024 * 1024)
    r = client.post(
        "/api/v1/documents", data={"session_id": "abcdefgh1234"}, files={"file": ("a.pdf", big, "application/pdf")}
    )
    assert r.status_code == 413


def test_quality_check_refuses_non_images() -> None:
    r = client.post("/api/v1/quality-check", files={"file": ("a.txt", b"hello", "text/plain")})
    assert r.status_code == 415


def test_document_sessions_are_capped() -> None:
    from app.services import rag

    for i in range(rag.MAX_SESSIONS + 5):
        rag._collection(f"capsession{i:04d}")
    assert len(rag._born) <= rag.MAX_SESSIONS
