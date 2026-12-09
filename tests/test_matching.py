from app.services.matching import MedicineIndex, parse_strength, phonetic

ROWS = [
    {
        "id": 1,
        "brand": "Augmentin Duo",
        "strengths": "625|1000",
        "form": "tablet",
        "composition": "Amoxycillin + Clavulanic Acid",
    },
    {"id": 2, "brand": "Azithral", "strengths": "250mg|500mg", "form": "tablet", "composition": "Azithromycin"},
    {"id": 3, "brand": "Dolo", "strengths": "500mg|650mg", "form": "tablet", "composition": "Paracetamol"},
    {"id": 4, "brand": "Pantocid", "strengths": "40mg", "form": "tablet", "composition": "Pantoprazole"},
    {"id": 5, "brand": "Pantop", "strengths": "40mg", "form": "tablet", "composition": "Pantoprazole"},
    {"id": 6, "brand": "Zithrin", "strengths": "500mg", "form": "tablet", "composition": "Azithromycin"},
]
IX = MedicineIndex(ROWS)


def test_exact_match_scores_highest() -> None:
    top = IX.match("Dolo", None, "650mg")[0]
    assert top.name == "Dolo" and top.score > 0.95 and top.strength_ok is True


def test_misspelling_still_finds_brand() -> None:
    assert IX.match("Azithrall")[0].name == "Azithral"
    assert IX.match("Pantocd")[0].name == "Pantocid"


def test_alternatives_are_used() -> None:
    assert IX.match("Xqzv", ["Dolo"])[0].name == "Dolo"


def test_wrong_strength_is_penalised() -> None:
    good = IX.match("Dolo", None, "650")[0]
    bad = IX.match("Dolo", None, "900mg")[0]
    assert bad.strength_ok is False and bad.score < good.score


def test_returns_at_most_top_k_unique() -> None:
    res = IX.match("Pant", None, None, top_k=3)
    assert len(res) <= 3 and len({c.name for c in res}) == len(res)


def test_garbage_returns_nothing() -> None:
    assert IX.match("123 !!") == []


def test_strength_parsing_and_phonetics() -> None:
    assert parse_strength("500 mg") == "500mg" and parse_strength("650") == "650" and parse_strength("") is None
    assert phonetic("Zithrin") and phonetic("Phone") == phonetic("Fone")
