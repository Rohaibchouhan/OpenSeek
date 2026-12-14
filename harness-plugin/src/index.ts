import type { Context } from '@deepseek-ai/cordis'
import { ResearchEngineClient } from './client.ts'
import { resolveConfig, type OpenSeekConfig } from './config/schema.ts'
import { createWebCompareSourcesTool } from './tools/webCompareSources.ts'
import { createWebReadPageTool } from './tools/webReadPage.ts'
import { createWebResearchTool } from './tools/webResearch.ts'
import { createWebResearchReportTool } from './tools/webResearchReport.ts'
import { createWebSearchAdvancedTool } from './tools/webSearchAdvanced.ts'

export { ResearchEngineClient, EngineClientError } from './client.ts'
export { resolveConfig } from './config/schema.ts'
export type { OpenSeekConfig, ResolvedOpenSeekConfig } from './config/schema.ts'
export {
  createWebResearchTool,
  createWebSearchAdvancedTool,
  createWebReadPageTool,
  createWebCompareSourcesTool,
  createWebResearchReportTool,
}

/** Cordis plugin name used by DeepSeek Harness loader diagnostics. */
export const name = 'open-seek-research'

/** Services required before apply() runs. */
export const inject = ['tools'] as const

/**
 * Register OpenSeek's multi-step web research tools onto DeepSeek Harness's `ctx.tools`
 * without colliding with the built-in `web_search` and `web_fetch` tools.
 */
export function apply(ctx: Context, config: OpenSeekConfig = {}): void {
  const resolved = resolveConfig(config)
  const client = new ResearchEngineClient(resolved.engineUrl, resolved.requestTimeoutMs)

  if (resolved.enableResearch) {
    ctx.tools.register(createWebResearchTool(client, resolved.requestTimeoutMs))
  }
  if (resolved.enableSearchAdvanced) {
    ctx.tools.register(createWebSearchAdvancedTool(client, resolved.requestTimeoutMs))
  }
  if (resolved.enableReadPage) {
    ctx.tools.register(createWebReadPageTool(client, resolved.requestTimeoutMs))
  }
  if (resolved.enableCompareSources) {
    ctx.tools.register(createWebCompareSourcesTool(client, resolved.requestTimeoutMs))
  }
  if (resolved.enableReport) {
    ctx.tools.register(createWebResearchReportTool(client, resolved.requestTimeoutMs))
  }
}
