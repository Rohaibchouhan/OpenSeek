"""Tests for research orchestration, source comparison, citations, reports, and FastAPI endpoints."""

from __future__ import annotations

import httpx
import pytest
import respx
from fastapi.testclient import TestClient

from app.citations.manager import SourceRecord, classify_source
from app.config import Settings
from app.extraction.fetcher import SafeFetcher
from app.main import create_app
from app.research.comparator import SourceComparator
from app.research.reporter import ReportRequest, ResearchReporter
from app.research.researcher import ResearchEngine
from app.search.searxng import SearXNGClient
from app.security.url_validator import URLValidator


def _public_resolver(hostname: str, port: int) -> list[str]:
    return ["93.184.216.34"]


def _settings() -> Settings:
    return Settings(
        searxng_url="http://localhost:8080",
        cache_enabled=False,
        max_research_queries=4,
        max_research_sources=4,
        max_research_iterations=2,
    )


def test_source_comparison_detects_contradiction():
    comparator = SourceComparator()
    s1 = SourceRecord(
        url="https://docs.example.org/advisory",
        title="Official Advisory",
        domain="docs.example.org",
        extracted_content=(
            "WordPress plugin FooBar version 2.1.0 is vulnerable to remote code execution via REST API. "
            "Users must upgrade to version 2.1.1 immediately."
        ),
        extraction_status="success",
        source_type="official_docs",
    )
    s2 = SourceRecord(
        url="https://blog.example.com/analysis",
        title="Blog Analysis",
        domain="blog.example.com",
        extracted_content=(
            "WordPress plugin FooBar version 2.1.0 is not vulnerable to remote code execution via REST API. "
            "The issue only affects legacy XML-RPC handlers."
        ),
        extraction_status="success",
        source_type="technical_blog",
    )
    result = comparator.compare("WordPress FooBar vulnerability", [s1, s2])
    assert result.sources_compared == 2
    assert len(result.contradictions) >= 1
    assert "Polarity/negation mismatch" in result.contradictions[0].reason


def test_citation_classification_and_report_generation():
    assert classify_source("https://docs.python.org/3/") == "official_docs"
    assert classify_source("https://nvd.nist.gov/vuln/detail/CVE-2026-0001") == "primary"
    assert classify_source("https://stackoverflow.com/questions/123") == "community"

    reporter = ResearchReporter()
    req = ReportRequest(
        topic="Test Research Topic",
        summary="Summary of verified findings.",
        findings=[
            {
                "claim": "Verified claim A.",
                "source_urls": ["https://docs.python.org/3/", "https://fabricated.invalid/fake"],
                "confidence": "corroborated",
            }
        ],
        sources=[
            SourceRecord(
                url="https://docs.python.org/3/",
                title="Python Docs",
                domain="docs.python.org",
                extracted_content="Python 3 documentation.",
                relevant_excerpts=["Python 3 documentation excerpt."],
                extraction_status="success",
                source_type="official_docs",
            )
        ],
        format="markdown",
    )
    out = reporter.generate(req)
    assert out["format"] == "markdown"
    assert "## 1. Research Question" in out["report"]
    assert "## 9. References and Source URLs" in out["report"]
    assert "https://docs.python.org/3/" in out["report"]
    # Fabricated URL not in sources must not be cited
    assert "fabricated.invalid" not in out["report"]


@pytest.mark.asyncio
@respx.mock
async def test_research_engine_end_to_end():
    respx.get("http://localhost:8080/search").mock(
        return_value=httpx.Response(
            200,
            json={
                "results": [
                    {
                        "title": "Official WordPress Security",
                        "url": "https://wordpress.org/news/security-release",
                        "content": "Security release details.",
                    },
                    {
                        "title": "Security Blog",
                        "url": "https://example.com/wp-vuln",
                        "content": "Vulnerability analysis.",
                    },
                ]
            },
        )
    )
    respx.get("https://wordpress.org/news/security-release").mock(
        return_value=httpx.Response(
            200,
            headers={"Content-Type": "text/html"},
            text="<html><body><article><p>WordPress 6.8.1 patches an XSS vulnerability in the block editor.</p></article></body></html>",
        )
    )
    respx.get("https://example.com/wp-vuln").mock(
        return_value=httpx.Response(
            200,
            headers={"Content-Type": "text/html"},
            text="<html><body><article><p>WordPress 6.8.1 patches an XSS vulnerability and urges immediate updates.</p></article></body></html>",
        )
    )

    cfg = _settings()
    engine = ResearchEngine(
        settings=cfg,
        search_client=SearXNGClient(cfg),
        fetcher=SafeFetcher(cfg, validator=URLValidator(resolver=_public_resolver), pin_dns=False),
    )
    result = await engine.research("WordPress security vulnerabilities", depth="quick", max_sources=2, max_queries=2)
    assert result.iterations_completed >= 1
    assert len(result.queries_executed) <= 2
    assert len(result.sources) == 2
    assert result.findings


def test_fastapi_health_and_report_endpoints():
    app = create_app(_settings())
    client = TestClient(app)
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"

    report_resp = client.post(
        "/report",
        json={"topic": "FastAPI test", "sources": [], "findings": [], "format": "json"},
    )
    assert report_resp.status_code == 200
    assert report_resp.json()["format"] == "json"

    # Regression test: LLM-shaped payload omitting domain/title and using custom source_type/string findings
    llm_report_resp = client.post(
        "/report",
        json={
            "topic": "Multi-source LLM Report",
            "findings": [
                {"claim": "Finding A", "source_urls": ["https://docs.python.org/3/"]},
                "Plain string finding B",
            ],
            "sources": [
                {"url": "https://docs.python.org/3/", "title": "Python Docs", "source_type": "documentation"},
                {"url": "https://example.com/article"},
            ],
            "format": "markdown",
        },
    )
    assert llm_report_resp.status_code == 200
    data = llm_report_resp.json()
    assert data["format"] == "markdown"
    assert len(data["references"]) == 2
    assert "https://docs.python.org/3/" in data["report"]
    assert "https://example.com/article" in data["report"]
