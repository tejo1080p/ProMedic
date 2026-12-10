# ProMedic+ — Guide (textbook + interview manual)

## 1. The problem in plain words
Doctors' handwriting is hard to read. A pharmacist or a patient who misreads "Telma 40" as "Telma 80", or "1-0-1" as "1-1-1", can get hurt. A pure OCR app makes this worse: it prints confident-looking text that may be wrong. ProMedic+ reads the photo, but its design goal is *safe* reading: constrain guesses to real medicines, show uncertainty, and make a human confirm before anything is saved.

## 2. What the app does (screen by screen)
- **Home:** what it is, headline accuracy numbers (read from the saved evaluation), the safety notice.
- **Scan:** (1) Capture: upload or pick a sample. A quality gate rejects blurry, dark or badly tilted photos with a retake message. (2) Review: the photo with numbered boxes, one card per line with "as written", medicine candidates as chips, strength, form, days, and morning/afternoon/night doses. Green, amber, red confidence. (3) Confirm: amber and red lines must be ticked. (4) Saved: text only is stored.
- **Ask documents:** upload PDFs, ask questions, answers cite passages.
- **Pharmacies:** map of nearby pharmacies.
- **Accuracy:** the evaluation table and the calibration table.

### Design choices
A clinical calm style, because this app handles medicines and the screen should feel careful, not exciting. A single teal (`#0F9F8A`, with `#0B7F6D` for buttons; `#2DC4AC` in dark) on soft green-white surfaces, DM Sans for text, generous spacing, and rounded cards with no heavy shadows. Confidence is shown with three fixed colours (green, amber, red) that always come with a word and an icon, so colour is never the only signal. The scan flow is a four-step stepper (Capture, Review, Confirm, Saved) so a person always knows what is left. Dose controls are large tap targets (morning, afternoon, night, days) because many users are on a phone, where the main navigation moves to a bottom tab bar. The saved result is a printable label. Motion is 150-250 ms and switched off with `prefers-reduced-motion`.

## 3. Architecture
One Python process: FastAPI (`/api/v1`, `/health`, `/docs`) with NiceGUI pages mounted on it. Layers: `ui/` (pages) → `services/` (imaging, vision, matching, dose rules, pipeline, rag, pharmacy) → `repositories/` (Postgres) → `models/` (SQLAlchemy). Neon Postgres holds the 188k medicine names, confirmed prescriptions, corrections and an LLM cache for the sample images. Render runs the Docker image on the free plan.

```
photo → imaging.check_quality → imaging.clean → Tesseract (header) 
      → vision.read_page (Gemini, strict schema) → matching.MedicineIndex → dose_rules.parse
      → pipeline.build_line (confidence) → review UI → records.save_confirmed
```

## 4. Every tool and why
| Tool | Why |
|---|---|
| FastAPI | typed REST API, automatic `/docs`, the same process serves the UI |
| NiceGUI | Python-only UI with interactive image overlays, event-driven; no JS build |
| Neon Postgres | free, serverless, real SQL for 188k names and saved records |
| SQLAlchemy 2 + Alembic | typed models, versioned schema migrations |
| OpenCV (headless) | blur (Laplacian variance), brightness, tilt, CLAHE contrast |
| Tesseract | good on *printed* text, so it only reads the header (doctor, date) |
| Gemini vision | reads handwriting; free tier; structured output via a Pydantic schema |
| RapidFuzz + jellyfish | spelling similarity (WRatio) and sound similarity (metaphone + Jaro-Winkler) |
| Groq | fast text LLM for document Q&A; Gemini is the fallback |
| ChromaDB (in-memory) | per-visitor document search; nothing persists |
| pypdf | PDF text extraction |
| slowapi | rate limit on LLM endpoints (12/minute) |
| pytest, ruff | tests and lint; GitHub Actions CI |

