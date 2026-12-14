export declare class EngineClientError extends Error {
    readonly code: string;
    readonly status?: number;
    constructor(code: string, message: string, status?: number);
}
export declare class ResearchEngineClient {
    private readonly baseUrl;
    private readonly timeoutMs;
    constructor(baseUrl: string, timeoutMs?: number);
    post<TResponse>(path: string, body: unknown, signal?: AbortSignal): Promise<TResponse>;
}
//# sourceMappingURL=client.d.ts.map