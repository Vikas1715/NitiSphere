"""Small in-memory sliding-window rate limiter (per user or IP). Adequate for a single Render instance."""
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request

_hits: dict = defaultdict(deque)


def rate_limit(name: str, limit: int, window_seconds: int = 60):
    def dep(request: Request):
        user = getattr(request.state, "user", None)
        ident = user.id if user else (request.client.host if request.client else "anon")
        key = (name, ident)
        now = time.monotonic()
        q = _hits[key]
        while q and now - q[0] > window_seconds:
            q.popleft()
        if len(q) >= limit:
            raise HTTPException(429, f"Too many requests. Please wait and try again (limit {limit}/{window_seconds}s).")
        q.append(now)
    return dep


def reset_rate_limits():
    _hits.clear()