## 5. Data
- **Medicines:** A-Z Medicine Dataset of India: 253,973 rows → 188,410 distinct brand names (name, strength parsed, form, composition).
- **Handwriting (evaluation only):** BD handwritten medicine-name images, 78 classes; 780 test images; 151 evaluated (stratified, 2 per class).
- **Demo prescriptions:** synthetic images drawn by `scripts/make_samples.py` (clear, messy, blurry).
- **Privacy:** uploaded photos live in memory for the request only. Saved rows contain text, not images, and are tied to an anonymous browser session.

## 6. Model / AI logic in depth
**Vision.** One Gemini call per page returns `RxPage { lines: [RxLine { text, medicine, strength, form, frequency, duration, instructions, box, model_confidence, alternatives }] }`. A strict schema removes free-form text, so parsing cannot fail silently. Models are tried in order (`gemini-3.5-flash`, then Flash-Lite), one attempt each, so a rate limit does not stall the user.

**Why the LLM alone is not enough.** On the benchmark it reads the exact word 50.3 % of the time. It produces plausible but non-existent names ("Bocaid" for "Bacaid"). Free text from a model must never be trusted as a medicine name.

**Matching.** For each line, `MedicineIndex.top(query)` scores every brand with `WRatio` (spelling) and a phonetic score (metaphone codes compared with Jaro-Winkler, because handwriting errors are often sound-alike). Score = 0.75 × spelling similarity + 0.25 × phonetic similarity, a small bonus for an exact match, a 0.12 penalty if the written strength does not exist for that brand. Candidates (top 3) become chips the person can tap. Result: 86.8 % top-1 and 92.7 % top-3 on the closed 78-name set.

**Confidence** = 0.4 × model confidence + 0.45 × top match score + 0.15 × margin over the runner-up, minus 0.1 on a strength mismatch. Green >= 0.78, amber >= 0.5, red below. Calibration shows 91.8 % correct for the high band and 50 % for the low band, so colours carry real information.

**Dose rules.** Deterministic code, not an LLM: OD/BD/TDS/QID/HS/SOS, `1-0-1` and `½` patterns, "x 5 days", "after food". Unusual values (a very high dose per day, an unusually long course, a zero-day course) raise a warning. Rules are testable and never hallucinate.

**Human in the loop.** Saving requires the person to confirm. Edits are stored in a `corrections` table (written vs final), the seed of a future feedback loop.

## 7. Results
See [RESULTS.md](RESULTS.md). Key points: Tesseract 10.6 %, Gemini 50.3 %, Gemini + matching 86.8 % (top-3 92.7 %), high-confidence band 91.8 %. Closed set of 78 names; real prescriptions will score lower.

## 8. Code tour
| File | Role |
|---|---|
| `app/services/imaging.py` | decode, quality gate, tilt estimate, CLAHE, header OCR |
| `app/services/vision.py` | Gemini call and schema, model fallback, sample cache |
| `app/services/matching.py` | `MedicineIndex`, fuzzy + phonetic scoring |
| `app/services/dose_rules.py` | frequency, duration and timing parser |
| `app/services/pipeline.py` | orchestration, confidence, step callbacks |
| `app/repositories/records.py` | save confirmed prescriptions and corrections |
| `app/ui/pages/scan.py` | the stepper UI and review cards |
| `scripts/evaluate.py` | benchmark; resumable, writes JSONL |

```python
# pipeline.build_line (core idea)
def build_line(rx, index):
    cands = index.top(rx.medicine, strength=rx.strength, k=3)
    conf = 0.4*rx.model_confidence + 0.45*cands[0].score + 0.15*(cands[0].score - cands[1].score)
    if rx.strength and not cands[0].has_strength(rx.strength): conf -= 0.1
    level = "green" if conf >= .78 else "amber" if conf >= .5 else "red"
    return Line(candidates=cands, dose=parse_dose(rx.frequency, rx.duration), confidence=conf, level=level)
```

