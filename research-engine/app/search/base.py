"""Configurable search provider protocol."""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from app.search.models import SearchResultItem


@runtime_checkable
class SearchProvider(Protocol):
    """Interface implemented by all OpenSeek search backends."""

    @property
    def name(self) -> str:
        """Human-readable provider identifier."""
        ...

    async def health_check(self) -> bool:
        """Return True if the provider is ready to accept queries."""
        ...

    async def search_single(
        self,
        query: str,
        *,
        categories: list[str] | None = None,
        language: str = "en",
        safesearch: int = 1,
        max_results: int | None = None,
    ) -> list[SearchResultItem]:
        """Execute a single search query and return normalized results."""
        ...
