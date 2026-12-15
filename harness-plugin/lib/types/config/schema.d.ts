export interface OpenSeekConfig {
    /** Base URL of the local Python research engine (default: http://127.0.0.1:8765). */
    engineUrl?: string;
    /** Request timeout in milliseconds (default: 60000). */
    requestTimeoutMs?: number;
    /** Automatically start the local Python backend if not running (default: true). */
    autoStart?: boolean;
    /** Automatically create .venv and install requirements if missing (default: true). */
    autoBootstrap?: boolean;
    /** Maximum milliseconds to wait for backend /health on startup (default: 30000). */
    startupTimeoutMs?: number;
    /** Maximum automatic restarts after unexpected backend exit (default: 3). */
    maxRestarts?: number;
    /** Optional explicit path to the research-engine directory. */
    researchEngineDir?: string;
    /** Register `web_research` tool (default: true). */
    enableResearch?: boolean;
    /** Register `web_search_advanced` tool (default: true). */
    enableSearchAdvanced?: boolean;
    /** Register `web_read_page` tool (default: true). */
    enableReadPage?: boolean;
    /** Register `web_compare_sources` tool (default: true). */
    enableCompareSources?: boolean;
    /** Register `web_research_report` tool (default: true). */
    enableReport?: boolean;
}
export interface ResolvedOpenSeekConfig {
    engineUrl: string;
    requestTimeoutMs: number;
    autoStart: boolean;
    autoBootstrap: boolean;
    startupTimeoutMs: number;
    maxRestarts: number;
    researchEngineDir?: string;
    enableResearch: boolean;
    enableSearchAdvanced: boolean;
    enableReadPage: boolean;
    enableCompareSources: boolean;
    enableReport: boolean;
}
export declare function resolveConfig(config?: OpenSeekConfig): ResolvedOpenSeekConfig;
//# sourceMappingURL=schema.d.ts.map