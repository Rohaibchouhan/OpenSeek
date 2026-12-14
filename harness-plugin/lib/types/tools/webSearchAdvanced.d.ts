import type { ResearchEngineClient } from '../client.ts';
export interface WebSearchAdvancedArgs {
    queries: string[];
    categories?: string[];
    language?: string;
    max_results?: number;
}
export interface WebSearchAdvancedOutput {
    queries: string[];
    results: Array<{
        title: string;
        url: string;
        snippet: string;
        engine?: string | null;
        engines: string[];
        published_date?: string | null;
        score: number;
    }>;
    total_raw_results: number;
    deduplicated_count: number;
    errors: string[];
}
export declare function createWebSearchAdvancedTool(client: ResearchEngineClient, timeoutMs: number): import("@deepseek-ai/dsh-tools").ToolDefinition<WebSearchAdvancedArgs, WebSearchAdvancedOutput>;
//# sourceMappingURL=webSearchAdvanced.d.ts.map