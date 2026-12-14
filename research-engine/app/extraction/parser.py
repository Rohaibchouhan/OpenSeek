"""HTML parsing, article extraction, Markdown conversion, and sanitization."""

from __future__ import annotations

import re
from typing import Literal
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup
from pydantic import BaseModel, Field
import trafilatura


class PageLink(BaseModel):
    """Relevant hyperlink extracted from a webpage."""

    text: str
    url: str


class ExtractedPage(BaseModel):
    """Structured content and metadata extracted from a webpage."""

    url: str
    final_url: str
    title: str
    markdown_content: str
    published_date: str | None = None
    canonical_url: str | None = None
    description: str | None = None
    author: str | None = None
    headings: list[str] = Field(default_factory=list)
    links: list[PageLink] = Field(default_factory=list)
    extraction_method: Literal["trafilatura", "beautifulsoup", "plain_text", "playwright"] = "trafilatura"
    char_count: int = 0


_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_MULTI_NEWLINE_RE = re.compile(r"\n{3,}")

_STRIP_TAGS = ("script", "style", "noscript", "iframe", "svg", "nav", "footer", "aside", "form")


def sanitize_text(text: str, max_chars: int) -> str:
    """Remove control characters, normalize whitespace, and bound length."""
    cleaned = _CONTROL_CHARS_RE.sub("", text)
    cleaned = _MULTI_NEWLINE_RE.sub("\n\n", cleaned).strip()
    if len(cleaned) > max_chars:
        cleaned = cleaned[:max_chars].rstrip() + "\n\n[Content truncated]"
    return cleaned


class ContentParser:
    """Extracts clean Markdown, metadata, headings, and links from HTML or plain text."""

    def __init__(self, max_content_chars: int = 20_000) -> None:
        self._max_content_chars = max_content_chars

    def parse(
        self,
        html: str,
        *,
        url: str,
        final_url: str,
        content_type: str = "text/html",
        extraction_mode: Literal["article", "full"] = "article",
        method_override: Literal["playwright"] | None = None,
    ) -> ExtractedPage:
        """Parse HTML/text into an ExtractedPage."""
        if content_type.startswith("text/plain"):
            cleaned = sanitize_text(html, self._max_content_chars)
            return ExtractedPage(
                url=url,
                final_url=final_url,
                title=urlparse(final_url).netloc,
                markdown_content=cleaned,
                extraction_method=method_override or "plain_text",
                char_count=len(cleaned),
            )

        soup = BeautifulSoup(html, "lxml")

        title = self._extract_title(soup, final_url)
        canonical_url = self._extract_canonical(soup, final_url)
        description = self._extract_meta(soup, ("description", "og:description", "twitter:description"))
        author = self._extract_meta(soup, ("author", "article:author"))
        published_date = self._extract_meta(
            soup,
            ("article:published_time", "og:published_time", "pubdate", "publishdate", "date", "dc.date"),
        )
        headings = self._extract_headings(soup)
        links = self._extract_links(soup, final_url)

        markdown_text = ""
        method: Literal["trafilatura", "beautifulsoup", "plain_text", "playwright"] = method_override or "trafilatura"

        if extraction_mode == "article":
            extracted = trafilatura.extract(
                html,
                url=final_url,
                output_format="markdown",
                include_links=True,
                include_formatting=True,
                favor_precision=True,
            )
            if extracted and len(extracted.strip()) >= 80:
                markdown_text = extracted.strip()

        if not markdown_text:
            if not method_override:
                method = "beautifulsoup"
            markdown_text = self._fallback_bs4_markdown(soup)

        markdown_text = sanitize_text(markdown_text, self._max_content_chars)

        return ExtractedPage(
            url=url,
            final_url=final_url,
            title=title,
            markdown_content=markdown_text,
            published_date=published_date,
            canonical_url=canonical_url,
            description=description,
            author=author,
            headings=headings[:30],
            links=links[:25],
            extraction_method=method,
            char_count=len(markdown_text),
        )

    def _extract_title(self, soup: BeautifulSoup, fallback_url: str) -> str:
        og_title = soup.find("meta", attrs={"property": "og:title"})
        if og_title and og_title.get("content"):
            return str(og_title["content"]).strip()
        if soup.title and soup.title.string:
            return soup.title.string.strip()
        h1 = soup.find("h1")
        if h1:
            text = h1.get_text(" ", strip=True)
            if text:
                return text
        return urlparse(fallback_url).netloc

    def _extract_canonical(self, soup: BeautifulSoup, base_url: str) -> str | None:
        link = soup.find("link", rel=lambda v: v and "canonical" in v)
        if link and link.get("href"):
            return urljoin(base_url, str(link["href"]).strip())
        return None

    def _extract_meta(self, soup: BeautifulSoup, names: tuple[str, ...]) -> str | None:
        for key in names:
            tag = soup.find("meta", attrs={"name": key}) or soup.find("meta", attrs={"property": key})
            if tag and tag.get("content"):
                val = str(tag["content"]).strip()
                if val:
                    return val
        return None

    def _extract_headings(self, soup: BeautifulSoup) -> list[str]:
        headings: list[str] = []
        for tag in soup.find_all(["h1", "h2", "h3"]):
            text = tag.get_text(" ", strip=True)
            if text and text not in headings:
                headings.append(text)
        return headings

    def _extract_links(self, soup: BeautifulSoup, base_url: str) -> list[PageLink]:
        links: list[PageLink] = []
        seen: set[str] = set()
        for a in soup.find_all("a", href=True):
            href = str(a["href"]).strip()
            if not href or href.startswith(("#", "javascript:", "mailto:")):
                continue
            abs_url = urljoin(base_url, href)
            if not abs_url.startswith(("http://", "https://")) or abs_url in seen:
                continue
            text = a.get_text(" ", strip=True)
            if not text or len(text) < 2:
                continue
            seen.add(abs_url)
            links.append(PageLink(text=text[:120], url=abs_url))
        return links

    def _fallback_bs4_markdown(self, soup: BeautifulSoup) -> str:
        clone = BeautifulSoup(str(soup), "lxml")
        for tag in clone.find_all(_STRIP_TAGS):
            tag.decompose()

        root = clone.find("main") or clone.find("article") or clone.body or clone
        lines: list[str] = []
        for el in root.find_all(["h1", "h2", "h3", "h4", "p", "li", "pre", "blockquote"]):
            text = el.get_text(" ", strip=True)
            if not text:
                continue
            name = el.name
            if name == "h1":
                lines.append(f"# {text}")
            elif name == "h2":
                lines.append(f"## {text}")
            elif name in ("h3", "h4"):
                lines.append(f"### {text}")
            elif name == "li":
                lines.append(f"- {text}")
            elif name == "blockquote":
                lines.append(f"> {text}")
            elif name == "pre":
                lines.append(f"```\n{text}\n```")
            else:
                lines.append(text)
        return "\n\n".join(lines)
