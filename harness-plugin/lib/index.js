import { ResearchEngineClient } from "./client.js";
import { resolveConfig } from "./config/schema.js";
import { BackendManager } from "./lifecycle/backendManager.js";
import { createWebCompareSourcesTool } from "./tools/webCompareSources.js";
import { createWebReadPageTool } from "./tools/webReadPage.js";
import { createWebResearchTool } from "./tools/webResearch.js";
import { createWebResearchReportTool } from "./tools/webResearchReport.js";
import { createWebSearchAdvancedTool } from "./tools/webSearchAdvanced.js";
export { ResearchEngineClient, EngineClientError } from "./client.js";
export { BackendManager, findResearchEngineDir } from "./lifecycle/backendManager.js";
export { resolveConfig } from "./config/schema.js";
export { createWebResearchTool, createWebSearchAdvancedTool, createWebReadPageTool, createWebCompareSourcesTool, createWebResearchReportTool, };
/** Cordis plugin name used by DeepSeek Harness loader diagnostics. */
export const name = 'open-seek-research';
/** Services required before apply() runs. */
export const inject = ['tools'];
/**
 * Mount OpenSeek in DeepSeek Harness:
 * - Automatically checks/starts the local Python research engine via BackendManager.
 * - Registers the 5 research tools only once /health confirms backend & search readiness.
 * - Gracefully unregisters tools and stops any owned Python child process on Harness shutdown.
 */
export function apply(ctx, config = {}) {
    const resolved = resolveConfig(config);
    const client = new ResearchEngineClient(resolved.engineUrl, resolved.requestTimeoutMs);
    let toolDisposers = [];
    const unregisterTools = () => {
        for (const dispose of toolDisposers) {
            try {
                dispose();
            }
            catch {
                // ignore disposal errors during teardown
            }
        }
        toolDisposers = [];
    };
    const registerTools = () => {
        if (toolDisposers.length > 0)
            return;
        if (resolved.enableResearch) {
            toolDisposers.push(ctx.tools.register(createWebResearchTool(client, resolved.requestTimeoutMs)));
        }
        if (resolved.enableSearchAdvanced) {
            toolDisposers.push(ctx.tools.register(createWebSearchAdvancedTool(client, resolved.requestTimeoutMs)));
        }
        if (resolved.enableReadPage) {
            toolDisposers.push(ctx.tools.register(createWebReadPageTool(client, resolved.requestTimeoutMs)));
        }
        if (resolved.enableCompareSources) {
            toolDisposers.push(ctx.tools.register(createWebCompareSourcesTool(client, resolved.requestTimeoutMs)));
        }
        if (resolved.enableReport) {
            toolDisposers.push(ctx.tools.register(createWebResearchReportTool(client, resolved.requestTimeoutMs)));
        }
    };
    const manager = new BackendManager({
        engineUrl: resolved.engineUrl,
        autoStart: resolved.autoStart,
        autoBootstrap: resolved.autoBootstrap,
        startupTimeoutMs: resolved.startupTimeoutMs,
        maxRestarts: resolved.maxRestarts,
        researchEngineDir: resolved.researchEngineDir,
        onHealthy: () => registerTools(),
        onUnhealthy: () => unregisterTools(),
    });
    ctx.effect(() => {
        void manager.start();
        return () => {
            unregisterTools();
            void manager.stop();
        };
    });
}
//# sourceMappingURL=index.js.map