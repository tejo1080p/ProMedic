"""Read the handwritten medicine lines with Gemini Flash vision and a strict JSON schema.

One call per page. Model order: gemini_model, then the Flash-Lite fallback. Responses for built-in sample images are
cached in Postgres (llm_cache); user uploads are never cached or stored.
"""

import hashlib
import json
import logging
import time

from pydantic import BaseModel, Field

from app.core.config import get_settings

logger = logging.getLogger(__name__)


class RxLine(BaseModel):
    raw_text: str = Field(description="The line exactly as written, letter by letter, even if unclear")
    best_guess: str = Field(description="Most likely medicine brand name only (no strength, no dose); '' if unreadable")
    alternatives: list[str] = Field(description="Up to 3 other plausible medicine names, most likely first; [] if none")
    strength: str = Field(description="Strength as written, e.g. '500 mg' or '650'; '' if not written")
    form: str = Field(
        description="tablet, capsule, syrup, injection, drops, cream, etc., if written (Tab., Cap., Syp., Inj.); else ''"
    )
    dose_pattern: str = Field(description="How often, as written: '1-0-1', 'BD', 'TDS', 'OD', 'SOS', 'HS' or ''")
    duration: str = Field(description="Course length as written, e.g. '5 days', '1 week'; '' if not written")
    instructions: str = Field(description="Extra words such as 'after food', 'before sleep'; '' if none")
    confidence: float = Field(description="0 to 1: how sure you are about the medicine name only", ge=0, le=1)
    bbox: list[int] = Field(description="[ymin, xmin, ymax, xmax] of the line, integers 0-1000 relative to the image")


class RxPage(BaseModel):
    doctor_name: str = Field(description="Doctor name if visible, else ''")
    date: str = Field(description="Prescription date if visible, else ''")
    lines: list[RxLine] = Field(description="Only lines that prescribe a medicine, top to bottom")


PROMPT = (
    "You read photographed Indian doctor's prescriptions. List every prescribed medicine line, top to bottom. "
    "Ignore letterhead, patient details, diagnosis, vitals, advice and signatures. "
    "Transcribe honestly: if a name is hard to read, give your best guess, lower the confidence, and list alternatives. "
    "Never invent a medicine for a line you cannot see. Expand nothing: keep dose shorthand as written. "
    "Give each line a bounding box [ymin, xmin, ymax, xmax] on a 0-1000 scale."
)


class VisionError(RuntimeError):
    pass


def _cache_get(key: str) -> dict | None:
    try:
        from app.core.db import session_scope
        from app.models import LlmCache

        with session_scope() as s:
            row = s.get(LlmCache, key)
            return dict(row.response) if row else None
    except Exception:
        return None


def _cache_put(key: str, provider: str, model: str, response: dict) -> None:
    try:
        from app.core.db import session_scope
        from app.models import LlmCache

        with session_scope() as s:
            s.merge(LlmCache(key=key, provider=provider, model=model, response=response))
    except Exception as e:
        logger.warning("vision cache write failed: %s", e)


def read_page(jpeg: bytes, cache: bool = False, cache_id: str | None = None) -> tuple[RxPage, dict]:
    """Returns (page, meta). Set cache=True only for built-in sample images.

    `cache_id` names the sample (for example "messy"), so the saved answer does not depend on the exact bytes of the
    cleaned image, which can differ between machines.
    """
    s = get_settings()
    digest = hashlib.sha256((cache_id or "").encode() + (b"" if cache_id else jpeg) + PROMPT.encode()).hexdigest()
    key = ("vs:" if cache_id else "v:") + digest[:60]  # llm_cache.key is VARCHAR(64)
    if cache and s.llm_cache_enabled and (hit := _cache_get(key)):
        return RxPage.model_validate(hit["page"]), {"model": hit["model"], "cached": True, "ms": 0}
    if not s.gemini_api_key:
        raise VisionError("No vision model is configured.")
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=s.gemini_api_key, http_options=types.HttpOptions(timeout=s.llm_timeout_s * 1000))
    errors: list[str] = []
    for model in (s.gemini_model, s.gemini_lite_model):
        for _attempt in range(1):
            t0 = time.perf_counter()
            try:
                resp = client.models.generate_content(
                    model=model,
                    contents=[types.Part.from_bytes(data=jpeg, mime_type="image/jpeg"), PROMPT],
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json", response_schema=RxPage, temperature=0.0
                    ),
                )
                page = RxPage.model_validate(json.loads(resp.text))
                ms = int((time.perf_counter() - t0) * 1000)
                if cache and s.llm_cache_enabled:
                    _cache_put(key, "gemini", model, {"page": page.model_dump(), "model": model})
                return page, {"model": model, "cached": False, "ms": ms}
            except Exception as e:  # rate limit, timeout, bad JSON
                errors.append(f"{model}: {type(e).__name__}: {str(e)[:120]}")
                logger.warning("vision call failed: %s", errors[-1])
                break  # next model; each model gets one attempt so a slow model cannot stall the user
    raise VisionError("The reading service is busy right now. Please try again in a minute.")
