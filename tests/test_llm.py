import pytest
from pydantic import BaseModel

from app.services import llm


class Out(BaseModel):
    answer: str


def test_falls_back_to_next_provider(monkeypatch):
    calls = []

    def groq(model, system, prompt, schema):
        calls.append("groq")
        raise RuntimeError("429")

    def gemini(model, system, prompt, schema):
        calls.append(model)
        return Out(answer="ok")

    monkeypatch.setattr(llm, "_groq", groq)
    monkeypatch.setattr(llm, "_gemini", gemini)
    monkeypatch.setattr(llm, "_chain", lambda tier: [("groq", "g"), ("gemini", "m1")])
    r = llm.complete("hi", Out, use_cache=False)
    assert r.data.answer == "ok" and r.provider == "gemini" and calls == ["groq", "m1"]


def test_raises_when_every_provider_fails(monkeypatch):
    monkeypatch.setattr(llm, "_groq", lambda *a: (_ for _ in ()).throw(RuntimeError("x")))
    monkeypatch.setattr(llm, "_chain", lambda tier: [("groq", "g")])
    with pytest.raises(llm.LlmUnavailableError):
        llm.complete("hi", Out, use_cache=False)


def test_no_provider_configured(monkeypatch):
    monkeypatch.setattr(llm, "_chain", lambda tier: [])
    with pytest.raises(llm.LlmUnavailableError):
        llm.complete("hi", use_cache=False)


def test_cache_key_depends_on_prompt_and_schema():
    assert llm._cache_key("strong", Out, "", "a") != llm._cache_key("strong", Out, "", "b")
    assert llm._cache_key("strong", Out, "", "a") != llm._cache_key("strong", None, "", "a")


def test_rag_module_can_import_the_llm_layer():
    import importlib

    assert importlib.import_module("app.services.llm").complete
