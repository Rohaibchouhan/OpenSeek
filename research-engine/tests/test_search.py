"""Tests for SearXNG search client, deduplication, and error handling."""

from __future__ import annotations

import httpx
import pytest
import respx

from app.config import Settings
from app.search.ddgs_provider import DDGSMetaSearchClient
from app.search.duckduckgo import DuckDuckGoHTMLClient
from app.search.router import SearchRouter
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


@pytest.mark.asyncio
@respx.mock
async def test_search_router_falls_back_to_ddgs_when_searxng_unavailable(monkeypatch):
    respx.get("http://localhost:8080/search").mock(side_effect=httpx.ConnectError("Connection refused"))

    class _FakeDDGS:
        def __init__(self, timeout: int = 20) -> None:
            pass

        def text(self, query: str, **kwargs):
            return [
                {"title": "Relative Junk", "href": "/go/v1/redirect", "body": "skip"},
                {"title": "Python 3 Docs", "href": "https://docs.python.org/3/", "body": "Official Python documentation."},
            ]

    monkeypatch.setattr("app.search.ddgs_provider.DDGS", _FakeDDGS)
    cfg = _settings()
    router = SearchRouter(cfg, searxng=SearXNGClient(cfg), ddgs_client=DDGSMetaSearchClient(cfg))
    resp = await router.search_many(["python docs"])
    assert len(resp.results) == 1
    assert resp.results[0].url == "https://docs.python.org/3/"
    assert resp.results[0].engine == "ddgs"


@pytest.mark.asyncio
async def test_ddgs_reports_ratelimit_as_search_error(monkeypatch):
    from ddgs.exceptions import RatelimitException

    class _RateLimitedDDGS:
        def __init__(self, timeout: int = 20) -> None:
            pass

        def text(self, query: str, **kwargs):
            raise RatelimitException("429 Too Many Requests")

    monkeypatch.setattr("app.search.ddgs_provider.DDGS", _RateLimitedDDGS)
    cfg = _settings()
    client = DDGSMetaSearchClient(cfg)
    with pytest.raises(SearchError, match="rate-limited"):
        await client.search_single("test query")


@pytest.mark.asyncio
@respx.mock
async def test_duckduckgo_reports_http_202_challenge_as_search_error():
    respx.post("https://html.duckduckgo.com/html/").mock(return_value=httpx.Response(202, text="challenge"))
    cfg = _settings()
    ddg = DuckDuckGoHTMLClient(cfg)
    with pytest.raises(SearchError, match="HTTP 202"):
        await ddg.search_single("HVAC contractors Houston")
