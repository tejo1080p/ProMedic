"""Word-accuracy evaluation on the Doctor's Handwritten Prescription BD dataset (test split, stratified sample).

Systems compared on the same images:
  (a) Tesseract alone
  (b) Gemini alone (its best guess, free text)
  (c) Gemini + medicine matching restricted to the dataset's 78 names (top-1)
  (d) same as (c), correct if the true name is in the top-3 candidates
  (e) Gemini + matching against the full Indian medicine index (open vocabulary; shows why restriction matters)

A prediction is correct when it equals the true name ignoring case, spaces and punctuation.
Results are cached line by line in eval/outputs/word_results.jsonl so an interrupted run resumes.

Usage: python -m scripts.evaluate [--per-class=2] [--sleep=2.0]
"""

import json
import pathlib
import random
import sys
import time

import cv2
import numpy as np
import pandas as pd
import pytesseract
from google import genai
from google.genai import types
from pydantic import BaseModel, Field

from app.core.config import get_settings
from app.services.matching import MedicineIndex, get_index, letters

ROOT = pathlib.Path("data/raw/bd")
TEST_DIR = next(ROOT.glob("*/Testing"))
OUT = pathlib.Path("eval/outputs")
RESULTS = OUT / "word_results.jsonl"


class WordRead(BaseModel):
    best_guess: str = Field(description="The medicine name as you read it, letters only")
    alternatives: list[str] = Field(description="Up to 3 other plausible readings, most likely first; [] if none")
    confidence: float = Field(description="0 to 1", ge=0, le=1)


PROMPT = (
    "This image is a crop of one handwritten medicine name from a doctor's prescription. Transcribe the word. "
    "Give your best guess and up to 3 alternative readings if the handwriting is ambiguous."
)


def tesseract_word(path: pathlib.Path) -> str:
    img = cv2.imdecode(np.fromfile(str(path), dtype=np.uint8), cv2.IMREAD_GRAYSCALE)
    img = cv2.resize(img, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
    img = cv2.copyMakeBorder(img, 20, 20, 20, 20, cv2.BORDER_CONSTANT, value=255)
    _, bw = cv2.threshold(img, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    return pytesseract.image_to_string(bw, lang="eng", config="--psm 7").strip()


def gemini_word(client: genai.Client, models: list[str], path: pathlib.Path) -> tuple[WordRead | None, str]:
    data = path.read_bytes()
    for model in models:
        try:
            r = client.models.generate_content(
                model=model,
                contents=[types.Part.from_bytes(data=data, mime_type="image/png"), PROMPT],
                config=types.GenerateContentConfig(
                    response_mime_type="application/json", response_schema=WordRead, temperature=0.0
                ),
            )
            return WordRead.model_validate(json.loads(r.text)), model
        except Exception as e:
            print(f"  {model} failed: {type(e).__name__} {str(e)[:70]}", flush=True)
    return None, ""


def main() -> None:
    args = dict(a.lstrip("-").split("=", 1) for a in sys.argv[1:] if "=" in a)
    per_class, pause = int(args.get("per-class", 2)), float(args.get("sleep", 2.0))
    s = get_settings()
    labels = pd.read_csv(next(TEST_DIR.glob("*labels.csv")))
    names = sorted(labels["MEDICINE_NAME"].unique())
    rng = random.Random(42)
    sample = (
        pd.concat(
            [
                g.sample(min(per_class, len(g)), random_state=rng.randint(0, 10**6))
                for _, g in labels.groupby("MEDICINE_NAME")
            ]
        )
        .sort_values("IMAGE")
        .reset_index(drop=True)
    )
    print(
        f"{len(labels)} test images, {len(names)} classes; evaluating a stratified sample of {len(sample)}", flush=True
    )

    OUT.mkdir(parents=True, exist_ok=True)
    done = {}
    if RESULTS.exists():
        for line in RESULTS.read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            done[r["image"]] = r
    restricted = MedicineIndex.from_names(names)
    full = get_index()
    client = genai.Client(api_key=s.gemini_api_key, http_options=types.HttpOptions(timeout=30_000))
    models = [s.gemini_model, s.gemini_lite_model]

    with RESULTS.open("a", encoding="utf-8") as fh:
        for i, row in sample.iterrows():
            if row["IMAGE"] in done:
                continue
            path = TEST_DIR / "testing_words" / row["IMAGE"]
            truth = row["MEDICINE_NAME"]
            tess = tesseract_word(path)
            word, model = gemini_word(client, models, path)
            if word is None:
                print(f"{i + 1}/{len(sample)} {row['IMAGE']} skipped (Gemini unavailable)", flush=True)
                continue
            c_cands = restricted.match(word.best_guess, word.alternatives, None, top_k=3)
            e_cands = full.match(word.best_guess, word.alternatives, None, top_k=1)
            rec = {
                "image": row["IMAGE"],
                "truth": truth,
                "tesseract": tess,
                "gemini": word.best_guess,
                "gemini_alts": word.alternatives,
                "restricted_top3": [c.name for c in c_cands],
                "full_top1": [c.name for c in e_cands],
                "model": model,
                "conf": word.confidence,
            }
            fh.write(json.dumps(rec) + "\n")
            fh.flush()
            print(
                f"{i + 1}/{len(sample)} {truth:12s} tess={tess[:14]:14s} gem={word.best_guess[:14]:14s} "
                f"rest={(c_cands[0].name if c_cands else '-')[:14]}",
                flush=True,
            )
            time.sleep(pause)

    rows = [json.loads(ln) for ln in RESULTS.read_text(encoding="utf-8").splitlines()]
    same = lambda a, b: letters(a) == letters(b)  # noqa: E731
    n = len(rows)
    acc = {
        "a_tesseract": sum(same(r["tesseract"], r["truth"]) for r in rows) / n,
        "b_gemini_alone": sum(same(r["gemini"], r["truth"]) for r in rows) / n,
        "c_gemini_plus_matching_78": sum(
            bool(r["restricted_top3"]) and same(r["restricted_top3"][0], r["truth"]) for r in rows
        )
        / n,
        "d_top3_matching_78": sum(any(same(c, r["truth"]) for c in r["restricted_top3"]) for r in rows) / n,
        "e_gemini_plus_full_indian_index": sum(
            bool(r["full_top1"]) and same(r["full_top1"][0], r["truth"]) for r in rows
        )
        / n,
    }
    models_used = {m: sum(1 for r in rows if r["model"] == m) for m in {r["model"] for r in rows}}
    summary = {
        "n_images": n,
        "n_classes": len(names),
        "test_split_size": len(labels),
        "accuracy_pct": {k: round(100 * v, 1) for k, v in acc.items()},
        "models_used": models_used,
        "ran_at": time.strftime("%Y-%m-%d %H:%M"),
    }
    (OUT / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
