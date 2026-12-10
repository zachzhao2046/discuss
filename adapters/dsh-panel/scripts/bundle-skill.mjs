/**
 * Pack the skill this bundle ships beside into `skill/`, so an npm-installed
 * copy can still link the skill on first activation.
 *
 * Runs as `prepack`; `skill/` is generated output and is not committed.
 */
import { cp, mkdir, rm } from 'node:fs/promises'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const here = dirname(fileURLToPath(import.meta.url))
const packageDir = resolve(here, '..')
const skillDir = resolve(packageDir, '..', '..')
const target = join(packageDir, 'skill')

const ENTRIES = ['SKILL.md', 'README.md', 'LICENSE', 'scripts', 'references']

await rm(target, { recursive: true, force: true })
await mkdir(target, { recursive: true })
for (const entry of ENTRIES) {
  await cp(join(skillDir, entry), join(target, entry), {
    recursive: true,
    filter: (source) => !source.includes('__pycache__') && !source.endsWith('.pyc'),
  })
}
console.error(`packed the discuss skill into ${target}`)
