"""Optional live integration tests requiring a running local SearXNG instance."""

from __future__ import annotations

import pytest

from app.config import Settings
from app.search.searxng import SearXNGClient


@pytest.mark.integration
@pytest.mark.asyncio
async def test_live_searxng_search():
    settings = Settings()
    client = SearXNGClient(settings)
    results = await client.search_single("Python 3.12 release notes", max_results=3)
    assert len(results) >= 1
    assert results[0].url.startswith(("http://", "https://"))
