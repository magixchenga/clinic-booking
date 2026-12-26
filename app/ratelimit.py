import threading
import time
from collections import defaultdict, deque

from fastapi import Request


class RateLimiter:
    """Sliding-window limiter, in-memory (fine for one instance; use Redis when scaling out)."""

    def __init__(self):
        self._hits: dict[str, deque] = defaultdict(deque)
        self._lock = threading.Lock()

    def _prune(self, q: deque, window: float, now: float) -> None:
        while q and q[0] <= now - window:
            q.popleft()

    def allow(self, key: str, limit: int, window: float) -> bool:
        """Record a hit; False if the caller is over the limit."""
        now = time.monotonic()
        with self._lock:
            if len(self._hits) > 20000:  # crude memory bound
                self._hits.clear()
            q = self._hits[key]
            self._prune(q, window, now)
            if len(q) >= limit:
                return False
            q.append(now)
            return True

    def failures(self, key: str, window: float) -> int:
        now = time.monotonic()
        with self._lock:
            q = self._hits.get(key)
            if not q:
                return 0
            self._prune(q, window, now)
            return len(q)

    def fail(self, key: str) -> None:
        with self._lock:
            self._hits[key].append(time.monotonic())

    def clear(self, key: str) -> None:
        with self._lock:
            self._hits.pop(key, None)

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


limiter = RateLimiter()


def client_ip(request: Request) -> str:
    # Behind Cloudflare -> Render. Cloudflare overwrites CF-Connecting-IP, so it can't be spoofed through the
    # proxy; XFF is client-controlled in part. Rate limiting is one layer, never the only one.
    cf = request.headers.get("cf-connecting-ip")
    if cf:
        return cf.strip()
    xff = request.headers.get("x-forwarded-for")
    return xff.split(",")[0].strip() if xff else (request.client.host if request.client else "unknown")
