export function resolveConfig(config = {}) {
    const engineUrl = (config.engineUrl ?? process.env.OPENSEEK_ENGINE_URL ?? 'http://127.0.0.1:8765')
        .trim()
        .replace(/\/+$/, '');
    if (!engineUrl.startsWith('http://') && !engineUrl.startsWith('https://')) {
        throw new Error(`open-seek-research: invalid engineUrl "${engineUrl}". Expected http:// or https://`);
    }
    const requestTimeoutMs = config.requestTimeoutMs ?? 60_000;
    if (!Number.isInteger(requestTimeoutMs) || requestTimeoutMs < 1000) {
        throw new Error('open-seek-research: requestTimeoutMs must be an integer >= 1000');
    }
    return {
        engineUrl,
        requestTimeoutMs,
        enableResearch: config.enableResearch ?? true,
        enableSearchAdvanced: config.enableSearchAdvanced ?? true,
        enableReadPage: config.enableReadPage ?? true,
        enableCompareSources: config.enableCompareSources ?? true,
        enableReport: config.enableReport ?? true,
    };
}
//# sourceMappingURL=schema.js.map