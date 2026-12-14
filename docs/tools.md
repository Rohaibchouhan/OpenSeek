# Harness Tools Reference

OpenSeek registers 5 tools on `ctx.tools` without colliding with DeepSeek Harness's built-in `web_search` and `web_fetch` tools.

## 1. `web_research`
Conduct bounded multi-step research on a complex topic.
- **Inputs**: `topic` (required), `depth` (`quick` | `standard` | `deep`), `max_sources`, `max_queries`
- **Outputs**: `summary`, `findings` (with `source_urls`), `sources`, `limitations`

## 2. `web_search_advanced`
Execute multi-query searches via self-hosted SearXNG with deduplication and ranking.
- **Inputs**: `queries` (required string array), `categories`, `language`, `max_results`
- **Outputs**: deduplicated `results` with `title`, `url`, `snippet`, `engines`, `published_date`, `score`

## 3. `web_read_page`
Fetch an HTTP/HTTPS URL safely (SSRF-protected) and extract clean Markdown + metadata.
- **Inputs**: `url` (required), `extraction_mode` (`article` | `full`)
- **Outputs**: `title`, `markdown_content`, `published_date`, `canonical_url`, `headings`, `links`

## 4. `web_compare_sources`
Fetch and compare multiple URLs on a topic to surface common findings and contradictions.
- **Inputs**: `topic` (required), `source_urls` (required, minimum 2 URLs)
- **Outputs**: `common_findings`, `unique_points`, `contradictions`

## 5. `web_research_report`
Generate a structured 9-section research report (Markdown or JSON) from verified findings and sources.
- **Inputs**: `topic` (required), `findings` (required), `sources` (required), `format` (`markdown` | `json`)
- **Outputs**: `report`, `references`
