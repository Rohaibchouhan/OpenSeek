import { defineTool, ToolArgsError } from '@deepseek-ai/dsh-tools'
import type { ResearchEngineClient } from '../client.ts'
import { EXTERNAL_WEB_CONTENT_NOTICE } from './trust.ts'

export interface WebCompareSourcesArgs {
  topic: string
  source_urls: string[]
}

export interface WebCompareSourcesOutput {
  topic: string
  sources_compared: number
  common_findings: string[]
  unique_points: Record<string, string[]>
  contradictions: Array<{
    topic_hint: string
    source_a_url: string
    source_a_claim: string
    source_b_url: string
    source_b_claim: string
    reason: string
  }>
}

export function createWebCompareSourcesTool(client: ResearchEngineClient, timeoutMs: number) {
  return defineTool<WebCompareSourcesArgs, WebCompareSourcesOutput>({
    name: 'web_compare_sources',
    description:
      'Fetch and compare information across multiple source URLs on a topic, surfacing common findings, unique points, and potential contradictions.',
    timeoutMs,
    parameters: {
      topic: { type: 'string', required: true, description: 'The topic or question to compare sources against.' },
      source_urls: {
        type: 'array',
        required: true,
        items: { type: 'string' },
        description: 'At least two HTTP/HTTPS URLs to compare.',
      },
    },
    output: {
      schema: { type: 'object', additionalProperties: true },
      render: (_args, value) => {
        const lines: string[] = [
          EXTERNAL_WEB_CONTENT_NOTICE,
          '',
          `## Source Comparison: ${value.topic} (${value.sources_compared} source(s) compared)`,
          '',
          '### Common Findings',
          ...(value.common_findings.length > 0 ? value.common_findings.map(c => `- ${c}`) : ['- None detected.']),
          '',
          '### Contradictions',
          ...(value.contradictions.length > 0
            ? value.contradictions.map(
                c =>
                  `- **${c.topic_hint}** (${c.reason})\n  - A (${c.source_a_url}): ${c.source_a_claim}\n  - B (${c.source_b_url}): ${c.source_b_claim}`,
              )
            : ['- No contradictions detected.']),
        ]
        return [{ type: 'text', text: lines.join('\n') }]
      },
    },
    async execute(args, exec) {
      if (!args.topic || !args.topic.trim()) {
        throw new ToolArgsError(['topic must be a non-empty string'])
      }
      if (!Array.isArray(args.source_urls) || args.source_urls.length < 2) {
        throw new ToolArgsError(['source_urls must contain at least 2 URLs'])
      }
      return client.post<WebCompareSourcesOutput>('/compare', args, exec.signal)
    },
  })
}
