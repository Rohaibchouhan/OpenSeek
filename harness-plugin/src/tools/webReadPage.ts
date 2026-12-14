import { defineTool, ToolArgsError } from '@deepseek-ai/dsh-tools'
import type { ResearchEngineClient } from '../client.ts'
import { EXTERNAL_WEB_CONTENT_NOTICE } from './trust.ts'

export interface WebReadPageArgs {
  url: string
  extraction_mode?: 'article' | 'full'
}

export interface WebReadPageOutput {
  url: string
  final_url: string
  title: string
  markdown_content: string
  published_date?: string | null
  canonical_url?: string | null
  description?: string | null
  author?: string | null
  headings: string[]
  links: Array<{ text: string; url: string }>
  extraction_method: string
  char_count: number
}

export function createWebReadPageTool(client: ResearchEngineClient, timeoutMs: number) {
  return defineTool<WebReadPageArgs, WebReadPageOutput>({
    name: 'web_read_page',
    description:
      'Fetch an HTTP/HTTPS webpage safely (with SSRF protection) and extract readable Markdown content, title, metadata, headings, and links.',
    timeoutMs,
    parameters: {
      url: { type: 'string', required: true, description: 'The HTTP or HTTPS URL to fetch and extract.' },
      extraction_mode: {
        type: 'string',
        enum: ['article', 'full'],
        description: 'Extraction mode: article (main content via Trafilatura) or full (structured page text).',
      },
    },
    output: {
      schema: { type: 'object', additionalProperties: true },
      render: (_args, value) => {
        const meta: string[] = [`Source URL: ${value.final_url}`]
        if (value.published_date) meta.push(`Published: ${value.published_date}`)
        if (value.author) meta.push(`Author: ${value.author}`)
        if (value.canonical_url) meta.push(`Canonical: ${value.canonical_url}`)

        return [
          {
            type: 'text',
            text: [
              EXTERNAL_WEB_CONTENT_NOTICE,
              '',
              `# ${value.title}`,
              meta.join(' | '),
              '',
              value.markdown_content,
            ].join('\n'),
          },
        ]
      },
    },
    async execute(args, exec) {
      if (!args.url || !args.url.trim().startsWith('http')) {
        throw new ToolArgsError(['url must be a valid http:// or https:// URL'])
      }
      return client.post<WebReadPageOutput>('/read', args, exec.signal)
    },
  })
}
