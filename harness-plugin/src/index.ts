import type { Context } from '@deepseek-ai/cordis'
import { ResearchEngineClient } from './client.ts'
import { resolveConfig, type OpenSeekConfig } from './config/schema.ts'
import { BackendManager } from './lifecycle/backendManager.ts'
import { createWebCompareSourcesTool } from './tools/webCompareSources.ts'
import { createWebReadPageTool } from './tools/webReadPage.ts'
import { createWebResearchTool } from './tools/webResearch.ts'
import { createWebResearchReportTool } from './tools/webResearchReport.ts'
import { createWebSearchAdvancedTool } from './tools/webSearchAdvanced.ts'

export { ResearchEngineClient, EngineClientError } from './client.ts'
export { BackendManager, findResearchEngineDir } from './lifecycle/backendManager.ts'
export type { BackendManagerOptions, HealthResponse } from './lifecycle/backendManager.ts'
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
 * Mount OpenSeek in DeepSeek Harness:
 * - Automatically checks/starts the local Python research engine via BackendManager.
 * - Registers the 5 research tools only once /health confirms backend & search readiness.
 * - Gracefully unregisters tools and stops any owned Python child process on Harness shutdown.
 */
export function apply(ctx: Context, config: OpenSeekConfig = {}): void {
  const resolved = resolveConfig(config)
  const client = new ResearchEngineClient(resolved.engineUrl, resolved.requestTimeoutMs)
  let toolDisposers: Array<() => void> = []

  const unregisterTools = () => {
    for (const dispose of toolDisposers) {
      try {
        dispose()
      } catch {
        // ignore disposal errors during teardown
      }
    }
    toolDisposers = []
  }

  const registerTools = () => {
    if (toolDisposers.length > 0) return
    if (resolved.enableResearch) {
      toolDisposers.push(ctx.tools.register(createWebResearchTool(client, resolved.requestTimeoutMs)))
    }
    if (resolved.enableSearchAdvanced) {
      toolDisposers.push(ctx.tools.register(createWebSearchAdvancedTool(client, resolved.requestTimeoutMs)))
    }
    if (resolved.enableReadPage) {
      toolDisposers.push(ctx.tools.register(createWebReadPageTool(client, resolved.requestTimeoutMs)))
    }
    if (resolved.enableCompareSources) {
      toolDisposers.push(ctx.tools.register(createWebCompareSourcesTool(client, resolved.requestTimeoutMs)))
    }
    if (resolved.enableReport) {
      toolDisposers.push(ctx.tools.register(createWebResearchReportTool(client, resolved.requestTimeoutMs)))
    }
  }

  const manager = new BackendManager({
    engineUrl: resolved.engineUrl,
    autoStart: resolved.autoStart,
    autoBootstrap: resolved.autoBootstrap,
    startupTimeoutMs: resolved.startupTimeoutMs,
    maxRestarts: resolved.maxRestarts,
    researchEngineDir: resolved.researchEngineDir,
    onHealthy: () => registerTools(),
    onUnhealthy: () => unregisterTools(),
  })

  ctx.effect(() => {
    void manager.start()
    return () => {
      unregisterTools()
      void manager.stop()
    }
  })
}