## 9. STAR story (about 90 seconds)
**Situation:** My earlier prescription reader used Tesseract, which fails on handwriting, and saved whatever came out. **Task:** make it trustworthy enough that a wrong medicine can't be saved by accident. **Action:** I replaced OCR for handwriting with Gemini vision under a strict schema, added a matching layer over 188k real Indian brands so guesses snap to real medicines, wrote deterministic dose rules, built a review screen with colour-coded confidence, and made confirmation mandatory. I measured everything: Tesseract 10.6 %, Gemini 50.3 %, with matching 86.8 %. **Result:** the matching layer added 36 points, confidence bands are calibrated (92 % vs 50 %), and the app is live on a free tier with no photo storage.

## 10. Interview questions with model answers

**Basics**
1. *What does ProMedic+ do?* Reads a handwritten prescription photo, maps each line to a real medicine and dose, and asks a person to confirm before saving.
2. *Why not just OCR?* Tesseract got 10.6 % on handwritten words; it is built for print. I use it only for the printed header.
3. *Why a vision LLM?* It reads handwriting far better (50.3 % exact) and returns structured JSON.
4. *Why isn't 50 % good enough?* Because errors look plausible. So the LLM is only a proposer; matching and a human are the checkers.
5. *What does "human in the loop" mean here?* Amber and red lines cannot be saved until the person confirms or edits them.

**Design choices**
6. *Why fuzzy plus phonetic matching?* Handwriting errors are visual (u/v, c/e) and phonetic ("Bocaid"/"Bacaid"). WRatio covers spelling, metaphone covers sound; blending (75/25) improves recall.
7. *How is confidence computed?* 40 % model self-report, 45 % match score, 15 % margin over the runner-up, minus a penalty for strength mismatch. Margin matters: a tie between two brands means low trust.
8. *Why not trust the model's own confidence?* LLMs are overconfident. The calibration table checks that the blended score tracks accuracy (91.8 % → 50 %).
9. *Why rules for dose and not an LLM?* Dose patterns are a small closed grammar. Rules are testable, instant, and cannot invent a number.
10. *Why a quality gate before the model?* A blurry photo wastes a rate-limited call and yields confident garbage. Laplacian variance, brightness and tilt are cheap to measure.
11. *Why don't you store the photo?* Privacy: prescriptions are health data. Only confirmed text is kept, under an anonymous session id.
12. *Why Postgres for 188k names?* Single source of truth, loaded once; the index is cached in memory at startup for speed. Neon is free.
13. *Why in-memory ChromaDB for documents?* Per-visitor, short-lived, no persistence of personal documents, no cost.
14. *Why NiceGUI and FastAPI together?* One process, one deploy; the same services back both the UI and the API.
15. *Why a Gemini fallback chain with one attempt each?* Free-tier 429s are common. A single attempt per model fails fast; the user sees a clear message rather than a long hang.

**Evaluation and honesty**
16. *How did you evaluate?* 151 stratified images from 78 classes; compared Tesseract, Gemini alone, Gemini + matching, top-3, and a full-index variant.
17. *Why is the full-index variant only 17.9 %?* The test words are Bangladeshi brands that mostly don't exist in the Indian list. It shows a dataset mismatch; I report it rather than hide it.
18. *What are the weaknesses of 86.8 %?* It's a closed set of 78 names. With 188k candidates real accuracy is lower. Hence mandatory confirmation.
19. *Is 151 images enough?* It is a small sample; I give counts, not just percentages, and call the middle bands indicative.
20. *What would you do with real data?* Collect confirmed corrections (already logged), measure how often people change the top suggestion, and fine-tune matching weights.

**Safety and production**
21. *What are the failure modes?* Misread strength, similar brand names (e.g. Telma / Telma H), unusual abbreviations, model rate limits. Mitigations: strength penalty, candidate chips, "as written" shown next to interpreted dose, warnings.
22. *How do you handle rate limits?* Model fallback, an LLM cache for the demo samples, and slowapi limits on LLM endpoints.
23. *How would this scale?* Stateless app; the medicine index is read-only so replicas are cheap. The bottleneck is the vision API quota; add a queue and a paid tier.
24. *Memory on a 512 MB free instance?* Index (~40 MB), OpenCV, ONNX embedding model: 399 MB peak locally. I pre-download the ONNX model at build time and use headless OpenCV.
25. *Is it a medical device?* No. It carries a persistent notice and is a reading aid, not advice. A real product would need clinical validation and regulatory review.
26. *How did you test?* 53 unit and API tests: dose rules, matching, imaging, pipeline with a stubbed model, API validation, page rendering.

