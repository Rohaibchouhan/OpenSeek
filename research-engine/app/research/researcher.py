"""Bounded multi-step research orchestrator."""

from __future__ import annotations

import asyncio
from urllib.parse import urlparse

from pydantic import BaseModel, Field

from app.citations.manager import (
    CitationManager,
    SourceRecord,
    classify_source,
    extract_relevant_excerpts,
)
from app.config import Settings
from app.extraction.browser import BrowserFallback
from app.extraction.fetcher import FetchError, SafeFetcher
from app.extraction.parser import ContentParser
from app.research.comparator import ComparisonResult, SourceComparator
from app.research.planner import QueryPlanner, ResearchDepth
from app.search.models import SearchResultItem
from app.search.router import SearchRouter
from app.search.searxng import SearXNGClient, SearchError
from app.security.url_validator import normalize_url


class ResearchFinding(BaseModel):
    """Evidence-backed finding linked to retrieved source URLs."""

    claim: str
    source_urls: list[str] = Field(default_factory=list)
    confidence: str = "corroborated"


class ResearchResult(BaseModel):
    """Complete output of a multi-step web research run."""

    topic: str
    depth: ResearchDepth
    queries_executed: list[str]
    iterations_completed: int
    summary: str
    findings: list[ResearchFinding] = Field(default_factory=list)
    comparison: ComparisonResult | None = None
    sources: list[SourceRecord] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


