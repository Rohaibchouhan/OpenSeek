"""Query decomposition and follow-up query generation."""

from __future__ import annotations

import re
from typing import Literal

ResearchDepth = Literal["quick", "standard", "deep"]

_STOP_WORDS = frozenset(
    {
        "the",
        "and",
        "for",
        "with",
        "that",
        "this",
        "from",
        "into",
        "about",
        "what",
        "when",
        "where",
        "which",
        "their",
        "explain",
        "describe",
        "research",
        "investigate",
        "latest",
        "recent",
        "how",
        "why",
        "are",
        "was",
        "were",
    }
)


class QueryPlanner:
    """Breaks complex research questions into focused, bounded search queries."""

    def plan_initial_queries(
        self,
        topic: str,
        *,
        depth: ResearchDepth = "standard",
        max_queries: int = 5,
    ) -> list[str]:
        """Generate initial search queries from the user's research topic."""
        cleaned = " ".join(topic.strip().split())
        if not cleaned:
            return []

        target_count = {"quick": 2, "standard": 4, "deep": 6}[depth]
        target_count = min(target_count, max_queries)

        queries: list[str] = [cleaned]

        # Extract core keywords for focused angles
        tokens = [
            t
            for t in re.findall(r"[A-Za-z0-9._-]+", cleaned)
            if len(t) > 2 and t.lower() not in _STOP_WORDS
        ]
        core = " ".join(tokens[:6]) if tokens else cleaned

        candidates = [
            f"{core} official documentation advisory",
            f"{core} analysis impact details",
            f"{core} technical comparison benchmark",
            f"{core} limitations issues criticism",
            f"{core} recent updates changelog",
        ]

        for candidate in candidates:
            if len(queries) >= target_count:
                break
            if candidate.lower() not in {q.lower() for q in queries}:
                queries.append(candidate)

        return queries[:target_count]

    def plan_followup_queries(
        self,
        topic: str,
        existing_queries: list[str],
        *,
        missing_aspects: list[str] | None = None,
        max_new: int = 2,
    ) -> list[str]:
        """Generate follow-up queries when initial evidence is sparse or conflicting."""
        seen = {q.lower() for q in existing_queries}
        tokens = [
            t
            for t in re.findall(r"[A-Za-z0-9._-]+", topic)
            if len(t) > 2 and t.lower() not in _STOP_WORDS
        ]
        core = " ".join(tokens[:5]) if tokens else topic.strip()

        followups: list[str] = []
        if missing_aspects:
            for aspect in missing_aspects:
                q = f"{core} {aspect}".strip()
                if q.lower() not in seen:
                    followups.append(q)
                    seen.add(q.lower())
                if len(followups) >= max_new:
                    return followups

        defaults = [
            f"{core} primary source verification",
            f"{core} CVE security advisory" if "vulnerab" in topic.lower() or "security" in topic.lower() else f"{core} evidence data",
        ]
        for q in defaults:
            if len(followups) >= max_new:
                break
            if q.lower() not in seen:
                followups.append(q)
                seen.add(q.lower())
        return followups
