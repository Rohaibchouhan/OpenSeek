export interface OpenSeekConfig {
  /** Base URL of the local Python research engine (default: http://127.0.0.1:8765). */
  engineUrl?: string
  /** Request timeout in milliseconds (default: 60000). */
  requestTimeoutMs?: number
  /** Automatically start the local Python backend if not running (default: true). */
  autoStart?: boolean
  /** Automatically create .venv and install requirements if missing (default: true). */
  autoBootstrap?: boolean
  /** Maximum milliseconds to wait for backend /health on startup (default: 30000). */
  startupTimeoutMs?: number
  /** Maximum automatic restarts after unexpected backend exit (default: 3). */
  maxRestarts?: number
  /** Optional explicit path to the research-engine directory. */
  researchEngineDir?: string
  /** Register `web_research` tool (default: true). */
  enableResearch?: boolean
  /** Register `web_search_advanced` tool (default: true). */
  enableSearchAdvanced?: boolean
  /** Register `web_read_page` tool (default: true). */
  enableReadPage?: boolean
  /** Register `web_compare_sources` tool (default: true). */
  enableCompareSources?: boolean
  /** Register `web_research_report` tool (default: true). */
  enableReport?: boolean
}

export interface ResolvedOpenSeekConfig {
  engineUrl: string
  requestTimeoutMs: number
  autoStart: boolean
  autoBootstrap: boolean
  startupTimeoutMs: number
  maxRestarts: number
  researchEngineDir?: string
  enableResearch: boolean
  enableSearchAdvanced: boolean
  enableReadPage: boolean
  enableCompareSources: boolean
  enableReport: boolean
}

export function resolveConfig(config: OpenSeekConfig = {}): ResolvedOpenSeekConfig {
  const engineUrl = (config.engineUrl ?? process.env.OPENSEEK_ENGINE_URL ?? 'http://127.0.0.1:8765')
    .trim()
    .replace(/\/+$/, '')

  if (!engineUrl.startsWith('http://') && !engineUrl.startsWith('https://')) {
    throw new Error(`open-seek-research: invalid engineUrl "${engineUrl}". Expected http:// or https://`)
  }

  const requestTimeoutMs = config.requestTimeoutMs ?? 60_000
  if (!Number.isInteger(requestTimeoutMs) || requestTimeoutMs < 1000) {
    throw new Error('open-seek-research: requestTimeoutMs must be an integer >= 1000')
  }

  const startupTimeoutMs = config.startupTimeoutMs ?? 30_000
  if (!Number.isInteger(startupTimeoutMs) || startupTimeoutMs < 1000) {
    throw new Error('open-seek-research: startupTimeoutMs must be an integer >= 1000')
  }

  const maxRestarts = config.maxRestarts ?? 3
  if (!Number.isInteger(maxRestarts) || maxRestarts < 0) {
    throw new Error('open-seek-research: maxRestarts must be a non-negative integer')
  }

  return {
    engineUrl,
    requestTimeoutMs,
    autoStart: config.autoStart ?? true,
    autoBootstrap: config.autoBootstrap ?? true,
    startupTimeoutMs,
    maxRestarts,
    researchEngineDir: config.researchEngineDir,
    enableResearch: config.enableResearch ?? true,
    enableSearchAdvanced: config.enableSearchAdvanced ?? true,
    enableReadPage: config.enableReadPage ?? true,
    enableCompareSources: config.enableCompareSources ?? true,
    enableReport: config.enableReport ?? true,
  }
}
