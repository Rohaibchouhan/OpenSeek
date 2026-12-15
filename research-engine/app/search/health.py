"""Per-provider health tracking and circuit breaker."""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Literal

CircuitState = Literal["closed", "open", "half_open"]


@dataclass
class ProviderHealthSnapshot:
    """Sanitized diagnostic snapshot for a search provider."""

    name: str
    state: CircuitState
    available: bool
    successes: int
    failures: int
    rate_limits: int
    consecutive_failures: int
    last_error: str | None = None


class ProviderCircuitBreaker:
    """Tracks provider health metrics and temporarily trips on repeated failures."""

    def __init__(
        self,
        name: str,
        *,
        failure_threshold: int = 3,
        cooldown_seconds: float = 30.0,
    ) -> None:
        self.name = name
        self._threshold = failure_threshold
        self._cooldown = cooldown_seconds
        self._state: CircuitState = "closed"
        self._opened_at: float | None = None
        self.successes = 0
        self.failures = 0
        self.rate_limits = 0
        self.consecutive_failures = 0
        self.last_error: str | None = None

    @property
    def state(self) -> CircuitState:
        if self._state == "open" and self._opened_at is not None:
            if time.monotonic() - self._opened_at >= self._cooldown:
                self._state = "half_open"
        return self._state

    def allow_request(self) -> bool:
        """Return True if the provider can accept a request."""
        return self.state != "open"

    def record_success(self) -> None:
        self.successes += 1
        self.consecutive_failures = 0
        self.last_error = None
        self._state = "closed"
        self._opened_at = None

    def record_failure(self, error: str, *, rate_limited: bool = False) -> None:
        self.failures += 1
        if rate_limited:
            self.rate_limits += 1
        self.consecutive_failures += 1
        self.last_error = error[:200]
        if self._state == "half_open" or self.consecutive_failures >= self._threshold:
            self._state = "open"
            self._opened_at = time.monotonic()

    def snapshot(self) -> ProviderHealthSnapshot:
        current = self.state
        return ProviderHealthSnapshot(
            name=self.name,
            state=current,
            available=current != "open",
            successes=self.successes,
            failures=self.failures,
            rate_limits=self.rate_limits,
            consecutive_failures=self.consecutive_failures,
            last_error=self.last_error,
        )
