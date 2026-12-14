"""Source management, classification, and citation tracking."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal
from urllib.parse import urlparse

from pydantic import BaseModel, Field

from app.security.url_validator import normalize_url

SourceType = Literal[
    "primary",
    "official_docs",
    "news",
    "technical_blog",
    "community",
    "unknown",
]

ExtractionStatus = Literal["success", "partial", "failed", "skipped"]


class SourceRecord(BaseModel):
    """Tracked web source with provenance and extraction metadata."""

    url: str
    title: str
    domain: str
    discovered_by_query: str = ""
    retrieved_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    published_date: str | None = None
    extracted_content: str = ""
    relevant_excerpts: list[str] = Field(default_factory=list)
    extraction_status: ExtractionStatus = "success"
    source_type: SourceType = "unknown"
    error: str | None = None


_OFFICIAL_DOCS_PREFIXES = ("docs.", "developer.", "developers.", "learn.", "support.")
_PRIMARY_DOMAINS = (
    "github.com",
    "gitlab.com",
    "cve.mitre.org",
    "nvd.nist.gov",
    "cisa.gov",
    "rfc-editor.org",
    "w3.org",
    "ietf.org",
    "arxiv.org",
    "wordpress.org",
    "python.org",
    "nodejs.org",
)
_COMMUNITY_DOMAINS = (
    "stackoverflow.com",
    "stackexchange.com",
    "reddit.com",
    "news.ycombinator.com",
    "discuss.",
    "forum.",
    "community.",
)
_NEWS_DOMAINS = (
    "reuters.com",
    "apnews.com",
    "bbc.com",
    "bbc.co.uk",
    "theverge.com",
    "arstechnica.com",
    "bleepingcomputer.com",
    "thehackernews.com",
    "zdnet.com",
    "techcrunch.com",
    "wired.com",
)
_BLOG_INDICATORS = ("medium.com", "dev.to", "substack.com", "hashnode.", "blog.")


def classify_source(url: str) -> SourceType:
    """Heuristically classify a source URL without fabricating authority."""
    parsed = urlparse(url)
    host = parsed.netloc.lower()
    path = parsed.path.lower()

    if host.startswith(_OFFICIAL_DOCS_PREFIXES) or "/docs/" in path or "/documentation/" in path:
        return "official_docs"
    if any(host == d or host.endswith(f".{d}") for d in _PRIMARY_DOMAINS) or host.endswith((".gov", ".edu")):
        return "primary"
    if any(ind in host for ind in _COMMUNITY_DOMAINS):
        return "community"
    if any(host == d or host.endswith(f".{d}") for d in _NEWS_DOMAINS):
        return "news"
    if any(ind in host for ind in _BLOG_INDICATORS) or "/blog/" in path:
        return "technical_blog"
    return "unknown"


def extract_relevant_excerpts(content: str, topic: str, max_excerpts: int = 3) -> list[str]:
    """Select paragraphs from extracted content that overlap with topic keywords."""
    if not content.strip():
        return []
    keywords = {w.lower() for w in topic.split() if len(w) > 3}
    paragraphs = [p.strip() for p in content.split("\n\n") if len(p.strip()) >= 40]
    if not keywords:
        return paragraphs[:max_excerpts]

    scored: list[tuple[int, str]] = []
    for para in paragraphs:
        lower = para.lower()
        hits = sum(1 for kw in keywords if kw in lower)
        if hits > 0:
            scored.append((hits, para[:500]))
    scored.sort(key=lambda pair: pair[0], reverse=True)
    if not scored:
        return [p[:500] for p in paragraphs[:max_excerpts]]
    return [p for _, p in scored[:max_excerpts]]


class CitationManager:
    """Maintains deduplicated, verified source records for a research session."""

    def __init__(self) -> None:
        self._records: dict[str, SourceRecord] = {}

    def add_source(self, record: SourceRecord) -> SourceRecord:
        norm = normalize_url(record.url)
        if norm not in self._records or (
            self._records[norm].extraction_status != "success" and record.extraction_status == "success"
        ):
            self._records[norm] = record
        return self._records[norm]

    def list_sources(self) -> list[SourceRecord]:
        return list(self._records.values())

    def verified_sources(self) -> list[SourceRecord]:
        return [r for r in self._records.values() if r.extraction_status == "success" and r.extracted_content]

    def format_references(self) -> list[str]:
        refs: list[str] = []
        for idx, src in enumerate(self.list_sources(), start=1):
            date_part = f" ({src.published_date})" if src.published_date else ""
            refs.append(f"[{idx}] {src.title}{date_part} — {src.url} [{src.source_type}]")
        return refs
