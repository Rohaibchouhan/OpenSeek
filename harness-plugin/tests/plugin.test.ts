import { afterEach, describe, expect, it, vi } from 'vitest'

vi.mock('@deepseek-ai/dsh-tools', () => {
  class ToolArgsError extends Error {
    constructor(issues: string[]) {
      super(issues.join('; '))
      this.name = 'ToolArgsError'
    }
  }
  return {
    defineTool: <T>(def: T) => def,
    ToolArgsError,
  }
})

import { apply, name, inject, resolveConfig } from '../src/index.ts'

describe('OpenSeek DeepSeek Harness Plugin', () => {
  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('exports expected Cordis plugin metadata', () => {
    expect(name).toBe('open-seek-research')
    expect(inject).toEqual(['tools'])
  })

  it('validates configuration defaults and rejects invalid engineUrl', () => {
    const cfg = resolveConfig()
    expect(cfg.engineUrl).toBe('http://127.0.0.1:8765')
    expect(cfg.requestTimeoutMs).toBe(60_000)
    expect(cfg.autoStart).toBe(true)
    expect(cfg.autoBootstrap).toBe(true)
    expect(cfg.startupTimeoutMs).toBe(30_000)
    expect(cfg.maxRestarts).toBe(3)

    expect(() => resolveConfig({ engineUrl: 'ftp://127.0.0.1:8765' })).toThrow(/invalid engineUrl/)
    expect(() => resolveConfig({ requestTimeoutMs: 100 })).toThrow(/requestTimeoutMs/)
    expect(() => resolveConfig({ startupTimeoutMs: 100 })).toThrow(/startupTimeoutMs/)
    expect(() => resolveConfig({ maxRestarts: -1 })).toThrow(/maxRestarts/)
  })

  it('registers all 5 non-colliding research tools on ctx.tools once healthy and disposes on cleanup', async () => {
    const registered: Array<{ name: string; execute: Function; output: { render: Function }; parameters: Record<string, unknown> }> = []
    let disposedCount = 0
    let cleanupFn: (() => void) | undefined

    vi.spyOn(globalThis, 'fetch').mockResolvedValue(
      new Response(JSON.stringify({ status: 'ok', search_available: true, search_backend: 'duckduckgo_html' }), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      }),
    )

    const ctx = {
      tools: {
        register(def: { name: string; execute: Function; output: { render: Function }; parameters: Record<string, unknown> }) {
          registered.push(def)
          return () => {
            disposedCount += 1
          }
        },
      },
      effect(cb: () => void | (() => void)) {
        const res = cb()
        if (typeof res === 'function') cleanupFn = res
        return () => cleanupFn?.()
      },
    }

    apply(ctx as never, { engineUrl: 'http://127.0.0.1:8765', autoStart: false })
    await vi.waitFor(() => expect(registered.length).toBe(5))

    const toolNames = registered.map(t => t.name)
    expect(toolNames).toEqual([
      'web_research',
      'web_search_advanced',
      'web_read_page',
      'web_compare_sources',
      'web_research_report',
    ])
    expect(toolNames).not.toContain('web_search')
    expect(toolNames).not.toContain('web_fetch')

    for (const tool of registered as Array<{
      parameters: Record<string, { type: string; items?: { type: string; additionalProperties?: boolean } }>
      output: { schema: { type: string; additionalProperties?: boolean } }
    }>) {
      if (tool.output.schema.type === 'object') {
        expect(typeof tool.output.schema.additionalProperties).toBe('boolean')
      }
      for (const param of Object.values(tool.parameters)) {
        if (param.items?.type === 'object') {
          expect(typeof param.items.additionalProperties).toBe('boolean')
        }
      }
    }

    cleanupFn?.()
    expect(disposedCount).toBe(5)
  })

  it('executes web_research against the local Python engine and includes untrusted-content notice', async () => {
    const registered: Array<{ name: string; execute: Function; output: { render: Function } }> = []
    let cleanupFn: (() => void) | undefined

    const mockResponse = {
      topic: 'WordPress security',
      depth: 'quick',
      queries_executed: ['WordPress security'],
      iterations_completed: 1,
      summary: 'Analyzed 1 verified source.',
      findings: [{ claim: 'Patch released.', source_urls: ['https://wordpress.org/news'], confidence: 'single_source' }],
      sources: [
        {
          url: 'https://wordpress.org/news',
          title: 'WordPress News',
          domain: 'wordpress.org',
          source_type: 'primary',
          extraction_status: 'success',
        },
      ],
      limitations: [],
    }

    const fetchSpy = vi
      .spyOn(globalThis, 'fetch')
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ status: 'ok', search_available: true }), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        }),
      )
      .mockResolvedValueOnce(
        new Response(JSON.stringify(mockResponse), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        }),
      )

    const ctx = {
      tools: {
        register(def: { name: string; execute: Function; output: { render: Function } }) {
          registered.push(def)
          return () => {}
        },
      },
      effect(cb: () => void | (() => void)) {
        const res = cb()
        if (typeof res === 'function') cleanupFn = res
        return () => cleanupFn?.()
      },
    }

    apply(ctx as never, { engineUrl: 'http://127.0.0.1:8765', autoStart: false })
    await vi.waitFor(() => expect(registered.length).toBe(5))

    const researchTool = registered.find(t => t.name === 'web_research')!
    const controller = new AbortController()
    const result = await researchTool.execute(
      { topic: 'WordPress security', depth: 'quick' },
      { callId: 'c1', name: 'web_research', signal: controller.signal },
    )

    expect(fetchSpy).toHaveBeenCalledTimes(2)
    expect(result.summary).toBe('Analyzed 1 verified source.')

    const rendered = researchTool.output.render({ topic: 'WordPress security' }, result)
    expect(rendered[0].text).toContain('[UNTRUSTED EXTERNAL WEB CONTENT]')
    expect(rendered[0].text).toContain('https://wordpress.org/news')
    cleanupFn?.()
  })
})
