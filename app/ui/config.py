"""ProMedic+ product config for the shared design system. Results come from eval/outputs/summary.json."""

import json
import pathlib

from app.core.config import get_settings
from app.ui.theme import NavItem, ProductConfig

SUMMARY_PATH = pathlib.Path(__file__).resolve().parents[2] / "eval" / "outputs" / "summary.json"
BANNER = "Not medical advice. Always confirm medicines and doses with a pharmacist or your doctor."

MERMAID = """flowchart LR
  P[Phone photo or upload] --> Q[OpenCV quality check<br/>blur, light, tilt]
  Q --> C[Crop, deskew, contrast]
  C --> T[Tesseract<br/>printed header]
  C --> G[Gemini Flash vision<br/>JSON per medicine line]
  G --> M[Medicine matching<br/>RapidFuzz + phonetic<br/>190k Indian brands]
  M --> D[Dose rules<br/>OD BD TDS 1-0-1]
  D --> R[Review screen<br/>green amber red]
  R -->|human confirms| S[(Neon Postgres<br/>text only, no photos)]
  U[PDF upload] --> K[ChromaDB in memory<br/>+ Groq answers with sources]
"""


def eval_summary() -> dict:
    try:
        return json.loads(SUMMARY_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def product_config() -> ProductConfig:
    s = get_settings()
    ev = eval_summary()
    results = []
    if ev:
        a = ev["accuracy_pct"]
        results = [
            ("Tesseract alone (word accuracy)", f"{a['a_tesseract']}%"),
            ("Gemini alone", f"{a['b_gemini_alone']}%"),
            ("Gemini + matching (top-1)", f"{a['c_gemini_plus_matching_78']}%"),
            ("Gemini + matching (top-3)", f"{a['d_top3_matching_78']}%"),
        ]
    return ProductConfig(
        name="ProMedic+",
        tagline="Read a handwritten prescription, check every medicine, confirm before saving.",
        icon="medication",
        accent="#14B8A6",
        accent_strong="#0F766E",
        banner=BANNER,
        default_dark=False,
        nav=[
            NavItem("/", "Home", "home"),
            NavItem("/scan", "Scan", "photo_camera"),
            NavItem("/documents", "Ask documents", "forum"),
            NavItem("/pharmacies", "Pharmacies", "local_pharmacy"),
            NavItem("/accuracy", "Accuracy", "fact_check"),
        ],
        github_url=s.github_url,
        guide_url=s.guide_url,
        about_problem=(
            "Handwritten prescriptions are hard to read, and a misread medicine can harm a patient. ProMedic+ does not "
            "pretend to read everything: it reads each line, constrains guesses to real Indian medicines, expands dose "
            "shorthand, and asks a human to confirm every uncertain line before anything is saved."
        ),
        about_mermaid=MERMAID,
        about_stack=[
            "Python 3.12",
            "FastAPI",
            "NiceGUI",
            "OpenCV",
            "Tesseract",
            "Gemini vision",
            "RapidFuzz",
            "Neon Postgres",
            "SQLAlchemy",
            "ChromaDB",
            "Groq",
            "OpenStreetMap",
            "Docker",
            "Render",
        ],
        about_results=results,
    )
