import { ResearchEngineClient } from "./client.js";
import { resolveConfig } from "./config/schema.js";
import { createWebCompareSourcesTool } from "./tools/webCompareSources.js";
import { createWebReadPageTool } from "./tools/webReadPage.js";
import { createWebResearchTool } from "./tools/webResearch.js";
import { createWebResearchReportTool } from "./tools/webResearchReport.js";
import { createWebSearchAdvancedTool } from "./tools/webSearchAdvanced.js";
export { ResearchEngineClient, EngineClientError } from "./client.js";
export { resolveConfig } from "./config/schema.js";
export { createWebResearchTool, createWebSearchAdvancedTool, createWebReadPageTool, createWebCompareSourcesTool, createWebResearchReportTool, };
/** Cordis plugin name used by DeepSeek Harness loader diagnostics. */
export const name = 'open-seek-research';
/** Services required before apply() runs. */
export const inject = ['tools'];
/**
 * Register OpenSeek's multi-step web research tools onto DeepSeek Harness's `ctx.tools`
 * without colliding with the built-in `web_search` and `web_fetch` tools.
 */
export function apply(ctx, config = {}) {
    const resolved = resolveConfig(config);
    const client = new ResearchEngineClient(resolved.engineUrl, resolved.requestTimeoutMs);
    if (resolved.enableResearch) {
        ctx.tools.register(createWebResearchTool(client, resolved.requestTimeoutMs));
    }
    if (resolved.enableSearchAdvanced) {
        ctx.tools.register(createWebSearchAdvancedTool(client, resolved.requestTimeoutMs));
    }
    if (resolved.enableReadPage) {
        ctx.tools.register(createWebReadPageTool(client, resolved.requestTimeoutMs));
    }
    if (resolved.enableCompareSources) {
        ctx.tools.register(createWebCompareSourcesTool(client, resolved.requestTimeoutMs));
    }
    if (resolved.enableReport) {
        ctx.tools.register(createWebResearchReportTool(client, resolved.requestTimeoutMs));
    }
}
//# sourceMappingURL=index.js.map