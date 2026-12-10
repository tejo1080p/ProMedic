"""Ask questions about uploaded medical PDFs, with cited sources.

Per-visitor in-memory ChromaDB collections (default ONNX MiniLM embeddings). Nothing is written to disk or Postgres,
and collections are dropped after 2 hours or when the visitor clears them. Answers come from Groq (Gemini fallback)
using only the retrieved passages, and every answer lists the file and page it used.
"""

import io
import logging
import re
import threading
import time

from pydantic import BaseModel, Field
from pypdf import PdfReader

from app.core.config import get_settings

logger = logging.getLogger(__name__)
TTL_SECONDS = 2 * 3600
CHUNK, OVERLAP = 900, 150
MAX_CHUNKS = 600
MAX_SESSIONS = 40  # in-memory collections kept at once; the oldest is dropped first
_client = None
_lock = threading.Lock()
_born: dict[str, float] = {}


class PdfError(ValueError):
    pass


def _chroma():
    global _client
    with _lock:
        if _client is None:
            import chromadb

            _client = chromadb.EphemeralClient()
        return _client


def _collection(session_id: str, create: bool = True):
    name = "s" + re.sub(r"[^a-z0-9]", "", session_id.lower())[:40].ljust(8, "0")
    c = _chroma()
    now = time.time()
    for old in [n for n, t in _born.items() if now - t > TTL_SECONDS]:
        try:
            c.delete_collection(old)
        except Exception:
            pass
        _born.pop(old, None)
    if not create:
        try:
            return c.get_collection(name)
        except Exception:
            return None
    if name not in _born:
        while len(_born) >= MAX_SESSIONS:
            oldest = min(_born, key=_born.get)
            try:
                c.delete_collection(oldest)
            except Exception:
                pass
            _born.pop(oldest, None)
        _born[name] = now
    return c.get_or_create_collection(name)


def split_text(text: str) -> list[str]:
    text = re.sub(r"\s+", " ", text).strip()
    out, i = [], 0
    while i < len(text):
        out.append(text[i : i + CHUNK])
        i += CHUNK - OVERLAP
    return [c for c in out if len(c) > 60]


def ingest_pdf(session_id: str, filename: str, data: bytes) -> dict:
    s = get_settings()
    if not data.startswith(b"%PDF"):
        raise PdfError(f"{filename} is not a PDF file.")
    if len(data) > s.max_upload_mb * 1024 * 1024:
        raise PdfError(f"{filename} is larger than {s.max_upload_mb} MB.")
    try:
        reader = PdfReader(io.BytesIO(data))
        pages = reader.pages[: s.max_pdf_pages]
        texts = [(i + 1, p.extract_text() or "") for i, p in enumerate(pages)]
    except Exception as e:
        raise PdfError(f"{filename} could not be read as a PDF.") from e
    ids, docs, metas = [], [], []
    for page_no, text in texts:
        for j, chunk in enumerate(split_text(text)):
            ids.append(f"{filename}-{page_no}-{j}")
            docs.append(chunk)
            metas.append({"file": filename, "page": page_no})
    if not docs:
        raise PdfError(f"{filename} has no readable text (it may be a scanned image).")
    col = _collection(session_id)
    if col.count() + len(docs) > MAX_CHUNKS:
        raise PdfError("You have reached the document limit for this demo. Clear your documents and try again.")
    col.upsert(ids=ids, documents=docs, metadatas=metas)
    return {"file": filename, "pages": len(texts), "chunks": len(docs)}


def list_files(session_id: str) -> list[str]:
    col = _collection(session_id, create=False)
    if col is None or col.count() == 0:
        return []
    return sorted({m["file"] for m in col.get(include=["metadatas"])["metadatas"]})


def clear(session_id: str) -> None:
    name = "s" + re.sub(r"[^a-z0-9]", "", session_id.lower())[:40].ljust(8, "0")
    try:
        _chroma().delete_collection(name)
    except Exception:
        pass
    _born.pop(name, None)


class RagAnswer(BaseModel):
    answer: str = Field(
        description="Answer using only the passages. If they do not contain the answer, say so plainly."
    )
    used_passages: list[int] = Field(description="Numbers of the passages the answer relied on, e.g. [1, 3]")


def ask(session_id: str, question: str, k: int = 5) -> dict:
    col = _collection(session_id, create=False)
    if col is None or col.count() == 0:
        return {"answer": "Upload at least one PDF first.", "sources": [], "error": "no_documents"}
    res = col.query(query_texts=[question], n_results=min(k, col.count()))
    docs, metas, dists = res["documents"][0], res["metadatas"][0], res["distances"][0]
    passages = "\n\n".join(
        f"[{i + 1}] ({m['file']}, page {m['page']}) {d}" for i, (d, m) in enumerate(zip(docs, metas, strict=False))
    )
    from app.services import llm

    prompt = (
        f"Passages from the user's documents:\n{passages}\n\nQuestion: {question}\n"
        "Answer in plain English in 2-5 sentences, using only the passages. Mention page numbers in words only if useful. "
        "This is information from the documents, not medical advice."
    )
    try:
        r = llm.complete(
            prompt,
            RagAnswer,
            tier="strong",
            system="You answer questions about medical documents strictly from the given passages.",
        )
    except llm.LlmUnavailableError:
        return {
            "answer": "The AI service is busy right now. Here are the most relevant passages instead.",
            "sources": [
                {"file": m["file"], "page": m["page"], "text": d[:400], "distance": round(x, 3)}
                for d, m, x in zip(docs, metas, dists, strict=False)
            ],
            "error": "llm_unavailable",
        }
    used = {n - 1 for n in r.data.used_passages if 1 <= n <= len(docs)} or set(range(min(3, len(docs))))
    sources = [
        {"file": metas[i]["file"], "page": metas[i]["page"], "text": docs[i][:400], "distance": round(dists[i], 3)}
        for i in sorted(used)
    ]
    return {"answer": r.data.answer, "sources": sources, "error": None, "cached": r.cached}
