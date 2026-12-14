"""Source tracking, classification, and citation management."""

from app.citations.manager import CitationManager, SourceRecord, SourceType, classify_source

__all__ = ["CitationManager", "SourceRecord", "SourceType", "classify_source"]
