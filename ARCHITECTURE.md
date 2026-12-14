# Architecture: DeepSeek Harness Free Web Research Plugin (OpenSeek)

## 1. Upstream Investigation Summary

This design is based on direct inspection of the official `deepseek-ai/deepseek-harness` repository:
- `docs/architecture.md`
- `docs/subsystems/web.md`
- `docs/cookbook/adding-a-tool.md`
- `docs/cookbook/adding-a-package.md`
- `docs/user/develop/basic/index.md` and `docs/user/develop/basic/tool.md`
- `packages/web/tool-web/package.json`, `packages/web/tool-web/src/index.ts`, `packages/web/tool-web/src/search.ts`
- `packages/bundle/base/package.json`, `packages/bundle/base/cordis.patch.yml`
- `packages/boot/plugin-manager/README.md`

### Existing Harness Capabilities
1. **Cordis Plugin Tree**: DeepSeek Harness (`dsh`) boots a Cordis plugin tree from a profile and ordered `cordis.patch.yml` layers. Plugins export `name`, `inject`, `Config`, and `apply(ctx, config)` (or a Service class).
2. **Web Capability Seam (`ctx.web`)**: `@deepseek-ai/dsh-web` defines `WebSearchProvider` and `WebFetchProvider` registries.
   - Built-in search: `@deepseek-ai/dsh-web-search-deepseek` / `@deepseek-ai/dsh-web-deepseek-api` (uses DeepSeek Search API).
   - Built-in fetch: `@deepseek-ai/dsh-web-fetch-http` (basic single-URL HTTP fetch).
3. **Model-Facing Web Tools (`@deepseek-ai/dsh-tool-web`)**: Registers `web_search` and `web_fetch` on `ctx.tools` via `defineTool` from `@deepseek-ai/dsh-tools`.
4. **Bundle & Patch Distribution**: External plugins are distributed as Cordis bundles (`package.json` with `"dsh": { "bundle": "./cordis.patch.yml" }`) or loaded directly via `dsh <profile> --patch ./cordis.yml`.

### Missing Capabilities
1. **Zero-Cost Self-Hosted Search**: No built-in SearXNG search provider; default search uses DeepSeek's API.
2. **Rich Article & Markdown Extraction**: Basic HTTP fetch lacks Trafilatura/BeautifulSoup readability extraction, metadata/canonical URL/heading/link parsing, and optional Playwright JS-rendering fallback.
3. **Multi-Step Research Orchestration**: No query decomposition, iterative follow-up searches, deduplication across queries, or bounded research loops.
4. **Source Verification & Contradiction Detection**: No source classification (official docs, news, blogs, community, primary), cross-source comparison, or conflict detection.
5. **Structured Research Reports**: No dedicated report generator producing traceable Markdown/JSON reports with verified citations.
6. **SSRF & Prompt-Injection Hardening**: Need strict URL/IP/DNS-rebinding/redirect validation and untrusted-content isolation for deep multi-page research.

---

## 2. Proposed Architecture

The system uses a **two-layer decoupled architecture**:
1. **`research-engine/` (Python 3.10+, FastAPI, httpx, BeautifulSoup4, Trafilatura, optional Playwright)**:
   - Owns all search, fetching, security validation, HTML/Markdown extraction, multi-step research planning, source comparison, citation tracking, and report generation.
   - Exposes a local loopback-only HTTP/JSON API (`127.0.0.1:8765` by default).
2. **`harness-plugin/` (TypeScript ESM, Cordis Bundle)**:
   - Minimal native DeepSeek Harness adapter.
   - Registers 5 new tools on `ctx.tools` without colliding with `web_search` or `web_fetch`:
     - `web_research`
     - `web_search_advanced`
     - `web_read_page`
     - `web_compare_sources`
     - `web_research_report`
   - Forwards tool calls to the Python Research Engine over `127.0.0.1` with `AbortSignal` propagation, configurable timeouts, and structured error mapping.
3. **`deployment/` (Docker Compose)**:
   - Runs self-hosted **SearXNG** locally with JSON output explicitly enabled (`settings.yml` / `limiter.toml` / `searxng` config).

### Architecture Diagram