class ResearchEngine:
    """Orchestrates planning, multi-query search, safe fetching, extraction, and comparison."""

    def __init__(
        self,
        settings: Settings,
        search_client: SearXNGClient | SearchRouter,
        fetcher: SafeFetcher,
        parser: ContentParser | None = None,
        browser: BrowserFallback | None = None,
        planner: QueryPlanner | None = None,
        comparator: SourceComparator | None = None,
    ) -> None:
        self._settings = settings
        self._search = search_client
        self._fetcher = fetcher
        self._parser = parser or ContentParser(max_content_chars=settings.max_content_chars)
        self._browser = browser or BrowserFallback(settings)
        self._planner = planner or QueryPlanner()
        self._comparator = comparator or SourceComparator()

    async def research(
        self,
        topic: str,
        *,
        depth: ResearchDepth = "standard",
        max_sources: int | None = None,
        max_queries: int | None = None,
    ) -> ResearchResult:
        """Execute bounded multi-iteration web research on `topic`."""
        cleaned_topic = topic.strip()
        if not cleaned_topic:
            raise ValueError("Research topic must be a non-empty string.")

        query_cap = min(max_queries or self._settings.max_research_queries, self._settings.max_research_queries)
        source_cap = min(max_sources or self._settings.max_research_sources, self._settings.max_research_sources)
        max_iterations = min(
            {"quick": 1, "standard": 2, "deep": self._settings.max_research_iterations}[depth],
            self._settings.max_research_iterations,
        )

        citations = CitationManager()
        limitations: list[str] = []
        executed_queries: list[str] = []
        seen_urls: set[str] = set()
        iterations_done = 0

        pending_queries = self._planner.plan_initial_queries(
            cleaned_topic,
            depth=depth,
            max_queries=query_cap,
        )

        for iteration in range(1, max_iterations + 1):
            if not pending_queries or len(executed_queries) >= query_cap:
                break
            if len(citations.verified_sources()) >= source_cap:
                break

            iterations_done = iteration
            remaining_q = query_cap - len(executed_queries)
            batch_queries = pending_queries[:remaining_q]
            executed_queries.extend(batch_queries)

            try:
                search_resp = await self._search.search_many(batch_queries, max_results=source_cap * 2)
                limitations.extend(search_resp.errors)
            except SearchError as exc:
                limitations.append(f"Search failed in iteration {iteration}: {exc}")
                break

            candidates: list[SearchResultItem] = []
            for item in search_resp.results:
                norm = normalize_url(item.url)
                if norm not in seen_urls:
                    seen_urls.add(norm)
                    candidates.append(item)

            needed = source_cap - len(citations.verified_sources())
            to_fetch = candidates[: max(needed + 2, needed)]
            if to_fetch:
                records = await asyncio.gather(
                    *(self._fetch_and_extract(item, cleaned_topic) for item in to_fetch)
                )
                for rec in records:
                    citations.add_source(rec)

            verified_count = len(citations.verified_sources())
            if verified_count >= min(source_cap, 4) or iteration == max_iterations:
                break

            missing_aspects = ["details", "analysis"] if verified_count < 2 else ["verification"]
            pending_queries = self._planner.plan_followup_queries(
                cleaned_topic,
                executed_queries,
                missing_aspects=missing_aspects,
                max_new=max(1, query_cap - len(executed_queries)),
            )

        all_sources = citations.list_sources()
        verified = citations.verified_sources()
        failed_count = sum(1 for s in all_sources if s.extraction_status != "success")
        if failed_count:
            limitations.append(f"{failed_count} candidate source(s) could not be fetched or parsed.")
        if not verified:
            limitations.append("No full-text sources could be extracted; findings are unavailable.")

        comparison = self._comparator.compare(cleaned_topic, verified)
        findings = self._build_findings(verified, comparison)
        summary = self._build_summary(cleaned_topic, verified, findings, comparison)

        return ResearchResult(
            topic=cleaned_topic,
            depth=depth,
            queries_executed=executed_queries,
            iterations_completed=iterations_done,
            summary=summary,
            findings=findings,
            comparison=comparison,
            sources=all_sources[:source_cap],
            limitations=list(dict.fromkeys(limitations)),
        )

    async def _fetch_and_extract(self, item: SearchResultItem, topic: str) -> SourceRecord:
        domain = urlparse(item.url).netloc.lower()
        source_type = classify_source(item.url)
        try:
            fetched = await self._fetcher.fetch(item.url)
            parsed = self._parser.parse(
                fetched.html,
                url=item.url,
                final_url=fetched.final_url,
                content_type=fetched.content_type,
            )

            # Optional Playwright fallback only when enabled and static extraction is sparse.
            if self._browser.enabled and len(parsed.markdown_content.strip()) < 150:
                try:
                    rendered = await self._browser.fetch_rendered(item.url)
                    parsed = self._parser.parse(
                        rendered.html,
                        url=item.url,
                        final_url=rendered.final_url,
                        content_type=rendered.content_type,
                        method_override="playwright",
                    )
                except FetchError:
                    pass

            excerpts = extract_relevant_excerpts(parsed.markdown_content, topic)
            return SourceRecord(
                url=parsed.final_url,
                title=parsed.title or item.title,
                domain=urlparse(parsed.final_url).netloc.lower() or domain,
                discovered_by_query=item.query,
                published_date=parsed.published_date or item.published_date,
                extracted_content=parsed.markdown_content,
                relevant_excerpts=excerpts,
                extraction_status="success" if parsed.markdown_content.strip() else "partial",
                source_type=source_type,
            )
        except Exception as exc:
            return SourceRecord(
                url=item.url,
                title=item.title,
                domain=domain,
                discovered_by_query=item.query,
                published_date=item.published_date,
                extracted_content="",
                relevant_excerpts=[],
                extraction_status="failed",
                source_type=source_type,
                error=str(exc),
            )

    def _build_findings(
        self,
        verified: list[SourceRecord],
        comparison: ComparisonResult,
    ) -> list[ResearchFinding]:
        findings: list[ResearchFinding] = []
        for claim in comparison.common_findings[:6]:
            supporting = [
                s.url for s in verified if any(w in s.extracted_content.lower() for w in claim.lower().split()[:4])
            ] or [verified[0].url]
            findings.append(
                ResearchFinding(
                    claim=claim,
                    source_urls=supporting[:4],
                    confidence="corroborated" if len(supporting) >= 2 else "single_source",
                )
            )

        for src in verified:
            if len(findings) >= 10:
                break
            if src.relevant_excerpts:
                excerpt = src.relevant_excerpts[0]
                if not any(excerpt[:80] in f.claim for f in findings):
                    findings.append(
                        ResearchFinding(
                            claim=excerpt,
                            source_urls=[src.url],
                            confidence="single_source",
                        )
                    )
        return findings

    def _build_summary(
        self,
        topic: str,
        verified: list[SourceRecord],
        findings: list[ResearchFinding],
        comparison: ComparisonResult,
    ) -> str:
        if not verified:
            return f"Research on '{topic}' found no extractable full-text sources."
        conflict_note = (
            f" {len(comparison.contradictions)} potential contradiction(s) were detected across sources."
            if comparison.contradictions
            else " No major contradictions were detected among the extracted sources."
        )
        return (
            f"Analyzed {len(verified)} verified source(s) for '{topic}', "
            f"producing {len(findings)} evidence-backed finding(s).{conflict_note}"
        )
