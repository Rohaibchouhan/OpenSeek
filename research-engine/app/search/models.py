"""Pydantic models for web search."""

from __future__ import annotations

from pydantic import BaseModel, Field


class SearchResultItem(BaseModel):
    """Normalized search result item with provenance."""

    title: str
    url: str
    snippet: str = ""
    engine: str | None = None
    engines: list[str] = Field(default_factory=list)
    providers: list[str] = Field(default_factory=list)
    matched_queries: list[str] = Field(default_factory=list)
    published_date: str | None = None
    query: str = ""
    score: float = 0.0


class SearchStats(BaseModel):
    """Execution statistics for multi-query search."""

    total_queries: int = 0
    successful_queries: int = 0
    failed_queries: int = 0
    total_results: int = 0
    retried_queries: int = 0


class SearchResponse(BaseModel):
    """Aggregated response from one or more search queries."""

    queries: list[str]
    results: list[SearchResultItem]
    total_raw_results: int = 0
    deduplicated_count: int = 0
    errors: list[str] = Field(default_factory=list)
    stats: SearchStats = Field(default_factory=SearchStats)
    providers_used: list[str] = Field(default_factory=list)
