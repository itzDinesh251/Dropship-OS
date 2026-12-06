"""Base class for all trend sources.

Every source gets: polite per-domain rate limiting (1-2 s between requests),
exponential-backoff retries (3 retries, 1 → 2 → 4 s), a real User-Agent, and
graceful degradation — if a source ultimately fails it logs a warning and
returns [] instead of breaking the run.
"""
from __future__ import annotations

import abc
import json
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import aiohttp

from ..models import RawSignal
from ..rate_limit import RateLimiter
from ..retry import with_retries

DEFAULT_USER_AGENT = "TrendBot/1.0 (+https://example.com/bot)"

#: HTTP statuses that are worth retrying
_RETRYABLE_STATUS = frozenset({408, 425, 429, 500, 502, 503, 504})


class FatalHTTPError(Exception):
    """An HTTP failure that should not be retried (403, 404, …)."""

    def __init__(self, status: int, url: str) -> None:
        super().__init__(f"HTTP {status} from {url}")
        self.status = status
        self.url = url


def extract_json_blob(text: str, marker: str) -> Any | None:
    """Parse the JSON object that follows ``marker`` in an HTML page.

    Handles blobs like ``var ytInitialData = {...};`` without regex
    fragility by using JSONDecoder.raw_decode.
    """
    idx = text.find(marker)
    if idx < 0:
        return None
    idx += len(marker)
    while idx < len(text) and text[idx] in " \t\r\n=":
        idx += 1
    try:
        value, _ = json.JSONDecoder().raw_decode(text[idx:])
    except json.JSONDecodeError:
        return None
    return value


class BaseSource(abc.ABC):
    """One trend source. Subclasses implement :meth:`_gather`."""

    name: str = "base"
    platform: str = "base"
    host: str = "example.com"

    def __init__(
        self,
        *,
        session: aiohttp.ClientSession | None = None,
        rate_limiter: RateLimiter | None = None,
        logger: logging.Logger | None = None,
        user_agent: str = DEFAULT_USER_AGENT,
        timeout: float = 20.0,
        retries: int = 3,
        retry_base_delay: float = 1.0,
    ) -> None:
        self._session = session
        self.rate_limiter = rate_limiter or RateLimiter()
        self.log = logger or logging.getLogger("trend_discovery")
        self.user_agent = user_agent
        self.timeout = float(timeout)
        self.retries = int(retries)
        self.retry_base_delay = float(retry_base_delay)

    # -- public API -----------------------------------------------------------

    async def gather(self) -> list[RawSignal]:
        """Fetch signals, retrying transient failures; never raises."""
        try:
            return await with_retries(
                self._throttled_gather,
                retries=self.retries,
                base_delay=self.retry_base_delay,
                logger=self.log,
                label=f"source:{self.name}",
            )
        except Exception as exc:  # noqa: BLE001 - graceful degradation is the contract
            self.log.warning("source %s failed, continuing without it: %s", self.name, exc)
            return []

    async def _throttled_gather(self) -> list[RawSignal]:
        await self.rate_limiter.wait(self.host)
        return await self._gather()

    @abc.abstractmethod
    async def _gather(self) -> list[RawSignal]:
        """Fetch and parse one source. Raise to trigger retries / fallback."""

    # -- HTTP helpers ---------------------------------------------------------

    @asynccontextmanager
    async def _open_session(self) -> AsyncIterator[aiohttp.ClientSession]:
        if self._session is not None:
            yield self._session
            return
        timeout = aiohttp.ClientTimeout(total=self.timeout)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            yield session

    def _headers(self, extra: dict[str, str] | None = None) -> dict[str, str]:
        headers = {
            "User-Agent": self.user_agent,
            "Accept": "text/html,application/json;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
        }
        if extra:
            headers.update(extra)
        return headers

    async def _get_text(self, url: str, *, params: dict[str, Any] | None = None,
                        headers: dict[str, str] | None = None) -> str:
        async with self._open_session() as session:
            async with session.get(url, params=params, headers=self._headers(headers),
                                   timeout=aiohttp.ClientTimeout(total=self.timeout)) as resp:
                if resp.status >= 400:
                    if resp.status in _RETRYABLE_STATUS:
                        raise aiohttp.ClientResponseError(
                            resp.request_info, resp.history,
                            status=resp.status, message=f"retryable HTTP {resp.status}",
                        )
                    raise FatalHTTPError(resp.status, str(resp.url))
                return await resp.text()

    async def _get_json(self, url: str, *, params: dict[str, Any] | None = None,
                        headers: dict[str, str] | None = None) -> Any:
        text = await self._get_text(url, params=params, headers=headers)
        return json.loads(text)


def as_number(value: Any, default: float = 0.0) -> float:
    """Best-effort numeric coercion from API/page values ("1,234", "45%", …)."""
    if isinstance(value, (int, float)):
        return float(value)
    if value is None:
        return default
    text = str(value)
    digits = []
    seen_digit = False
    for ch in text:
        if ch.isdigit() or (ch in "+-" and not digits) or (ch == "." and seen_digit):
            digits.append(ch)
            if ch.isdigit():
                seen_digit = True
    if not digits:
        return default
    try:
        return float("".join(digits))
    except ValueError:
        return default
