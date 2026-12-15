import type { ResearchEngineClient } from '../client.ts';
export interface WebResearchReportArgs {
    topic: string;
    summary?: string;
    findings: Array<{
        claim: string;
        source_urls?: string[];
        confidence?: string;
    }>;
    sources: Array<{
        url: string;
        title?: string;
        domain?: string;
        source_type?: string;
        published_date?: string | null;
        extraction_status?: string;
        relevant_excerpts?: string[];
    }>;
    format?: 'markdown' | 'json';
}
export interface WebResearchReportOutput {
    format: string;
    report: string;
    references: Array<{
        index: number;
        title: string;
        url: string;
        source_type: string;
    }>;
}
export declare function createWebResearchReportTool(client: ResearchEngineClient, timeoutMs: number): import("@deepseek-ai/dsh-tools").ToolDefinition<WebResearchReportArgs, WebResearchReportOutput>;
//# sourceMappingURL=webResearchReport.d.ts.map