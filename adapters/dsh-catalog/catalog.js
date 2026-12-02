// Pure collector over DSH's public LLM registry; deliberately no Session filter.
function safeCode(error) {
  return typeof error?.code === 'string' && /^[A-Z_0-9]+$/.test(error.code) ? error.code : 'CATALOG_READ_FAILED';
}
export async function collectCatalog(llm, { signal, timeoutMs = 30000, profile, generation = () => 0 } = {}) {
  const startedGeneration = generation();
  const registered = llm.listProviders().map(({ id, name }) => ({ id, name }));
  const failures = [];
  async function bounded(operation) {
    signal?.throwIfAborted();
    let timer;
    let abort;
    try {
      return await Promise.race([
        Promise.resolve().then(operation),
        new Promise((_, reject) => { timer = setTimeout(() => reject(Object.assign(new Error('Catalog timeout'), { code: 'CATALOG_TIMEOUT' })), timeoutMs); }),
        ...(signal ? [new Promise((_, reject) => { abort = () => reject(signal.reason); signal.addEventListener('abort', abort, { once: true }); })] : []),
      ]);
    } finally {
      clearTimeout(timer);
      if (abort) signal.removeEventListener('abort', abort);
    }
  }
  const providers = await Promise.all(registered.map(async provider => {
    try {
      const advertised = await bounded(() => llm.listModels(provider.id));
      const seen = new Set();
      const models = [];
      for (const model of advertised) {
        if (!model.id || seen.has(model.id)) throw Object.assign(new Error('Invalid catalog'), { code: 'INVALID_CATALOG' });
        seen.add(model.id);
        models.push({ id: model.id, name: model.name || model.id });
        try {
          // Same public metadata resolution used by the official modelCatalog.
          await bounded(() => llm.resolveModelInfo(provider.id, model.id, signal));
        } catch (error) {
          signal?.throwIfAborted();
          failures.push({ provider: provider.id, model: model.id, stage: 'resolveModelInfo', code: safeCode(error) });
        }
      }
      return { ...provider, models };
    } catch (error) {
      signal?.throwIfAborted();
      // Do not leak adapter errors, URLs, credentials or headers into exports.
      failures.push({ provider: provider.id, stage: 'listModels', code: safeCode(error) });
      return { ...provider, models: [] };
    }
  }));
  signal?.throwIfAborted();
  const current = llm.listProviders().map(p => p.id).sort();
  const initial = registered.map(p => p.id).sort();
  const changed = generation() !== startedGeneration || JSON.stringify(current) !== JSON.stringify(initial);
  if (changed) failures.push({ provider: '*', code: 'CATALOG_CHANGED_RETRY' });
  const result = {
    source: 'DSH live Host llm registry (listProviders/listModels/resolveModelInfo); @local/discuss-dsh-catalog',
    complete: failures.length === 0 && providers.length > 0,
    generatedAt: new Date().toISOString(),
    scope: 'All providers registered in the running Host, including providers with zero advertised models; not dormant vendor catalog entries or all models sold worldwide.',
    providers,
    failures,
    counts: { providers: providers.length, models: providers.reduce((n, p) => n + p.models.length, 0) },
  };
  if (profile && typeof profile.enabled === 'boolean' && Array.isArray(profile.allowedModels)
    && profile.allowedModels.every(r => r && typeof r.provider === 'string' && r.provider.length > 0 && typeof r.model === 'string' && r.model.length > 0)) {
    result.profileEnabled = profile.enabled;
    result.profileRoutes = profile.allowedModels.map(({ provider, model }) => ({ provider, model }));
  }
  return result;
}
