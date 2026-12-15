import type { Context } from '@deepseek-ai/cordis';
import { type OpenSeekConfig } from './config/schema.ts';
import { createWebCompareSourcesTool } from './tools/webCompareSources.ts';
import { createWebReadPageTool } from './tools/webReadPage.ts';
import { createWebResearchTool } from './tools/webResearch.ts';
import { createWebResearchReportTool } from './tools/webResearchReport.ts';
import { createWebSearchAdvancedTool } from './tools/webSearchAdvanced.ts';
export { ResearchEngineClient, EngineClientError } from './client.ts';
export { BackendManager, findResearchEngineDir } from './lifecycle/backendManager.ts';
export type { BackendManagerOptions, HealthResponse } from './lifecycle/backendManager.ts';
export { resolveConfig } from './config/schema.ts';
export type { OpenSeekConfig, ResolvedOpenSeekConfig } from './config/schema.ts';
export { createWebResearchTool, createWebSearchAdvancedTool, createWebReadPageTool, createWebCompareSourcesTool, createWebResearchReportTool, };
/** Cordis plugin name used by DeepSeek Harness loader diagnostics. */
export declare const name = "open-seek-research";
/** Services required before apply() runs. */
export declare const inject: readonly ["tools"];
/**
 * Mount OpenSeek in DeepSeek Harness:
 * - Automatically checks/starts the local Python research engine via BackendManager.
 * - Registers the 5 research tools only once /health confirms backend & search readiness.
 * - Gracefully unregisters tools and stops any owned Python child process on Harness shutdown.
 */
export declare function apply(ctx: Context, config?: OpenSeekConfig): void;
//# sourceMappingURL=index.d.ts.map