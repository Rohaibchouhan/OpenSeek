"""Free, zero-Docker in-process metasearch provider using the open-source `ddgs` library."""

from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
from typing import Any
from urllib.parse import urlparse

from ddgs import DDGS
from ddgs.exceptions import DDGSException, RatelimitException, TimeoutException

from app.cache.memory import TTLCache
from app.config import Settings
from app.search.models import SearchResultItem
from app.search.retry import NonRetryableSearchError, RetryableSearchError

_AD_REDIRECT_DOMAINS = (
    "bing.com/aclick",
    "googleadservices.com",
    "doubleclick.net",
    "adservice.google.",
)


def _is_ad_redirect(url: str) -> bool:
    lower = url.lower()
    return any(marker in lower for marker in _AD_REDIRECT_DOMAINS)


class DDGSMetaSearchClient:
    """In-process free metasearch provider with bounded executor and thread-safe per-call DDGS."""

    name = "ddgs"

    def __init__(
        self,
        settings: Settings,
        cache: TTLCache[list[SearchResultItem]] | None = None,
    ) -> None:
        self._settings = settings
        self._cache = cache or TTLCache(
            ttl_seconds=settings.cache_ttl_seconds,
            enabled=settings.cache_enabled,
        )
        self._semaphore = asyncio.Semaphore(settings.max_concurrent_searches)
        # DDGS caches engine instances in self._engines_cache, which is not thread-safe;
        # each search creates its own DDGS instance inside this bounded pool.
        self._executor = ThreadPoolExecutor(
            max_workers=settings.max_concurrent_searches,
            thread_name_prefix="openseek-ddgs",
        )

    async def health_check(self) -> bool:
        """In-process provider is ready whenever `ddgs` is importable and executor is active."""
        return not getattr(self._executor, "_shutdown", False)

    def close(self) -> None:
        self._executor.shutdown(wait=False)

    async def search_single(
        self,
        query: str,
        *,
        categories: list[str] | None = None,
        language: str = "en",
        safesearch: int = 1,
        max_results: int | None = None,
    ) -> list[SearchResultItem]:
        cleaned = query.strip()
        if not cleaned:
            raise NonRetryableSearchError("Search query must be a non-empty string.")

        limit = min(max_results or self._settings.max_search_results, self._settings.max_search_results)
        backends = self._settings.ddgs_backends
        cache_key = f"ddgs|{backends}|{cleaned}|{language}|{safesearch}|{limit}"
        cached = self._cache.get(cache_key)
        if cached is not None:
            return cached

        safesearch_str = {0: "off", 1: "moderate", 2: "strict"}.get(safesearch, "moderate")
        region = f"us-{language}" if len(language) == 2 else "wt-wt"

        def _run_sync() -> list[dict[str, Any]]:
            # Fresh DDGS instance per call prevents cross-thread state mutation.
            client = DDGS(timeout=self._settings.search_timeout)
            return list(
                client.text(
                    cleaned,
                    region=region,
                    safesearch=safesearch_str,
                    backend=backends,
                    max_results=limit + 3,
                )
            )

        async with self._semaphore:
            loop = asyncio.get_running_loop()
            try:
                raw_results = await asyncio.wait_for(
                    loop.run_in_executor(self._executor, _run_sync),
                    timeout=float(self._settings.search_timeout),
                )
            except asyncio.TimeoutError as exc:
                raise RetryableSearchError(
                    f"Metasearch timed out after {self._settings.search_timeout}s."
                ) from exc
            except RatelimitException as exc:
                raise RetryableSearchError(
                    f"Metasearch rate-limited by upstream public engine: {exc}. "
                    "Retry shortly or use self-hosted SearXNG.",
                    rate_limited=True,
                ) from exc
            except TimeoutException as exc:
                raise RetryableSearchError(
                    f"Metasearch timed out after {self._settings.search_timeout}s: {exc}"
                ) from exc
            except DDGSException as exc:
                msg = str(exc)
                # Empty upstream response on concurrent public engines is often transient; allow bounded retry.
                if "no results found" in msg.lower():
                    raise RetryableSearchError(f"Metasearch returned no results for {cleaned!r}: {msg}") from exc
                raise NonRetryableSearchError(f"Metasearch error for query {cleaned!r}: {msg}") from exc
            except Exception as exc:
                raise NonRetryableSearchError(f"Unexpected metasearch failure: {exc}") from exc

        items: list[SearchResultItem] = []
        for idx, raw in enumerate(raw_results):
            url = str(raw.get("href") or raw.get("url") or "").strip()
            if not url.startswith(("http://", "https://")) or _is_ad_redirect(url):
                continue
            title = str(raw.get("title") or urlparse(url).netloc).strip()
            snippet = str(raw.get("body") or raw.get("snippet") or "").strip()
            items.append(
                SearchResultItem(
                    title=title,
                    url=url,
                    snippet=snippet,
                    engine="ddgs",
                    engines=["ddgs"],
                    providers=["ddgs"],
                    matched_queries=[cleaned],
                    query=cleaned,
                    score=round(max(0.1, 1.0 - idx * 0.05), 4),
                )
            )
            if len(items) >= limit:
                break

        if not items:
            raise NonRetryableSearchError(
                f"Metasearch returned no valid organic HTTP/HTTPS results for query {cleaned!r}."
            )

        self._cache.set(cache_key, items)
        return items