**The three most instructive errors**
27. *Tilt detection returned 0.* The first estimator used Hough lines, which find nothing on handwriting. I replaced it with a projection-profile search (rotate in 0.5° steps, keep the angle with the sharpest row-sum variance) and verified it on a tilted sample. Lesson: choose the signal that exists in your data; handwriting has rows of ink, not straight edges.
28. *"Parent element of ui.timer deleted".* The timer was attached to a container that `body.clear()` removed when moving to the Review step. In NiceGUI an element's lifetime is its parent's lifetime, so I moved the timer into the progress card. Lesson: create effects inside the thing they belong to.
29. *Neon hostname failed to resolve locally, and Gemini 3.8-flash timed out.* The DNS issue was my local resolver, not the code: I added a local-only `DB_HOSTADDR` (libpq `hostaddr`) and kept it out of production. For the model, I measured latency, switched the primary to 3.5-flash and kept Flash-Lite as fallback. Lesson: separate environment faults from code faults before changing code; make the workaround local.

## 11. Coding / pseudo-code questions

**a) Blur check (Laplacian variance)**
```python
def blur_score(gray):
    return cv2.Laplacian(gray, cv2.CV_64F).var()   # low variance = few edges = blurry
ok = blur_score(gray) >= 60
```

**b) Parse a dose like "1-0-1 x 5 days after food"**
```python
m = re.search(r"(\d(?:\.\d)?|½)\s*-\s*(\d|½)\s*-\s*(\d|½)", s)
morning, noon, night = (to_float(x) for x in m.groups())
days = int(re.search(r"(\d+)\s*(?:d|days?)", s).group(1))
timing = "after food" if "after" in s.lower() else None
```

**c) Top-k medicine match**
```python
def top(query, names, k=3):
    scored = [(.75*fuzz.WRatio(query, n)/100 + .25*jaro_winkler(metaphone(query), metaphone(n)), n) for n in names]
    return heapq.nlargest(k, scored)
```

**d) Confidence band**
```python
conf = .4*model + .45*s1 + .15*(s1 - s2)
level = "green" if conf >= .78 else "amber" if conf >= .5 else "red"
```

**e) Estimate tilt by projection profile**
```python
def tilt(binary):
    best, angle = -1, 0
    for a in np.arange(-10, 10.5, .5):
        rot = rotate(binary, a)
        score = rot.sum(axis=1).var()      # sharp rows of ink => larger variance
        if score > best: best, angle = score, a
    return angle
```

**f) Why can't a save endpoint trust the client?** Validate every line server-side (name 2-200 chars, doses 0-10, days 1-365) with a Pydantic model, and reject with 422. The UI check is a convenience only.

## 12. How this scales, and honest limitations
Scale: stateless app, read-only index; add replicas, move vision calls to a worker queue, cache by image hash, paid Gemini tier. Limits: accuracy is measured on a closed set; free-tier quotas; abbreviations outside the rules are only flagged; no user accounts (anonymous session); not clinically validated.

## 13. Glossary
- **CLAHE:** local contrast enhancement that helps faint ink.
- **Laplacian variance:** a sharpness score; low means blurry.
- **WRatio:** RapidFuzz's blended string similarity.
- **Metaphone:** a code that maps similar-sounding words to the same string.
- **Jaro-Winkler:** string similarity that favours matching prefixes.
- **Structured output:** forcing an LLM to return JSON matching a schema.
- **Calibration:** whether stated confidence matches real accuracy.
- **OD / BD / TDS / QID / HS / SOS:** once, twice, three times, four times daily, at bedtime, if needed.
- **Human in the loop:** a person must approve before an action takes effect.
