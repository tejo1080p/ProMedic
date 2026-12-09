"""Constrain a model's reading of a medicine name to real medicines.

Score of a candidate = 0.75 * fuzzy similarity (RapidFuzz WRatio on letters/digits) + 0.25 * phonetic similarity
(Jaro-Winkler on Metaphone codes of the first word), minus a penalty when the written strength does not exist for
that brand. Handwriting errors are usually visual (a/o, n/u, l/i) or sound-alike, so both signals help.
"""

import logging
import re
import threading
from dataclasses import dataclass, field

import jellyfish
from rapidfuzz import fuzz, process

logger = logging.getLogger(__name__)

STRENGTH_PENALTY = 0.12
NUM_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(mg|mcg|g|ml|iu|%|gm)?", re.IGNORECASE)


def norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


def letters(s: str) -> str:
    return re.sub(r"[^a-z]", "", (s or "").lower())


def phonetic(s: str) -> str:
    first = re.split(r"[\s\-/]+", (s or "").strip())[0] if s else ""
    w = letters(first)
    return jellyfish.metaphone(w) if w else ""


def parse_strength(text: str | None) -> str | None:
    """'500 mg' -> '500mg'; '650' -> '650'"""
    if not text:
        return None
    m = NUM_RE.search(text)
    if not m:
        return None
    return m.group(1) + (m.group(2).lower().replace("gm", "g") if m.group(2) else "")


@dataclass
class Candidate:
    name: str
    score: float
    fuzzy: float
    phonetic: float
    strength_ok: bool | None = None
    form: str | None = None
    strengths: list[str] = field(default_factory=list)
    composition: str | None = None
    medicine_id: int | None = None


class MedicineIndex:
    def __init__(self, rows: list[dict]):
        """rows: dicts with id, brand, strengths (pipe string), form, composition."""
        self.rows = rows
        self.keys = [norm(r["brand"]) for r in rows]
        self.letters = [letters(r["brand"]) for r in rows]
        self.codes: dict[str, list[int]] = {}
        for i, r in enumerate(rows):
            code = phonetic(r["brand"])
            if code:
                self.codes.setdefault(code, []).append(i)

    @classmethod
    def from_names(cls, names: list[str]) -> "MedicineIndex":
        return cls(
            [{"id": i, "brand": n, "strengths": "", "form": None, "composition": None} for i, n in enumerate(names)]
        )

    def _score(self, query: str, i: int) -> tuple[float, float]:
        q_l = letters(query)
        fuzzy = fuzz.WRatio(q_l, self.letters[i]) / 100.0 if q_l else 0.0
        qc, cc = phonetic(query), phonetic(self.rows[i]["brand"])
        ph = jellyfish.jaro_winkler_similarity(qc, cc) if qc and cc else 0.0
        return fuzzy, ph

    def match(
        self, guess: str, alternatives: list[str] | None = None, strength: str | None = None, top_k: int = 3
    ) -> list[Candidate]:
        queries = [q for q in [guess, *(alternatives or [])] if q and letters(q)]
        if not queries:
            return []
        want = parse_strength(strength)
        pool: dict[int, tuple[float, float]] = {}
        for rank, q in enumerate(queries[:4]):
            weight = 1.0 if rank == 0 else 0.93  # alternatives count a little less than the main guess
            for _, _, i in process.extract(letters(q), self.letters, scorer=fuzz.WRatio, limit=12, score_cutoff=55):
                f, p = self._score(q, i)
                f, p = f * weight, p * weight
                if i not in pool or (0.75 * f + 0.25 * p) > (0.75 * pool[i][0] + 0.25 * pool[i][1]):
                    pool[i] = (f, p)
            code = phonetic(q)
            for i in self.codes.get(code, [])[:60]:
                f, p = self._score(q, i)
                f, p = f * weight, p * weight
                if i not in pool or (0.75 * f + 0.25 * p) > (0.75 * pool[i][0] + 0.25 * pool[i][1]):
                    pool[i] = (f, p)
        out: list[Candidate] = []
        for i, (f, p) in pool.items():
            row = self.rows[i]
            strengths = [s for s in (row.get("strengths") or "").split("|") if s]
            ok: bool | None = None
            score = 0.75 * f + 0.25 * p
            if want and strengths:
                digits = re.sub(r"[a-z%]", "", want)
                ok = want in strengths or any(re.sub(r"[a-z%]", "", s) == digits for s in strengths)
                if not ok:
                    score -= STRENGTH_PENALTY
            q0 = letters(queries[0])
            if q0 and q0 == self.letters[i]:
                score += 0.05  # exact brand-name match
            score -= 0.002 * max(0, len(self.letters[i]) - len(q0))  # prefer the plainer brand on ties
            out.append(
                Candidate(
                    name=row["brand"],
                    score=round(max(score, 0.0), 4),
                    fuzzy=round(f, 3),
                    phonetic=round(p, 3),
                    strength_ok=ok,
                    form=row.get("form"),
                    strengths=strengths[:6],
                    composition=row.get("composition"),
                    medicine_id=row.get("id"),
                )
            )
        # collapse duplicate display names, keep best
        best: dict[str, Candidate] = {}
        for c in sorted(out, key=lambda c: c.score, reverse=True):
            best.setdefault(c.name.lower(), c)
        return list(best.values())[:top_k]


_INDEX: MedicineIndex | None = None
_LOCK = threading.Lock()


def get_index() -> MedicineIndex:
    """Medicine index built once from Postgres (about 190k brands, ~40 MB)."""
    global _INDEX
    with _LOCK:
        if _INDEX is None:
            from sqlalchemy import text

            from app.core.db import get_engine

            with get_engine().connect() as c:
                rows = [
                    dict(r._mapping)
                    for r in c.execute(text("SELECT id, brand, strengths, form, composition FROM medicines"))
                ]
            logger.info("medicine index loaded: %d brands", len(rows))
            _INDEX = MedicineIndex(rows)
        return _INDEX
