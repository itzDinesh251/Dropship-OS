"""Polite rate limiting: 1-2 seconds between requests to the same domain."""
from __future__ import annotations

import asyncio
import random
import time
from collections.abc import Awaitable, Callable
from urllib.parse import urlparse

DEFAULT_MIN_DELAY = 1.0
DEFAULT_MAX_DELAY = 2.0


class RateLimiter:
    """Enforce a randomized 1-2 s gap between requests per domain.

    Different domains are limited independently so sources can run
    concurrently without hammering any single host.
    """

    def __init__(
        self,
        min_delay: float = DEFAULT_MIN_DELAY,
        max_delay: float = DEFAULT_MAX_DELAY,
        *,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
        rng: random.Random | None = None,
    ) -> None:
        if min_delay < 0 or max_delay < min_delay:
            raise ValueError("require 0 <= min_delay <= max_delay")
        self.min_delay = float(min_delay)
        self.max_delay = float(max_delay)
        self._clock = clock
        self._sleep = sleep
        self._rng = rng or random.Random()
        self._locks: dict[str, asyncio.Lock] = {}
        self._last_request: dict[str, float] = {}

    @staticmethod
    def domain_of(url_or_domain: str) -> str:
        text = (url_or_domain or "").strip()
        if "://" in text:
            return (urlparse(text).netloc or text).lower()
        return text.lower()

    async def wait(self, url_or_domain: str) -> float:
        """Block until this domain may be hit; returns the delay applied."""
        domain = self.domain_of(url_or_domain)
        lock = self._locks.setdefault(domain, asyncio.Lock())
        async with lock:
            now = self._clock()
            gap = self._rng.uniform(self.min_delay, self.max_delay)
            last = self._last_request.get(domain)
            delay = 0.0
            if last is not None:
                delay = max(0.0, last + gap - now)
            if delay > 0:
                await self._sleep(delay)
            self._last_request[domain] = self._clock()
            return delay
