# OpenSeek — Free Web Research Plugin for DeepSeek Harness

**OpenSeek** (`@openseek/dsh-web-research`) is a completely free, open-source multi-step web research plugin for the official [DeepSeek Harness](https://github.com/deepseek-ai/deepseek-harness) (`dsh`).

It extends DeepSeek Harness with multi-query internet search, SSRF-safe webpage reading, source classification, contradiction detection, and structured citation reporting—without paid search APIs, paid scrapers, or modifying your existing Harness model configuration.

---

## Features

- **Automatic Backend Startup**: When DeepSeek Harness starts, the plugin automatically checks `127.0.0.1:8765`, bootstraps `research-engine/.venv` on first run if needed, launches Uvicorn, waits for `/health`, gates tool registration on health, restarts on unexpected crashes, and gracefully terminates only its own child process on Harness shutdown.
- **100% Free & Model-Independent Search**: Prefers self-hosted **SearXNG** (`json` format) when running, and automatically falls back to a free, zero-API-key **DuckDuckGo HTML** provider when SearXNG is not running. Requires no DeepSeek API key and works with any tool-calling model configured in DeepSeek Harness.
- **Clean Webpage Extraction**: Uses `httpx`, `trafilatura`, and `BeautifulSoup` to extract readable Markdown, titles, metadata, publication dates, canonical URLs, headings, and links. Optional Playwright fallback for JS-rendered pages (`ENABLE_PLAYWRIGHT=false` by default).
- **Bounded Multi-Step Research**: Decomposes complex questions into sub-queries, runs bounded search/read iterations, performs follow-up searches when evidence is sparse, and enforces strict query/source/iteration limits.
- **Source Verification & Contradiction Detection**: Classifies sources (`primary`, `official_docs`, `news`, `technical_blog`, `community`, `unknown`), compares claims across pages, and flags contradictions.
- **Structured Research Reports**: Generates 9-section Markdown or JSON reports with traceable citations (never fabricates URLs or metadata).
- **Security Hardened**: SSRF protection (blocks loopback, private RFC-1918, link-local, cloud metadata IPs, unsafe redirects, and non-HTTP/HTTPS schemes), response size caps, and explicit untrusted-content prompt-injection boundaries.

---

## Architecture

```
DeepSeek Harness (dsh)
  └── @openseek/dsh-web-research (Cordis plugin, TypeScript)
        ├── web_research
        ├── web_search_advanced
        ├── web_read_page
        ├── web_compare_sources
        └── web_research_report
              │
              │ HTTP/JSON (127.0.0.1:8765)
              ▼
Python Research Engine (FastAPI + Uvicorn)
  ├── SearXNG Client ──────────► Self-Hosted SearXNG (localhost:8080)
  ├── SSRF URL/IP Validator
  ├── Safe HTTP Fetcher + Trafilatura / BS4 (+ optional Playwright)
  ├── Source Manager & Comparator
  └── Report Generator
```

See [ARCHITECTURE.md](./ARCHITECTURE.md) for the full upstream investigation, data flow, and security boundaries.

---

## Technology Stack

| Component | Technology |
|---|---|
| Harness Adapter | TypeScript, Cordis (`@deepseek-ai/dsh-tools`, `@deepseek-ai/cordis`) |
| Research Engine | Python 3.10+, FastAPI, Uvicorn |
| Web Search | Self-hosted SearXNG |
| HTTP & Parsing | `httpx`, `beautifulsoup4`, `lxml`, `trafilatura` |
| Optional Browser | `playwright` (disabled by default) |
| Caching | In-memory TTL cache |
| Testing | `pytest`, `pytest-asyncio`, `respx`, `vitest` |

---

## Quick Start (DeepSeek Harness Desktop)

### One-Time Prerequisites
- **Python 3.10+** installed on `PATH` (for the local research engine).
- **Optional (Recommended for heavy research)**: **Docker** to run self-hosted SearXNG. Without Docker/SearXNG, OpenSeek automatically uses its free DuckDuckGo HTML fallback (note: public search engines may impose rate limits or CAPTCHAs under heavy automated queries).

### Install in DeepSeek Harness Desktop
1. Open **Plugins** in DeepSeek Harness Desktop and install from Git:
   ```
   https://github.com/Rohaibchouhan/OpenSeek.git
   ```
2. Enable **OpenSeek Web Research** (`@openseek/dsh-web-research`).
3. On startup, OpenSeek automatically bootstraps `research-engine/.venv` (first run only) and starts the local Python backend on `127.0.0.1:8765`. No manual `uvicorn` command is required.

### Manual CLI / Development Setup

```sh
git clone https://github.com/Rohaibchouhan/OpenSeek.git
cd OpenSeek
```

**Windows (PowerShell):**
```powershell
Copy-Item .env.example .env
```

**Linux / macOS:**
```bash
cp .env.example .env
```

### 2. Start Self-Hosted SearXNG

```sh
docker compose -f deployment/docker-compose.yml up -d
```

> **Note:** `deployment/searxng/settings.yml` explicitly enables `json` under `search.formats`. Public SearXNG instances often disable JSON output and will return HTTP 403.

### 3. Start the Python Research Engine

**Windows (PowerShell):**
```powershell
python -m venv research-engine\.venv
.\research-engine\.venv\Scripts\pip.exe install -r research-engine\requirements.txt
.\research-engine\.venv\Scripts\uvicorn.exe app.main:app --app-dir research-engine --host 127.0.0.1 --port 8765
```

**Linux / macOS:**
```bash
python3 -m venv research-engine/.venv
research-engine/.venv/bin/pip install -r research-engine/requirements.txt
research-engine/.venv/bin/uvicorn app.main:app --app-dir research-engine --host 127.0.0.1 --port 8765
```

### 4. Build & Integrate with DeepSeek Harness

```sh
cd harness-plugin
npm install
npm run build
```

Load into DeepSeek Harness using `--patch` (use the absolute path to `cordis.patch.yml`):
```sh
dsh web --patch /absolute/path/to/OpenSeek/harness-plugin/cordis.patch.yml
```

Or install into a `dsh` profile as a bundle:
```sh
dsh plugin --profile web install /absolute/path/to/OpenSeek/harness-plugin
```

Restart or reload `dsh` as required. Your existing DeepSeek Harness model configuration is preserved.

---

## Documentation

- [Architecture](./ARCHITECTURE.md)
- [Installation Guide](./docs/installation.md)
- [Configuration Reference](./docs/configuration.md)
- [Tools Reference](./docs/tools.md)
- [Troubleshooting](./docs/troubleshooting.md)
- [Contributing](./CONTRIBUTING.md)

---

## Running Tests

**Python unit tests (mocked HTTP, no live SearXNG required):**
```sh
pytest -m "not integration" -v research-engine/tests
```

**Optional live SearXNG integration test (requires SearXNG running on `localhost:8080`):**
```sh
pytest -m integration -v research-engine/tests
```

**TypeScript plugin build & tests:**
```sh
cd harness-plugin
npm run typecheck
npm run build
npm test
```

---

## Security & Limitations

- **Untrusted Web Data**: All extracted webpage content is wrapped with an explicit untrusted-content boundary notice. Scraped code is never executed.
- **SSRF Protection**: Blocks `localhost`, private IP ranges, `.local`/`.internal` domains, cloud metadata endpoints (`169.254.169.254`), non-HTTP/HTTPS schemes, and unsafe redirect targets.
- **No Auth/CAPTCHA Bypass**: Sites requiring login, paywalls, or anti-bot challenges are not bypassed and are reported as failed/skipped.
- **Sidecar Service**: Because DeepSeek Harness runs on Node.js/Cordis, the Python research engine runs locally on `127.0.0.1:8765`.

---

## License

[MIT](./LICENSE)
