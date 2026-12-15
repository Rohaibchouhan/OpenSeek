"""Structured research report generator (Markdown and JSON)."""

from __future__ import annotations

import json
from typing import Any, Literal
from urllib.parse import urlparse

from pydantic import BaseModel, Field, field_validator, model_validator

from app.citations.manager import SourceRecord
from app.research.comparator import ContradictionItem


class ReportSourceInput(BaseModel):
    """Flexible source input for report generation; derives missing domain/title from URL."""

    url: str
    title: str = ""
    domain: str = ""
    discovered_by_query: str = ""
    published_date: str | None = None
    extracted_content: str = ""
    relevant_excerpts: list[str] = Field(default_factory=list)
    extraction_status: str = "success"
    source_type: str = "unknown"

    @model_validator(mode="before")
    @classmethod
    def _coerce_string_url(cls, value: Any) -> Any:
        if isinstance(value, str):
            return {"url": value.strip()}
        return value

    @model_validator(mode="after")
    def _fill_defaults_from_url(self) -> "ReportSourceInput":
        host = urlparse(self.url).netloc.lower()
        if not self.domain.strip():
            self.domain = host or "unknown"
        if not self.title.strip():
            self.title = host or self.url
        return self


class ReportRequest(BaseModel):
    """Input payload for generating a structured research report."""

    topic: str = Field(min_length=1)
    summary: str = ""
    findings: list[dict[str, Any] | str] = Field(default_factory=list)
    sources: list[ReportSourceInput | SourceRecord] = Field(default_factory=list)
    contradictions: list[dict[str, Any] | ContradictionItem] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    format: Literal["markdown", "json"] = "markdown"

    @field_validator("format", mode="before")
    @classmethod
    def _normalize_format(cls, value: Any) -> str:
        if isinstance(value, str):
            lowered = value.strip().lower()
            if lowered in ("md", "markdown"):
                return "markdown"
            if lowered == "json":
                return "json"
        return str(value)


class ResearchReporter:
    """Generates traceable 9-section research reports in Markdown or JSON."""

    def generate(self, req: ReportRequest) -> dict[str, Any]:
        verified_urls = {s.url for s in req.sources if s.url}
        references = [
            {
                "index": idx,
                "title": src.title,
                "url": src.url,
                "source_type": src.source_type,
                "published_date": src.published_date,
                "status": src.extraction_status,
            }
            for idx, src in enumerate(req.sources, start=1)
        ]

        # Normalize findings (accept dict or plain string) and keep only traceable URLs.
        clean_findings: list[dict[str, Any]] = []
        for f in req.findings:
            if isinstance(f, str):
                claim = f.strip()
                if claim:
                    clean_findings.append({"claim": claim, "source_urls": [], "confidence": "single_source"})
                continue
            claim = str(f.get("claim", "")).strip()
            if not claim:
                continue
            raw_urls = f.get("source_urls", [])
            urls = [u for u in raw_urls if isinstance(u, str) and u in verified_urls] if isinstance(raw_urls, list) else []
            clean_findings.append(
                {
                    "claim": claim,
                    "source_urls": urls,
                    "confidence": f.get("confidence", "single_source"),
                }
            )

        exec_summary = req.summary.strip() or (
            f"Research report on '{req.topic}' synthesized from {len(req.sources)} retrieved source(s)."
        )

        conclusion = (
            f"Based on {len(req.sources)} retrieved source(s), {len(clean_findings)} key finding(s) "
            f"were documented for '{req.topic}'."
            if clean_findings
            else f"Insufficient verified evidence was retrieved to draw strong conclusions for '{req.topic}'."
        )

        normalized_contradictions = [
            c.model_dump() if isinstance(c, ContradictionItem) else c for c in req.contradictions
        ]

        structured = {
            "research_question": req.topic,
            "executive_summary": exec_summary,
            "key_findings": clean_findings,
            "detailed_explanation": [
                {
                    "source_url": src.url,
                    "title": src.title,
                    "source_type": src.source_type,
                    "excerpts": src.relevant_excerpts[:2],
                }
                for src in req.sources
                if src.extraction_status == "success"
            ],
            "important_evidence": [
                {"excerpt": ex, "source_url": src.url}
                for src in req.sources
                for ex in src.relevant_excerpts[:1]
                if src.extraction_status == "success"
            ],
            "conflicting_information": normalized_contradictions,
            "limitations": req.limitations
            or ["Automated extraction may omit dynamic content or paywalled sources."],
            "conclusion": conclusion,
            "references": references,
        }

        if req.format == "json":
            return {
                "format": "json",
                "report": json.dumps(structured, indent=2),
                "structured": structured,
                "references": references,
            }

        md = self._render_markdown(structured)
        return {
            "format": "markdown",
            "report": md,
            "references": references,
        }

    def _render_markdown(self, data: dict[str, Any]) -> str:
        lines: list[str] = [
            f"# Research Report: {data['research_question']}",
            "",
            "## 1. Research Question",
            data["research_question"],
            "",
            "## 2. Executive Summary",
            data["executive_summary"],
            "",
            "## 3. Key Findings",
        ]
        if data["key_findings"]:
            for idx, item in enumerate(data["key_findings"], start=1):
                cites = ", ".join(item["source_urls"]) if item["source_urls"] else "No direct URL attached"
                lines.append(f"{idx}. {item['claim']} *(Sources: {cites})*")
        else:
            lines.append("- No verified findings available.")

        lines.extend(["", "## 4. Detailed Explanation"])
        if data["detailed_explanation"]:
            for detail in data["detailed_explanation"]:
                lines.append(f"### {detail['title']} (`{detail['source_type']}`)")
                lines.append(f"Source: {detail['source_url']}")
                for ex in detail["excerpts"]:
                    lines.append(f"> {ex}")
                lines.append("")
        else:
            lines.append("No detailed source explanations available.")

        lines.extend(["", "## 5. Important Evidence"])
        if data["important_evidence"]:
            for ev in data["important_evidence"]:
                lines.append(f"- {ev['excerpt']} ([source]({ev['source_url']}))")
        else:
            lines.append("- None extracted.")

        lines.extend(["", "## 6. Conflicting Information"])
        if data["conflicting_information"]:
            for c in data["conflicting_information"]:
                lines.append(f"- **{c.get('topic_hint', 'Conflict')}**: {c.get('reason', '')}")
                lines.append(f"  - Source A ({c.get('source_a_url', '')}): {c.get('source_a_claim', '')}")
                lines.append(f"  - Source B ({c.get('source_b_url', '')}): {c.get('source_b_claim', '')}")
        else:
            lines.append("- No significant contradictions detected across retrieved sources.")

        lines.extend(["", "## 7. Limitations"])
        for lim in data["limitations"]:
            lines.append(f"- {lim}")

        lines.extend(["", "## 8. Conclusion", data["conclusion"], "", "## 9. References and Source URLs"])
        if data["references"]:
            for ref in data["references"]:
                date_str = f" ({ref['published_date']})" if ref["published_date"] else ""
                lines.append(
                    f"[{ref['index']}] {ref['title']}{date_str} — {ref['url']} (`{ref['source_type']}`)"
                )
        else:
            lines.append("- No references.")

        return "\n".join(lines)
