"""Bounded exponential backoff retry policy with jitter and error classification."""

from __future__ import annotations

import asyncio
import random
from dataclasses import dataclass
from typing import Awaitable, Callable, TypeVar

T = TypeVar("T")


class SearchError(RuntimeError):
    """Base error raised when a search provider fails or is misconfigured."""


class RetryableSearchError(SearchError):
    """Transient error (e.g., HTTP 429 rate limit or network timeout) safe to retry."""

    def __init__(self, message: str, *, rate_limited: bool = False) -> None:
        super().__init__(message)
        self.rate_limited = rate_limited


class NonRetryableSearchError(SearchError):
    """Permanent or anti-bot error (e.g., HTTP 202 CAPTCHA, HTTP 403, invalid query) not retried."""


@dataclass(frozen=True)
class RetryOutcome:
    """Retry execution metadata alongside the result."""

    attempts: int
    retries: int


async def execute_with_retry(
    operation: Callable[[], Awaitable[T]],
    *,
    max_retries: int = 2,
    initial_delay: float = 1.0,
    max_delay: float = 8.0,
    overall_timeout: float = 30.0,
) -> tuple[T, RetryOutcome]:
    """Execute `operation` with bounded exponential backoff + jitter and overall timeout."""

    async def _run_loop() -> tuple[T, RetryOutcome]:
        attempts = 0
        while True:
            attempts += 1
            try:
                result = await operation()
                return result, RetryOutcome(attempts=attempts, retries=attempts - 1)
            except asyncio.CancelledError:
                raise
            except RetryableSearchError:
                if attempts > max_retries:
                    raise
                base = min(max_delay, initial_delay * (2 ** (attempts - 1)))
                jitter = random.uniform(0.0, min(0.5, base * 0.3))
                await asyncio.sleep(min(max_delay, base + jitter))

    return await asyncio.wait_for(_run_loop(), timeout=overall_timeout)
