"""Prescription pipeline: capture check -> clean-up -> printed header (Tesseract) -> handwriting (Gemini)
-> medicine matching (RapidFuzz + phonetic) -> dose rules -> review lines with confidence colours.

Confidence of a line = 0.40 * model confidence + 0.45 * best match score + 0.15 * margin over the 2nd candidate,
minus 0.10 if the written strength does not exist for that brand.
green >= 0.78 (confident), amber >= 0.50 (check), red below (unreadable) or no match. A dose warning caps a line at amber.
"""

import logging
import time
from dataclasses import asdict, dataclass, field

from app.services import imaging, vision
from app.services.dose_rules import parse_dose
from app.services.matching import Candidate, MedicineIndex, get_index, parse_strength

logger = logging.getLogger(__name__)
GREEN, AMBER = 0.78, 0.50


@dataclass
class ReviewLine:
    idx: int
    raw_text: str
    model_guess: str
    medicine: str
    candidates: list[dict]
    strength: str
    form: str
    morning: float
    afternoon: float
    night: float
    frequency_code: str | None
    duration_days: int | None
    instructions: str
    dose_plain: str
    confidence: float
    status: str  # green | amber | red
    bbox: list[float]  # x, y, w, h as fractions of the cleaned image
    warnings: list[str] = field(default_factory=list)


@dataclass
class PipelineResult:
    retake: bool
    quality: dict
    header: dict = field(default_factory=dict)
    lines: list[ReviewLine] = field(default_factory=list)
    meta: dict = field(default_factory=dict)
    image_jpeg: bytes | None = None


def _status(conf: float) -> str:
    return "green" if conf >= GREEN else ("amber" if conf >= AMBER else "red")


def _bbox(b: list[int]) -> list[float]:
    if len(b) != 4:
        return [0.0, 0.0, 0.0, 0.0]
    ymin, xmin, ymax, xmax = [max(0, min(1000, v)) / 1000 for v in b]
    return [xmin, ymin, max(0.0, xmax - xmin), max(0.0, ymax - ymin)]


def build_line(idx: int, raw: vision.RxLine, index: MedicineIndex) -> ReviewLine:
    cands: list[Candidate] = (
        index.match(raw.best_guess, raw.alternatives, raw.strength, top_k=3) if raw.best_guess else []
    )
    if not cands and raw.alternatives:
        cands = index.match(raw.alternatives[0], raw.alternatives[1:], raw.strength, top_k=3)
    dose = parse_dose(" ".join([raw.raw_text, raw.instructions]), raw.dose_pattern, raw.duration)
    if cands:
        top = cands[0]
        margin = top.score - (cands[1].score if len(cands) > 1 else 0.0)
        conf = 0.40 * raw.confidence + 0.45 * top.score + 0.15 * min(1.0, margin / 0.15)
        if top.strength_ok is False:
            conf -= 0.10
        medicine = top.name
    else:
        conf, medicine = min(0.2, raw.confidence), ""
    conf = max(0.0, min(1.0, conf))
    status = _status(conf)
    if dose.warnings and status == "green":
        status = "amber"
    return ReviewLine(
        idx=idx,
        raw_text=raw.raw_text,
        model_guess=raw.best_guess,
        medicine=medicine if status != "red" or cands else "",
        candidates=[asdict(c) for c in cands],
        strength=parse_strength(raw.strength) or raw.strength,
        form=(raw.form or (cands[0].form if cands else "") or ""),
        morning=dose.morning,
        afternoon=dose.afternoon,
        night=dose.night,
        frequency_code=dose.frequency_code,
        duration_days=dose.duration_days,
        instructions=raw.instructions or (dose.timing or ""),
        dose_plain=dose.plain,
        confidence=round(conf, 3),
        status=status,
        bbox=_bbox(raw.bbox),
        warnings=dose.warnings,
    )


STEPS = [
    ("quality", "Checking photo quality"),
    ("clean", "Straightening and cleaning the page"),
    ("header", "Reading the printed header"),
    ("vision", "Reading the handwriting"),
    ("match", "Matching medicines and doses"),
]


def analyze(
    data: bytes, *, sample: bool = False, sample_id: str | None = None, force: bool = False, on_step=None
) -> PipelineResult:
    note = on_step or (lambda key: None)
    t0 = time.perf_counter()
    note("quality")
    img = imaging.decode_image(data)
    quality = imaging.check_quality(img)
    if not quality.ok and not force and not sample:
        return PipelineResult(retake=True, quality=asdict(quality))
    note("clean")
    clean = imaging.clean(img, quality.tilt_deg)
    t1 = time.perf_counter()
    note("header")
    header = imaging.parse_header(imaging.header_text(clean))
    t2 = time.perf_counter()
    jpeg = imaging.to_jpeg(clean)
    note("vision")
    page, vmeta = vision.read_page(jpeg, cache=sample, cache_id=sample_id)
    note("match")
    t3 = time.perf_counter()
    header["doctor"] = header.get("doctor") or page.doctor_name or None
    header["date"] = header.get("date") or page.date or None
    index = get_index()
    lines = [build_line(i, ln, index) for i, ln in enumerate(page.lines)]
    t4 = time.perf_counter()
    meta = {
        **vmeta,
        "ms_clean": int((t1 - t0) * 1000),
        "ms_header": int((t2 - t1) * 1000),
        "ms_vision": int((t3 - t2) * 1000),
        "ms_match": int((t4 - t3) * 1000),
        "ms_total": int((t4 - t0) * 1000),
    }
    return PipelineResult(retake=False, quality=asdict(quality), header=header, lines=lines, meta=meta, image_jpeg=jpeg)
