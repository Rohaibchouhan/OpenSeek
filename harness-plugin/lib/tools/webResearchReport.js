import { defineTool, ToolArgsError } from '@deepseek-ai/dsh-tools';
export function createWebResearchReportTool(client, timeoutMs) {
    return defineTool({
        name: 'web_research_report',
        description: 'Generate a structured 9-section research report (Markdown or JSON) from verified findings and retrieved sources with real citations.',
        timeoutMs,
        parameters: {
            topic: { type: 'string', required: true, description: 'The research question or topic.' },
            summary: { type: 'string', description: 'Optional executive summary.' },
            findings: {
                type: 'array',
                required: true,
                items: {
                    type: 'object',
                    additionalProperties: true,
                    properties: {
                        claim: { type: 'string', required: true, description: 'Verified finding statement.' },
                        source_urls: { type: 'array', items: { type: 'string' }, description: 'Supporting source URLs.' },
                        confidence: { type: 'string', description: 'Confidence level (e.g., corroborated, single_source).' },
                    },
                },
                description: 'List of verified findings with claim and source_urls.',
            },
            sources: {
                type: 'array',
                required: true,
                items: {
                    type: 'object',
                    additionalProperties: true,
                    properties: {
                        url: { type: 'string', required: true, description: 'Retrieved source URL.' },
                        title: { type: 'string', description: 'Page title.' },
                        domain: { type: 'string', description: 'Hostname (optional; derived from url if omitted).' },
                        source_type: { type: 'string', description: 'Source category (e.g., official_docs, primary, news).' },
                        relevant_excerpts: { type: 'array', items: { type: 'string' }, description: 'Supporting excerpts.' },
                    },
                },
                description: 'List of retrieved source records.',
            },
            format: {
                type: 'string',
                enum: ['markdown', 'json'],
                description: 'Output report format (default: markdown).',
            },
        },
        output: {
            schema: { type: 'object', additionalProperties: true },
            render: (_args, value) => [{ type: 'text', text: value.report }],
        },
        async execute(args, exec) {
            if (!args.topic || !args.topic.trim()) {
                throw new ToolArgsError(['topic must be a non-empty string']);
            }
            return client.post('/report', args, exec.signal);
        },
    });
}
//# sourceMappingURL=webResearchReport.js.map