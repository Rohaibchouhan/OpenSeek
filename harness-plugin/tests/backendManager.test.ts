import { existsSync, mkdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { BackendManager } from '../src/lifecycle/backendManager.ts'

describe('BackendManager hardening', () => {
  const createdLocks: string[] = []

  afterEach(() => {
    vi.restoreAllMocks()
    for (const p of createdLocks) {
      rmSync(p, { force: true })
    }
    createdLocks.length = 0
  })

  it('reuses an existing healthy backend without spawning or terminating it on stop()', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(
      new Response(JSON.stringify({ status: 'ok', search_available: true, search_backend: 'ddgs' }), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      }),
    )

    let healthyCalled = false
    const mgr = new BackendManager({
      engineUrl: 'http://127.0.0.1:19991',
      autoStart: true,
      autoBootstrap: false,
      startupTimeoutMs: 2000,
      maxRestarts: 0,
      onHealthy: () => {
        healthyCalled = true
      },
      onUnhealthy: () => {},
    })

    const ok = await mgr.start()
    expect(ok).toBe(true)
    expect(healthyCalled).toBe(true)
    // stop() must succeed cleanly without touching an external process
    await mgr.stop()
  })

  it('recovers stale lockfiles whose PID is dead and acquires lock atomically', () => {
    const lockDir = join(tmpdir(), 'openseek-locks')
    mkdirSync(lockDir, { recursive: true })
    const lockPath = join(lockDir, 'backend-test-stale.lock')
    createdLocks.push(lockPath)

    // Write a stale lockfile with an impossible dead PID
    writeFileSync(lockPath, JSON.stringify({ pid: 99999999, createdAt: Date.now() - 60000 }), 'utf8')

    const mgr1 = new BackendManager({
      engineUrl: 'http://127.0.0.1:19992',
      autoStart: false,
      autoBootstrap: false,
      startupTimeoutMs: 2000,
      maxRestarts: 0,
      onHealthy: () => {},
      onUnhealthy: () => {},
    })
    const mgr2 = new BackendManager({
      engineUrl: 'http://127.0.0.1:19992',
      autoStart: false,
      autoBootstrap: false,
      startupTimeoutMs: 2000,
      maxRestarts: 0,
      onHealthy: () => {},
      onUnhealthy: () => {},
    })

    // Access private acquireLock via cast to test atomic O_CREAT|O_EXCL semantics
    const acquired1 = (mgr1 as unknown as { acquireLock(p: string): boolean }).acquireLock(lockPath)
    const acquired2 = (mgr2 as unknown as { acquireLock(p: string): boolean }).acquireLock(lockPath)

    expect(acquired1).toBe(true)
    expect(acquired2).toBe(false)
    expect(existsSync(lockPath)).toBe(true)
    const content = JSON.parse(readFileSync(lockPath, 'utf8')) as { pid: number }
    expect(content.pid).toBe(process.pid)
  })

  it('reports unhealthy when autoStart is disabled and no backend responds', async () => {
    vi.spyOn(globalThis, 'fetch').mockRejectedValue(new Error('ECONNREFUSED'))

    let unhealthyReason = ''
    const mgr = new BackendManager({
      engineUrl: 'http://127.0.0.1:19993',
      autoStart: false,
      autoBootstrap: false,
      startupTimeoutMs: 1000,
      maxRestarts: 0,
      onHealthy: () => {},
      onUnhealthy: reason => {
        unhealthyReason = reason
      },
    })

    const ok = await mgr.start()
    expect(ok).toBe(false)
    expect(unhealthyReason).toContain('autoStart is disabled')
  })
})