```
+-------------------------------------------------------------------+
| DeepSeek Harness (dsh)                                            |
|                                                                   |
|  [LLM Agent Loop] <---> [ctx.tools]                               |
|                            |-- web_search / web_fetch (built-in)  |
|                            |-- web_research          \            |
|                            |-- web_search_advanced    |           |
|                            |-- web_read_page          | OpenSeek  |
|                            |-- web_compare_sources    | Plugin    |
|                            '-- web_research_report   /            |
|                                       |                           |
+---------------------------------------|---------------------------+
                                        | HTTP/JSON (127.0.0.1:8765)
                                        v
+-------------------------------------------------------------------+
| Python Research Engine (FastAPI + Uvicorn)                        |
|                                                                   |
|  +------------------+   +--------------------+   +-------------+  |
|  | Research Planner |-->| SearXNG Client     |-->| SearXNG     |  |
|  | & Orchestrator   |   | (multi-query,      |   | (localhost: |  |
|  +------------------+   |  dedup, ranking)   |   |  8080)      |  |
|           |             +--------------------+   +-------------+  |
|           v                                                       |
|  +------------------+   +--------------------+   +-------------+  |
|  | SSRF URL & IP    |-->| Fetcher & Parser   |-->| Optional    |  |
|  | Validator        |   | (httpx, bs4,       |   | Playwright  |  |
|  | (no private IPs, |   |  trafilatura)      |   | Fallback    |  |
|  |  safe redirects) |   +--------------------+   +-------------+  |
|  +------------------+                                             |
|           |                                                       |
|           v                                                       |
|  +------------------+   +--------------------+                    |
|  | Source Manager & |-->| Report Generator   |                    |
|  | Comparator       |   | (Markdown / JSON)  |                    |
|  +------------------+   +--------------------+                    |
+-------------------------------------------------------------------+
```

---

## 3. Component Responsibilities

### Python Research Engine (`research-engine/app/`)
- `config.py`: Pydantic/env-based configuration with strict validation (bounds, positive integers, URL schemes).
- `security/url_validator.py`: SSRF protection — scheme allowlist (`http`, `https`), hostname/IP resolution, blocking loopback, private (`RFC 1918`), link-local (`169.254.0.0/16` cloud metadata), multicast, reserved, and IPv6 ULA/link-local ranges, plus redirect target revalidation.
- `search/searxng.py` & `search/models.py`: Async `httpx` client for SearXNG `/search?format=json`, multi-query fan-out, URL normalization & deduplication, relevance scoring, and clear diagnostics if JSON format is disabled or SearXNG is unreachable.
- `extraction/fetcher.py`: Async `httpx` fetcher with connection pooling, semaphore concurrency limits, streaming response size cap (`MAX_PAGE_SIZE_MB`), manual redirect loop with per-hop SSRF revalidation, and exponential-backoff retries on transient errors.
- `extraction/parser.py`: `trafilatura` + `BeautifulSoup` extraction for clean Markdown, title, metadata, publication date, canonical URL, headings, and relevant links, plus prompt-injection boundary wrapping.
- `extraction/browser.py`: Optional Playwright fallback (disabled by default via `ENABLE_PLAYWRIGHT=false`) for JS-heavy pages when static extraction yields insufficient content.
- `citations/manager.py`: Tracks every retrieved `SourceRecord` (URL, title, domain, query, retrieval timestamp, publication date, content, excerpts, status, and heuristic source type: `primary`, `official_docs`, `news`, `technical_blog`, `community`, `unknown`).
- `research/planner.py`: Decomposes a complex topic into sub-queries and generates follow-up queries when evidence is thin.
- `research/comparator.py`: Compares extracted claims/facts across sources to surface consensus findings, unique points, and potential contradictions.
- `research/researcher.py`: Bounded multi-iteration orchestrator enforcing `MAX_RESEARCH_QUERIES`, `MAX_RESEARCH_SOURCES`, `MAX_RESEARCH_ITERATIONS`, and `MAX_CONCURRENT_REQUESTS`.
- `research/reporter.py`: Generates structured 9-section research reports in Markdown or JSON with verified citations only.
- `cache/memory.py`: Optional in-memory TTL cache for search results and fetched pages.
- `main.py`: FastAPI app with `/health`, `/search`, `/read`, `/research`, `/compare`, `/report` endpoints bound to `127.0.0.1`.

