# Configuration Reference

## Python Research Engine (`.env`)

| Variable | Default | Description |
|---|---|---|
| `SEARXNG_URL` | `http://localhost:8080` | Base URL of your self-hosted SearXNG instance |
| `SEARCH_TIMEOUT` | `20` | SearXNG request timeout (seconds) |
| `MAX_SEARCH_RESULTS` | `10` | Maximum search results returned per query |
| `MAX_RESEARCH_QUERIES` | `8` | Hard cap on queries executed per `web_research` call |
| `MAX_RESEARCH_SOURCES` | `10` | Hard cap on sources collected per `web_research` call |
| `MAX_RESEARCH_ITERATIONS` | `3` | Hard cap on search/read iterations |
| `MAX_PAGE_SIZE_MB` | `5` | Maximum webpage download size in MiB |
| `MAX_CONCURRENT_REQUESTS` | `5` | Concurrent HTTP requests semaphore limit |
| `REQUEST_TIMEOUT` | `15` | Per-page HTTP timeout (seconds) |
| `MAX_REDIRECTS` | `5` | Maximum HTTP redirects followed (each hop is SSRF-checked) |
| `ENABLE_PLAYWRIGHT` | `false` | Enable headless Chromium fallback for JS-heavy pages |
| `CACHE_ENABLED` | `true` | Enable in-memory TTL cache |
| `CACHE_TTL_SECONDS` | `300` | Cache entry lifetime in seconds |
| `ENGINE_HOST` | `127.0.0.1` | Bind host for FastAPI (keep `127.0.0.1` for local security) |
| `ENGINE_PORT` | `8765` | Port for FastAPI |

## Harness Plugin (`cordis.patch.yml`)

```yaml
- insert:
    - id: openseek-web-research
      name: '@openseek/dsh-web-research'
      config:
        engineUrl: 'http://127.0.0.1:8765'
        requestTimeoutMs: 60000
        enableResearch: true
        enableSearchAdvanced: true
        enableReadPage: true
        enableCompareSources: true
        enableReport: true
```
