export interface HealthResponse {
    status: string;
    version?: string;
    search_backend?: string;
    search_available?: boolean;
}
export interface BackendManagerOptions {
    engineUrl: string;
    autoStart: boolean;
    autoBootstrap: boolean;
    startupTimeoutMs: number;
    maxRestarts: number;
    researchEngineDir?: string;
    onHealthy: (health: HealthResponse) => void;
    onUnhealthy: (reason: string) => void;
    log?: (level: 'info' | 'warn' | 'error', msg: string) => void;
}
export declare function findResearchEngineDir(explicitDir?: string): string;
export declare class BackendManager {
    private readonly opts;
    private ownedChild;
    private stopping;
    private restartCount;
    private lockFilePath;
    private startupPromise;
    constructor(opts: BackendManagerOptions);
    private log;
    checkHealth(timeoutMs?: number): Promise<HealthResponse | null>;
    start(): Promise<boolean>;
    private _startInternal;
    private ensurePythonEnv;
    private waitForHealthy;
    private acquireLock;
    private releaseLock;
    private killOwnedChild;
    stop(): Promise<void>;
}
//# sourceMappingURL=backendManager.d.ts.map