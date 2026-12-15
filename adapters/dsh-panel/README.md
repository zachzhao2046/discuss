# dsh-discuss

[![License: AGPL-3.0-or-later](https://img.shields.io/badge/license-AGPL--3.0--or--later-blue.svg)](LICENSE)
[![Commercial license](https://img.shields.io/badge/commercial-license%20required-green.svg)](COMMERCIAL.md)

A DSH bundle (`dsh-discuss`) that ships **inside the discuss skill**, at `<skill>/adapters/dsh-panel`.
It adds a sidebar entry and one settings page for the skill's round table, so the
participants and rounds are configured from the GUI instead of by hand-editing JSON.

## Relationship to the skill

The package lives in this repository on purpose: it is the skill's DSH adapter, next to
`adapters/dsh-catalog`. The Host half links the skill it ships beside into a skills root,
so installing the plugin also installs the skill — one checkout, one upgrade path.

## What it does

- **Left sidebar entry** — a "Round table" row beside the other plugin panels. Clicking it opens a full page in the main column, exactly like Plugins or Automation tasks.
- **Entry on its own plugin page** — alongside the shipped plugins, this bundle's page in **Plugins** carries an **Open round table** action and its version, so the panel is one click away from where users install it.
- **Discussion settings** — rounds (1–8) and output mode (`auto` / `text` / `artifact`). The discussion topic itself is given in the conversation through the skill, so there is no target field.
- **Model list** — every provider and model the running host registers, grouped by provider, with search. The list comes from the same live catalogue the Subagent settings page uses.
- **One save, everything applied** — pressing **Save** writes three things together:
  1. this plugin's settings (rounds, mode, participants);
  2. the `subagent-model-selection-settings` route list, so the checked models appear under **Plugins → Subagent** immediately;
  3. `~/.discuss/config.json`, mirrored by the Host half, keeping every field the panel does not own (`providers`, `artifactDir`, …). The next `/discuss` run uses the new participants with no follow-up command.
- **Pre-discussion web research** — a "Pre-discussion web research" card detects the search engines this machine can actually use (host `web_search` plus its current provider, ready ModSearch engines, Doubao Search when `WEB_SEARCH_API_KEY` is present) and lets you check which ones to use, pick the region focus, and set pack size/timeout. `research` is mirrored into `config.json`, where the skill's research stage reads it.

## Install

Published as **`dsh-discuss`** on npm. Three ways in, pick one:

**1. From the interface** — **Plugins → Add plugin**, enter `dsh-discuss`, install, then enable it.

**2. From a terminal** — installs into the profile you name:

```sh
dsh plugin --profile desktop add -w dsh-discuss    # Desktop
dsh plugin --profile web add -w dsh-discuss        # a dsh web deployment
```

**3. From a checkout** — for development or an air-gapped machine. Point **Plugins → Add plugin → local directory** at `<repo>/adapters/dsh-panel`. A local directory is linked, not copied, so edits apply immediately.

Installing the plugin also installs the skill: on activation the Host half links the skill this package sits in, as `<skills root>/discuss` (a junction on Windows, a directory symlink elsewhere), unless an entry already exists there. Set `installSkill: false` on the plugin row to opt out and place the skill yourself.

After installing, reload the client and open a new session; the sidebar shows **Round table**, and `/discuss` is available as a skill. The packaged Desktop build binds no page-reload shortcut — **Ctrl+R does nothing there**. Either restart the app (**应用 → 退出应用**, then reopen) or press **F12** and run `location.reload()` in the Console. Ctrl+R applies only to the browser/web surface.

### If something does not show up

| Symptom | Fix |
|---|---|
| `dsh-discuss` is not found in China | The local registry mirror lags behind npm. Add `--registry https://registry.npmjs.org/` to the install command, or wait for the mirror to sync. |
| The plugin row is active but the sidebar has no **Round table** | The browser half has not loaded yet. Desktop: restart the app, or F12 → `location.reload()`. Web: Ctrl+R. Then open a new session. |
| The skill is not installed | Your skills root may be non-standard. Put the checkout (or its `skill/` directory) under `~/.agents/skills/discuss` or `~/.dsh/skills/discuss` manually. |
| The skill is installed where you do not want it | Set `installSkill: false` on the plugin row and manage the directory yourself. |

**Do not switch a linked install to the registry one in place.** In the DSH build this was verified against (0.2.2-rc.5), installing a bundle from a local directory creates a `link:` dependency, and the next *install by package name* — after removing the link — **empties that local directory**: all of its files are deleted, not just the link. Reproduced twice. Keep the checkout committed (or copy it elsewhere) before switching, and restore with `git checkout -- adapters/dsh-panel` if it happens.

## Updating when DS Bot's plugin consent is enabled

If the profile also runs **DS Bot**, it fingerprint-checks every plugin bundle and disables one whose content changed since it was approved:

```
ds-bot: disabling plugin bundle dsh-discuss in the profile: its content changed since it was approved.
It will not run at the next startup; approve it again in Settings → Plugins to re-enable.
```

That is DS Bot's supply-chain consent, not a defect of this bundle, and it fires on **every version upgrade**. After installing a new version, approve `dsh-discuss` once in DS Bot's plugin page (the card reads **需要重新批准 / Approval needed**). The bundle stays stopped until that click, so the sidebar entry and the panel do not appear.

The diagnostic lands in `~/.dsh/bot/logs/diagnostics.jsonl`, and the recorded fingerprints are in `~/.dsh/bot/state.json` under `plugins.consent`.

### Clearing the stale approval without the Plugins page

Removing the stored consent record turns the next activation into a first-time
activation, which records a fresh baseline for the bytes that are installed now.
DS Bot's store adopts an outside edit of `state.json` on its next load and keeps
its own copy aside as `state.json.replaced-<timestamp>`, so this is safe while
DS Bot runs:

```sh
python3 <skill>/scripts/ds-bot-consent-reset.py            # dsh-discuss
python3 <skill>/scripts/ds-bot-consent-reset.py --bundle modsearch --dry-run
```

Then re-enable the bundle (`dsh plugin --profile <profile> add -w dsh-discuss@<version>`),
which makes DS Bot record the new baseline. This is the same fix as clicking
**Approve** once, minus the click.

## How the mirror works

The Host half declares a volatile `Config` (rounds, mode, models, research) and watches the profile
patch the settings editor commits. When that document changes and the row already carries
user values, it rewrites `~/.discuss/config.json` from the live configuration. A profile
that never saved from the page is left untouched, so installing the plugin cannot
overwrite an existing discussion configuration.

The schema factory is imported from the running installation's ASAR
(`process.resourcesPath` / `DSH_INSTALL_DIR`), because a profile-installed bundle cannot
resolve `@deepseek-ai/*` through ordinary Node resolution. When that import fails, the
Host half stays inert and the page reports that the settings namespace is unavailable.

## Research engines

The research card is **detect-then-check**: it never shows an engine as selectable
unless this machine reported it usable.

- **Host `web_search`** — the provider listing and current provider come from the Host
  half's read-only `GET /discuss-panel/research` route (registered through `webServer`
  when the host has one). `web_search` always follows the provider pinned in DSH's Web
  search settings; the card shows which one that is (e.g. `modsearch`).
- **ModSearch engines** — the panel reads the same `GET /modsearch/config?doctor=1`
  readiness list ModSearch's own card uses. Ready keyless engines (Firecrawl, Keenable,
  You.com, Antigravity CLI) are selectable as `modsearch:<engine>`; engines needing a key
  (Tavily, Exa) stay out until configured.
- **Doubao Search** — the Host half checks `WEB_SEARCH_API_KEY` in the environment and in
  `byted-web-search`'s `.env`, and reports availability without exposing the key.
- Nothing in detection searches the web, spends quota, or changes settings. The
  `research` engine ids are saved in `.discuss/config.json` under `research.engines`.

The heavy lifting lives in the skill: `scripts/research.py` runs the CLI-able engines and
writes `last-research.json` / `last-research.md`; the main agent collects host
`web_search` sources with `--host-results`. Portable `run` builds the pack automatically.

## Limitations

- The mirror writes `rounds`, `mode`, `models`, and `research`; other discussion fields are preserved from the existing file rather than surfaced in the UI.
- Research is executed by the skill (main agent + `scripts/research.py`), not by the browser page; the card only detects engines and stores the selection. The `host` engine is only usable in the DSH native flow; the portable API engine skips it.
- Providers that fail to load are reported and omitted; the rest of the catalogue still renders.
- **Update button follows the install source**: the Plugins page derives an "update to X" button from the npm registry, and the panel header offers the same update when a newer stable version is published. A local-directory link is not updatable and shows neither; the in-panel update also needs the plugin manager and takes effect after a restart.
- Requires DSH 0.3+. Verified against the packaged Windows Desktop build on DSH 0.3.0-rc.2. The page injects `remote.models` and reads `remote.models.catalog()`, the same namespace and call the Subagent settings page uses.

## Changes

- **1.1.1** — Move the pre-discussion research card above the participant list, so the retrieval settings come first; the save note now mentions the research settings.

- **1.1.0** — Pre-discussion web research: the panel detects available engines and stores the selection (`.researchEnabled`, `.researchEngines`, `.researchRegion`, `.researchPerEngine`, `.researchTotal`, `.researchTimeoutSeconds`, `.researchRoundExtra`); the Host half adds a read-only `GET /discuss-panel/research` detection route and mirrors `research` into `config.json`; the skill adds `scripts/research.py`, `discuss.py research`, prompt injection of the shared sourced pack, and `run --research-file`.
- **1.0.7** — Version bump so 1.0.6 installs can exercise the in-panel update button; no code changes. Verified end to end on the packaged Desktop build: 1.0.6 offered the button, installed 1.0.7, and the panel came back reporting v1.0.7.
- **1.0.6** — The panel header checks the npm registry through the plugin manager and offers an **Update to vX** button when a newer stable version exists; the running version is shown beside the title.
- **1.0.5** — Documentation: correct the reload instructions for the packaged Desktop build (no page-reload shortcut; restart the app or F12 → `location.reload()`), and describe how the update button follows the install source.
- **1.0.4** — Inject `remote.models` so `remote.models.catalog()` is reachable on DSH 0.3; show the underlying catalogue error in the panel; require DSH 0.3+.
- **1.0.3** — Read the model catalogue on DSH 0.3; tolerate the logger shape; skip tests that need the DSH runtime; register slots directly.
- **1.0.2** — First registry release with the model catalogue and subagent authorization.

## Tests

`npm test` runs the two suite files under plain Node; they skip themselves when the DSH installation's schema factory cannot be read from inside `app.asar`. Run them against the real runtime instead:

```powershell
$env:ELECTRON_RUN_AS_NODE = '1'
& $env:DSH_NODE_EXECUTABLE --test tests/mirror.test.mjs tests/install-skill.test.mjs
```

`mirror.test.mjs` covers the `~/.discuss/config.json` mirror (including "never write before the first save" and preservation of `providers`/`artifactDir`); `install-skill.test.mjs` covers the skill link, idempotence and the `installSkill: false` opt-out.

## Releasing

The published name is `dsh-discuss`. The first public version is **1.0.1**; earlier
`0.1.0` was only submitted, never released.

```sh
npm version patch          # or minor / major
npm publish --registry https://registry.npmjs.org/
```

npm places a new publisher's first submissions in **staged publishing**: the registry lists
a `0.0.0-stage` placeholder owned by the publisher while the submitted versions await
review, and the real version becomes installable once that review approves it. Publishing
again during the wait only queues another version; check `npm view dsh-discuss dist-tags`
before announcing a release.

## License

Dual-licensed:

- **Open source**: [AGPL-3.0-or-later](LICENSE). Network services that use it must offer their complete source to their users, as section 13 requires.
- **Commercial**: closed-source integration, SaaS/hosting, or large internal deployments need a commercial license — see [COMMERCIAL.md](COMMERCIAL.md) or write to **zach.zhao.2046@gmail.com**.

Contributions need [CLA.md](CLA.md) so the dual license stays possible. Repository snapshots before this change were MIT (never published to npm); 0.1.0 is the first release under the dual license.
