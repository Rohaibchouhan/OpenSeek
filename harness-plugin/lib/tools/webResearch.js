import { defineTool, ToolArgsError } from '@deepseek-ai/dsh-tools';
import { EXTERNAL_WEB_CONTENT_NOTICE } from "./trust.js";
export function createWebResearchTool(client, timeoutMs) {
    return defineTool({
        name: 'web_research',
        description: 'Conduct bounded multi-step internet research on a complex topic using self-hosted SearXNG. ' +
            'Decomposes the topic into sub-queries, fetches and extracts pages, compares sources, detects contradictions, and returns cited findings.',
        timeoutMs,
        parameters: {
            topic: { type: 'string', required: true, description: 'The research question or topic to investigate.' },
            depth: {
                type: 'string',
                enum: ['quick', 'standard', 'deep'],
                description: 'Research depth: quick (1 iteration), standard (2 iterations), or deep (up to 3 iterations).',
            },
            max_sources: { type: 'integer', description: 'Maximum number of sources to collect (1-30).' },
            max_queries: { type: 'integer', description: 'Maximum number of search queries to execute (1-20).' },
        },
        output: {
            schema: { type: 'object', additionalProperties: true },
            render: (_args, value) => {
                const lines = [
                    EXTERNAL_WEB_CONTENT_NOTICE,
                    '',
                    `## Research Summary: ${value.topic}`,
                    value.summary,
                    '',
                    '### Key Findings',
                    ...value.findings.map((f, i) => `${i + 1}. ${f.claim} (Sources: ${f.source_urls.join(', ')})`),
                    '',
                    '### Sources',
                    ...value.sources.map((s, i) => `[${i + 1}] ${s.title} — ${s.url} (${s.source_type}, ${s.extraction_status})`),
                ];
                if (value.limitations.length > 0) {
                    lines.push('', '### Limitations', ...value.limitations.map(l => `- ${l}`));
                }
                return [{ type: 'text', text: lines.join('\n') }];
            },
        },
        async execute(args, exec) {
            if (!args.topic || args.topic.trim().length === 0) {
                throw new ToolArgsError(['topic must be a non-empty string']);
            }
            return client.post('/research', args, exec.signal);
        },
    });
}
//# sourceMappingURL=webResearch.js.map