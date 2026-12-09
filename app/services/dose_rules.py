"""Expand prescription shorthand into plain timings and flag impossible values.

Handles: OD, BD/BID, TDS/TID, QID, HS, SOS/PRN, AC/PC, "1-0-1" style patterns (also "1/2-0-1", "1-1-1-1"),
and duration phrases ("x 5 days", "for 1 week", "2 weeks", "1 month").
"""

import re
from dataclasses import dataclass, field

MAX_UNITS_PER_DOSE = 4.0  # more than 4 tablets in one dose is flagged
MAX_UNITS_PER_DAY = 12.0
MAX_DURATION_DAYS = 180

ABBREVIATIONS: dict[str, tuple[tuple[float, float, float], str]] = {
    "od": ((1, 0, 0), "once daily"),
    "qd": ((1, 0, 0), "once daily"),
    "bd": ((1, 0, 1), "twice daily"),
    "bid": ((1, 0, 1), "twice daily"),
    "tds": ((1, 1, 1), "three times daily"),
    "tid": ((1, 1, 1), "three times daily"),
    "qid": ((1, 1, 1), "four times daily"),
    "hs": ((0, 0, 1), "at bedtime"),
    "qhs": ((0, 0, 1), "at bedtime"),
    "sos": ((0, 0, 0), "only if needed"),
    "prn": ((0, 0, 0), "only if needed"),
    "stat": ((1, 0, 0), "immediately, once"),
}
TIMING_WORDS = {
    "ac": "before food",
    "a/c": "before food",
    "pc": "after food",
    "p/c": "after food",
    "before food": "before food",
    "after food": "after food",
    "with food": "with food",
    "empty stomach": "on an empty stomach",
}
FRACTIONS = {"1/2": 0.5, "½": 0.5, "1/4": 0.25, "¼": 0.25, "3/4": 0.75, "¾": 0.75, "1½": 1.5, "1 1/2": 1.5}
PATTERN_RE = re.compile(
    r"(?<![\w/])((?:\d+(?:\.\d+)?|1/2|1/4|3/4|½|¼|¾|1½)(?:\s*[-–]\s*(?:\d+(?:\.\d+)?|1/2|1/4|3/4|½|¼|¾|1½)){2,3})(?![\w/])"
)
DURATION_RE = re.compile(
    r"(?:x|×|for|\bfor\s+)?\s*(\d{1,3})\s*(day|days|d|week|weeks|wk|wks|month|months|mo)\b", re.IGNORECASE
)


@dataclass
class DoseResult:
    morning: float = 0.0
    afternoon: float = 0.0
    night: float = 0.0
    frequency_code: str | None = None
    plain: str = ""
    duration_days: int | None = None
    timing: str | None = None
    as_needed: bool = False
    warnings: list[str] = field(default_factory=list)

    @property
    def per_day(self) -> float:
        return self.morning + self.afternoon + self.night


def _num(token: str) -> float:
    token = token.strip()
    if token in FRACTIONS:
        return FRACTIONS[token]
    return float(token)


def parse_pattern(text: str) -> tuple[float, float, float] | None:
    """'1-0-1' -> (1, 0, 1); 'QID-style' 4-part patterns are folded into 3 slots (morning, afternoon+evening, night)."""
    m = PATTERN_RE.search(text or "")
    if not m:
        return None
    parts = [_num(p) for p in re.split(r"\s*[-–]\s*", m.group(1))]
    if len(parts) == 3:
        return parts[0], parts[1], parts[2]
    return parts[0], parts[1] + parts[2], parts[3]


def parse_duration(text: str) -> int | None:
    m = DURATION_RE.search(text or "")
    if not m:
        return None
    n, unit = int(m.group(1)), m.group(2).lower()
    if unit.startswith(("week", "wk")):
        return n * 7
    if unit.startswith("mo"):
        return n * 30
    return n


def _describe(m: float, a: float, n: float) -> str:
    def fmt(x: float) -> str:
        return "½" if x == 0.5 else ("¼" if x == 0.25 else ("¾" if x == 0.75 else f"{x:g}"))

    slots = [(m, "morning"), (a, "afternoon"), (n, "night")]
    active = [f"{fmt(q)} in the {name}" for q, name in slots if q > 0]
    return ", ".join(active) if active else ""


def parse_dose(text: str, explicit_pattern: str | None = None, explicit_duration: str | None = None) -> DoseResult:
    """Combine a model-read dose pattern with any shorthand found in the line text."""
    res = DoseResult()
    blob = " ".join(filter(None, [explicit_pattern, text]))
    low = blob.lower()

    pattern = parse_pattern(explicit_pattern or "") or parse_pattern(text or "")
    if pattern:
        res.morning, res.afternoon, res.night = pattern
        res.frequency_code = "-".join(f"{x:g}" for x in pattern)
    else:
        for code, (slots, _) in ABBREVIATIONS.items():
            if re.search(rf"(?<![a-z]){re.escape(code)}(?![a-z])", low):
                res.frequency_code = code.upper()
                res.morning, res.afternoon, res.night = slots
                if code == "qid":
                    res.warnings.append(
                        "QID means four doses a day; shown as morning, afternoon and night (one slot "
                        "carries two doses)."
                    )
                    res.afternoon = 2.0
                break

    res.as_needed = bool(re.search(r"(?<![a-z])(sos|prn)(?![a-z])", low))
    for key, label in TIMING_WORDS.items():
        if re.search(rf"(?<![a-z]){re.escape(key)}(?![a-z])", low):
            res.timing = label
            break

    res.duration_days = parse_duration(explicit_duration or "") or parse_duration(text or "")

    # plain-language description
    parts = []
    if res.as_needed:
        parts.append("only when needed")
    desc = _describe(res.morning, res.afternoon, res.night)
    if desc:
        parts.append(desc)
    if res.timing:
        parts.append(res.timing)
    if res.duration_days:
        parts.append(f"for {res.duration_days} days")
    res.plain = "; ".join(parts)

    # impossible value checks
    for name, q in (("morning", res.morning), ("afternoon", res.afternoon), ("night", res.night)):
        if q > MAX_UNITS_PER_DOSE:
            res.warnings.append(f"{q:g} units in the {name} is unusually high. Please check the line.")
    if res.per_day > MAX_UNITS_PER_DAY:
        res.warnings.append(f"{res.per_day:g} units a day is unusually high. Please check the line.")
    if res.duration_days is not None and res.duration_days > MAX_DURATION_DAYS:
        res.warnings.append(f"A course of {res.duration_days} days is unusually long. Please check the line.")
    if res.duration_days is not None and res.duration_days <= 0:
        res.warnings.append("A course length of zero days is not possible.")
    return res
