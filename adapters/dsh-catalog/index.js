import { createRequire } from 'node:module';
import { join } from 'node:path';
import { collectCatalog } from './catalog.js';

// Local bundles are symlinked outside the application's node_modules. Resolve
// shipped APIs from the running installation rather than installing a second copy.
const anchor = process.env.DSH_INSTALL_DIR
  ? join(process.env.DSH_INSTALL_DIR, 'package.json')
  : process.argv[1]; // DSH Desktop Host's installed executable module entry.
if (!anchor) throw new Error('Cannot locate the running Host module entry');
const hostRequire = createRequire(anchor);
const { defineTool } = hostRequire('@deepseek-ai/dsh-tools');

export const name = 'discuss-dsh-catalog';
export const inject = ['llm', 'tools'];

export function apply(ctx) {
  let revision = 0;
  ctx.on('llm/models-updated', () => { revision += 1; });
  ctx.tools.register(defineTool({
    name: 'discuss_model_catalog',
    description: 'Read every provider and its advertised models from the running DSH Host, without filtering by subagent authorization. Returns complete, providers, failures, counts and optional future-session authorization. Does not change settings or test model inference. Only complete:true may be used for full discuss model selection.',
    parameters: {},
    output: {
      schema: { type: 'string' },
      render: (_args, result) => [{ type: 'text', text: result }],
    },
    isConcurrencySafe: () => true,
    async execute(_args, exec) {
      let profile;
      const settings = ctx.get('settings');
      if (settings) {
        try {
          // Supported effective settings projection, not raw profile/credential files.
          const descriptor = settings.describe({ redactSecrets: true }).find(d => d.ns === 'subagent-model-selection-settings');
          profile = descriptor?.value;
        } catch { /* Unknown permissions remain omitted, never inferred. */ }
      }
      const catalog = await collectCatalog(ctx.llm, { signal: exec.signal, profile, generation: () => revision });
      return JSON.stringify(catalog, null, 2);
    },
  }));
}
