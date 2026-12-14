import { defineTool, ToolArgsError } from '@deepseek-ai/dsh-tools'
import type { ResearchEngineClient } from '../client.ts'

export interface WebResearchReportArgs {
  topic: string
  findings: Array<{ claim: string; source_urls: string[]; confidence?: string }>
  sources: Array<{
    url: string
    title: string
    domain: string
    source_type?: string
    published_date?: string | null
    extraction_status?: string
    relevant_excerpts?: string[]
  }>
  format?: 'markdown' | 'json'
}

export interface WebResearchReportOutput {
  format: string
  report: string
  references: Array<{ index: number; title: string; url: string; source_type: string }>
}

export function createWebResearchReportTool(client: ResearchEngineClient, timeoutMs: number) {
  return defineTool<WebResearchReportArgs, WebResearchReportOutput>({
    name: 'web_research_report',
    description:
      'Generate a structured 9-section research report (Markdown or JSON) from verified findings and retrieved sources with real citations.',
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
        throw new ToolArgsError(['topic must be a non-empty string'])
      }
      return client.post<WebResearchReportOutput>('/report', args, exec.signal)
    },
  })
}
