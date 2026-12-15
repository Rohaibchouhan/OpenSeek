"""Self-hosted SearXNG async search client."""

from __future__ import annotations

import asyncio
from typing import Any
from urllib.parse import urlparse

import httpx

from app.cache.memory import TTLCache
from app.config import Settings
from app.search.models import SearchResponse, SearchResultItem
from app.search.retry import NonRetryableSearchError, RetryableSearchError, SearchError
from app.security.url_validator import normalize_url


class SearXNGClient:
    """Async client for self-hosted SearXNG JSON search API."""

    name = "searxng"

    def __init__(
        self,
        settings: Settings,
        client: httpx.AsyncClient | None = None,
        cache: TTLCache[list[SearchResultItem]] | None = None,
    ) -> None:
        self._settings = settings
        self._client = client
        self._cache = cache or TTLCache(
            ttl_seconds=settings.cache_ttl_seconds,
            enabled=settings.cache_enabled,
        )

    async def search_single(
        self,
        query: str,
        *,
        categories: list[str] | None = None,
        language: str = "en",
        safesearch: int = 1,
        max_results: int | None = None,
    ) -> list[SearchResultItem]:
        """Execute a single query against SearXNG `/search?format=json`."""
        cleaned = query.strip()
        if not cleaned:
            raise NonRetryableSearchError("Search query must be a non-empty string.")

        limit = min(max_results or self._settings.max_search_results, self._settings.max_search_results)
        cat_key = ",".join(sorted(categories)) if categories else ""
        cache_key = f"{cleaned}|{cat_key}|{language}|{safesearch}|{limit}"
        cached = self._cache.get(cache_key)
        if cached is not None:
            return cached

        params: dict[str, Any] = {
            "q": cleaned,
            "format": "json",
            "language": language,
            "safesearch": safesearch,
        }
        if categories:
            params["categories"] = ",".join(categories)

        url = f"{self._settings.searxng_url}/search"

        try:
            if self._client is not None:
                resp = await self._client.get(url, params=params, timeout=self._settings.search_timeout)
            else:
                async with httpx.AsyncClient(timeout=self._settings.search_timeout) as client:
                    resp = await client.get(url, params=params)
        except httpx.ConnectError as exc:
            raise NonRetryableSearchError(
                f"Cannot connect to SearXNG at {self._settings.searxng_url}. "
                "Ensure SearXNG is running (e.g., `docker compose -f deployment/docker-compose.yml up -d`)."
            ) from exc
        except httpx.TimeoutException as exc:
            raise RetryableSearchError(f"SearXNG request timed out after {self._settings.search_timeout}s.") from exc
        except httpx.HTTPError as exc:
            raise RetryableSearchError(f"SearXNG HTTP error: {exc}") from exc

        if resp.status_code == 403:
            raise NonRetryableSearchError(
                "SearXNG returned HTTP 403 Forbidden. JSON output is likely disabled on this instance. "
                "Enable `json` under `search.formats` in your SearXNG settings.yml."
            )
        if resp.status_code == 429:
            raise RetryableSearchError("SearXNG returned HTTP 429 Rate Limited.", rate_limited=True)
        if resp.status_code >= 500:
            raise RetryableSearchError(f"SearXNG returned HTTP {resp.status_code}: {resp.text[:200]}")
        if resp.status_code >= 400:
            raise NonRetryableSearchError(f"SearXNG returned HTTP {resp.status_code}: {resp.text[:200]}")

        try:
            payload = resp.json()
        except ValueError as exc:
            raise NonRetryableSearchError(
                "SearXNG did not return valid JSON. Verify `formats: [html, json]` is enabled in settings.yml."
            ) from exc

        raw_results = payload.get("results", [])
        items: list[SearchResultItem] = []
        for idx, raw in enumerate(raw_results):
            item_url = str(raw.get("url", "")).strip()
            if not item_url.startswith(("http://", "https://")):
                continue
            engines = [str(e) for e in raw.get("engines", []) if e]
            primary_engine = raw.get("engine") or (engines[0] if engines else None)
            raw_score = raw.get("score")
            score = float(raw_score) if isinstance(raw_score, (int, float)) else max(0.1, 1.0 - idx * 0.05)
            # Boost items corroborated by multiple SearXNG engines
            if len(engines) > 1:
                score += 0.25 * (len(engines) - 1)

            pub_date = raw.get("publishedDate") or raw.get("pubdate") or None
            if pub_date is not None:
                pub_date = str(pub_date)

            items.append(
                SearchResultItem(
                    title=str(raw.get("title") or urlparse(item_url).netloc).strip(),
                    url=item_url,
                    snippet=str(raw.get("content") or raw.get("snippet") or "").strip(),
                    engine=str(primary_engine) if primary_engine else None,
                    engines=engines,
                    published_date=pub_date,
                    query=cleaned,
                    score=round(score, 4),
                )
            )

        items.sort(key=lambda r: r.score, reverse=True)
        bounded = items[:limit]
        self._cache.set(cache_key, bounded)
        return bounded

    async def search_many(
        self,
        queries: list[str],
        *,
        categories: list[str] | None = None,
        language: str = "en",
        safesearch: int = 1,
        max_results: int | None = None,
    ) -> SearchResponse:
        """Execute multiple queries concurrently, deduplicate URLs, and rank results."""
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
                    # Keep highest-scoring entry, merge engines, and prefer richer snippet/date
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
