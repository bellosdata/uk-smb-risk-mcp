"""In-memory async TTL cache and sliding-window rate limiter."""

import asyncio
import time
from collections import deque
from typing import Any


class AsyncTTLCache:
    """Lightweight in-memory TTL cache to avoid redundant upstream API calls."""

    def __init__(self, ttl_seconds: int = 3600, max_size: int = 2048) -> None:
        self._ttl = ttl_seconds
        self._max_size = max_size
        self._store: dict[str, tuple[float, Any]] = {}

    def get(self, key: str) -> Any | None:
        item = self._store.get(key)
        if item is None:
            return None
        expires_at, value = item
        if time.monotonic() >= expires_at:
            self._store.pop(key, None)
            return None
        return value

    def set(self, key: str, value: Any, ttl_seconds: int | None = None) -> None:
        if len(self._store) >= self._max_size:
            self._evict_expired_or_oldest()
        ttl = self._ttl if ttl_seconds is None else ttl_seconds
        self._store[key] = (time.monotonic() + ttl, value)

    def clear(self) -> None:
        self._store.clear()

    def _evict_expired_or_oldest(self) -> None:
        now = time.monotonic()
        expired = [k for k, (exp, _) in self._store.items() if exp <= now]
        for key in expired:
            self._store.pop(key, None)
        if len(self._store) >= self._max_size and self._store:
            oldest_key = min(self._store, key=lambda k: self._store[k][0])
            self._store.pop(oldest_key, None)


class SlidingWindowRateLimiter:
    """Async sliding-window limiter (e.g., Companies House 600 req / 5 min)."""

    def __init__(self, max_requests: int, window_seconds: float) -> None:
        self._max_requests = max_requests
        self._window = window_seconds
        self._timestamps: deque[float] = deque()
        self._lock = asyncio.Lock()

    async def acquire(self) -> None:
        while True:
            async with self._lock:
                now = time.monotonic()
                while self._timestamps and (now - self._timestamps[0]) >= self._window:
                    self._timestamps.popleft()

                if len(self._timestamps) < self._max_requests:
                    self._timestamps.append(now)
                    return

                sleep_for = self._window - (now - self._timestamps[0]) + 0.05

            await asyncio.sleep(max(0.05, sleep_for))
