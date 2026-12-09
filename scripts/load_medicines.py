"""Clean the Kaggle A-Z Medicine Dataset of India and load one row per brand into Postgres.

Cleaning: drop discontinued products, split the product name into brand + strength + form, aggregate all strengths
and the first composition/manufacturer per brand (the raw file has ~250k product rows, many are the same brand in
different pack sizes), dedupe case-insensitively.

Usage: python -m scripts.load_medicines [path-to-csv]
"""

import io
import re
import sys
import time

import pandas as pd
import psycopg

from app.core.config import get_settings

FORMS = [
    "tablet",
    "capsule",
    "syrup",
    "suspension",
    "injection",
    "cream",
    "ointment",
    "gel",
    "drops",
    "lotion",
    "powder",
    "solution",
    "spray",
    "inhaler",
    "sachet",
    "shampoo",
    "soap",
    "oil",
    "kit",
    "paste",
    "respules",
    "granules",
    "liquid",
    "infusion",
    "serum",
    "wash",
    "patch",
    "tonic",
    "strip",
    "gargle",
    "mouthwash",
    "lozenges",
]
FORM_RE = re.compile(r"\b(" + "|".join(FORMS) + r")s?\b", re.IGNORECASE)
STRENGTH_RE = re.compile(r"\b(\d+(?:\.\d+)?)\s*(mg|mcg|g|ml|iu|%|gm)?\b", re.IGNORECASE)
# words that are part of a brand marketing name, not a strength
NOISE = {
    "duo",
    "plus",
    "forte",
    "ds",
    "sr",
    "xr",
    "er",
    "cr",
    "mr",
    "lb",
    "d",
    "m",
    "p",
    "pro",
    "max",
    "xl",
    "od",
    "gold",
}


def norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


def split_name(name: str) -> tuple[str, str | None, str | None]:
    """'Augmentin 625 Duo Tablet' -> ('Augmentin Duo', '625', 'tablet')"""
    form_m = FORM_RE.search(name)
    form = form_m.group(1).lower() if form_m else None
    no_form = FORM_RE.sub(" ", name)
    nums = STRENGTH_RE.findall(no_form)
    strength = nums[0][0] + (nums[0][1].lower() if nums[0][1] else "") if nums else None
    brand = STRENGTH_RE.sub(" ", no_form)
    brand = re.sub(r"\s+", " ", brand).strip(" -/")
    return brand, strength, form


def main() -> None:
    path = sys.argv[1] if len(sys.argv) > 1 else "data/raw/az/A_Z_medicines_dataset_of_India.csv"
    df = pd.read_csv(path)
    df.columns = ["id", "name", "price", "discontinued", "manufacturer", "type", "pack", "comp1", "comp2"]
    n0 = len(df)
    df = df[~df["discontinued"].astype(str).str.upper().eq("TRUE")].dropna(subset=["name"])
    df = df[df["name"].str.len().between(3, 120)]
    parts = df["name"].map(split_name)
    df["brand"] = [p[0] for p in parts]
    df["strength"] = [p[1] for p in parts]
    df["form"] = [p[2] for p in parts]
    df = df[df["brand"].str.len() >= 3]
    df["norm"] = df["brand"].map(norm)
    df = df[df["norm"].str.len() >= 3]
    df["composition"] = (df["comp1"].fillna("").str.strip() + " + " + df["comp2"].fillna("").str.strip()).str.strip(
        " +"
    )
    df["comp_strengths"] = (
        df["composition"]
        .str.findall(r"\((\d+(?:\.\d+)?\s*(?:mg|mcg|g|ml|iu|%))\)")
        .map(lambda xs: [x.replace(" ", "").lower() for x in xs])
    )

    def agg_strengths(g: pd.DataFrame) -> str:
        s = {x for x in g["strength"].dropna()} | {x for xs in g["comp_strengths"] for x in xs}
        return "|".join(sorted(s, key=lambda v: (len(v), v))[:12])

    g = df.groupby("norm", sort=False)
    out = g.agg(
        name=("name", "first"),
        brand=("brand", "first"),
        manufacturer=("manufacturer", "first"),
        form=("form", "first"),
        composition=("composition", "first"),
        pack=("pack", "first"),
        price=("price", "min"),
    ).reset_index()
    out["strengths"] = g.apply(agg_strengths, include_groups=False).values
    out.insert(0, "id", range(1, len(out) + 1))
    out = out[["id", "name", "brand", "norm", "manufacturer", "form", "composition", "strengths", "pack", "price"]]
    out["composition"] = out["composition"].str.slice(0, 300)
    print(f"raw rows {n0:,} -> active {len(df):,} -> distinct brands {len(out):,}")

    url = get_settings().database_url.replace("postgresql+psycopg://", "postgresql://", 1)
    t0 = time.perf_counter()
    with psycopg.connect(url) as conn, conn.cursor() as cur:
        cur.execute("TRUNCATE medicines")
        buf = io.StringIO()
        out.to_csv(buf, index=False, header=False, na_rep="\\N")
        buf.seek(0)
        cols = "id, name, brand, norm, manufacturer, form, composition, strengths, pack, price_inr"
        with cur.copy(f"COPY medicines ({cols}) FROM STDIN WITH (FORMAT csv, NULL '\\N')") as cp:
            while chunk := buf.read(1 << 20):
                cp.write(chunk)
        cur.execute("ANALYZE medicines")
        conn.commit()
    print(f"loaded {len(out):,} medicines in {time.perf_counter() - t0:.1f}s")


if __name__ == "__main__":
    main()
