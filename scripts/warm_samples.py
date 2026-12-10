"""Read the built-in sample prescriptions once and save the answers, so the demo works even when the free vision API is busy.

Run: python -m scripts.warm_samples
"""

import pathlib

from app.services import pipeline

SAMPLES = pathlib.Path("app/ui/static/samples")


def main() -> None:
    for key in ("clear", "messy"):
        res = pipeline.analyze((SAMPLES / f"{key}.jpg").read_bytes(), sample=True, sample_id=key)
        print(key, "lines:", len(res.lines), "model:", res.meta.get("model"), "cached:", res.meta.get("cached"))


if __name__ == "__main__":
    main()
