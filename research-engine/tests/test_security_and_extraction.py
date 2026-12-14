"""Tests for SSRF URL validation, safe fetching, redirects, timeouts, size caps, and HTML parsing."""

from __future__ import annotations

import httpx
import pytest
import respx

from app.config import Settings
from app.extraction.fetcher import FetchError, SafeFetcher
from app.extraction.parser import ContentParser
from app.security.url_validator import SSRFError, URLValidator


def _public_resolver(hostname: str, port: int) -> list[str]:
    if hostname == "internal.example":
        return ["127.0.0.1"]
    if hostname == "metadata.example":
        return ["169.254.169.254"]
    return ["93.184.216.34"]


def _settings() -> Settings:
    return Settings(cache_enabled=False, max_page_size_mb=1, request_timeout=5, max_redirects=2)


def test_ssrf_blocks_schemes_and_private_ips():
    validator = URLValidator(resolver=_public_resolver)

    for bad_url in [
        "file:///etc/passwd",
        "ftp://example.com/file",
        "http://localhost:8080/admin",
        "http://127.0.0.1/secret",
        "http://10.0.0.1/internal",
        "http://192.168.1.1/",
        "http://169.254.169.254/latest/meta-data/",
        "http://metadata.google.internal/computeMetadata/v1/",
        "http://internal.example/test",
        "http://metadata.example/test",
        "https://user:pass@example.com/",
        "http://[::1]/",
        "http://[fe80::1]/",
        "http://[fc00::1]/",
        "http://[::ffff:127.0.0.1]/",
        "http://0.0.0.0/",
        "http://127%2e0%2e0%2e1/",
        "http://[::1%25lo]/",
    ]:
        with pytest.raises(SSRFError):
            validator.validate(bad_url)

    ok = validator.validate("https://example.com/article")
    assert ok.hostname == "example.com"
    assert ok.resolved_ips == ("93.184.216.34",)


@pytest.mark.asyncio
@respx.mock
async def test_fetcher_pins_dns_against_rebinding():
    # Even if DNS would later rebind, SafeFetcher connects directly to the validated IP
    # while preserving the Host header and SNI hostname.
    route = respx.get("https://93.184.216.34/rebind-test").mock(
        return_value=httpx.Response(200, headers={"Content-Type": "text/html"}, text="<p>Safe</p>")
    )
    fetcher = SafeFetcher(_settings(), validator=URLValidator(resolver=_public_resolver), pin_dns=True)
    res = await fetcher.fetch("https://example.com/rebind-test")
    assert res.status_code == 200
    assert route.called
    sent_request = route.calls.last.request
    assert sent_request.headers["Host"] == "example.com"


@pytest.mark.asyncio
@respx.mock
async def test_fetcher_blocks_unsafe_redirect():
    respx.get("https://example.com/start").mock(
        return_value=httpx.Response(302, headers={"Location": "http://127.0.0.1:8080/secret"})
    )
    fetcher = SafeFetcher(_settings(), validator=URLValidator(resolver=_public_resolver), pin_dns=False)
    with pytest.raises(FetchError, match="Blocked unsafe URL"):
        await fetcher.fetch("https://example.com/start")


@pytest.mark.asyncio
@respx.mock
async def test_fetcher_handles_timeout():
    respx.get("https://example.com/slow").mock(side_effect=httpx.ReadTimeout("Timed out"))
    fetcher = SafeFetcher(_settings(), validator=URLValidator(resolver=_public_resolver), pin_dns=False)
    with pytest.raises(FetchError, match="Failed to fetch"):
        await fetcher.fetch("https://example.com/slow")


@pytest.mark.asyncio
@respx.mock
async def test_fetcher_rejects_oversized_response():
    respx.get("https://example.com/huge").mock(
        return_value=httpx.Response(
            200,
            headers={"Content-Type": "text/html", "Content-Length": str(5 * 1024 * 1024)},
            text="x",
        )
    )
    fetcher = SafeFetcher(_settings(), validator=URLValidator(resolver=_public_resolver), pin_dns=False)
    with pytest.raises(FetchError, match="exceeds limit"):
        await fetcher.fetch("https://example.com/huge")


@pytest.mark.asyncio
@respx.mock
async def test_fetcher_and_parser_extract_markdown():
    html = """
    <html>
      <head>
        <title>Security Advisory 2026</title>
        <meta name="description" content="Critical patch details." />
        <meta property="article:published_time" content="2026-05-01T10:00:00Z" />
        <link rel="canonical" href="https://example.com/advisory" />
      </head>
      <body>
        <nav>Menu Home About</nav>
        <main>
          <h1>Security Advisory 2026</h1>
          <p>WordPress core 6.8 fixed a critical authentication bypass vulnerability affecting REST endpoints.</p>
          <p>Administrators should upgrade immediately to version 6.8.1 to mitigate remote exploitation.</p>
          <a href="/patch-notes">Read patch notes</a>
        </main>
        <footer>Copyright 2026</footer>
      </body>
    </html>
    """
    respx.get("https://example.com/advisory").mock(
        return_value=httpx.Response(200, headers={"Content-Type": "text/html"}, text=html)
    )
    fetcher = SafeFetcher(_settings(), validator=URLValidator(resolver=_public_resolver), pin_dns=False)
    fetched = await fetcher.fetch("https://example.com/advisory")
    parser = ContentParser()
    page = parser.parse(fetched.html, url=fetched.url, final_url=fetched.final_url)

    assert page.title == "Security Advisory 2026"
    assert page.canonical_url == "https://example.com/advisory"
    assert page.published_date == "2026-05-01T10:00:00Z"
    assert "authentication bypass" in page.markdown_content
    assert "Menu Home About" not in page.markdown_content
    assert any(link.url == "https://example.com/patch-notes" for link in page.links)
