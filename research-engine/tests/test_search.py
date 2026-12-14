"""Tests for SearXNG search client, deduplication, and error handling."""

from __future__ import annotations

import httpx
import pytest
import respx

from app.config import Settings
from app.search.searxng import SearXNGClient, SearchError


def _settings() -> Settings:
    return Settings(searxng_url="http://localhost:8080", cache_enabled=False, max_search_results=10)


@pytest.mark.asyncio
@respx.mock
async def test_search_single_success():
    respx.get("http://localhost:8080/search").mock(
        return_value=httpx.Response(
            200,
            json={
                "results": [
                    {
                        "title": "Python Docs",
                        "url": "https://docs.python.org/3/",
                        "content": "Official Python documentation.",
                        "engines": ["duckduckgo", "bing"],
                        "publishedDate": "2026-01-10",
                    }
                ]
            },
        )
    )
    client = SearXNGClient(_settings())
    results = await client.search_single("python docs")
    assert len(results) == 1
    assert results[0].title == "Python Docs"
    assert results[0].url == "https://docs.python.org/3/"
    assert results[0].engines == ["duckduckgo", "bing"]
    assert results[0].published_date == "2026-01-10"


@pytest.mark.asyncio
async def test_search_invalid_empty_query():
    client = SearXNGClient(_settings())
    with pytest.raises(SearchError, match="non-empty"):
        await client.search_single("   ")


@pytest.mark.asyncio
@respx.mock
async def test_search_forbidden_json_disabled():
    respx.get("http://localhost:8080/search").mock(return_value=httpx.Response(403, text="Forbidden"))
    client = SearXNGClient(_settings())
    with pytest.raises(SearchError, match="403 Forbidden"):
        await client.search_single("test query")


@pytest.mark.asyncio
@respx.mock
async def test_search_many_deduplicates_urls():
    route = respx.get("http://localhost:8080/search")
    route.side_effect = [
        httpx.Response(
            200,
            json={
                "results": [
                    {"title": "A", "url": "https://example.com/post?utm_source=x", "content": "Short"},
                    {"title": "B", "url": "https://other.org/page", "content": "Other"},
                ]
            },
        ),
        httpx.Response(
            200,
            json={
                "results": [
                    {"title": "A", "url": "https://example.com/post/", "content": "Longer snippet from second query"},
                ]
            },
        ),
    ]
    client = SearXNGClient(_settings())
    resp = await client.search_many(["query one", "query two"])
    assert resp.total_raw_results == 3
    assert resp.deduplicated_count == 2
    urls = {r.url for r in resp.results}
    assert len(urls) == 2
    # Merged richer snippet
    example_res = next(r for r in resp.results if "example.com" in r.url)
    assert "Longer snippet" in example_res.snippet
