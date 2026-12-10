# ProMedic+ — Audit of existing code (2026-12-10)

## What exists
- `ocr.py`: OpenCV preprocessing (grayscale, median blur, adaptive threshold), Tesseract OCR (image and PDF via PyMuPDF), regex medication-line picker, LLM structuring through **Ollama**, nutrition tips, optional **Azure Blob** upload, JSON record saving.
- `rag.py`: PDF ingestion (unstructured), ChromaDB with Ollama embeddings, LangChain Q&A chain.
- `pharmascysol.py`: pharmacy locator using Overpass (OpenStreetMap) + geopy + Folium.
- `model_provider.py`: switch between Ollama and Hugging Face hosted models.
- `app_streamlit.py`, `app_chainlit.py`, `main.py`: Streamlit/Chainlit front ends. Two notebooks on IAM handwriting.

## What works / what does not
| Item | State |
|---|---|
| Printed prescriptions | Tesseract reads them acceptably |
| Handwriting | **Fails**: Tesseract is built for printed text; adaptive threshold also destroys pen strokes |
| Medicine names | No medicine database, so OCR garbage is passed through as a "medicine" |
| Dose | Not parsed (no OD/BD/TDS or 1-0-1 handling) |
| Confirmation | None; output is saved without human review |
| Storage | Azure Blob + local JSON files (patient data on disk); Ollama needs a local GPU/CPU model |
| Deployment | None; Streamlit/Chainlit run locally |
| Tests / evaluation | None |
| Data hygiene | Repo contained a committed ChromaDB folder and OCR records of real prescriptions; now ignored and untracked |

## Ideas carried forward (reimplemented)
- Image preprocessing before reading, rebuilt with quality checks, deskew and crop.
- Tesseract kept only as the measured baseline.
- Document Q&A over PDFs, rebuilt on pypdf + ChromaDB + Groq/Gemini.

## What changes
- Handwritten lines: Gemini Flash vision with a strict JSON schema instead of Tesseract.
- New medicine matching layer (RapidFuzz + phonetic) over an Indian medicine list in Postgres, so guesses are constrained to real medicines.
- Dose rules engine (OD, BD, TDS, QID, SOS, HS, AC, PC, 1-0-1).
- Human confirmation screen; amber and red lines must be confirmed before saving. Photos are never stored.
- Ollama, Azure Blob and Hugging Face hosting removed (not free/deployable); LLMs are Gemini and Groq.
- Old Streamlit/Chainlit apps and notebooks removed; the app was rebuilt from scratch.
