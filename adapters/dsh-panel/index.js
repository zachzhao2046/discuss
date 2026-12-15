/**
 * Host half of the discuss panel bundle.
 *
 * The browser page writes its own settings namespace (rounds, mode and the
 * participant routes). This entry mirrors every accepted value into the
 * skill's `~/.discuss/config.json` so a discussion started right after saving
 * already uses them — no follow-up command.
 *
 * The schema factory is imported from the running installation: a
 * profile-installed bundle cannot resolve `@deepseek-ai/*` through Node, but
 * its own manifest already links into the installation, so the module is read
 * from the ASAR path the running process reports.
 */
import { existsSync, mkdirSync, symlinkSync, watch } from 'node:fs'
import { mkdir, readFile, writeFile } from 'node:fs/promises'
import { homedir } from 'node:os'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath, pathToFileURL } from 'node:url'

export const name = 'discuss-panel'

/** Settings namespace (profile entry id) this bundle owns. */
const ENTRY_ID = 'discuss-panel'

function schemaCandidates() {
  const list = []
  const resources = process.resourcesPath
  if (typeof resources === 'string' && resources.length > 0) {
    list.push(join(resources, 'app.asar', 'dsh', 'node_modules', '@deepseek-ai', 'schemastery', 'lib', 'index.mjs'))
    list.push(join(resources, 'dsh', 'node_modules', '@deepseek-ai', 'schemastery', 'lib', 'index.mjs'))
  }
  const installDir = process.env.DSH_INSTALL_DIR
  if (typeof installDir === 'string' && installDir.length > 0) {
    list.push(join(installDir, '..', '..', '@deepseek-ai', 'schemastery', 'lib', 'index.mjs'))
    list.push(join(installDir, '..', '@deepseek-ai', 'schemastery', 'lib', 'index.mjs'))
  }
  return list
}

async function loadSchemaFactory() {
  for (const candidate of schemaCandidates()) {
    try {
      const module = await import(pathToFileURL(candidate).href)
      const factory = module.default
      if (typeof factory === 'function' && typeof factory.object === 'function') return factory
    } catch (_error) {
      /* try the next installation layout */
    }
  }
  return undefined
}

const schemaFactory = await loadSchemaFactory()

/** Live fields: every one of them can change without remounting the plugin. */
export const Config = schemaFactory === undefined ? undefined : schemaFactory.object({
  rounds: schemaFactory.number().min(1).max(8).default(3).description('Discussion rounds per run (1-8).').volatile(),
  mode: schemaFactory.union([
    schemaFactory.const('auto'),
    schemaFactory.const('text'),
    schemaFactory.const('artifact'),
  ]).default('auto').description('Output shape: auto, a conclusion, or a deliverable.').volatile(),
  models: schemaFactory.array(schemaFactory.object({
    provider: schemaFactory.string().required(),
    model: schemaFactory.string().required(),
  })).default([]).description('Participant routes; each one is also authorized for subagents by the page.').volatile(),
  installSkill: schemaFactory.boolean().default(true)
    .description('Link the discuss skill this package ships beside into a skills root when it is not installed yet.'),
})

/** Read a config field whether the schema made it volatile or not. */
function readField(value, fallback) {
  if (value !== null && typeof value === 'object' && typeof value.get === 'function') return value.get()
  return value === undefined ? fallback : value
}

/**
 * Mirror the accepted settings into the skill's config file, keeping every
 * field this panel does not own.
 * @param values - rounds, mode and the participant routes.
 * @returns the written path.
 */
async function mirrorToSkill(values) {
  const file = join(homedir(), '.discuss', 'config.json')
  let existing = {}
  try {
    const raw = await readFile(file, 'utf8')
    const parsed = JSON.parse(raw)
    if (parsed !== null && typeof parsed === 'object' && !Array.isArray(parsed)) existing = parsed
  } catch (_error) {
    /* a missing or unreadable file starts from an empty document */
  }
  const models = {}
  for (const route of values.models) {
    if (route === null || typeof route !== 'object') continue
    const provider = route.provider
    const model = route.model
    if (typeof provider !== 'string' || provider.length === 0) continue
    if (typeof model !== 'string' || model.length === 0) continue
    if (models[provider] === undefined) models[provider] = []
    if (!models[provider].includes(model)) models[provider].push(model)
  }
  const next = { ...existing, rounds: values.rounds, mode: values.mode, models }
  await mkdir(dirname(file), { recursive: true })
  await writeFile(file, JSON.stringify(next, null, 2) + '\n', 'utf8')
  return file
}

export const inject = ['settings']

/** Directory name the skill occupies under a skills root. */
const SKILL_ENTRY = 'discuss'

