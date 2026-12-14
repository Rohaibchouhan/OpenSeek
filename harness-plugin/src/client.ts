export class EngineClientError extends Error {
  readonly code: string
  readonly status?: number

  constructor(code: string, message: string, status?: number) {
    super(message)
    this.name = 'EngineClientError'
    this.code = code
    this.status = status
  }
}

export class ResearchEngineClient {
  private readonly baseUrl: string
  private readonly timeoutMs: number

  constructor(baseUrl: string, timeoutMs = 60_000) {
    this.baseUrl = baseUrl.replace(/\/+$/, '')
    this.timeoutMs = timeoutMs
  }

  async post<TResponse>(path: string, body: unknown, signal?: AbortSignal): Promise<TResponse> {
    const controller = new AbortController()
    const timer = setTimeout(() => controller.abort(new Error(`Request timed out after ${this.timeoutMs}ms`)), this.timeoutMs)

    const onExternalAbort = () => controller.abort(signal?.reason)
    if (signal) {
      if (signal.aborted) {
        clearTimeout(timer)
        throw signal.reason instanceof Error ? signal.reason : new DOMException('Aborted', 'AbortError')
      }
      signal.addEventListener('abort', onExternalAbort, { once: true })
    }

    try {
      const response = await fetch(`${this.baseUrl}${path}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
        signal: controller.signal,
      })

      if (!response.ok) {
        let detail = response.statusText
        try {
          const errJson = (await response.json()) as { detail?: string }
          if (errJson?.detail) detail = errJson.detail
        } catch {
          // ignore non-JSON error body
        }
        throw new EngineClientError(
          'ENGINE_HTTP_ERROR',
          `Research engine returned HTTP ${response.status}: ${detail}`,
          response.status,
        )
      }

      return (await response.json()) as TResponse
    } catch (err) {
      if (err instanceof EngineClientError) throw err
      if (err instanceof Error && err.name === 'AbortError') throw err
      const msg = err instanceof Error ? err.message : String(err)
      throw new EngineClientError(
        'ENGINE_UNAVAILABLE',
        `Failed to reach OpenSeek Python research engine at ${this.baseUrl}: ${msg}. ` +
          'Ensure the Python service is running (uvicorn app.main:app --host 127.0.0.1 --port 8765).',
      )
    } finally {
      clearTimeout(timer)
      signal?.removeEventListener('abort', onExternalAbort)
    }
  }
}
