from app.services import vision
from app.services.matching import MedicineIndex
from app.services.pipeline import build_line

IX = MedicineIndex(
    [
        {"id": 1, "brand": "Augmentin Duo", "strengths": "625", "form": "tablet", "composition": None},
        {"id": 2, "brand": "Dolo", "strengths": "650mg", "form": "tablet", "composition": None},
    ]
)


def _line(**kw) -> vision.RxLine:
    base = dict(
        raw_text="Tab. Dolo 650 TDS x 3 days",
        best_guess="Dolo",
        alternatives=[],
        strength="650",
        form="tablet",
        dose_pattern="TDS",
        duration="3 days",
        instructions="",
        confidence=0.95,
        bbox=[100, 50, 160, 900],
    )
    return vision.RxLine(**(base | kw))


def test_confident_exact_line_is_green_with_dose() -> None:
    ln = build_line(0, _line(), IX)
    assert ln.status == "green" and ln.medicine == "Dolo" and ln.duration_days == 3
    assert (ln.morning, ln.afternoon, ln.night) == (1, 1, 1)
    assert 0 < ln.bbox[2] <= 1 and 0 <= ln.bbox[0] <= 1


def test_unreadable_line_is_red_and_empty() -> None:
    ln = build_line(
        1, _line(raw_text="~~~", best_guess="", strength="", dose_pattern="", duration="", confidence=0.1), IX
    )
    assert ln.status == "red" and ln.medicine == "" and ln.candidates == []


def test_uncertain_guess_is_not_green() -> None:
    ln = build_line(2, _line(best_guess="Dalo", alternatives=["Dulo"], confidence=0.4), IX)
    assert ln.status in ("amber", "red")


def test_dose_warning_caps_green_to_amber() -> None:
    ln = build_line(3, _line(dose_pattern="9-0-9"), IX)
    assert ln.status == "amber" and ln.warnings
