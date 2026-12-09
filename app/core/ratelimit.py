"""Simple per-client rate limiting for LLM endpoints (slowapi). Render sits behind a proxy, so use X-Forwarded-For."""

from slowapi import Limiter
from starlette.requests import Request


def client_ip(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for")
    if fwd:
        return fwd.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


limiter = Limiter(key_func=client_ip)
