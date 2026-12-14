import { defineTool, ToolArgsError } from '@deepseek-ai/dsh-tools'
import type { ResearchEngineClient } from '../client.ts'
import { EXTERNAL_WEB_CONTENT_NOTICE } from './trust.ts'

export interface WebSearchAdvancedArgs {
  queries: string[]
  categories?: string[]
  language?: string
  max_results?: number
}

export interface WebSearchAdvancedOutput {
  queries: string[]
  results: Array<{
    title: string
    url: string
    snippet: string
    engine?: string | null
    engines: string[]
    published_date?: string | null
    score: number
  }>
  total_raw_results: number
  deduplicated_count: number
  errors: string[]
}

export function createWebSearchAdvancedTool(client: ResearchEngineClient, timeoutMs: number) {
  return defineTool<WebSearchAdvancedArgs, WebSearchAdvancedOutput>({
    name: 'web_search_advanced',
    description:
      'Perform multi-query web search via self-hosted SearXNG with category, language, and result-limit controls, returning deduplicated ranked results.',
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
          ...value.results.map(
            (r, i) => `${i + 1}. **${r.title}** — ${r.url}${r.published_date ? ` (${r.published_date})` : ''}\n   ${r.snippet}`,
          ),
        ]
        return [{ type: 'text', text: lines.join('\n') }]
      },
    },
    async execute(args, exec) {
      if (!Array.isArray(args.queries) || args.queries.length === 0 || args.queries.some(q => !q.trim())) {
        throw new ToolArgsError(['queries must be a non-empty array of non-blank strings'])
      }
      return client.post<WebSearchAdvancedOutput>('/search', args, exec.signal)
    },
  })
}
