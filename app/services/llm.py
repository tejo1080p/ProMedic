"""One LLM layer: Groq first, Gemini as fallback, optional structured output, cached in Postgres.

Every call has a timeout, one retry inside the SDK, then the next provider in the chain. Responses are cached by a
hash of (tier, schema, system, prompt), so a repeated question costs nothing and still works when a free quota runs out.
"""

import hashlib
import json
import logging
import time
from dataclasses import dataclass
from typing import Any, Literal

from pydantic import BaseModel

from app.core.config import get_settings

logger = logging.getLogger(__name__)
Tier = Literal["strong", "fast"]


class LlmUnavailableError(RuntimeError):
    """Every provider failed."""


@dataclass
class LlmResult:
    data: Any
    provider: str
    model: str
    cached: bool
    latency_ms: int


def _cache_key(tier: str, schema: type[BaseModel] | None, system: str, prompt: str) -> str:
    sig = json.dumps(schema.model_json_schema(), sort_keys=True) if schema else "text"
    return hashlib.sha256(json.dumps([tier, sig, system, prompt]).encode()).hexdigest()


def _cache_get(key: str) -> dict | None:
    try:
        from app.core.db import session_scope
        from app.models import LlmCache

        with session_scope() as s:
            row = s.get(LlmCache, key)
            return {"response": row.response, "provider": row.provider, "model": row.model} if row else None
    except Exception as e:  # the cache must never break a request
        logger.warning("llm cache read failed: %s", e)
        return None


def _cache_put(key: str, provider: str, model: str, response: dict) -> None:
    try:
        from app.core.db import session_scope
        from app.models import LlmCache

        with session_scope() as s:
            s.merge(LlmCache(key=key, provider=provider, model=model, response=response))
    except Exception as e:
        logger.warning("llm cache write failed: %s", e)


def _groq(model: str, system: str, prompt: str, schema: type[BaseModel] | None) -> Any:
    from groq import Groq

    s = get_settings()
    client = Groq(api_key=s.groq_api_key, timeout=s.llm_timeout_s, max_retries=1)
    sys_text = system
    kwargs: dict[str, Any] = {}
    if schema:
        sys_text = (
            (system + "\n" if system else "")
            + "Reply with only a JSON object that matches this JSON schema:\n"
            + json.dumps(schema.model_json_schema())
        )
        kwargs["response_format"] = {"type": "json_object"}
    messages = ([{"role": "system", "content": sys_text}] if sys_text else []) + [{"role": "user", "content": prompt}]
    out = client.chat.completions.create(model=model, messages=messages, temperature=0, **kwargs)
    text = (out.choices[0].message.content or "").strip()
    return schema.model_validate_json(text) if schema else text


def _gemini(model: str, system: str, prompt: str, schema: type[BaseModel] | None) -> Any:
    from google import genai
    from google.genai import types

    s = get_settings()
    client = genai.Client(api_key=s.gemini_api_key, http_options=types.HttpOptions(timeout=s.llm_timeout_s * 1000))
    cfg: dict[str, Any] = {"temperature": 0}
    if system:
        cfg["system_instruction"] = system
    if schema:
        cfg.update(response_mime_type="application/json", response_schema=schema)
    out = client.models.generate_content(model=model, contents=prompt, config=types.GenerateContentConfig(**cfg))
    return schema.model_validate_json(out.text) if schema else (out.text or "").strip()


def _chain(tier: Tier) -> list[tuple[str, str]]:
    s = get_settings()
    chain: list[tuple[str, str]] = []
    if s.groq_api_key:
        chain.append(("groq", s.groq_model if tier == "strong" else s.groq_fast_model))
    if s.gemini_api_key:
        chain += [("gemini", s.gemini_model), ("gemini", s.gemini_lite_model)]
    return chain


def complete(
    prompt: str, schema: type[BaseModel] | None = None, tier: Tier = "strong", system: str = "", use_cache: bool = True
) -> LlmResult:
    key = _cache_key(tier, schema, system, prompt)
    use_cache = use_cache and get_settings().llm_cache_enabled
    if use_cache:
        hit = _cache_get(key)
        if hit:
            value = hit["response"]["value"]
            return LlmResult(schema.model_validate(value) if schema else value, hit["provider"], hit["model"], True, 0)
    last: Exception | None = None
    for provider, model in _chain(tier):
        t0 = time.perf_counter()
        try:
            data = (_groq if provider == "groq" else _gemini)(model, system, prompt, schema)
        except Exception as e:  # rate limit, timeout, bad JSON: try the next one
            last = e
            logger.warning("llm %s/%s failed: %s", provider, model, type(e).__name__)
            continue
        ms = int((time.perf_counter() - t0) * 1000)
        if use_cache:
            _cache_put(key, provider, model, {"value": data.model_dump() if schema else data})
        return LlmResult(data, provider, model, False, ms)
    raise LlmUnavailableError(str(last) if last else "no LLM provider configured")
