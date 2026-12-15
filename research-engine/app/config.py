"""Configuration management for the OpenSeek research engine."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal
from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Validated runtime settings loaded from environment variables or `.env`."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    searxng_url: str = Field(default="http://localhost:8080", description="Base URL of self-hosted SearXNG")
    search_backend: Literal["auto", "searxng", "ddgs"] = Field(
        default="auto",
        description="Search backend mode: auto (SearXNG if running, else in-process ddgs metasearch), searxng, or ddgs.",
    )
    ddgs_backends: str = Field(
        default="bing,yahoo",
        description="Comma-separated ddgs metasearch backends used when SearXNG is unavailable.",
    )
    search_timeout: int = Field(default=20, ge=1, le=120)
    max_search_results: int = Field(default=10, ge=1, le=50)

    max_concurrent_searches: int = Field(default=2, ge=1, le=10)
    max_retries: int = Field(default=2, ge=0, le=5)
    initial_retry_delay: float = Field(default=1.0, ge=0.1, le=30.0)
    max_retry_delay: float = Field(default=8.0, ge=0.5, le=60.0)
    circuit_breaker_threshold: int = Field(default=3, ge=1, le=20)
    circuit_breaker_cooldown: float = Field(default=30.0, ge=1.0, le=600.0)
    rrf_k: int = Field(default=60, ge=1, le=1000)

    max_research_queries: int = Field(default=8, ge=1, le=20)
    max_research_sources: int = Field(default=10, ge=1, le=30)
    max_research_iterations: int = Field(default=3, ge=1, le=6)
    max_page_size_mb: int = Field(default=5, ge=1, le=25)
    max_concurrent_requests: int = Field(default=5, ge=1, le=20)
    request_timeout: int = Field(default=15, ge=1, le=120)
    max_redirects: int = Field(default=5, ge=0, le=10)
    max_content_chars: int = Field(default=20_000, ge=500, le=200_000)

    enable_playwright: bool = Field(default=False)
    cache_enabled: bool = Field(default=True)
    cache_ttl_seconds: int = Field(default=300, ge=10, le=86400)

    engine_host: str = Field(default="127.0.0.1")
    engine_port: int = Field(default=8765, ge=1, le=65535)
    log_level: str = Field(default="INFO")

    @field_validator("searxng_url")
    @classmethod
    def validate_searxng_url(cls, value: str) -> str:
        cleaned = value.strip().rstrip("/")
        if not cleaned.startswith(("http://", "https://")):
            raise ValueError("SEARXNG_URL must start with http:// or https://")
        return cleaned

    @property
    def max_page_size_bytes(self) -> int:
        return self.max_page_size_mb * 1024 * 1024


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()
