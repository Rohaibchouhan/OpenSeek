import { defineTool, ToolArgsError } from '@deepseek-ai/dsh-tools';
import { EXTERNAL_WEB_CONTENT_NOTICE } from "./trust.js";
export function createWebSearchAdvancedTool(client, timeoutMs) {
    return defineTool({
        name: 'web_search_advanced',
        description: 'Perform multi-query web search via self-hosted SearXNG with category, language, and result-limit controls, returning deduplicated ranked results.',
        timeoutMs,
        parameters: {
            queries: {
                type: 'array',
                required: true,
                items: { type: 'string' },
                description: 'List of search queries to execute.',
            },
            categories: {
                type: 'array',
                items: { type: 'string' },
                description: 'Optional SearXNG categories (e.g., general, it, news, science).',
            },
            language: { type: 'string', description: 'Preferred language code (e.g., en).' },
            max_results: { type: 'integer', description: 'Maximum deduplicated results to return (1-50).' },
        },
        output: {
            schema: { type: 'object', additionalProperties: true },
            render: (_args, value) => {
                const lines = [
                    EXTERNAL_WEB_CONTENT_NOTICE,
                    '',
                    `Found ${value.results.length} deduplicated result(s) across ${value.queries.length} query/queries:`,
                    ...value.results.map((r, i) => `${i + 1}. **${r.title}** — ${r.url}${r.published_date ? ` (${r.published_date})` : ''}\n   ${r.snippet}`),
                ];
                return [{ type: 'text', text: lines.join('\n') }];
            },
        },
        async execute(args, exec) {
            if (!Array.isArray(args.queries) || args.queries.length === 0 || args.queries.some(q => !q.trim())) {
                throw new ToolArgsError(['queries must be a non-empty array of non-blank strings']);
            }
            return client.post('/search', args, exec.signal);
        },
    });
}
//# sourceMappingURL=webSearchAdvanced.js.map