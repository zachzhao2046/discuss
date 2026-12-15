import { mkdtemp, mkdir, readFile, writeFile } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath, pathToFileURL } from 'node:url'

const here = dirname(fileURLToPath(import.meta.url))
const packageDir = resolve(here, '..')

const scratch = await mkdtemp(join(tmpdir(), 'discuss-panel-mirror-'))
const profile = join(scratch, 'profile')
await mkdir(profile, { recursive: true })
await writeFile(join(profile, 'cordis.patch.yml'), '- id: discuss-panel\n  name: dsh-discuss\n', 'utf8')

process.env.USERPROFILE = scratch
process.env.HOME = scratch
// Read the schema factory from whatever DSH runs this test, when one is
// reported; the packaged Desktop default keeps it runnable without setup.
process.env.DSH_INSTALL_DIR = process.env.DSH_INSTALL_DIR
  || 'D:/Programs/DeepSeekdHarness/resources/app.asar/dsh/node_modules/@deepseek-ai/dsh'

// Pre-existing skill config: providers and artifactDir must survive the mirror.
const skillDir = join(scratch, '.discuss')
await mkdir(skillDir, { recursive: true })
await writeFile(join(skillDir, 'config.json'), JSON.stringify({
  rounds: 3,
  mode: 'auto',
  artifactDir: './docs',
  providers: { 'arkcli-agent-plan': { baseURL: 'https://example.invalid/v3' } },
  models: { openai: ['old-model'] },
}, null, 2) + '\n', 'utf8')

const mod = await import(pathToFileURL(join(packageDir, 'index.js')).href)
console.log('Config schema:', typeof mod.Config)
if (mod.Config === undefined) {
  console.log('SKIP: reading the schema factory needs the DSH runtime; run this test with')
  console.log('      ELECTRON_RUN_AS_NODE=1 "<dsh executable>" --test tests/mirror.test.mjs')
  process.exit(0)
}

const ref = (value) => ({ get: () => value })
let saved = false
const settings = {
  documentPath: join(profile, 'cordis.patch.yml'),
  describe: () => [{ ns: 'discuss-panel', user: saved ? { rounds: 2 } : undefined, value: {} }],
}
const cleanups = []
const ctx = {
  get: (name) => (name === 'settings' ? settings : undefined),
  effect: (fn) => { const off = fn(); if (typeof off === 'function') cleanups.push(off); return off },
  logger: { warn: (...args) => console.log('warn:', ...args) },
}
const config = {
  rounds: ref(2),
  mode: ref('text'),
  models: ref([{ provider: 'openai', model: 'gpt-6.1-sol' }, { provider: 'minimax-cn', model: 'MiniMax-M3.1-Flash' }]),
  researchEnabled: ref(true),
  researchEngines: ref(['modsearch:firecrawl', 'byted']),
  researchRegion: ref('both'),
  researchPerEngine: ref(2),
  researchTotal: ref(6),
  researchTimeoutSeconds: ref(15),
  researchRoundExtra: ref(true),
}

mod.apply(ctx, config)
await new Promise((resolve) => setTimeout(resolve, 150))

const path = join(scratch, '.discuss', 'config.json')
const before = JSON.parse(await readFile(path, 'utf8'))
console.log('before save (user section absent):', JSON.stringify(before))

saved = true
await writeFile(join(profile, 'cordis.patch.yml'), '- id: discuss-panel\n  name: dsh-discuss\n  config:\n    rounds: 2\n', 'utf8')
await new Promise((resolve) => setTimeout(resolve, 400))

const after = JSON.parse(await readFile(path, 'utf8'))
console.log('after save:', JSON.stringify(after, null, 2))
console.log('rounds mirrored:', after.rounds === 2)
console.log('mode mirrored:', after.mode === 'text')
console.log('models mirrored:', JSON.stringify(after.models))
console.log('providers preserved:', after.providers !== undefined && after.providers['arkcli-agent-plan'] !== undefined)
console.log('artifactDir preserved:', after.artifactDir === './docs')
console.log('no target written:', after.target === undefined)
console.log('research mirrored:', JSON.stringify(after.research))
console.log('research fields mirrored:', after.research !== undefined
  && after.research.enabled === true
  && JSON.stringify(after.research.engines) === JSON.stringify(['modsearch:firecrawl', 'byted'])
  && after.research.region === 'both'
  && after.research.perEngine === 2
  && after.research.total === 6
  && after.research.timeoutSeconds === 15
  && after.research.roundExtra === true)

for (const off of cleanups) off()
