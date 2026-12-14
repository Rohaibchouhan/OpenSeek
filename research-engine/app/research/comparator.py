"""Cross-source comparison and contradiction detection."""

from __future__ import annotations

import re
from pydantic import BaseModel, Field

from app.citations.manager import SourceRecord

_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")
_NEGATION_RE = re.compile(r"\b(no|not|never|none|cannot|can't|doesn't|isn't|false|deprecated|unaffected)\b", re.I)
_VERSION_OR_NUM_RE = re.compile(r"\b(?:v?\d+(?:\.\d+){1,3}|\d+(?:\.\d+)?%)\b")


class ContradictionItem(BaseModel):
    """Potential disagreement or discrepancy detected across sources."""

    topic_hint: str
    source_a_url: str
    source_a_claim: str
    source_b_url: str
    source_b_claim: str
    reason: str


class ComparisonResult(BaseModel):
    """Structured comparison across multiple retrieved sources."""

    topic: str
    sources_compared: int
    common_findings: list[str] = Field(default_factory=list)
    unique_points: dict[str, list[str]] = Field(default_factory=dict)
    contradictions: list[ContradictionItem] = Field(default_factory=list)


def _extract_sentences(text: str, max_sentences: int = 25) -> list[str]:
    cleaned = " ".join(text.split())
    sentences = [s.strip() for s in _SENTENCE_SPLIT_RE.split(cleaned) if 35 <= len(s.strip()) <= 360]
    return sentences[:max_sentences]


def _keywords(text: str) -> set[str]:
    return {w.lower() for w in re.findall(r"[A-Za-z0-9]{4,}", text)}


class SourceComparator:
    """Compares extracted source contents to find consensus and contradictions."""

    def compare(self, topic: str, sources: list[SourceRecord]) -> ComparisonResult:
        usable = [s for s in sources if s.extraction_status == "success" and s.extracted_content.strip()]
        if len(usable) < 2:
            unique = {s.url: _extract_sentences(s.extracted_content, 5) for s in usable}
            return ComparisonResult(
                topic=topic,
                sources_compared=len(usable),
                common_findings=[],
                unique_points=unique,
                contradictions=[],
            )

        topic_kws = _keywords(topic)
        sentences_by_source: dict[str, list[str]] = {
            s.url: _extract_sentences(s.extracted_content, 20) for s in usable
        }

        common_findings: list[str] = []
        contradictions: list[ContradictionItem] = []
        seen_common: set[str] = set()
        seen_conflict_pairs: set[tuple[str, str]] = set()

        urls = list(sentences_by_source.keys())
        for i in range(len(urls)):
            for j in range(i + 1, len(urls)):
                u1, u2 = urls[i], urls[j]
                for s1 in sentences_by_source[u1]:
                    kw1 = _keywords(s1)
                    if not kw1:
                        continue
                    for s2 in sentences_by_source[u2]:
                        kw2 = _keywords(s2)
                        overlap = kw1 & kw2
                        # Require meaningful shared terms beyond generic topic words
                        specific_overlap = overlap - topic_kws
                        if len(overlap) < 4 or len(specific_overlap) < 2:
                            continue

                        neg1 = bool(_NEGATION_RE.search(s1))
                        neg2 = bool(_NEGATION_RE.search(s2))
                        nums1 = set(_VERSION_OR_NUM_RE.findall(s1))
                        nums2 = set(_VERSION_OR_NUM_RE.findall(s2))

                        pair_key = (min(u1, u2), max(u1, u2))
                        if neg1 != neg2 and pair_key not in seen_conflict_pairs:
                            seen_conflict_pairs.add(pair_key)
                            contradictions.append(
                                ContradictionItem(
                                    topic_hint=", ".join(sorted(specific_overlap)[:4]),
                                    source_a_url=u1,
                                    source_a_claim=s1,
                                    source_b_url=u2,
                                    source_b_claim=s2,
                                    reason="Polarity/negation mismatch on shared subject terms.",
                                )
                            )
                        elif nums1 and nums2 and nums1 != nums2 and pair_key not in seen_conflict_pairs:
                            seen_conflict_pairs.add(pair_key)
                            contradictions.append(
                                ContradictionItem(
                                    topic_hint=", ".join(sorted(specific_overlap)[:4]),
                                    source_a_url=u1,
                                    source_a_claim=s1,
                                    source_b_url=u2,
                                    source_b_claim=s2,
                                    reason=f"Conflicting numeric/version values ({sorted(nums1)} vs {sorted(nums2)}).",
                                )
                            )
                        elif len(common_findings) < 8:
                            norm_key = " ".join(sorted(specific_overlap)[:5])
                            if norm_key not in seen_common:
                                seen_common.add(norm_key)
                                common_findings.append(s1)

        unique_points: dict[str, list[str]] = {}
        for src in usable:
            sents = sentences_by_source[src.url]
            unique_points[src.url] = sents[:3]

        return ComparisonResult(
            topic=topic,
            sources_compared=len(usable),
            common_findings=common_findings,
            unique_points=unique_points,
            contradictions=contradictions[:10],
        )
