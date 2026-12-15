import { spawn, spawnSync } from 'node:child_process';
import { closeSync, existsSync, mkdirSync, openSync, readFileSync, rmSync, writeFileSync, writeSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
function isProcessAlive(pid) {
    try {
        process.kill(pid, 0);
        return true;
    }
    catch {
        return false;
    }
}
function sleep(ms) {
    return new Promise(resolveSleep => setTimeout(resolveSleep, ms));
}
export function findResearchEngineDir(explicitDir) {
    if (explicitDir && existsSync(join(explicitDir, 'app', 'main.py'))) {
        return resolve(explicitDir);
    }
    const here = dirname(fileURLToPath(import.meta.url));
    const candidates = [
        resolve(here, '../../../research-engine'), // from harness-plugin/lib/lifecycle
        resolve(here, '../../research-engine'), // from harness-plugin/src/lifecycle
        resolve(process.cwd(), 'research-engine'),
    ];
    for (const dir of candidates) {
        if (existsSync(join(dir, 'app', 'main.py'))) {
            return dir;
        }
    }
    throw new Error('OpenSeek research-engine directory not found. Set config.researchEngineDir or ensure research-engine/app/main.py exists.');
}
function findSystemPython() {
    const candidates = process.platform === 'win32'
        ? [
            { cmd: 'py', prefixArgs: ['-3'] },
            { cmd: 'python', prefixArgs: [] },
            { cmd: 'python3', prefixArgs: [] },
        ]
        : [
            { cmd: 'python3', prefixArgs: [] },
            { cmd: 'python', prefixArgs: [] },
        ];
    for (const c of candidates) {
        const res = spawnSync(c.cmd, [...c.prefixArgs, '--version'], {
            stdio: 'pipe',
            windowsHide: true,
            timeout: 5000,
        });
        if (res.status === 0) {
            return c;
        }
    }
    return null;
}
function getVenvPythonPath(engineDir) {
    return process.platform === 'win32'
        ? join(engineDir, '.venv', 'Scripts', 'python.exe')
        : join(engineDir, '.venv', 'bin', 'python');
}
export class BackendManager {
    opts;
    ownedChild = null;
    ownedByThisManager = false;
    ownsLock = false;
    stopping = false;
    restartCount = 0;
    lockFilePath = null;
    startupPromise = null;
    constructor(opts) {
        this.opts = opts;
    }
    log(level, msg) {
        if (this.opts.log) {
            this.opts.log(level, msg);
        }
        else if (level === 'error') {
            console.error(`[open-seek-research] ${msg}`);
        }
        else if (level === 'warn') {
            console.warn(`[open-seek-research] ${msg}`);
        }
    }
    async checkHealth(timeoutMs = 2500) {
        const controller = new AbortController();
        const timer = setTimeout(() => controller.abort(), timeoutMs);
        try {
            const resp = await fetch(`${this.opts.engineUrl}/health`, { signal: controller.signal });
            if (!resp.ok)
                return null;
            const data = (await resp.json());
            return data?.status === 'ok' ? data : null;
        }
        catch {
            return null;
        }
        finally {
            clearTimeout(timer);
        }
    }
    async start() {
        if (this.startupPromise)
            return this.startupPromise;
        this.startupPromise = this._startInternal().finally(() => {
            this.startupPromise = null;
        });
        return this.startupPromise;
    }
    async _startInternal() {
        if (this.stopping)
            return false;
        // 1. Reuse an already-running healthy backend without spawning a duplicate.
        const existing = await this.checkHealth();
        if (existing && existing.search_available !== false) {
            this.log('info', `Connected to existing OpenSeek backend at ${this.opts.engineUrl}`);
            this.opts.onHealthy(existing);
            return true;
        }
        if (!this.opts.autoStart) {
            this.opts.onUnhealthy('Backend not running and autoStart is disabled.');
            return false;
        }
        const parsed = new URL(this.opts.engineUrl);
        const host = parsed.hostname;
        const port = parsed.port || (parsed.protocol === 'https:' ? '443' : '80');
        if (host !== '127.0.0.1' && host !== 'localhost') {
            this.opts.onUnhealthy(`Refusing to auto-start non-local engineUrl host: ${host}`);
            return false;
        }
        const lockDir = join(tmpdir(), 'openseek-locks');
        mkdirSync(lockDir, { recursive: true });
        this.lockFilePath = join(lockDir, `backend-${port}.lock`);
        if (!this.acquireLock(this.lockFilePath)) {
            // Another instance is starting on the same port; wait for it to become healthy.
            const adopted = await this.waitForHealthy(this.opts.startupTimeoutMs);
            if (adopted) {
                this.opts.onHealthy(adopted);
                return true;
            }
            this.opts.onUnhealthy('Timed out waiting for concurrent OpenSeek backend startup.');
            return false;
        }
        try {
            const engineDir = findResearchEngineDir(this.opts.researchEngineDir);
            const pythonExe = await this.ensurePythonEnv(engineDir);
            const child = spawn(pythonExe, ['-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', port], {
                cwd: engineDir,
                stdio: ['ignore', 'pipe', 'pipe'],
                windowsHide: true,
                detached: false,
            });
            this.ownedChild = child;
            this.ownedByThisManager = true;
            if (child.pid) {
                this.writeLockPayload(this.lockFilePath, child.pid, Number(port));
            }
            child.stderr?.on('data', chunk => {
                const line = chunk.toString().trim();
                if (line && (line.includes('ERROR') || line.includes('Traceback'))) {
                    this.log('warn', `backend stderr: ${line.slice(0, 300)}`);
                }
            });
            child.on('exit', (code, signal) => {
                if (this.ownedChild === child) {
                    this.ownedChild = null;
                    this.ownedByThisManager = false;
                }
                this.releaseLock();
                if (this.stopping)
                    return;
                this.opts.onUnhealthy(`OpenSeek backend exited unexpectedly (code=${code}, signal=${signal}).`);
                if (this.restartCount < this.opts.maxRestarts) {
                    this.restartCount += 1;
                    const delayMs = 500 * 2 ** (this.restartCount - 1);
                    this.log('warn', `Restarting OpenSeek backend (attempt ${this.restartCount}/${this.opts.maxRestarts}) in ${delayMs}ms...`);
                    setTimeout(() => {
                        if (!this.stopping) {
                            void this.start();
                        }
                    }, delayMs);
                }
                else {
                    this.log('error', `OpenSeek backend exceeded maxRestarts (${this.opts.maxRestarts}).`);
                }
            });
            const health = await this.waitForHealthy(this.opts.startupTimeoutMs);
            if (!health || health.search_available === false) {
                await this.killOwnedChild();
                this.opts.onUnhealthy('OpenSeek backend failed health check within startup timeout.');
                return false;
            }
            this.restartCount = 0;
            this.opts.onHealthy(health);
            return true;
        }
        catch (err) {
            this.releaseLock();
            const msg = err instanceof Error ? err.message : String(err);
            this.opts.onUnhealthy(msg);
            return false;
        }
    }
    async ensurePythonEnv(engineDir) {
        const venvPython = getVenvPythonPath(engineDir);
        if (existsSync(venvPython)) {
            return venvPython;
        }
        if (!this.opts.autoBootstrap) {
            throw new Error(`Python virtualenv not found at ${venvPython} and autoBootstrap is disabled.`);
        }
        const sysPy = findSystemPython();
        if (!sysPy) {
            throw new Error('Python 3.10+ is required for first-time OpenSeek setup, but no Python executable was found on PATH.');
        }
        this.log('info', 'Bootstrapping OpenSeek Python virtual environment (first-time setup)...');
        const venvRes = spawnSync(sysPy.cmd, [...sysPy.prefixArgs, '-m', 'venv', '.venv'], {
            cwd: engineDir,
            stdio: 'pipe',
            windowsHide: true,
            timeout: 120_000,
        });
        if (venvRes.status !== 0) {
            throw new Error(`Failed to create Python venv: ${venvRes.stderr?.toString() || venvRes.status}`);
        }
        const pipRes = spawnSync(venvPython, ['-m', 'pip', 'install', '-r', 'requirements.txt'], {
            cwd: engineDir,
            stdio: 'pipe',
            windowsHide: true,
            timeout: 240_000,
        });
        if (pipRes.status !== 0) {
            throw new Error(`Failed to install Python requirements: ${pipRes.stderr?.toString() || pipRes.status}`);
        }
        return venvPython;
    }
    async waitForHealthy(timeoutMs) {
        const deadline = Date.now() + timeoutMs;
        while (Date.now() < deadline && !this.stopping) {
            const h = await this.checkHealth(2500);
            if (h && h.search_available !== false) {
                return h;
            }
            await sleep(250);
        }
        return null;
    }
    writeLockPayload(path, pid, port) {
        const payload = JSON.stringify({ pid, port, createdAt: Date.now() });
        writeFileSync(path, payload, 'utf8');
    }
    readLockPid(path) {
        try {
            const raw = readFileSync(path, 'utf8').trim();
            if (!raw)
                return null;
            if (raw.startsWith('{')) {
                const parsed = JSON.parse(raw);
                return typeof parsed.pid === 'number' && Number.isInteger(parsed.pid) ? parsed.pid : null;
            }
            const num = Number(raw);
            return Number.isInteger(num) && num > 0 ? num : null;
        }
        catch {
            return null;
        }
    }
    acquireLock(path) {
        for (let attempt = 0; attempt < 2; attempt++) {
            try {
                const fd = openSync(path, 'wx');
                try {
                    const payload = JSON.stringify({ pid: process.pid, createdAt: Date.now() });
                    writeSync(fd, payload, 0, 'utf8');
                }
                finally {
                    closeSync(fd);
                }
                this.ownsLock = true;
                return true;
            }
            catch (err) {
                const code = err?.code;
                if (code !== 'EEXIST') {
                    return false;
                }
                const existingPid = this.readLockPid(path);
                if (existingPid !== null && isProcessAlive(existingPid)) {
                    return false;
                }
                // Stale lockfile (process no longer alive): remove and retry atomic create once.
                try {
                    rmSync(path, { force: true });
                }
                catch {
                    return false;
                }
            }
        }
        return false;
    }
    releaseLock() {
        if (!this.ownsLock || !this.lockFilePath)
            return;
        this.ownsLock = false;
        if (existsSync(this.lockFilePath)) {
            try {
                rmSync(this.lockFilePath, { force: true });
            }
            catch {
                // ignore cleanup error
            }
        }
    }
    async killOwnedChild() {
        if (!this.ownedByThisManager)
            return;
        const child = this.ownedChild;
        this.ownedByThisManager = false;
        this.ownedChild = null;
        if (!child || child.killed)
            return;
        const pid = child.pid;
        this.ownedChild = null;
        await new Promise(resolveKill => {
            const forceTimer = setTimeout(() => {
                if (pid && isProcessAlive(pid)) {
                    if (process.platform === 'win32') {
                        spawnSync('taskkill', ['/PID', String(pid), '/T', '/F'], { stdio: 'ignore', windowsHide: true });
                    }
                    else {
                        try {
                            process.kill(pid, 'SIGKILL');
                        }
                        catch {
                            // already dead
                        }
                    }
                }
                resolveKill();
            }, 2500);
            child.once('exit', () => {
                clearTimeout(forceTimer);
                resolveKill();
            });
            try {
                child.kill('SIGTERM');
            }
            catch {
                clearTimeout(forceTimer);
                resolveKill();
            }
        });
    }
    async stop() {
        this.stopping = true;
        await this.killOwnedChild();
        this.releaseLock();
    }
}
//# sourceMappingURL=backendManager.js.map