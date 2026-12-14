"""Optional Playwright fallback for JavaScript-rendered webpages."""

from __future__ import annotations

from app.config import Settings
from app.extraction.fetcher import FetchError, FetchResult
from app.security.url_validator import SSRFError, URLValidator


class BrowserFallback:
    """Renders JS-heavy pages via Playwright only when explicitly enabled."""

    def __init__(self, settings: Settings, validator: URLValidator | None = None) -> None:
        self._settings = settings
        self._validator = validator or URLValidator()

    @property
    def enabled(self) -> bool:
        return self._settings.enable_playwright

    async def fetch_rendered(self, url: str) -> FetchResult:
        """Render a URL in headless Chromium. Does not bypass auth or CAPTCHAs."""
        if not self.enabled:
            raise FetchError("Playwright fallback is disabled (set ENABLE_PLAYWRIGHT=true to enable).")

        try:
            self._validator.validate(url)
        except SSRFError as exc:
            raise FetchError(f"Blocked unsafe URL ({url}): {exc}") from exc

        try:
            from playwright.async_api import async_playwright
        except ImportError as exc:
            raise FetchError(
                "Playwright is not installed. Run `pip install playwright && playwright install chromium`."
            ) from exc

        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            try:
                context = await browser.new_context(
                    user_agent="OpenSeekResearchBot/0.1 (+https://github.com/Rohaibchouhan/OpenSeek)"
                )
                page = await context.new_page()
                response = await page.goto(
                    url,
                    wait_until="domcontentloaded",
                    timeout=self._settings.request_timeout * 1000,
                )
                await page.wait_for_timeout(1200)
                final_url = page.url
                self._validator.validate(final_url)
                html = await page.content()
                status = response.status if response else 200
                return FetchResult(
                    url=url,
                    final_url=final_url,
                    status_code=status,
                    content_type="text/html",
                    html=html,
                    truncated=False,
                )
            finally:
                await browser.close()
