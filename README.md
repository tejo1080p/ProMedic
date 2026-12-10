# ProMedic+ — Handwritten Prescription Reader with Human Confirmation

Handwritten prescriptions are hard to read, and a wrong medicine is dangerous. ProMedic+ reads a photo of a prescription, checks it against a list of 188k real Indian medicine names, explains each dose in plain words, and **never saves anything until a person has confirmed every line**.

**Live demo:** https://promedic.onrender.com (free tier: the first load after idle takes about a minute) · **API docs:** `/docs`

![Review screen](docs/screenshots/review-desktop-light.png)

## Results

| Metric | Value |
|---|---|
| Tesseract alone, handwritten word accuracy | 10.6 % |
| Gemini vision alone | 50.3 % |
| Gemini + medicine matching (top 1 / top 3, 78-name set) | **86.8 % / 92.7 %** |
| Top-1 accuracy when confidence is high (>= 0.8) | 91.8 % |
| Tests | 58 passing |

151 images, 78 classes. Details, commands and caveats (closed 78-name set, not real prescriptions) are in [RESULTS.md](RESULTS.md). Teaching guide: [GUIDE.md](GUIDE.md).

## How it works

```mermaid
flowchart LR
  P[Photo] --> Q[Quality check: blur, dark, tilt]
  Q -->|bad| R[Retake prompt]
  Q -->|ok| C[Clean: CLAHE, deskew]
  C --> H[Tesseract: printed header]
  C --> V[Gemini vision: lines as strict JSON]
  V --> M[Match: RapidFuzz + metaphone vs 188k medicines]
  V --> D[Dose rules: OD, BD, 1-0-1, durations]
  M --> U[Review screen: boxes, candidates, confidence colours]
  D --> U
  U -->|person confirms every line| S[(Neon Postgres: text only)]
```

## Features
- **Scan:** upload or use a sample, quality gate, live steps, boxes drawn on the photo, medicine candidates, dose editor, confirm and save.
- **Safety:** persistent not-medical-advice notice, red and amber lines must be confirmed, impossible doses warned, photos never stored.
- **Ask documents:** upload PDFs (reports, leaflets) and ask questions; answers cite their source passages (in-memory ChromaDB, per visitor, auto-expiring).
- **Pharmacies:** nearby pharmacies on a map from OpenStreetMap (Overpass + Nominatim).
- **Accuracy:** the evaluation numbers, read from the saved results.

## Run locally
```bash
python -m venv .venv && .venv/Scripts/activate        # source .venv/bin/activate on macOS/Linux
pip install -r requirements-dev.txt                     # Tesseract binary must be installed for the header step
cp .env.example .env                                    # DATABASE_URL, GROQ_API_KEY, GEMINI_API_KEY
alembic upgrade head
python -m scripts.load_medicines                        # needs data/raw/az (Kaggle A-Z medicines India)
python -m app                                           # http://localhost:8000
pytest -q && python -m scripts.evaluate                 # tests, evaluation (needs data/raw/bd)
```

## Honest limitations
- Accuracy is measured on a closed set of 78 handwritten names, not on real prescriptions; expect lower on the full list. That is why confirmation is mandatory.
- Free-tier Gemini rate limits: the app falls back to Flash-Lite and shows a clear message if both are limited.
- Handwriting dosage abbreviations are parsed by rules; unusual notation is shown as written and flagged.
- Not a medical device and not medical advice.
- The first version (Streamlit, Chainlit, Ollama, Azure Blob) was replaced by this rebuild; see [AUDIT.md](AUDIT.md).
