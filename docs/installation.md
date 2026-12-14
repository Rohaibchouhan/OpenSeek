# Installation Guide

This guide covers setting up **OpenSeek** (the free Web Research Plugin for DeepSeek Harness) on **Windows (PowerShell)** and **Linux / macOS**.

## Prerequisites

- **Python 3.10+**
- **Node.js 20+** and `npm`
- **Docker** (recommended for self-hosted SearXNG) or a local SearXNG installation
- **DeepSeek Harness (`dsh`)** installed and configured with your model

---

## 1. Clone the Repository

```sh
git clone https://github.com/Rohaibchouhan/OpenSeek.git
cd OpenSeek
```

Copy `.env.example` to `.env` and adjust settings if needed:

### Windows (PowerShell)
```powershell
Copy-Item .env.example .env
```

### Linux / macOS
```bash
cp .env.example .env
```

---

## 2. Start Self-Hosted SearXNG

SearXNG must have `json` output enabled in `search.formats`. The included `deployment/searxng/settings.yml` enables both `html` and `json`.

```sh
docker compose -f deployment/docker-compose.yml up -d
```

Verify SearXNG returns JSON:

### Windows (PowerShell)
```powershell
Invoke-RestMethod "http://127.0.0.1:8080/search?q=python&format=json" | Select-Object -ExpandProperty results | Select-Object -First 2 title, url
```

### Linux / macOS
```bash
curl -s "http://127.0.0.1:8080/search?q=python&format=json" | head -c 400
```

---

## 3. Install & Start the Python Research Engine

### Windows (PowerShell)
```powershell
python -m venv research-engine\.venv
.\research-engine\.venv\Scripts\pip.exe install -r research-engine\requirements.txt
.\research-engine\.venv\Scripts\uvicorn.exe app.main:app --app-dir research-engine --host 127.0.0.1 --port 8765
```

### Linux / macOS
```bash
python3 -m venv research-engine/.venv
research-engine/.venv/bin/pip install -r research-engine/requirements.txt
research-engine/.venv/bin/uvicorn app.main:app --app-dir research-engine --host 127.0.0.1 --port 8765
```

### Optional: Enable Playwright Fallback (JS-rendered pages)
```sh
pip install playwright
playwright install chromium
```
Then set `ENABLE_PLAYWRIGHT=true` in `.env`.

---

## 4. Build & Register the DeepSeek Harness Plugin

```sh
cd harness-plugin
npm install
npm run build
```

### Option A: Load via `--patch` (Recommended for local testing)
Use the absolute path to `harness-plugin/cordis.patch.yml`:

```sh
dsh web --patch /absolute/path/to/OpenSeek/harness-plugin/cordis.patch.yml
```

### Option B: Install as a Profile Bundle
```sh
dsh plugin --profile web install /absolute/path/to/OpenSeek/harness-plugin
```

Restart or reload `dsh` if HMR is disabled. Your existing model configuration remains untouched.
