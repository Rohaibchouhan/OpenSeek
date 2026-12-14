import type { ResearchEngineClient } from '../client.ts';
export interface WebCompareSourcesArgs {
    topic: string;
    source_urls: string[];
}
export interface WebCompareSourcesOutput {
    topic: string;
    sources_compared: number;
    common_findings: string[];
    unique_points: Record<string, string[]>;
    contradictions: Array<{
        topic_hint: string;
        source_a_url: string;
        source_a_claim: string;
        source_b_url: string;
        source_b_claim: string;
        reason: string;
    }>;
}
export declare function createWebCompareSourcesTool(client: ResearchEngineClient, timeoutMs: number): import("@deepseek-ai/dsh-tools").ToolDefinition<WebCompareSourcesArgs, WebCompareSourcesOutput>;
//# sourceMappingURL=webCompareSources.d.ts.map