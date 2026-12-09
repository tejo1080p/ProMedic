# ProMedic+ — Results

All numbers come from scripts in this repo. Raw outputs: `eval/outputs/word_results.jsonl`, `summary.json`, `calibration.json`.

## Handwriting reading (BD handwritten medicine names, 151 images, 78 classes)

Command: `python -m scripts.evaluate --per-class=2 --sleep=2` (run 2026-12-10, stratified sample of the 780-image test split; 5 of 156 sampled images had no model answer after both Gemini models were rate-limited and are excluded). Then `python -m scripts.calibration`.

| Method | Word accuracy |
|---|---|
| A. Tesseract alone | 10.6 % |
| B. Gemini vision alone (exact word) | 50.3 % |
| **C. Gemini + fuzzy/phonetic matching against the 78 known names (top 1)** | **86.8 %** |
| D. Same, correct name within the top 3 suggestions | **92.7 %** |
| E. Gemini + matching against the full 188k Indian brand list (top 1) | 17.9 % |

Models used: `gemini-3.5-flash` for 21 images, `gemini-3.5-flash-lite` for 130 (free-tier 429s trigger the fallback).

**Reading the table honestly.** The matching layer is what turns "a plausible guess" into a real medicine name: +36 points over the raw model. Row E is low because the test words are Bangladeshi brand names (Azyth, Bacaid) that mostly do not exist in the Indian list, so it measures a dataset mismatch, not the app. In production the index is the Indian list; there is no public handwritten Indian-prescription set with labels, so row C/D measure the matching idea on a closed set of 78 names. Real prescriptions with 188k candidates will score lower. This is why every line needs human confirmation.

## Confidence calibration

| Confidence band | Images | Top-1 correct |
|---|---|---|
| High (>= 0.8) | 122 | 91.8 % |
| Medium (0.5 - 0.8) | 19 | 73.7 % |
| Low (< 0.5) | 10 | 50.0 % |

Higher confidence does mean more often right, which is what the green / amber / red colours rely on. Bands are small, so treat the middle and low rows as indicative.

## Other checks

| Check | Result |
|---|---|
| `pytest` | 53 pass, 1 skipped by default (needs a database for the save/list round trip) |
| `ruff check` | clean |
| Image quality gate | the blurry sample is rejected with a retake prompt; the clear and messy samples pass |
| Dose rules | OD, BD, TDS, QID, HS, SOS and 1-0-1 style patterns, durations and timing words covered by `tests/test_dose_rules.py` |
| Memory (local, medicine index + OpenCV + ONNX model loaded, pages and one scan exercised) | 399 MB peak, under Render's 512 MB |
| Scan latency (sample, live Gemini) | about 17 s for a 5-line prescription on Flash-Lite |

## Data

- Handwriting: Bangladeshi handwritten medicine-name images (78 classes), Kaggle, used only to evaluate.
- Medicines: A-Z Medicine Dataset of India, 253,973 rows, 188,410 distinct brand names loaded into Postgres.
- The demo prescriptions in the app are synthetic images made by `scripts/make_samples.py`.
- Photos uploaded to the live app are never stored; only the confirmed text lines are saved.
