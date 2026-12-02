import test from 'node:test';
import assert from 'node:assert/strict';
import { collectCatalog } from '../adapters/dsh-catalog/catalog.js';

const registry = () => ({
  listProviders: () => [{ id: 'a', name: 'A' }, { id: 'b', name: 'B' }, { id: 'empty', name: 'Empty' }],
  listModels: async p => p === 'empty' ? [] : [{ id: 'same', name: 'Same' }, { id: p + '-extra', name: 'Extra' }],
  resolveModelInfo: async () => ({}),
});

test('all providers including empty and all models, no session filtering', async () => {
  const result = await collectCatalog(registry());
  assert.equal(result.complete, true);
  assert.deepEqual(result.counts, { providers: 3, models: 4 });
  assert.deepEqual(result.providers.map(p => p.id), ['a', 'b', 'empty']);
  assert.equal(result.providers[2].models.length, 0);
  assert.equal('sessionRoutes' in result, false);
  assert.equal('profileEnabled' in result, false);
});
test('independent effective profile state without leaking settings fields', async () => {
  const result = await collectCatalog(registry(), { profile: { enabled: false, allowedModels: [{ provider: 'b', model: 'same', secret: 'NO' }], secret: 'NO' } });
  assert.equal(result.profileEnabled, false);
  assert.deepEqual(result.profileRoutes, [{ provider: 'b', model: 'same' }]);
  assert.equal(JSON.stringify(result).includes('NO'), false);
});
test('failure is incomplete, retained provider is not a successful empty group, errors redacted', async () => {
  const llm = registry();
  llm.listModels = async p => { if (p === 'b') throw new Error('secret API_KEY'); return []; };
  const result = await collectCatalog(llm);
  assert.equal(result.complete, false);
  assert.equal(result.providers.length, 3);
  assert.deepEqual(result.failures, [{ provider: 'b', stage: 'listModels', code: 'CATALOG_READ_FAILED' }]);
  assert.equal(JSON.stringify(result).includes('secret'), false);
});
test('resolution failures, duplicates and timeout all reject completeness', async () => {
  let llm = registry();
  llm.resolveModelInfo = async () => { throw new Error('bad'); };
  assert.equal((await collectCatalog(llm)).complete, false);
  llm = registry();
  llm.listModels = async () => [{ id: 'dup' }, { id: 'dup' }];
  assert.equal((await collectCatalog(llm)).complete, false);
  llm = registry();
  llm.listModels = () => new Promise(() => {});
  const result = await collectCatalog(llm, { timeoutMs: 10 });
  assert.equal(result.complete, false);
  assert.equal(result.failures.every(f => f.code === 'CATALOG_TIMEOUT'), true);
});
test('provider topology or models-updated during read is incomplete', async () => {
  const llm = registry();
  let calls = 0;
  llm.listProviders = () => ++calls === 1 ? [{ id: 'a' }] : [{ id: 'a' }, { id: 'new' }];
  assert.equal((await collectCatalog(llm)).complete, false);
  calls = 0;
  assert.equal((await collectCatalog(registry(), { generation: () => calls++ })).complete, false);
});
test('abort propagates and empty registry is not a usable directory', async () => {
  const ac = new AbortController(); ac.abort(new Error('stop'));
  await assert.rejects(collectCatalog(registry(), { signal: ac.signal }), /stop/);
  const llm = registry(); llm.listProviders = () => [];
  assert.equal((await collectCatalog(llm)).complete, false);
});
