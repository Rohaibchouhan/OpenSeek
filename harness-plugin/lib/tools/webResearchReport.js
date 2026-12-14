import { defineTool, ToolArgsError } from '@deepseek-ai/dsh-tools';
export function createWebResearchReportTool(client, timeoutMs) {
    return defineTool({
        name: 'web_research_report',
        description: 'Generate a structured 9-section research report (Markdown or JSON) from verified findings and retrieved sources with real citations.',
        timeoutMs,
        parameters: {
            topic: { type: 'string', required: true, description: 'The research question or topic.' },
            findings: {
                type: 'array',
                required: true,
                items: { type: 'object', additionalProperties: true },
                description: 'List of verified findings with claim and source_urls.',
            },
            sources: {
                type: 'array',
                required: true,
                items: { type: 'object', additionalProperties: true },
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