declare module '@deepseek-ai/cordis' {
  export interface Context {
    tools: {
      register(definition: unknown): () => void
    }
    effect(callback: () => void | (() => void)): () => void
  }
}

declare module '@deepseek-ai/dsh-tools' {
  export interface ToolExecutionContext {
    callId: string
    name: string
    signal: AbortSignal
  }

  export interface ToolParameterSpec {
    type: 'string' | 'number' | 'integer' | 'boolean' | 'array' | 'object'
    required?: boolean
    description?: string
    enum?: readonly string[]
    items?: ToolParameterSpec
    properties?: Record<string, ToolParameterSpec>
    additionalProperties?: boolean
  }

  export interface ToolDefinition<TArgs = Record<string, unknown>, TResult = unknown> {
    name: string
    description: string
    timeoutMs?: number
    parameters: Record<string, ToolParameterSpec>
    output: {
      schema: Record<string, unknown>
      render: (args: TArgs, value: TResult) => Array<{ type: 'text'; text: string }>
    }
    execute: (args: TArgs, exec: ToolExecutionContext) => Promise<TResult>
  }

  export function defineTool<TArgs = Record<string, unknown>, TResult = unknown>(
    definition: ToolDefinition<TArgs, TResult>,
  ): ToolDefinition<TArgs, TResult>

  export class ToolArgsError extends Error {
    constructor(issues: string[])
  }
}
