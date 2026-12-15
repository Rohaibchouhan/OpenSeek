"""FastAPI local service entrypoint for the OpenSeek research engine."""

from __future__ import annotations

import asyncio
from typing import Literal
from urllib.parse import urlparse

from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app import __version__
from app.citations.manager import SourceRecord, classify_source, extract_relevant_excerpts
from app.config import Settings, get_settings
from app.extraction.browser import BrowserFallback
from app.extraction.fetcher import FetchError, SafeFetcher
from app.extraction.parser import ContentParser, ExtractedPage
from app.research.comparator import ComparisonResult, SourceComparator
from app.research.planner import ResearchDepth
from app.research.reporter import ReportRequest, ResearchReporter
from app.research.researcher import ResearchEngine, ResearchResult
from app.search.models import SearchResponse
from app.search.router import SearchRouter
from app.search.searxng import SearchError
from app.security.url_validator import SSRFError


class SearchRequest(BaseModel):
    queries: list[str] = Field(min_length=1)
    categories: list[str] | None = None
    language: str = "en"
    safesearch: int = Field(default=1, ge=0, le=2)
    max_results: int | None = Field(default=None, ge=1, le=50)


class ReadPageRequest(BaseModel):
    url: str
    extraction_mode: Literal["article", "full"] = "article"


class ResearchRequest(BaseModel):
    topic: str = Field(min_length=1)
    depth: ResearchDepth = "standard"
    max_sources: int | None = Field(default=None, ge=1, le=30)
    max_queries: int | None = Field(default=None, ge=1, le=20)


class CompareRequest(BaseModel):
    topic: str = Field(min_length=1)
    source_urls: list[str] = Field(min_length=2, max_length=15)


def create_app(settings: Settings | None = None) -> FastAPI:
    cfg = settings or get_settings()
    app = FastAPI(title="OpenSeek Research Engine", version=__version__)

    search_router = SearchRouter(cfg)
    fetcher = SafeFetcher(cfg)
    parser = ContentParser(max_content_chars=cfg.max_content_chars)
    browser = BrowserFallback(cfg)
    comparator = SourceComparator()
    reporter = ResearchReporter()
    engine = ResearchEngine(
        settings=cfg,
        search_client=search_router,
        fetcher=fetcher,
        parser=parser,
        browser=browser,
        comparator=comparator,
    )

    @app.get("/health")
    async def health() -> dict[str, object]:
        search_status = await search_router.health_check()
        return {
            "status": "ok",
            "live": True,
            "ready": bool(search_status["search_available"]),
            "version": __version__,
            "searxng_url": cfg.searxng_url,
            "search_backend": search_status["search_backend"],
            "search_available": search_status["search_available"],
            "providers": search_status["providers"],
            "playwright_enabled": cfg.enable_playwright,
        }

    @app.get("/ready")
    async def ready() -> JSONResponse:
        search_status = await search_router.health_check()
        is_ready = bool(search_status["search_available"])
        return JSONResponse(
            status_code=200 if is_ready else 503,
            content={
                "ready": is_ready,
                "search_backend": search_status["search_backend"],
                "providers": search_status["providers"],
            },
        )

    @app.post("/search", response_model=SearchResponse)
    async def search(req: SearchRequest) -> SearchResponse:
        try:
            return await search_router.search_many(
                req.queries,
                categories=req.categories,
                language=req.language,
                safesearch=req.safesearch,
                max_results=req.max_results,
            )
        except SearchError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    @app.post("/read", response_model=ExtractedPage)
    async def read_page(req: ReadPageRequest) -> ExtractedPage:
        try:
            fetched = await fetcher.fetch(req.url)
            parsed = parser.parse(
                fetched.html,
                url=req.url,
                final_url=fetched.final_url,
                content_type=fetched.content_type,
                extraction_mode=req.extraction_mode,
            )
            if browser.enabled and len(parsed.markdown_content.strip()) < 150:
                rendered = await browser.fetch_rendered(req.url)
                parsed = parser.parse(
                    rendered.html,
                    url=req.url,
                    final_url=rendered.final_url,
                    content_type=rendered.content_type,
                    extraction_mode=req.extraction_mode,
                    method_override="playwright",
                )
            return parsed
        except (SSRFError, FetchError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/research", response_model=ResearchResult)
    async def run_research(req: ResearchRequest) -> ResearchResult:
        try:
            return await engine.research(
                req.topic,
                depth=req.depth,
                max_sources=req.max_sources,
                max_queries=req.max_queries,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/compare", response_model=ComparisonResult)
    async def compare_sources(req: CompareRequest) -> ComparisonResult:
        async def _load(url: str) -> SourceRecord:
            domain = urlparse(url).netloc.lower()
            try:
                fetched = await fetcher.fetch(url)
                parsed = parser.parse(
                    fetched.html,
                    url=url,
                    final_url=fetched.final_url,
                    content_type=fetched.content_type,
                )
                return SourceRecord(
                    url=parsed.final_url,
                    title=parsed.title,
                    domain=urlparse(parsed.final_url).netloc.lower() or domain,
                    published_date=parsed.published_date,
                    extracted_content=parsed.markdown_content,
                    relevant_excerpts=extract_relevant_excerpts(parsed.markdown_content, req.topic),
                    extraction_status="success",
                    source_type=classify_source(parsed.final_url),
                )
            except Exception as exc:
                return SourceRecord(
                    url=url,
                    title=domain or url,
                    domain=domain,
                    extraction_status="failed",
                    source_type=classify_source(url),
                    error=str(exc),
                )

        records = await asyncio.gather(*(_load(u) for u in req.source_urls))
        return comparator.compare(req.topic, list(records))

    @app.post("/report")
    async def generate_report(req: ReportRequest) -> dict[str, object]:
        return reporter.generate(req)

    return app


app = create_app()
