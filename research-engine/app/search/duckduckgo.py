"""Free, zero-API-key DuckDuckGo HTML search fallback when SearXNG is unavailable."""

from __future__ import annotations

from urllib.parse import parse_qs, unquote, urlparse

from bs4 import BeautifulSoup
import httpx

from app.cache.memory import TTLCache
from app.config import Settings
from app.search.models import SearchResultItem
from app.search.searxng import SearchError


def _unwrap_ddg_url(href: str) -> str:
    """Extract target URL from DuckDuckGo redirect links (`/l/?uddg=...`)."""
    if href.startswith("//"):
        href = "https:" + href
    parsed = urlparse(href)
    if "duckduckgo.com" in parsed.netloc and parsed.path.startswith("/l/"):
        qs = parse_qs(parsed.query)
        uddg = qs.get("uddg")
        if uddg and uddg[0]:
            return unquote(uddg[0])
    return href


class DuckDuckGoHTMLClient:
    """Free public HTML search fallback (no API key or Docker required)."""

    ENDPOINT = "https://html.duckduckgo.com/html/"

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
        max_results: int | None = None,
    ) -> list[SearchResultItem]:
        cleaned = query.strip()
        if not cleaned:
            raise SearchError("Search query must be a non-empty string.")

        limit = min(max_results or self._settings.max_search_results, self._settings.max_search_results)
        cache_key = f"ddg|{cleaned}|{limit}"
        cached = self._cache.get(cache_key)
        if cached is not None:
            return cached

        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
            "Accept": "text/html,application/xhtml+xml",
            "Accept-Language": "en-US,en;q=0.9",
        }

        try:
            if self._client is not None:
                resp = await self._client.post(
                    self.ENDPOINT,
                    data={"q": cleaned},
                    headers=headers,
                    timeout=self._settings.search_timeout,
                )
            else:
                async with httpx.AsyncClient(timeout=self._settings.search_timeout, follow_redirects=True) as client:
                    resp = await client.post(self.ENDPOINT, data={"q": cleaned}, headers=headers)
        except httpx.HTTPError as exc:
            raise SearchError(f"DuckDuckGo fallback search failed: {exc}") from exc

        if resp.status_code in (403, 429):
            raise SearchError(
                f"DuckDuckGo fallback returned HTTP {resp.status_code} (rate-limited or anti-bot challenge). "
                "Start self-hosted SearXNG for reliable high-volume search."
            )
        if resp.status_code >= 400:
            raise SearchError(f"DuckDuckGo fallback returned HTTP {resp.status_code}")

        soup = BeautifulSoup(resp.text, "lxml")
        items: list[SearchResultItem] = []
        for idx, block in enumerate(soup.select(".result")):
            link_el = block.select_one("a.result__a")
            if not link_el or not link_el.get("href"):
                continue
            target_url = _unwrap_ddg_url(str(link_el["href"]).strip())
            if not target_url.startswith(("http://", "https://")):
                continue
            title = link_el.get_text(" ", strip=True) or urlparse(target_url).netloc
            snippet_el = block.select_one(".result__snippet")
            snippet = snippet_el.get_text(" ", strip=True) if snippet_el else ""
            items.append(
                SearchResultItem(
                    title=title,
                    url=target_url,
                    snippet=snippet,
                    engine="duckduckgo_html",
                    engines=["duckduckgo_html"],
                    query=cleaned,
                    score=round(max(0.1, 1.0 - idx * 0.05), 4),
                )
            )
            if len(items) >= limit:
                break

        self._cache.set(cache_key, items)
        return items
