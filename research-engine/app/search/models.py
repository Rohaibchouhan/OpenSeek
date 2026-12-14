"""Pydantic models for web search."""

from __future__ import annotations

from pydantic import BaseModel, Field


class SearchResultItem(BaseModel):
    """Normalized search result item from SearXNG."""

    title: str
    url: str
    snippet: str = ""
    engine: str | None = None
    engines: list[str] = Field(default_factory=list)
    published_date: str | None = None
    query: str = ""
    score: float = 0.0


class SearchResponse(BaseModel):
    """Aggregated response from one or more search queries."""

    queries: list[str]
    results: list[SearchResultItem]
    total_raw_results: int = 0
    deduplicated_count: int = 0
    errors: list[str] = Field(default_factory=list)
