"""Small in-process sliding-window rate limiter.

For production, put rate limiting in SAP API Management (or a shared Redis
counter). This local limiter is still useful as defence in depth, but it only
sees the traffic that reaches a single application instance.
"""

from __future__ import annotations

import threading
import time
from collections import deque
from dataclasses import dataclass


@dataclass(frozen=True)
class RateDecision:
    allowed: bool
    retry_after: int = 0


class SlidingWindowLimiter:
    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def check(self, key: str, limit: int, window_seconds: int) -> RateDecision:
        now = time.time()
        cutoff = now - window_seconds
        with self._lock:
            bucket = self._hits.setdefault(key, deque())
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= limit:
                retry_after = max(1, int(window_seconds - (now - bucket[0])))
                return RateDecision(allowed=False, retry_after=retry_after)
            bucket.append(now)
            return RateDecision(allowed=True)

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()
