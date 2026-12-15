"""Search router with concurrency control, retry, circuit breaker, and RRF ranking."""

from __future__ import annotations

import asyncio
from dataclasses import asdict
from typing import Literal

import httpx

from app.config import Settings
from app.search.base import SearchProvider
from app.search.ddgs_provider import DDGSMetaSearchClient
from app.search.health import ProviderCircuitBreaker
from app.search.models import SearchResponse, SearchResultItem, SearchStats
from app.search.retry import (
    NonRetryableSearchError,
    RetryableSearchError,
    SearchError,
    execute_with_retry,
)
from app.search.searxng import SearXNGClient
from app.security.url_validator import normalize_url

SearchBackendMode = Literal["auto", "searxng", "ddgs"]


class SearchRouter:
    """Routes search queries with concurrency limits, retries, circuit breakers, and RRF."""

    def __init__(
        self,
        settings: Settings,
        searxng: SearXNGClient | None = None,
        ddgs_client: SearchProvider | None = None,
    ) -> None:
        self._settings = settings
        self._searxng = searxng or SearXNGClient(settings)
        self._ddgs = ddgs_client or DDGSMetaSearchClient(settings)
        self._semaphore = asyncio.Semaphore(settings.max_concurrent_searches)
        self._breakers: dict[str, ProviderCircuitBreaker] = {
            "searxng": ProviderCircuitBreaker(
                "searxng",
                failure_threshold=settings.circuit_breaker_threshold,
                cooldown_seconds=settings.circuit_breaker_cooldown,
            ),
            "ddgs": ProviderCircuitBreaker(
                "ddgs",
                failure_threshold=settings.circuit_breaker_threshold,
                cooldown_seconds=settings.circuit_breaker_cooldown,
            ),
        }

    async def check_searxng_available(self) -> bool:
        """Non-intrusive reachability check for SearXNG (never executes a search)."""
        if not self._breakers["searxng"].allow_request():
            return False
        try:
            async with httpx.AsyncClient(timeout=0.4) as client:
                resp = await client.get(f"{self._settings.searxng_url}/")
                return resp.status_code < 400
        except httpx.HTTPError:
            return False

    async def active_backend(self) -> str:
        mode = self._settings.search_backend
        if mode == "ddgs":
            return "ddgs"
        if mode == "searxng":
            return "searxng"
        if await self.check_searxng_available():
            return "searxng"
        if self._breakers["ddgs"].allow_request():
            return "ddgs"
        return "none"

    async def health_check(self) -> dict[str, object]:
        """Return liveness/readiness and per-provider health without running a live search."""
        mode = self._settings.search_backend
        searxng_ok = False if mode == "ddgs" else await self.check_searxng_available()
        ddgs_ok = (
            False
            if mode == "searxng"
            else (self._breakers["ddgs"].allow_request() and await self._ddgs.health_check())
        )

        if mode == "searxng":
            backend = "searxng"
            available = searxng_ok
        elif mode == "ddgs":
            backend = "ddgs"
            available = ddgs_ok
        else:
            if searxng_ok:
                backend = "searxng"
                available = True
            elif ddgs_ok:
                backend = "ddgs"
                available = True
            else:
                backend = "none"
                available = False

        return {
            "search_backend": backend,
            "search_available": available,
            "providers": {
                "searxng": asdict(self._breakers["searxng"].snapshot()),
                "ddgs": asdict(self._breakers["ddgs"].snapshot()),
            },
        }

    def _provider_chain(self) -> list[tuple[str, SearchProvider]]:
        mode = self._settings.search_backend
        if mode == "searxng":
            return [("searxng", self._searxng)]
        if mode == "ddgs":
            return [("ddgs", self._ddgs)]
        return [("searxng", self._searxng), ("ddgs", self._ddgs)]

    async def _search_with_provider(
        self,
        provider_name: str,
        provider: SearchProvider,
        query: str,
        *,
        categories: list[str] | None,
        language: str,
        safesearch: int,
        max_results: int | None,
    ) -> tuple[list[SearchResultItem], int]:
        breaker = self._breakers[provider_name]
        if not breaker.allow_request():
            raise SearchError(f"Provider '{provider_name}' circuit breaker is open; cooling down.")

        overall_timeout = float(self._settings.search_timeout) + (
            self._settings.max_retries * self._settings.max_retry_delay
        )

        async def _call() -> list[SearchResultItem]:
            return await provider.search_single(
                query,
                categories=categories,
                language=language,
                safesearch=safesearch,
                max_results=max_results,
            )

        try:
            items, outcome = await execute_with_retry(
                _call,
                max_retries=self._settings.max_retries,
                initial_delay=self._settings.initial_retry_delay,
                max_delay=self._settings.max_retry_delay,
                overall_timeout=overall_timeout,
            )
            breaker.record_success()
            return items, outcome.retries
        except asyncio.CancelledError:
            raise
        except asyncio.TimeoutError as exc:
            msg = f"Provider '{provider_name}' exceeded overall timeout ({overall_timeout:.1f}s)."
            breaker.record_failure(msg)
            raise SearchError(msg) from exc
        except RetryableSearchError as exc:
            breaker.record_failure(str(exc), rate_limited=exc.rate_limited)
            raise
        except NonRetryableSearchError as exc:
            breaker.record_failure(str(exc))
            raise
        except SearchError as exc:
            breaker.record_failure(str(exc))
            raise

    async def search_single_with_meta(
        self,
        query: str,
        *,
        categories: list[str] | None = None,
        language: str = "en",
        safesearch: int = 1,
        max_results: int | None = None,
    ) -> tuple[list[SearchResultItem], str, int]:
        """Run one query across the configured provider chain with fallback."""
        chain = self._provider_chain()
        errors: list[str] = []
        total_retries = 0

        for provider_name, provider in chain:
            try:
                items, retries = await self._search_with_provider(
                    provider_name,
                    provider,
                    query,
                    categories=categories,
                    language=language,
                    safesearch=safesearch,
                    max_results=max_results,
                )
                total_retries += retries
                return items, provider_name, total_retries
            except asyncio.CancelledError:
                raise
            except SearchError as exc:
                errors.append(f"{provider_name}: {exc}")
                continue

        raise SearchError("; ".join(errors))

    async def search_single(
        self,
        query: str,
        *,
        categories: list[str] | None = None,
        language: str = "en",
        safesearch: int = 1,
        max_results: int | None = None,
    ) -> list[SearchResultItem]:
        items, _, _ = await self.search_single_with_meta(
            query,
            categories=categories,
            language=language,
            safesearch=safesearch,
            max_results=max_results,
        )
        return items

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
            raise NonRetryableSearchError("At least one non-empty search query is required.")

        bounded_queries = list(dict.fromkeys(cleaned_queries))[: self._settings.max_research_queries]
        limit = min(max_results or self._settings.max_search_results, self._settings.max_search_results)

        async def _run(q: str) -> tuple[str, list[SearchResultItem] | None, str | None, int, str | None]:
            async with self._semaphore:
                try:
                    res, provider_used, retries = await self.search_single_with_meta(
                        q,
                        categories=categories,
                        language=language,
                        safesearch=safesearch,
                        max_results=limit,
                    )
                    return q, res, provider_used, retries, None
                except asyncio.CancelledError:
                    raise
                except SearchError as exc:
                    return q, None, None, 0, str(exc)

        outcomes = await asyncio.gather(*(_run(q) for q in bounded_queries))

        total_raw = 0
        successful_queries = 0
        failed_queries = 0
        retried_queries = 0
        errors: list[str] = []
        providers_used: list[str] = []

        # RRF accumulation keyed by normalized URL
        k = self._settings.rrf_k
        rrf_scores: dict[str, float] = {}
        by_norm_url: dict[str, SearchResultItem] = {}

        for q, res, provider_used, retries, err in outcomes:
            if retries > 0:
                retried_queries += 1
            if err is not None:
                failed_queries += 1
                errors.append(f"[{q}] {err}")
                continue
            assert res is not None
            successful_queries += 1
            if provider_used and provider_used not in providers_used:
                providers_used.append(provider_used)
            total_raw += len(res)

            for rank_idx, item in enumerate(res, start=1):
                norm = normalize_url(item.url)
                rrf_scores[norm] = rrf_scores.get(norm, 0.0) + (1.0 / (k + rank_idx))

                existing = by_norm_url.get(norm)
                if existing is None:
                    copy = item.model_copy(deep=True)
                    if provider_used and provider_used not in copy.providers:
                        copy.providers.append(provider_used)
                    if q not in copy.matched_queries:
                        copy.matched_queries.append(q)
                    by_norm_url[norm] = copy
                else:
                    if len(item.snippet) > len(existing.snippet):
                        existing.snippet = item.snippet
                    if not existing.published_date and item.published_date:
                        existing.published_date = item.published_date
                    for eng in item.engines:
                        if eng not in existing.engines:
                            existing.engines.append(eng)
                    if provider_used and provider_used not in existing.providers:
                        existing.providers.append(provider_used)
                    if q not in existing.matched_queries:
                        existing.matched_queries.append(q)

        if successful_queries == 0 and errors:
            raise SearchError("; ".join(errors))

        # Apply deterministic RRF scores and sort (-score, norm_url)
        ranked_pairs = sorted(
            by_norm_url.items(),
            key=lambda kv: (-rrf_scores[kv[0]], kv[0]),
        )
        ranked_items: list[SearchResultItem] = []
        for norm, item in ranked_pairs[:limit]:
            item.score = round(rrf_scores[norm], 6)
            ranked_items.append(item)

        stats = SearchStats(
            total_queries=len(bounded_queries),
            successful_queries=successful_queries,
            failed_queries=failed_queries,
            total_results=len(ranked_items),
            retried_queries=retried_queries,
        )

        return SearchResponse(
            queries=bounded_queries,
            results=ranked_items,
            total_raw_results=total_raw,
            deduplicated_count=len(by_norm_url),
            errors=errors,
            stats=stats,
            providers_used=providers_used,
        )
