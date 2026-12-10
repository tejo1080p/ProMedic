"""The saved-answer key must fit the llm_cache.key column (VARCHAR(64)); it never did before, so sample answers were never saved."""

from app.services import vision


def _key_for(monkeypatch, jpeg: bytes, cache_id: str | None) -> str:
    seen: dict = {}

    def fake_get(key: str):
        seen["key"] = key
        return {"page": {"doctor_name": "", "date": "", "lines": []}, "model": "m"}

    monkeypatch.setattr(vision, "_cache_get", fake_get)
    monkeypatch.setenv("LLM_CACHE_ENABLED", "true")
    from app.core.config import get_settings

    get_settings.cache_clear()
    vision.read_page(jpeg, cache=True, cache_id=cache_id)
    return seen["key"]


def test_cache_key_fits_the_column(monkeypatch) -> None:
    assert len(_key_for(monkeypatch, b"abc", None)) <= 64
    assert len(_key_for(monkeypatch, b"abc", "messy")) <= 64


def test_sample_key_ignores_image_bytes(monkeypatch) -> None:
    assert _key_for(monkeypatch, b"one", "clear") == _key_for(monkeypatch, b"two", "clear")
    assert _key_for(monkeypatch, b"one", "clear") != _key_for(monkeypatch, b"one", "messy")
