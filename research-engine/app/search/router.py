"""Search router preferring self-hosted SearXNG with free DuckDuckGo HTML fallback."""

from __future__ import annotations

import asyncio
from typing import Literal

import httpx

from app.config import Settings
from app.search.duckduckgo import DuckDuckGoHTMLClient
from app.search.models import SearchResponse, SearchResultItem
from app.search.searxng import SearXNGClient, SearchError
from app.security.url_validator import normalize_url

SearchBackendMode = Literal["auto", "searxng", "duckduckgo"]


class SearchRouter:
    """Routes search queries to SearXNG or the free DuckDuckGo HTML fallback."""

    def __init__(
        self,
        settings: Settings,
        searxng: SearXNGClient | None = None,
        duckduckgo: DuckDuckGoHTMLClient | None = None,
    ) -> None:
        self._settings = settings
        self._searxng = searxng or SearXNGClient(settings)
        self._duckduckgo = duckduckgo or DuckDuckGoHTMLClient(settings)

    async def check_searxng_available(self) -> bool:
        """Return True if SearXNG responds on its base URL."""
        try:
            async with httpx.AsyncClient(timeout=0.4) as client:
                resp = await client.get(f"{self._settings.searxng_url}/")
                return resp.status_code < 400
        except httpx.HTTPError:
            return False

    async def active_backend(self) -> str:
        mode = self._settings.search_backend
        if mode == "duckduckgo":
            return "duckduckgo_html"
        if mode == "searxng":
            return "searxng"
        return "searxng" if await self.check_searxng_available() else "duckduckgo_html"

    async def search_single(
        self,
        query: str,
        *,
        categories: list[str] | None = None,
        language: str = "en",
        safesearch: int = 1,
        max_results: int | None = None,
    ) -> list[SearchResultItem]:
        mode = self._settings.search_backend
        if mode == "duckduckgo":
            return await self._duckduckgo.search_single(query, max_results=max_results)

        try:
            return await self._searxng.search_single(
                query,
                categories=categories,
                language=language,
                safesearch=safesearch,
                max_results=max_results,
            )
        except SearchError:
            if mode == "searxng":
                raise
            return await self._duckduckgo.search_single(query, max_results=max_results)

    async def search_many(
        self,
        queries: list[str],
        *,
        categories: list[str] | None = None,
        language: str = "en",
        safesearch: int = 1,
        max_results: int | None = None,
    ) -> SearchResponse:
        cleaned_queries = [q.strip() for q in queries if isinstance(q, str) and q.strip()]
        if not cleaned_queries:
            raise SearchError("At least one non-empty search query is required.")

        bounded_queries = list(dict.fromkeys(cleaned_queries))[: self._settings.max_research_queries]
        limit = min(max_results or self._settings.max_search_results, self._settings.max_search_results)
        semaphore = asyncio.Semaphore(self._settings.max_concurrent_requests)

        async def _run(q: str) -> tuple[str, list[SearchResultItem] | None, str | None]:
            async with semaphore:
                try:
                    res = await self.search_single(
                        q,
                        categories=categories,
                        language=language,
                        safesearch=safesearch,
                        max_results=limit,
                    )
                    return q, res, None
                except SearchError as exc:
                    return q, None, str(exc)

        outcomes = await asyncio.gather(*(_run(q) for q in bounded_queries))

        total_raw = 0
        errors: list[str] = []
        by_norm_url: dict[str, SearchResultItem] = {}

        for q, res, err in outcomes:
            if err is not None:
                errors.append(f"[{q}] {err}")
                continue
            assert res is not None
            total_raw += len(res)
            for item in res:
                norm = normalize_url(item.url)
                existing = by_norm_url.get(norm)
                if existing is None:
                    by_norm_url[norm] = item
                else:
                    if item.score > existing.score:
                        existing.score = item.score
                    if len(item.snippet) > len(existing.snippet):
                        existing.snippet = item.snippet
                    if not existing.published_date and item.published_date:
                        existing.published_date = item.published_date
                    for eng in item.engines:
                        if eng not in existing.engines:
                            existing.engines.append(eng)

        if not by_norm_url and errors and len(errors) == len(bounded_queries):
            raise SearchError("; ".join(errors))

        ranked = sorted(by_norm_url.values(), key=lambda r: r.score, reverse=True)
        return SearchResponse(
            queries=bounded_queries,
            results=ranked[:limit],
            total_raw_results=total_raw,
            deduplicated_count=len(ranked),
            errors=errors,
        )
