import type { ResearchEngineClient } from '../client.ts';
export interface WebReadPageArgs {
    url: string;
    extraction_mode?: 'article' | 'full';
}
export interface WebReadPageOutput {
    url: string;
    final_url: string;
    title: string;
    markdown_content: string;
    published_date?: string | null;
    canonical_url?: string | null;
    description?: string | null;
    author?: string | null;
    headings: string[];
    links: Array<{
        text: string;
        url: string;
    }>;
    extraction_method: string;
    char_count: number;
}
export declare function createWebReadPageTool(client: ResearchEngineClient, timeoutMs: number): import("@deepseek-ai/dsh-tools").ToolDefinition<WebReadPageArgs, WebReadPageOutput>;
//# sourceMappingURL=webReadPage.d.ts.map