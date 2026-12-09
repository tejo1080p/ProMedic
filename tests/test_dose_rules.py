import pytest

from app.services.dose_rules import parse_dose, parse_duration, parse_pattern


@pytest.mark.parametrize(
    "text,expected",
    [
        ("1-0-1", (1, 0, 1)),
        ("1-1-1", (1, 1, 1)),
        ("0-0-1", (0, 0, 1)),
        ("1/2-0-1/2", (0.5, 0, 0.5)),
        ("½-0-1", (0.5, 0, 1)),
        ("2-0-2", (2, 0, 2)),
        ("1-1-1-1", (1, 2, 1)),
    ],
)
def test_pattern(text, expected) -> None:
    assert parse_pattern(text) == expected


@pytest.mark.parametrize(
    "code,slots", [("OD", (1, 0, 0)), ("BD", (1, 0, 1)), ("TDS", (1, 1, 1)), ("HS", (0, 0, 1)), ("bid", (1, 0, 1))]
)
def test_abbreviations(code, slots) -> None:
    r = parse_dose(f"Tab. X 500 {code}")
    assert (r.morning, r.afternoon, r.night) == slots


def test_qid_means_four_doses() -> None:
    r = parse_dose("Cap. Y QID")
    assert r.per_day == 4 and r.warnings


def test_sos_is_as_needed() -> None:
    r = parse_dose("Tab. Dolo 650 SOS")
    assert r.as_needed and r.per_day == 0 and "only when needed" in r.plain


@pytest.mark.parametrize(
    "text,days",
    [("x 5 days", 5), ("for 1 week", 7), ("2 weeks", 14), ("1 month", 30), ("x 10 d", 10), ("no duration", None)],
)
def test_duration(text, days) -> None:
    assert parse_duration(text) == days


def test_timing_words() -> None:
    assert parse_dose("Tab. Pantocid 40 OD before food").timing == "before food"
    assert parse_dose("1-0-1 after food", None).timing == "after food"
    assert parse_dose("take pc").timing == "after food"


def test_strength_is_not_mistaken_for_dose_pattern() -> None:
    r = parse_dose("Tab. Augmentin 625 Duo")
    assert r.frequency_code is None and r.per_day == 0


def test_impossible_values_are_flagged() -> None:
    assert parse_dose("9-0-9").warnings
    assert parse_dose("1-0-1 x 400 days").warnings
    assert not parse_dose("1-0-1 x 5 days").warnings


def test_explicit_pattern_wins_over_text() -> None:
    r = parse_dose("Tab. A 10 OD", explicit_pattern="1-0-1", explicit_duration="3 days")
    assert (r.morning, r.night, r.duration_days) == (1, 1, 3)