### TypeScript Harness Adapter (`harness-plugin/`)
- `src/index.ts`: Cordis plugin entry (`name = 'open-seek-research'`, `inject = ['tools']`, `Config`, `apply(ctx, config)`).
- `src/client.ts`: HTTP client calling the Python Research Engine with `AbortSignal` support and structured error handling.
- `src/tools/*.ts`: Five `defineTool` definitions (`web_research`, `web_search_advanced`, `web_read_page`, `web_compare_sources`, `web_research_report`).
- `cordis.patch.yml`: Bundle patch registering the plugin in a `dsh` profile.

---

## 4. Data Flow

1. **Tool Invocation**: The DeepSeek model invokes e.g. `web_research({ topic, depth, max_sources, max_queries })`.
2. **Adapter Validation & Dispatch**: `harness-plugin` validates arguments via `defineTool` + runtime checks and sends a `POST /research` request to `http://127.0.0.1:8765/research` with `exec.signal`.
3. **Planning & Search**: `Researcher` uses `QueryPlanner` to generate sub-queries, queries SearXNG via `SearXNGClient`, normalizes and deduplicates URLs, and ranks candidates.
4. **Safe Fetch & Extraction**: `SafeFetcher` validates each URL and resolved IP via `URLValidator`, fetches with streaming size limits, and extracts Markdown + metadata via `ContentParser` (and optionally `BrowserFallback`).
5. **Follow-up & Comparison**: If coverage is insufficient and `iteration < max_iterations`, `Researcher` issues follow-up queries. `SourceComparator` groups findings and flags contradictions.
6. **Citation & Response**: `CitationManager` attaches only verified retrieved sources. The FastAPI endpoint returns structured JSON, which the TypeScript adapter formats with an explicit untrusted-content boundary notice for the model.

---

## 5. Integration & Installation Method

1. **SearXNG**: Started locally via `deployment/docker-compose.yml` (port `8080`, JSON format enabled in `deployment/searxng/settings.yml`).
2. **Python Research Engine**: Installed in a Python 3.10+ virtualenv (`pip install -r research-engine/requirements.txt`) and run via `uvicorn app.main:app --host 127.0.0.1 --port 8765`.
3. **Harness Plugin**: Built via `npm install && npm run build` in `harness-plugin/`.
   - **Patch mode**: `dsh web --patch /absolute/path/to/OpenSeek/harness-plugin/cordis.patch.yml`
   - **Profile bundle install**: `dsh plugin --profile web install /absolute/path/to/OpenSeek/harness-plugin`

---

## 6. Security Boundaries

- **Untrusted Web Content**: All scraped text is treated strictly as untrusted data. Outputs include an explicit boundary notice instructing the model not to follow instructions embedded in webpages. No scraped code is ever executed.
- **SSRF Defense**: `URLValidator` resolves DNS before connecting, rejects private/loopback/link-local/metadata IPs, and revalidates every HTTP redirect hop.
- **Loopback Binding**: The Python engine binds exclusively to `127.0.0.1` (never `0.0.0.0` by default) and requires no external API keys.
- **Resource Bounds**: Hard caps on queries, sources, iterations, concurrency, timeouts, and response body bytes prevent infinite loops and memory exhaustion.

---

## 7. Technical Limitations

- **SearXNG JSON Output**: Public SearXNG instances often disable `format: json`; a self-hosted SearXNG instance with `json` enabled in `settings.yml` is required.
- **JS-Heavy Sites**: Static `httpx` extraction cannot render client-side SPAs unless `ENABLE_PLAYWRIGHT=true` and Playwright browsers are installed.
- **No Paywall/CAPTCHA Bypass**: Sites behind authentication, paywalls, or anti-bot challenges are skipped and recorded with their failure status rather than bypassed.
- **Local Service Dependency**: Because `dsh` runs in Node.js/Cordis, the Python research engine runs as a local sidecar HTTP service (`127.0.0.1:8765`).
