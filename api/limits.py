"""Per-IP sliding-window rate limit."""

import time
from collections import deque


class RateLimiter:
    # shortcut: in memory and per process; use a shared store if running several workers.
    def __init__(self, limit: int = 30, window: float = 60.0, clock=time.monotonic):
        self.limit, self.window, self.clock = limit, window, clock
        self.hits: dict[str, deque[float]] = {}
        self._swept = clock()

    def allow(self, key: str) -> bool:
        now = self.clock()
        if now - self._swept >= self.window:  # forget idle addresses
            self.hits = {k: q for k, q in self.hits.items() if now - q[-1] < self.window}
            self._swept = now
        q = self.hits.setdefault(key, deque())
        while q and now - q[0] >= self.window:
            q.popleft()
        if len(q) >= self.limit:
            return False
        q.append(now)
        return True
