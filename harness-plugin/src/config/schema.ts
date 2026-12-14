export interface OpenSeekConfig {
  /** Base URL of the local Python research engine (default: http://127.0.0.1:8765). */
  engineUrl?: string
  /** Request timeout in milliseconds (default: 60000). */
  requestTimeoutMs?: number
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

  return {
    engineUrl,
    requestTimeoutMs,
    enableResearch: config.enableResearch ?? true,
    enableSearchAdvanced: config.enableSearchAdvanced ?? true,
    enableReadPage: config.enableReadPage ?? true,
    enableCompareSources: config.enableCompareSources ?? true,
    enableReport: config.enableReport ?? true,
  }
}
