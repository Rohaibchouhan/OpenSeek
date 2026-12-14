"""Simple bounded in-memory TTL cache for search results and fetched pages."""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Generic, TypeVar

T = TypeVar("T")


@dataclass
class _Entry(Generic[T]):
    value: T
    expires_at: float


class TTLCache(Generic[T]):
    """In-memory key-value cache with TTL expiration and max-entry eviction."""

    def __init__(self, ttl_seconds: int = 300, max_entries: int = 256, enabled: bool = True) -> None:
        self._ttl = ttl_seconds
        self._max_entries = max_entries
        self._enabled = enabled
        self._store: dict[str, _Entry[T]] = {}

    def get(self, key: str) -> T | None:
        if not self._enabled:
            return None
        entry = self._store.get(key)
        if entry is None:
            return None
        if time.monotonic() >= entry.expires_at:
            self._store.pop(key, None)
            return None
        return entry.value

    def set(self, key: str, value: T) -> None:
        if not self._enabled:
            return
        if len(self._store) >= self._max_entries and key not in self._store:
            # Evict oldest inserted entry.
            oldest_key = next(iter(self._store))
            self._store.pop(oldest_key, None)
        self._store[key] = _Entry(value=value, expires_at=time.monotonic() + self._ttl)

    def clear(self) -> None:
        self._store.clear()