/**
 * The discuss skill this bundle ships inside: the package sits at
 * `<skill>/adapters/dsh-panel`, so the skill root is two levels up.
 * @returns the skill directory, or undefined for a bundle copied out of the skill.
 */
function skillSource() {
  const packageDir = dirname(fileURLToPath(import.meta.url))
  // A checkout keeps the skill two levels up, beside `adapters/`; a published
  // copy carries it in `skill/`. The live checkout wins so edits apply at once.
  for (const candidate of [resolve(packageDir, '..', '..'), join(packageDir, 'skill')]) {
    const hasManifest = existsSync(join(candidate, 'SKILL.md'))
    const hasEngine = existsSync(join(candidate, 'scripts', 'discuss.py'))
    if (hasManifest && hasEngine) return candidate
  }
  return undefined
}

/**
 * The shared skills root a user profile already has, else the standard one.
 * @returns an absolute directory; it is created only when the skill is linked.
 */
function skillRoot() {
  const home = homedir()
  const agents = join(home, '.agents', 'skills')
  if (existsSync(agents)) return agents
  const dsh = join(home, '.dsh', 'skills')
  if (existsSync(dsh)) return dsh
  return agents
}

/**
 * Report a diagnostic without assuming which logger shape the host provides:
 * `ctx.logger.info`/`warn` exist on some builds and not others, and a thrown
 * logging call must never abort the work it was describing.
 * @param ctx - plugin context.
 * @param level - 'info' or 'warn'.
 * @param message - one-line message.
 * @param detail - optional extra value appended to the message.
 */
function log(ctx, level, message, detail) {
  const logger = ctx?.logger
  const write = logger !== null && typeof logger === 'object' ? logger[level] : undefined
  if (typeof write !== 'function') return
  try {
    if (detail === undefined) write.call(logger, message)
    else write.call(logger, message + ' ' + String(detail))
  } catch (_error) {
    /* logging is best-effort */
  }
}

/**
 * Install the shipped skill once, as a link so later skill updates apply.
 * An existing entry is never replaced: a found installation wins.
 * @param ctx - plugin context, for logging.
 * @param enabled - whether this row asks for the link.
 */
function ensureSkillInstalled(ctx, enabled) {
  if (!enabled) return
  const source = skillSource()
  if (source === undefined) return
  const root = skillRoot()
  const target = join(root, SKILL_ENTRY)
  if (existsSync(target)) return
  try {
    mkdirSync(root, { recursive: true })
    symlinkSync(source, target, process.platform === 'win32' ? 'junction' : 'dir')
    log(ctx, 'info', 'discuss-panel: linked the discuss skill at ' + target)
  } catch (error) {
    log(ctx, 'warn', 'discuss-panel: could not link the discuss skill into ' + root, error)
  }
}

/**
 * Mirror saved values into the skill configuration whenever the user commits
 * them, and once at activation for a profile that already stored them.
 * @param ctx - Host plugin context.
 * @param config - this row's live configuration.
 */
export function apply(ctx, config) {
  if (config === undefined || schemaFactory === undefined) return
  const settings = ctx.get('settings')
  const settled = () => {
    try {
      const row = settings?.describe().find(candidate => candidate.ns === ENTRY_ID)
      // Nothing was saved from the page yet: keep the skill file as the user left it.
      return row?.user !== undefined
    } catch (_error) {
      return false
    }
  }
  const values = () => ({
    rounds: readField(config.rounds, 3),
    mode: readField(config.mode, 'auto'),
    models: readField(config.models, []),
  })
  let pending
  const sync = () => {
    if (!settled()) return
    void mirrorToSkill(values()).catch((error) => {
      log(ctx, 'warn', 'discuss-panel: could not write the skill configuration', error)
    })
  }
  const schedule = () => {
    if (pending !== undefined) clearTimeout(pending)
    pending = setTimeout(() => {
      pending = undefined
      sync()
    }, 150)
    if (typeof pending.unref === 'function') pending.unref()
  }
  const documentPath = settings?.documentPath
  if (typeof documentPath === 'string' && documentPath.length > 0) {
    try {
      const watcher = watch(dirname(documentPath), (_event, filename) => {
        if (filename === null || String(filename) === documentPath.slice(dirname(documentPath).length + 1)) schedule()
      })
      watcher.unref?.()
      ctx.effect(() => () => { watcher.close() }, 'discuss-panel: skill config mirror')
    } catch (error) {
      log(ctx, 'warn', 'discuss-panel: cannot watch the profile patch', error)
    }
  }
  ctx.effect(() => {
    const timer = setTimeout(sync, 0)
    if (typeof timer.unref === 'function') timer.unref()
    return () => clearTimeout(timer)
  }, 'discuss-panel: initial mirror')
  ensureSkillInstalled(ctx, readField(config.installSkill, true))
}
