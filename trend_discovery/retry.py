"""Retry with exponential backoff (3 retries, 1 → 2 → 4 seconds)."""
from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from typing import TypeVar

import aiohttp

T = TypeVar("T")

#: errors worth retrying: network hiccups and timeouts, not 4xx/parse errors
RETRYABLE: tuple[type[BaseException], ...] = (
    aiohttp.ClientError,
    asyncio.TimeoutError,
    ConnectionError,
    OSError,
)

DEFAULT_RETRIES = 3
DEFAULT_BASE_DELAY = 1.0


async def with_retries(
    operation: Callable[[], Awaitable[T]],
    *,
    retries: int = DEFAULT_RETRIES,
    base_delay: float = DEFAULT_BASE_DELAY,
    logger: logging.Logger | None = None,
    label: str = "operation",
    retry_on: tuple[type[BaseException], ...] = RETRYABLE,
) -> T:
    """Run ``operation`` retrying on transient errors with backoff 1, 2, 4…s."""
    log = logger or logging.getLogger("trend_discovery")
    attempts = max(0, retries) + 1
    last_error: BaseException | None = None

    for attempt in range(attempts):
        try:
            return await operation()
        except retry_on as exc:  # noqa: PERF203 - retry loop is the point
            last_error = exc
            if attempt >= attempts - 1:
                break
            delay = base_delay * (2 ** attempt)
            log.warning(
                "%s failed (attempt %d/%d): %s — retrying in %.1fs",
                label,
                attempt + 1,
                attempts,
                exc,
                delay,
            )
            await asyncio.sleep(delay)

    assert last_error is not None
    raise last_error
