"""Confidence calibration from eval/outputs/word_results.jsonl (no API calls)."""

import json
from pathlib import Path

rows = [
    json.loads(x) for x in Path("eval/outputs/word_results.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()
]
out = {"n": len(rows), "bands": {}}
bands = [("high (>=0.8)", 0.8, 2), ("medium (0.5-0.8)", 0.5, 0.8), ("low (<0.5)", -1, 0.5)]
for name, lo, hi in bands:
    sel = [r for r in rows if lo <= (r.get("conf") or 0) < hi]
    ok = sum(1 for r in sel if r["restricted_top3"] and r["restricted_top3"][0].lower() == r["truth"].lower())
    out["bands"][name] = {"n": len(sel), "top1_correct": ok, "pct": round(100 * ok / len(sel), 1) if sel else None}
Path("eval/outputs/calibration.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
print(json.dumps(out))
