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
import { existsSync, mkdirSync, readFileSync, symlinkSync, watch } from 'node:fs'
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
  researchEnabled: schemaFactory.boolean().default(false)
    .description('Search the web before the discussion and share one sourced material pack with every participant.').volatile(),
  researchEngines: schemaFactory.array(schemaFactory.string()).default([])
    .description('Detected engine ids to use (host, byted, modsearch:<engine>); empty = automatic.').volatile(),
  researchRegion: schemaFactory.union([
    schemaFactory.const('auto'),
    schemaFactory.const('cn'),
    schemaFactory.const('intl'),
    schemaFactory.const('both'),
  ]).default('auto').description('Region preference for the pre-discussion search.').volatile(),
  researchPerEngine: schemaFactory.number().min(1).max(10).default(3)
    .description('Sources kept per engine.').volatile(),
  researchTotal: schemaFactory.number().min(1).max(20).default(8)
    .description('Total sources in the shared material pack.').volatile(),
  researchTimeoutSeconds: schemaFactory.number().min(5).max(120).default(20)
    .description('Timeout for one engine call, in seconds.').volatile(),
  researchRoundExtra: schemaFactory.boolean().default(false)
    .description('Allow one round-boundary supplemental search when a factual dispute needs it.').volatile(),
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
  const research = {
    enabled: values.research.enabled === true,
    engines: Array.isArray(values.research.engines) ? values.research.engines : [],
    region: values.research.region || 'auto',
    perEngine: Number.isInteger(values.research.perEngine) ? values.research.perEngine : 3,
    total: Number.isInteger(values.research.total) ? values.research.total : 8,
    timeoutSeconds: Number.isInteger(values.research.timeoutSeconds) ? values.research.timeoutSeconds : 20,
    roundExtra: values.research.roundExtra === true,
  }
  const next = { ...existing, rounds: values.rounds, mode: values.mode, models, research }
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
 * Where a Doubao Search credential comes from: the environment first, then the
 * byted-web-search skill's `.env`. Only presence and origin are reported.
 * @returns {{key: string | undefined, source: string | undefined}}
 */
function readBytedKey() {
  const env = process.env.WEB_SEARCH_API_KEY
  if (typeof env === 'string' && env.trim()) return { key: env.trim(), source: 'environment' }
  const candidates = [
    join(homedir(), '.agents', 'skills', 'byted-web-search', '.env'),
    join(homedir(), '.dsh', 'skills', 'byted-web-search', '.env'),
  ]
  for (const file of candidates) {
    try {
      if (!existsSync(file)) continue
      const match = /^\s*WEB_SEARCH_API_KEY\s*=\s*(.+?)\s*$/m.exec(readFileSync(file, 'utf8'))
      if (match) {
        const value = match[1].trim().replace(/^["']|["']$/g, '')
        if (value) return { key: value, source: file }
      }
    } catch (_error) {
      /* try the next skills root */
    }
  }
  return { key: undefined, source: undefined }
}

/**
 * Read-only research detection for the panel: registered host web providers,
 * the pinned search provider, and the Doubao Search credential. No network and
 * no paid request happens here.
 * @param ctx - Host plugin context.
 */
function detectResearch(ctx) {
  const result = {
    host: { providers: [], current: null },
    byted: { available: false, keySource: null, reason: '' },
  }
  try {
    const web = ctx.get('web')
    const list = web !== null && typeof web === 'object' && typeof web.listProviders === 'function'
      ? web.listProviders()
      : undefined
    if (list !== null && typeof list === 'object' && Array.isArray(list.search)) {
      result.host.providers = list.search
        .filter((provider) => provider !== null && typeof provider === 'object' && typeof provider.id === 'string')
        .map((provider) => ({
          id: provider.id,
          title: typeof provider.title === 'string' && provider.title ? provider.title : provider.id,
          description: typeof provider.description === 'string'
            ? provider.description
            : (provider.description !== null && typeof provider.description === 'object'
              ? String(provider.description.en || provider.description.zh || '')
              : ''),
        }))
    }
  } catch (_error) {
    /* the host provider listing is best effort */
  }
  try {
    const settings = ctx.get('settings')
    const rows = settings !== null && typeof settings === 'object' && typeof settings.describe === 'function'
      ? settings.describe()
      : undefined
    const row = Array.isArray(rows) ? rows.find((candidate) => candidate !== null && candidate.ns === 'web') : undefined
    const user = row !== null && row !== undefined ? row.user : undefined
    if (user !== null && typeof user === 'object' && typeof user.searchProvider === 'string' && user.searchProvider) {
      result.host.current = user.searchProvider
    }
  } catch (_error) {
    /* the current selection is informational only */
  }
  const byted = readBytedKey()
  result.byted = {
    available: typeof byted.key === 'string',
    keySource: byted.source || null,
    reason: typeof byted.key === 'string'
      ? ''
      : 'WEB_SEARCH_API_KEY is not configured (environment or byted-web-search .env)',
  }
  return result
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
    research: {
      enabled: readField(config.researchEnabled, false),
      engines: readField(config.researchEngines, []),
      region: readField(config.researchRegion, 'auto'),
      perEngine: readField(config.researchPerEngine, 3),
      total: readField(config.researchTotal, 8),
      timeoutSeconds: readField(config.researchTimeoutSeconds, 20),
      roundExtra: readField(config.researchRoundExtra, false),
    },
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
  // Read-only engine detection for the panel. Registered through the optional
  // webServer service, so hosts without an HTTP surface keep working.
  if (typeof ctx.inject === 'function') ctx.inject(['webServer'], (scope) => {
    try {
      const route = {
        name: 'discuss-panel-research',
        kind: 'exact',
        path: '/discuss-panel/research',
        handler: async (req, res) => {
          const send = (status, body) => {
            res.writeHead(status, { 'content-type': 'application/json' })
            res.end(JSON.stringify(body))
          }
          if (req.method !== 'GET') {
            res.writeHead(405).end()
            return
          }
          try {
            send(200, detectResearch(ctx))
          } catch (error) {
            send(500, { error: String((error && error.message) || error) })
          }
        },
      }
      scope.effect(() => scope.webServer.register(route), 'discuss-panel: research route')
    } catch (error) {
      log(ctx, 'warn', 'discuss-panel: could not register the research route', error)
    }
  })
}
