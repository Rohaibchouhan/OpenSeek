# Contributing to OpenSeek

Contributions are welcome!

## Development Setup

1. **Python Research Engine**:
   ```sh
   python -m venv research-engine/.venv
   # Activate venv, then:
   pip install -r research-engine/requirements.txt
   pytest -m "not integration" research-engine/tests
   ```

2. **TypeScript Harness Plugin**:
   ```sh
   cd harness-plugin
   npm install
   npm run typecheck
   npm run build
   npm test
   ```

## Guidelines

- Keep all dependencies 100% free and open source (no paid search or scraping APIs).
- Preserve SSRF protections and untrusted-content boundaries.
- Add unit tests for all new features and bug fixes.
- Never commit `.env` files or secrets.
