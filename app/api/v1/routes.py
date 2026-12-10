"""REST API v1. Routers stay thin: validate input, call a service, return a schema."""

from dataclasses import asdict

from fastapi import APIRouter, File, Form, HTTPException, Query, Request, UploadFile

from app.core.config import get_settings
from app.core.ratelimit import limiter
from app.repositories import records
from app.schemas.api import AskDocsRequest, ConfirmRequest, DoseRequest
from app.services import dose_rules, imaging, matching, pharmacy, pipeline, rag, vision

router = APIRouter(prefix="/api/v1")
RATE = get_settings().llm_rate_limit
IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp"}


async def _read_limited(file: UploadFile) -> bytes:
    """Read an upload, refusing anything over the size limit without loading the rest into memory."""
    mb = get_settings().max_upload_mb
    data = await file.read(mb * 1024 * 1024 + 1)
    if len(data) > mb * 1024 * 1024:
        raise HTTPException(413, f"The file is larger than {mb} MB.")
    return data


@router.post(
    "/prescriptions/analyze",
    tags=["prescriptions"],
    summary="Read a prescription photo: quality check, clean-up, handwriting, medicine matching, dose rules",
    description="Returns review lines with a confidence colour (green, amber, red), top-3 medicine candidates and "
    "the plain-language dose. Nothing is stored. If the photo is too blurry or dark, `retake` is true; "
    "send `force=true` to read it anyway.",
)
@limiter.limit(RATE)
async def analyze(request: Request, file: UploadFile = File(...), force: bool = Form(False)) -> dict:
    if file.content_type not in IMAGE_TYPES:
        raise HTTPException(415, "Please upload a JPG, PNG or WebP image.")
    data = await _read_limited(file)
    try:
        res = pipeline.analyze(data, force=force)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    except vision.VisionError as e:
        raise HTTPException(503, str(e)) from e
    return {
        "retake": res.retake,
        "quality": res.quality,
        "header": res.header,
        "lines": [asdict(ln) for ln in res.lines],
        "meta": res.meta,
    }


@router.post(
    "/prescriptions",
    tags=["prescriptions"],
    status_code=201,
    summary="Save a human-confirmed prescription (text only, never the photo)",
)
def confirm(body: ConfirmRequest) -> dict:
    rid = records.save_confirmed(
        body.session_id,
        {"doctor": body.doctor, "date": body.date},
        [ln.model_dump() | {"model_guess": ln.model_guess or ln.medicine} for ln in body.lines],
    )
    return {"id": rid}


@router.get("/prescriptions", tags=["prescriptions"], summary="Your saved prescriptions (by session id)")
def history(session_id: str = Query(min_length=8, max_length=64), limit: int = Query(20, ge=1, le=50)) -> list[dict]:
    return records.list_for_session(session_id, limit)


@router.get("/medicines/search", tags=["medicines"], summary="Fuzzy + phonetic search over 190k Indian medicine brands")
def search_medicines(
    q: str = Query(min_length=2, max_length=60),
    strength: str | None = Query(None, max_length=20),
    k: int = Query(3, ge=1, le=10),
) -> list[dict]:
    return [asdict(c) for c in matching.get_index().match(q, None, strength, top_k=k)]


@router.post(
    "/dose/parse", tags=["medicines"], summary="Expand dose shorthand (OD, BD, TDS, 1-0-1, x 5 days) into plain timings"
)
def parse_dose(body: DoseRequest) -> dict:
    r = dose_rules.parse_dose(body.text)
    return {**asdict(r), "per_day": r.per_day}


@router.post("/documents", tags=["documents"], summary="Add a PDF to your in-memory document set")
async def upload_doc(session_id: str = Form(min_length=8, max_length=64), file: UploadFile = File(...)) -> dict:
    data = await _read_limited(file)
    try:
        return rag.ingest_pdf(session_id, file.filename or "document.pdf", data)
    except rag.PdfError as e:
        raise HTTPException(422, str(e)) from e


@router.post("/documents/ask", tags=["documents"], summary="Ask a question about your PDFs; answers cite file and page")
@limiter.limit(RATE)
def ask_docs(request: Request, body: AskDocsRequest) -> dict:
    return rag.ask(body.session_id, body.question)


@router.get("/pharmacies", tags=["pharmacies"], summary="Pharmacies near a point (OpenStreetMap)")
def pharmacies(
    lat: float = Query(ge=-90, le=90), lon: float = Query(ge=-180, le=180), radius_km: float = Query(3, ge=0.5, le=10)
) -> list[dict]:
    try:
        return pharmacy.nearby(lat, lon, radius_km)
    except RuntimeError as e:
        raise HTTPException(503, str(e)) from e


@router.post("/quality-check", tags=["prescriptions"], summary="Run only the capture quality check on a photo")
@limiter.limit(RATE)
async def quality(request: Request, file: UploadFile = File(...)) -> dict:
    if file.content_type not in IMAGE_TYPES:
        raise HTTPException(415, "Please upload a JPG, PNG or WebP image.")
    data = await _read_limited(file)
    try:
        return asdict(imaging.check_quality(imaging.decode_image(data)))
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
