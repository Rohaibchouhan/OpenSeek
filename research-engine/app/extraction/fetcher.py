"""SSRF-safe async HTTP fetcher with redirect validation, size caps, and retries."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from urllib.parse import urljoin, urlparse, urlunparse

import httpx

from app.cache.memory import TTLCache
from app.config import Settings
from app.security.url_validator import SSRFError, URLValidator, ValidatedTarget


class FetchError(RuntimeError):
    """Raised when a URL cannot be safely fetched."""


@dataclass
class FetchResult:
    """Raw HTTP fetch outcome."""

    url: str
    final_url: str
    status_code: int
    content_type: str
    html: str
    truncated: bool = False


_REDIRECT_STATUSES = frozenset({301, 302, 303, 307, 308})
_TRANSIENT_STATUSES = frozenset({429, 500, 502, 503, 504})
_ALLOWED_CONTENT_TYPES = ("text/html", "application/xhtml+xml", "text/plain", "application/xml", "text/xml")


class SafeFetcher:
    """Async HTTP/HTTPS fetcher enforcing SSRF checks, size limits, and safe redirects."""

    def __init__(
        self,
        settings: Settings,
        validator: URLValidator | None = None,
        client: httpx.AsyncClient | None = None,
        cache: TTLCache[FetchResult] | None = None,
        pin_dns: bool = True,
    ) -> None:
        self._settings = settings
        self._validator = validator or URLValidator()
        self._client = client
        self._pin_dns = pin_dns
        self._cache = cache or TTLCache(
            ttl_seconds=settings.cache_ttl_seconds,
            enabled=settings.cache_enabled,
        )
        self._semaphore = asyncio.Semaphore(settings.max_concurrent_requests)

    async def fetch(self, url: str) -> FetchResult:
        """Fetch URL safely, validating initial target and all redirect hops."""
        cached = self._cache.get(url)
        if cached is not None:
            return cached

        async with self._semaphore:
            result = await self._fetch_with_retries(url)
            self._cache.set(url, result)
            return result

    async def _fetch_with_retries(self, url: str) -> FetchResult:
        last_error: Exception | None = None
        for attempt in range(3):
            try:
                return await self._fetch_once(url)
            except (SSRFError, FetchError):
                raise
            except (httpx.TimeoutException, httpx.ConnectError, httpx.ReadError) as exc:
                last_error = exc
                if attempt < 2:
                    await asyncio.sleep(0.4 * (2**attempt))
            except httpx.HTTPError as exc:
                raise FetchError(f"HTTP error fetching {url}: {exc}") from exc

        raise FetchError(f"Failed to fetch {url} after retries: {last_error}")

    async def _fetch_once(self, url: str) -> FetchResult:
        current_url = url.strip()
        headers = {
            "User-Agent": "OpenSeekResearchBot/0.1 (+https://github.com/Rohaibchouhan/OpenSeek)",
            "Accept": "text/html,application/xhtml+xml,text/plain;q=0.9,*/*;q=0.5",
            "Accept-Language": "en-US,en;q=0.9",
        }

        own_client = self._client is None
        client = self._client or httpx.AsyncClient(
            timeout=self._settings.request_timeout,
            follow_redirects=False,
        )

        try:
            for hop in range(self._settings.max_redirects + 1):
                try:
                    target: ValidatedTarget = self._validator.validate(current_url)
                except SSRFError as exc:
                    raise FetchError(f"Blocked unsafe URL ({current_url}): {exc}") from exc

                request_url = current_url
                request_headers = dict(headers)
                extensions: dict[str, object] = {}

                if self._pin_dns and target.resolved_ips:
                    pinned_ip = target.resolved_ips[0]
                    parsed = urlparse(current_url)
                    ip_host = f"[{pinned_ip}]" if ":" in pinned_ip else pinned_ip
                    default_port = 443 if parsed.scheme.lower() == "https" else 80
                    netloc = f"{ip_host}:{target.port}" if target.port != default_port else ip_host
                    request_url = urlunparse(parsed._replace(netloc=netloc))
                    request_headers["Host"] = parsed.netloc
                    if parsed.scheme.lower() == "https":
                        extensions["sni_hostname"] = target.hostname

                async with client.stream(
                    "GET",
                    request_url,
                    headers=request_headers,
                    extensions=extensions or None,
                    follow_redirects=False,
                    timeout=self._settings.request_timeout,
                ) as resp:
                    if resp.status_code in _REDIRECT_STATUSES:
                        location = resp.headers.get("location")
                        if not location:
                            raise FetchError(f"Redirect response {resp.status_code} missing Location header.")
                        if hop >= self._settings.max_redirects:
                            raise FetchError(f"Exceeded maximum redirects ({self._settings.max_redirects}).")
                        current_url = urljoin(current_url, location)
                        continue

                    if resp.status_code in _TRANSIENT_STATUSES:
                        raise httpx.ReadError(f"Transient HTTP {resp.status_code} from {current_url}")

                    if resp.status_code >= 400:
                        raise FetchError(f"HTTP {resp.status_code} error from {current_url}")

                    content_type = resp.headers.get("content-type", "text/html").split(";")[0].strip().lower()
                    if content_type and not any(content_type.startswith(ct) for ct in _ALLOWED_CONTENT_TYPES):
                        raise FetchError(f"Unsupported content-type {content_type!r} from {current_url}")

                    content_length = resp.headers.get("content-length")
                    if content_length and content_length.isdigit():
                        if int(content_length) > self._settings.max_page_size_bytes:
                            raise FetchError(
                                f"Response size ({content_length} bytes) exceeds limit "
                                f"({self._settings.max_page_size_bytes} bytes)."
                            )

                    chunks: list[bytes] = []
                    total_bytes = 0
                    truncated = False
                    async for chunk in resp.aiter_bytes(chunk_size=16384):
                        total_bytes += len(chunk)
                        if total_bytes > self._settings.max_page_size_bytes:
                            truncated = True
                            break
                        chunks.append(chunk)

                    raw_bytes = b"".join(chunks)
                    encoding = resp.encoding or "utf-8"
                    text = raw_bytes.decode(encoding, errors="replace")
                    return FetchResult(
                        url=url,
                        final_url=current_url,
                        status_code=resp.status_code,
                        content_type=content_type or "text/html",
                        html=text,
                        truncated=truncated,
                    )

            raise FetchError(f"Exceeded maximum redirects ({self._settings.max_redirects}).")
        finally:
            if own_client:
                await client.aclose()
