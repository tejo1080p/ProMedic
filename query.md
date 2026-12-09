### Project 2: ProMedic+ — Handwritten Prescription Reader with AI
Repo: `tejo1080p/ProMedic` · Existing code: yes (OpenCV preprocessing, Tesseract OCR, LLM structuring, RAG over PDFs with ChromaDB, pharmacy locator with OpenStreetMap; works on clean printed prescriptions, fails on scribbled handwriting).

**Purpose:** a patient or pharmacist photographs or uploads a handwritten prescription and gets a list of medicines, strengths, dose and timing to check, with uncertain readings clearly flagged.

**Why it fails today and the design answer:** Tesseract is built for printed text. Research (Rosheta benchmark, Dec 2026) found pharmacists fully correct on 87.4% of medicines in real handwritten prescriptions vs 1.6% for the best vision model; MIRAGE (2024) reached 82% after fine-tuning on 743k simulated Indian prescriptions. So the product does not pretend to read everything: it reads, constrains guesses to real medicines, and asks a human to confirm uncertain lines.

**Pipeline**
1. Capture: upload or phone camera. OpenCV quality check (blur via Laplacian variance, darkness, tilt) → ask for retake if bad.
2. Clean-up: crop, deskew, contrast (keep existing OpenCV code).
3. Printed parts: Tesseract for letterhead, doctor name, date (only where it works).
4. Handwritten lines: Gemini Flash vision with a strict JSON schema per medicine line: `raw_text`, `best_guess`, `alternatives[]`, `strength`, `dose_pattern`, `duration`, `confidence (0–1)`, `bbox`.
5. Medicine matching: match each guess against an Indian medicine name list using fuzzy matching (RapidFuzz) plus phonetic matching (Double Metaphone or similar); check that the strength exists for that brand where data allows; keep the top 3 candidates with scores. Data: Kaggle "A-Z Medicine Dataset of India" (shudhanshusingh/az-medicine-dataset-of-india) if Kaggle keys exist, else a Hugging Face Indian medicines dataset. Store the cleaned list in Postgres.
6. Dose rules: expand OD, BD, TDS, QID, SOS, HS, AC, PC and patterns like 1-0-1 into plain timings; flag impossible values.
7. Confirm screen: each line's image crop beside the reading; green (confident), amber (check), red (unreadable); tap a candidate or type a correction. Nothing is saved as final until confirmed.
8. Save confirmed record to Postgres. Do not store the photo (privacy). Store corrections as future test data.

**Phase A:** steps 1–8 working on the live link, with 3 sample prescription images (public or synthetic, no real patient data) as one-click demos. Clear notice: "Not medical advice. Always confirm with a pharmacist."

**Phase B:** keep the existing RAG Q&A over uploaded medical PDFs (with source references) and the pharmacy locator, adapted to NiceGUI. Drop anything that breaks or needs paid services.

**Evaluation (honest numbers):** Doctor's Handwritten Prescription BD dataset (Kaggle mamun1113/doctors-handwritten-prescription-bd-dataset, or the Hugging Face copy lance-format/handwriting-ocr): 4,680 word images of 78 medicine names, test split of 780. Respect Gemini free rate limits: evaluate on a stratified sample of 150–200 test images with sleeps between calls. Compare word accuracy for: (a) Tesseract, (b) Gemini alone, (c) Gemini + medicine matching restricted to the dataset's 78 names, and (d) top-3 accuracy for (c). Put the table in `RESULTS.md` with an explanation.

**No login** for the MVP (demo app, no records shown publicly except the visitor's own session).
