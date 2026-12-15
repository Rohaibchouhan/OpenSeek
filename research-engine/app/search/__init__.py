"""Search providers, router, and models."""

from app.search.base import SearchProvider
from app.search.ddgs_provider import DDGSMetaSearchClient
from app.search.duckduckgo import DuckDuckGoHTMLClient
from app.search.health import ProviderCircuitBreaker, ProviderHealthSnapshot
from app.search.models import SearchResponse, SearchResultItem, SearchStats
from app.search.retry import NonRetryableSearchError, RetryableSearchError, SearchError
from app.search.router import SearchRouter
from app.search.searxng import SearXNGClient

__all__ = [
    "DDGSMetaSearchClient",
    "DuckDuckGoHTMLClient",
    "NonRetryableSearchError",
    "ProviderCircuitBreaker",
    "ProviderHealthSnapshot",
    "RetryableSearchError",
    "SearchError",
    "SearchProvider",
    "SearchResponse",
    "SearchResultItem",
    "SearchRouter",
    "SearchStats",
    "SearXNGClient",
]
