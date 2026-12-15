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
    let lastBackendError = null;
    const manager = new BackendManager({
        engineUrl: resolved.engineUrl,
        autoStart: resolved.autoStart,
        autoBootstrap: resolved.autoBootstrap,
        startupTimeoutMs: resolved.startupTimeoutMs,
        maxRestarts: resolved.maxRestarts,
        researchEngineDir: resolved.researchEngineDir,
        onHealthy: () => {
            lastBackendError = null;
        },
        onUnhealthy: reason => {
            lastBackendError = reason;
        },
    });
    // Wrap client.post so tool execution awaits automatic backend startup if still booting.
    const readyClient = new Proxy(client, {
        get(target, prop, receiver) {
            if (prop === 'post') {
                return async (path, body, signal) => {
                    const healthy = await manager.start();
                    if (!healthy && lastBackendError) {
                        throw new Error(`OpenSeek backend unavailable: ${lastBackendError}`);
                    }
                    return target.post(path, body, signal);
                };
            }
            return Reflect.get(target, prop, receiver);
        },
    });
    if (resolved.enableResearch) {
        ctx.tools.register(createWebResearchTool(readyClient, resolved.requestTimeoutMs));
    }
    if (resolved.enableSearchAdvanced) {
        ctx.tools.register(createWebSearchAdvancedTool(readyClient, resolved.requestTimeoutMs));
    }
    if (resolved.enableReadPage) {
        ctx.tools.register(createWebReadPageTool(readyClient, resolved.requestTimeoutMs));
    }
    if (resolved.enableCompareSources) {
        ctx.tools.register(createWebCompareSourcesTool(readyClient, resolved.requestTimeoutMs));
    }
    if (resolved.enableReport) {
        ctx.tools.register(createWebResearchReportTool(readyClient, resolved.requestTimeoutMs));
    }
    ctx.effect(() => {
        void manager.start();
        return () => {
            void manager.stop();
        };
    });
}
//# sourceMappingURL=index.js.map