import type { ResearchEngineClient } from '../client.ts';
export interface WebResearchArgs {
    topic: string;
    depth?: 'quick' | 'standard' | 'deep';
    max_sources?: number;
    max_queries?: number;
}
export interface WebResearchOutput {
    topic: string;
    depth: string;
    queries_executed: string[];
    iterations_completed: number;
    summary: string;
    findings: Array<{
        claim: string;
        source_urls: string[];
        confidence: string;
    }>;
    sources: Array<{
        url: string;
        title: string;
        domain: string;
        source_type: string;
        published_date?: string | null;
        extraction_status: string;
        relevant_excerpts?: string[];
    }>;
    limitations: string[];
}
export declare function createWebResearchTool(client: ResearchEngineClient, timeoutMs: number): import("@deepseek-ai/dsh-tools").ToolDefinition<WebResearchArgs, WebResearchOutput>;
//# sourceMappingURL=webResearch.d.ts.map