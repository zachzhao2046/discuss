import { mkdtemp, mkdir, readlink, realpath, writeFile } from 'node:fs/promises'
import { existsSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'

const scratch = await mkdtemp(join(tmpdir(), 'discuss-panel-skill-'))
process.env.USERPROFILE = scratch
process.env.HOME = scratch
process.env.DSH_INSTALL_DIR = 'D:/Programs/DeepSeekdHarness/resources/app.asar/dsh/node_modules/@deepseek-ai/dsh'

const mod = await import('file:///C:/Users/edwin/.agents/skills/discuss/adapters/dsh-panel/index.js')
console.log('Config schema:', typeof mod.Config)
if (mod.Config === undefined) {
  console.log('SKIP: reading the schema factory needs the DSH runtime; run this test with')
  console.log('      ELECTRON_RUN_AS_NODE=1 "<dsh executable>" --test tests/install-skill.test.mjs')
  process.exit(0)
}

const ref = (value) => ({ get: () => value })
const settings = { documentPath: join(scratch, 'cordis.patch.yml'), describe: () => [] }
const ctx = {
  get: (name) => (name === 'settings' ? settings : undefined),
  effect: (fn) => { const off = fn(); return typeof off === 'function' ? off : () => {} },
  logger: { info: (...args) => console.log('info:', ...args), warn: (...args) => console.log('warn:', ...args) },
}
await writeFile(settings.documentPath, '- id: discuss-panel\n', 'utf8')

mod.apply(ctx, {
  rounds: ref(3),
  mode: ref('auto'),
  models: ref([]),
  installSkill: ref(true),
})
await new Promise((r) => setTimeout(r, 100))

const target = join(scratch, '.agents', 'skills', 'discuss')
const linked = existsSync(target)
console.log('skill link created:', linked)
if (linked) {
  console.log('link target:', await readlink(target))
  const real = await realpath(target)
  console.log('resolves to:', real)
  console.log('SKILL.md reachable:', existsSync(join(target, 'SKILL.md')))
  console.log('engine reachable:', existsSync(join(target, 'scripts', 'discuss.py')))
}

// A second apply must not replace or duplicate the entry.
mod.apply(ctx, { rounds: ref(3), mode: ref('auto'), models: ref([]), installSkill: ref(true) })
console.log('idempotent:', existsSync(target))

// Opting out leaves no entry behind.
const scratch2 = await mkdtemp(join(tmpdir(), 'discuss-panel-skill-off-'))
process.env.USERPROFILE = scratch2
process.env.HOME = scratch2
await mkdir(join(scratch2, '.agents', 'skills'), { recursive: true })
mod.apply(ctx, { rounds: ref(3), mode: ref('auto'), models: ref([]), installSkill: ref(false) })
console.log('opt-out respected:', !existsSync(join(scratch2, '.agents', 'skills', 'discuss')))
