"""Global token-bucket rate limiter for API calls."""

from __future__ import annotations

import threading
import time


class TokenBucketRateLimiter:
    """Thread-safe token-bucket rate limiter.

    Allows at most `rpm` requests per minute, with bursts up to `burst` tokens.
    """

    def __init__(self, rpm: int = 30, burst: int | None = None):
        self._rpm = rpm
        self._burst = burst or max(rpm // 3, 1)
        self._tokens = float(self._burst)
        self._interval = 60.0 / rpm
        self._last_refill = time.monotonic()
        self._lock = threading.Lock()

    def acquire(self, timeout: float = 120.0) -> bool:
        """Block until a token is available. Returns False on timeout."""
        deadline = time.monotonic() + timeout
        while True:
            with self._lock:
                self._refill()
                if self._tokens >= 1.0:
                    self._tokens -= 1.0
                    return True
                wait = self._interval - (time.monotonic() - self._last_refill)
            wait = max(wait, 0.05)
            if time.monotonic() + wait > deadline:
                return False
            time.sleep(min(wait, 0.5))

    def _refill(self) -> None:
        now = time.monotonic()
        elapsed = now - self._last_refill
        new_tokens = elapsed / self._interval
        self._tokens = min(self._tokens + new_tokens, float(self._burst))
        self._last_refill = now

    @property
    def rpm(self) -> int:
        return self._rpm

    @rpm.setter
    def rpm(self, value: int) -> None:
        with self._lock:
            self._rpm = value
            self._interval = 60.0 / value
            self._burst = max(value // 3, 1)


# Global instance — shared across all agents
global_limiter = TokenBucketRateLimiter(rpm=30)
