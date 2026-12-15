"""Deterministic unit tests for concurrency, retry, circuit breaker, RRF ranking, and /ready."""

from __future__ import annotations

import asyncio
from typing import Any

import httpx
import pytest
import respx
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.search.health import ProviderCircuitBreaker
from app.search.models import SearchResultItem
from app.search.retry import NonRetryableSearchError, RetryableSearchError, SearchError, execute_with_retry
from app.search.router import SearchRouter
from app.search.searxng import SearXNGClient


def _cfg(**overrides: Any) -> Settings:
    defaults: dict[str, Any] = {
        "searxng_url": "http://localhost:8080",
        "search_backend": "ddgs",
        "cache_enabled": False,
        "max_concurrent_searches": 2,
        "max_retries": 2,
        "initial_retry_delay": 0.1,
        "max_retry_delay": 0.5,
        "circuit_breaker_threshold": 2,
        "circuit_breaker_cooldown": 1.0,
        "rrf_k": 60,
    }
    defaults.update(overrides)
    return Settings(**defaults)


class _StubProvider:
    def __init__(self, name: str, fn) -> None:
        self.name = name
        self._fn = fn
        self.calls = 0

    async def health_check(self) -> bool:
        return True

    async def search_single(self, query: str, **kwargs) -> list[SearchResultItem]:
        self.calls += 1
        return await self._fn(query, self.calls)


@pytest.mark.asyncio
async def test_router_enforces_max_concurrent_searches():
    active = 0
    peak = 0

    async def _fn(query: str, call_num: int) -> list[SearchResultItem]:
        nonlocal active, peak
        active += 1
        peak = max(peak, active)
        await asyncio.sleep(0.03)
        active -= 1
        return [SearchResultItem(title=query, url=f"https://example.com/{call_num}", engine="ddgs")]

    cfg = _cfg(max_concurrent_searches=2)
    provider = _StubProvider("ddgs", _fn)
    router = SearchRouter(cfg, searxng=SearXNGClient(cfg), ddgs_client=provider)

    resp = await router.search_many(["q1", "q2", "q3", "q4", "q5"])
    assert peak <= 2
    assert resp.stats.total_queries == 5
    assert resp.stats.successful_queries == 5


@pytest.mark.asyncio
async def test_retry_policy_retries_transient_and_skips_non_retryable():
    attempts = 0

    async def _transient_then_ok() -> str:
        nonlocal attempts
        attempts += 1
        if attempts < 3:
            raise RetryableSearchError("429 Rate Limit", rate_limited=True)
        return "ok"

    val, outcome = await execute_with_retry(
        _transient_then_ok, max_retries=2, initial_delay=0.01, max_delay=0.02, overall_timeout=2.0
    )
    assert val == "ok"
    assert outcome.retries == 2

    perm_attempts = 0

    async def _permanent() -> str:
        nonlocal perm_attempts
        perm_attempts += 1
        raise NonRetryableSearchError("HTTP 202 anti-bot challenge")

    with pytest.raises(NonRetryableSearchError):
        await execute_with_retry(
            _permanent, max_retries=2, initial_delay=0.01, max_delay=0.02, overall_timeout=2.0
        )
    assert perm_attempts == 1


@pytest.mark.asyncio
async def test_retry_policy_cancellation_and_timeout():
    async def _slow() -> str:
        await asyncio.sleep(0.5)
        return "late"

    with pytest.raises(asyncio.TimeoutError):
        await execute_with_retry(_slow, max_retries=0, overall_timeout=0.05)

    async def _cancel() -> str:
        raise asyncio.CancelledError()

    with pytest.raises(asyncio.CancelledError):
        await execute_with_retry(_cancel, max_retries=2, overall_timeout=1.0)


@pytest.mark.asyncio
async def test_circuit_breaker_trips_and_recovers_after_cooldown():
    cb = ProviderCircuitBreaker("ddgs", failure_threshold=2, cooldown_seconds=0.05)
    assert cb.allow_request() is True
    cb.record_failure("429", rate_limited=True)
    assert cb.state == "closed"
    cb.record_failure("429", rate_limited=True)
    assert cb.state == "open"
    assert cb.allow_request() is False
    assert cb.rate_limits == 2

    await asyncio.sleep(0.06)
    assert cb.state == "half_open"
    assert cb.allow_request() is True
    cb.record_success()
    assert cb.state == "closed"
    assert cb.consecutive_failures == 0


@pytest.mark.asyncio
async def test_router_preserves_partial_results_and_computes_rrf():
    async def _fn(query: str, call_num: int) -> list[SearchResultItem]:
        if query == "bad query":
            raise NonRetryableSearchError("upstream empty")
        if query == "q1":
            return [
                SearchResultItem(title="Only Q1", url="https://only-q1.example/", engine="ddgs"),
                SearchResultItem(title="Shared", url="https://shared.example/page?utm_source=a", engine="ddgs"),
            ]
        return [
            SearchResultItem(title="Only Q2", url="https://only-q2.example/", engine="ddgs"),
            SearchResultItem(title="Shared", url="https://shared.example/page/", engine="ddgs"),
        ]

    cfg = _cfg(rrf_k=60)
    provider = _StubProvider("ddgs", _fn)
    router = SearchRouter(cfg, searxng=SearXNGClient(cfg), ddgs_client=provider)

    resp = await router.search_many(["q1", "q2", "bad query"], max_results=5)
    assert resp.stats.total_queries == 3
    assert resp.stats.successful_queries == 2
    assert resp.stats.failed_queries == 1
    assert len(resp.errors) == 1
    assert resp.providers_used == ["ddgs"]
    # Shared URL appeared at rank 2 in both q1 and q2 -> RRF = 2 * 1/(60+2) = 0.032258 > 1/(60+1) = 0.016393
    assert resp.results[0].url.startswith("https://shared.example/page")
    assert set(resp.results[0].matched_queries) == {"q1", "q2"}
    assert resp.results[0].score == round(2.0 / 62.0, 6)


@pytest.mark.asyncio
@respx.mock
async def test_router_searxng_circuit_open_does_not_disable_ddgs():
    respx.get("http://localhost:8080/search").mock(side_effect=httpx.ConnectError("refused"))

    async def _ddgs_fn(query: str, call_num: int) -> list[SearchResultItem]:
        return [SearchResultItem(title="DDGS OK", url="https://example.org/ok", engine="ddgs")]

    cfg = _cfg(search_backend="auto", max_retries=0, circuit_breaker_threshold=1)
    router = SearchRouter(cfg, searxng=SearXNGClient(cfg), ddgs_client=_StubProvider("ddgs", _ddgs_fn))

    resp = await router.search_many(["test"])
    assert resp.results[0].url == "https://example.org/ok"
    health = await router.health_check()
    assert health["search_available"] is True
    assert health["providers"]["searxng"]["state"] == "open"
    assert health["providers"]["ddgs"]["state"] == "closed"


def test_health_and_ready_endpoints():
    app = create_app(_cfg(search_backend="ddgs"))
    client = TestClient(app)
    h = client.get("/health")
    assert h.status_code == 200
    body = h.json()
    assert body["live"] is True
    assert "providers" in body

    r = client.get("/ready")
    assert r.status_code == 200
    assert r.json()["ready"] is True
