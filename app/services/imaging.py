"""Capture checks and clean-up with OpenCV: blur, darkness, tilt, crop, deskew, contrast.

We keep colour (the vision model reads colour pens and stamps better) and avoid hard binarisation, which the
original project used and which destroys thin pen strokes.
"""

import io
import re
from dataclasses import dataclass, field

import cv2
import numpy as np
from PIL import Image, ImageOps

from app.core.config import get_settings

MAX_SIDE = 1600
MIN_SIDE = 480


@dataclass
class QualityReport:
    ok: bool
    blur_score: float
    brightness: float
    contrast: float
    tilt_deg: float
    width: int
    height: int
    issues: list[str] = field(default_factory=list)  # reasons to retake
    notes: list[str] = field(default_factory=list)  # things we fixed automatically


def decode_image(data: bytes) -> np.ndarray:
    """Bytes -> BGR array, honouring phone EXIF rotation. Raises ValueError for unreadable files."""
    try:
        img = Image.open(io.BytesIO(data))
        img = ImageOps.exif_transpose(img).convert("RGB")
    except Exception as e:
        raise ValueError("That file could not be read as an image.") from e
    return cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR)


def _estimate_tilt(gray: np.ndarray) -> float:
    """Skew angle of the handwriting in degrees (positive = rotate image counter-clockwise to straighten).

    Projection-profile method: threshold the pen strokes, rotate through candidate angles and keep the angle where
    the row sums are most 'peaky' (text lines line up). Works on photos with a table or desk around the paper.
    """
    h, w = gray.shape[:2]
    f = 600 / max(h, w)
    small = cv2.resize(gray, None, fx=f, fy=f, interpolation=cv2.INTER_AREA) if f < 1 else gray
    ink = cv2.adaptiveThreshold(
        cv2.GaussianBlur(small, (3, 3), 0), 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY_INV, 25, 12
    )
    if cv2.countNonZero(ink) < 300:
        return 0.0
    sh, sw = ink.shape
    centre = (sw / 2, sh / 2)

    def score(angle: float) -> float:
        m = cv2.getRotationMatrix2D(centre, angle, 1.0)
        rot = cv2.warpAffine(ink, m, (sw, sh), flags=cv2.INTER_NEAREST)
        rows = rot[int(sh * 0.15) : int(sh * 0.85), int(sw * 0.1) : int(sw * 0.9)].sum(axis=1).astype(np.float64)
        return float(np.sum(np.diff(rows) ** 2))

    coarse = max(np.arange(-15, 15.1, 1.0), key=score)
    fine = max(np.arange(coarse - 1, coarse + 1.01, 0.25), key=score)
    return float(fine)


def check_quality(img: np.ndarray) -> QualityReport:
    s = get_settings()
    h, w = img.shape[:2]
    scale = 1000 / max(h, w) if max(h, w) > 1000 else 1.0
    gray = cv2.cvtColor(cv2.resize(img, None, fx=scale, fy=scale) if scale != 1 else img, cv2.COLOR_BGR2GRAY)
    blur = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    brightness = float(gray.mean())
    contrast = float(gray.std())
    tilt = _estimate_tilt(gray)
    issues: list[str] = []
    notes: list[str] = []
    if min(h, w) < MIN_SIDE:
        issues.append("The photo is too small. Move closer or use a higher-quality setting.")
    if blur < s.min_blur_score:
        issues.append("The photo looks blurry. Hold the phone steady and tap to focus before taking it again.")
    if brightness < s.min_brightness:
        issues.append("The photo is too dark. Take it near a window or turn on a light.")
    elif contrast < 28:
        issues.append("The writing has very little contrast with the paper. Retake it in better light.")
    if abs(tilt) > 3:
        notes.append(f"Straightened a tilt of about {abs(tilt):.0f} degrees.")
    return QualityReport(
        ok=not issues,
        blur_score=round(blur, 1),
        brightness=round(brightness, 1),
        contrast=round(contrast, 1),
        tilt_deg=round(tilt, 1),
        width=w,
        height=h,
        issues=issues,
        notes=notes,
    )


def clean(img: np.ndarray, tilt_deg: float | None = None) -> np.ndarray:
    """Deskew, crop to the paper/content, even out contrast, limit size."""
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    tilt = _estimate_tilt(gray) if tilt_deg is None else tilt_deg
    if 3 < abs(tilt) <= 35:
        h, w = img.shape[:2]
        m = cv2.getRotationMatrix2D((w / 2, h / 2), tilt, 1.0)
        img = cv2.warpAffine(img, m, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    # crop to ink bounding box with a margin
    _, bw = cv2.threshold(cv2.GaussianBlur(gray, (5, 5), 0), 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    ys, xs = np.where(bw > 0)
    if len(xs) > 500:
        x0, x1 = np.percentile(xs, [0.5, 99.5]).astype(int)
        y0, y1 = np.percentile(ys, [0.5, 99.5]).astype(int)
        pad = int(0.04 * max(img.shape[:2]))
        x0, y0 = max(0, x0 - pad), max(0, y0 - pad)
        x1, y1 = min(img.shape[1], x1 + pad), min(img.shape[0], y1 + pad)
        if (x1 - x0) > 0.4 * img.shape[1] and (y1 - y0) > 0.4 * img.shape[0]:
            img = img[y0:y1, x0:x1]
    lab = cv2.cvtColor(img, cv2.COLOR_BGR2LAB)
    lum, a, b = cv2.split(lab)
    lum = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(lum)
    img = cv2.cvtColor(cv2.merge([lum, a, b]), cv2.COLOR_LAB2BGR)
    h, w = img.shape[:2]
    if max(h, w) > MAX_SIDE:
        f = MAX_SIDE / max(h, w)
        img = cv2.resize(img, None, fx=f, fy=f, interpolation=cv2.INTER_AREA)
    return img


def to_jpeg(img: np.ndarray, quality: int = 88) -> bytes:
    ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, quality])
    if not ok:
        raise ValueError("Could not encode the image.")
    return buf.tobytes()


def header_text(img: np.ndarray) -> str:
    """Tesseract on the printed letterhead (top 28% of the page). Returns '' if Tesseract is unavailable."""
    try:
        import pytesseract

        h = img.shape[0]
        crop = img[: int(h * 0.28)]
        gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
        gray = cv2.resize(gray, None, fx=1.5, fy=1.5, interpolation=cv2.INTER_CUBIC)
        return pytesseract.image_to_string(gray, lang="eng", config="--psm 6", timeout=15).strip()
    except Exception:
        return ""


DATE_RE = re.compile(r"\b(\d{1,2}[/\-.]\d{1,2}[/\-.]\d{2,4}|\d{1,2}\s+[A-Za-z]{3,9}\.?,?\s+\d{2,4})\b")
DOC_RE = re.compile(r"\b(?:Dr|DR|Doctor)\.?\s+([A-Z][A-Za-z.]+(?:\s+[A-Z][A-Za-z.]+){0,3})")


def parse_header(text: str) -> dict:
    d = DATE_RE.search(text or "")
    doc = DOC_RE.search(text or "")
    first = next((ln.strip() for ln in (text or "").splitlines() if len(ln.strip()) > 5), None)
    return {
        "doctor": ("Dr. " + doc.group(1).strip()) if doc else None,
        "date": d.group(1) if d else None,
        "clinic": first,
    }
