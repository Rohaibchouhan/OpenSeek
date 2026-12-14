# Troubleshooting

## SearXNG returns HTTP 403 Forbidden or HTML instead of JSON
- **Cause**: JSON output is disabled by default on many SearXNG setups.
- **Fix**: Ensure `deployment/searxng/settings.yml` contains:
  ```yaml
  search:
    formats:
      - html
      - json
  ```
  Restart SearXNG: `docker compose -f deployment/docker-compose.yml restart searxng`.

## `Failed to reach OpenSeek Python research engine at http://127.0.0.1:8765`
- **Cause**: The FastAPI service is not running or is listening on a different port.
- **Fix**: Start the Python engine:
  `uvicorn app.main:app --app-dir research-engine --host 127.0.0.1 --port 8765`

## `Blocked unsafe URL` / SSRF Error
- **Cause**: OpenSeek blocks `localhost`, `127.0.0.1`, private RFC-1918 networks, `.local`/`.internal` hostnames, and cloud metadata IPs (`169.254.169.254`).
- **Fix**: Only public `http://` and `https://` URLs are permitted for webpage fetching.

## Empty or sparse content on JavaScript-heavy sites
- **Cause**: Static HTTP fetching does not execute client-side JavaScript.
- **Fix**: Install Playwright (`pip install playwright && playwright install chromium`) and set `ENABLE_PLAYWRIGHT=true` in `.env`.
