# ProMedic+ review (before the redesign)

| Area | Finding | Severity | Fix | Status |
|---|---|---|---|---|
| Correctness | The vision cache key was 71 characters but the `llm_cache` column is VARCHAR(64), so every cache write failed silently and the sample demo always called live Gemini (503s and 120 s timeouts under load) | high | Shorter key (60-char digest), a per-sample key, `scripts/warm_samples.py` to pre-read both samples, regression test `tests/test_vision_cache.py` | done |
| Security | Uploads were read fully into memory before the size check, so a large file could use memory before being rejected | medium | `_read_limited` reads at most limit+1 bytes and returns 413; used by analyze, documents and quality | done |
| Security | `/quality` had no rate limit while the other upload routes did | medium | Same limiter added; 4 new API tests | done |
| Performance | Per-session document stores (in-memory ChromaDB) were never evicted, so memory grew with sessions | medium | Capped at 40 sessions, oldest evicted | done |
| Tests | No browser tests for the scan flow | medium | 5 Playwright tests in `tests/e2e` (pages and banner, theme and About, sample to saved label, accuracy, pharmacies), run with `E2E_BASE_URL` | done |
| Correctness | Lines where the days were not written show "0 days" in the review card | low | The person sets the days with the counter before confirming; accepted, not changed | accepted |
| Docs | Test counts in the README and results were out of date | low | Updated from the pytest run | done |
| Data and model | Accuracy evaluation untouched: no change touched matching or the prompt, so RESULTS numbers (10.6%, 50.3%, 86.8%, 92.7%) stand | none | none | done |
| Safety | "Not medical advice" banner on every page, nothing saved before confirmation, photo never stored | none | kept in the new layout, checked on every page by an e2e test | done |
