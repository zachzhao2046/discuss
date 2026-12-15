window.__ModuleLoader__.load({
  id: 'dsh-discuss',
  factory(require) {
    const React = require('react')
    const { useCallback, useEffect, useMemo, useRef, useState } = React
    const h = React.createElement

    /** Dictionary namespace owned by this plugin. */
    const NS = 'discussPanel'
    /** The id shared by the sidebar entry, the main panel, and the Host settings row. */
    const PANEL_ID = 'discuss-panel'
    /** Host-owned allowlist of routes subagents may be given. */
    const SUBAGENT_NS = 'subagent-model-selection-settings'
    /** The package name the Plugins page compares against when drawing row actions. */
    const PACKAGE_NAME = 'dsh-discuss'
    /** Shown on this bundle's page; keep in step with package.json. */
    const VERSION = '1.1.1'

    const DICTS = {
      zh: {
        panel: '讨论组',
        openPanel: '打开讨论组',
        title: '多模型圆桌讨论',
        subtitle: '设置讨论轮数、产出模式与参战模型。保存会同时更新子智能体授权和 ~/.discuss/config.json，下一次 /discuss 直接生效。',
        basics: '讨论设置',
        rounds: '讨论轮数',
        roundsHint: '1-8，默认 3',
        mode: '产出模式',
        modeAuto: '自动',
        modeText: '结论',
        modeArtifact: '交付物',
        models: '参战模型',
        modelsHint: '列出当前宿主注册的全部 provider 与模型；勾选即授权给子智能体，并写入讨论配置。',
        search: '搜索 provider 或模型',
        loading: '正在读取模型目录…',
        loadFailed: '模型目录读取失败',
        retry: '重试',
        partial: '部分 provider 读取失败，列表可能不完整',
        empty: '没有匹配的模型',
        authorizedBadge: '已授权',
        selectedCount: (n) => `已选 ${n} 个模型`,
        providerCount: (n) => `${n} 个 provider`,
        save: '保存',
        saving: '保存中…',
        saved: '已保存：${n} 个模型，讨论配置已同步',
        saveFailed: '保存失败，宿主拒绝了这次写入',
        conflict: '宿主配置已变化，已重新读取，请再保存一次',
        copyConfig: '复制讨论配置',
        copied: '已复制到剪贴板',
        copyFailed: '复制失败，请手动选择文本',
        loadingSettings: '正在读取宿主配置…',
        nextSteps: '保存后立即生效',
        step1: '1. 参战模型与子智能体授权同步写入，无需再执行 /discuss models。',
        step2: '2. 轮数、产出模式与参战模型写入 ~/.discuss/config.json（开启检索时一并写入检索设置），下一场讨论直接按它跑。',
        step3: '3. 已存在的 providers、artifactDir 等字段会原样保留。',
        dirty: '有未保存的改动',
        upToDate: '与宿主配置一致',
        unavailablePanel: '宿主未提供本插件的设置命名空间，插件无法读写讨论配置。',
        updateTo: (version) => `更新到 v${version}`,
        updateConfirm: (version) => `安装 v${version}？更新期间面板可能短暂消失。`,
        updateNow: '更新',
        cancel: '取消',
        updating: (version) => `正在更新到 v${version}…`,
        updateInstalled: (version) => `已安装 v${version}，重启应用后生效。`,
        updateFailed: (message) => `更新失败：${message}`,
        research: '讨论前联网检索',
        researchHint: '讨论开始前，主 agent 先按下面的选择统一检索一次，整理成一份带来源链接的共享资料包发给全体参与者。默认关闭；这里的设置会镜像到 ~/.discuss/config.json。',
        researchEnabled: '启用讨论前联网检索',
        researchDetect: '正在检测可用的搜索引擎…',
        researchNoEngines: '没有检测到可用的搜索引擎；启用后仍可用宿主 web_search。',
        researchEngines: '搜索引擎（已检测，勾选要用的）',
        researchNoneChecked: '未勾选 = 自动（宿主 web_search；便携引擎用 ModSearch / 豆包）',
        researchRegion: '检索侧重',
        researchRegionAuto: '自动',
        researchRegionCn: '国内',
        researchRegionIntl: '国外',
        researchRegionBoth: '双源',
        researchPerEngine: '每个引擎最多',
        researchTotal: '资料包最多',
        researchTimeout: '单次超时（秒）',
        researchRoundExtra: '允许轮间补充检索（每场至多 1 次）',
        researchHostCurrent: '宿主当前提供方',
        researchTagFollow: '跟随宿主',
        researchTagCn: '国内',
        researchTagIntl: '国外',
        researchReady: '就绪',
        researchUnit: '条',
        researchHostRegistered: (ids) => `宿主已注册：${ids}`,
        researchBytedMissing: (reason) => `豆包搜索不可用：${reason}`,
        researchNotReady: (ids) => `ModSearch 未就绪引擎：${ids}`,
      },
      en: {
        panel: 'Round table',
        openPanel: 'Open round table',
        title: 'Multi-model round table',
        subtitle: 'Set rounds, output mode, and participants. Saving updates the subagent authorization and ~/.discuss/config.json, so the next /discuss run already uses them.',
        basics: 'Discussion',
        rounds: 'Rounds',
        roundsHint: '1-8, default 3',
        mode: 'Output',
        modeAuto: 'Auto',
        modeText: 'Conclusion',
        modeArtifact: 'Deliverable',
        models: 'Participants',
        modelsHint: 'Every provider and model registered in this host; checking one authorizes it for subagents and writes it to the discussion configuration.',
        search: 'Search providers or models',
        loading: 'Reading the model catalog…',
        loadFailed: 'The model catalog could not be read',
        retry: 'Retry',
        partial: 'Some providers failed to load; the list may be incomplete',
        empty: 'No matching model',
        authorizedBadge: 'Authorized',
        selectedCount: (n) => `${n} selected`,
        providerCount: (n) => `${n} provider(s)`,
        save: 'Save',
        saving: 'Saving…',
        saved: 'Saved: ${n} model(s); the discussion configuration was synced',
        saveFailed: 'Save failed; the host rejected the write',
        conflict: 'The host configuration changed; reloaded, please save again',
        copyConfig: 'Copy discussion config',
        copied: 'Copied to the clipboard',
        copyFailed: 'Copy failed; select the text manually',
        loadingSettings: 'Reading the host configuration…',
        nextSteps: 'Effective immediately',
        step1: '1. Participants and the subagent authorization are written together; no /discuss models needed.',
        step2: '2. Rounds, output mode, and participants go to ~/.discuss/config.json for the next discussion, together with the research settings when research is on.',
        step3: '3. Existing fields such as providers and artifactDir are preserved.',
        dirty: 'Unsaved changes',
        upToDate: 'In sync with the host',
        unavailablePanel: 'The host does not serve this plugin\'s settings namespace, so the page cannot read or write the discussion configuration.',
        updateTo: (version) => `Update to v${version}`,
        updateConfirm: (version) => `Install v${version}? The panel may briefly disappear during the update.`,
        updateNow: 'Update',
        cancel: 'Cancel',
        updating: (version) => `Updating to v${version}…`,
        updateInstalled: (version) => `v${version} installed; restart the app to apply.`,
        updateFailed: (message) => `Update failed: ${message}`,
        research: 'Pre-discussion web research',
        researchHint: 'Before the discussion starts, the main agent searches once with the options below and hands every participant one shared, sourced material pack. Off by default; these settings are mirrored to ~/.discuss/config.json.',
        researchEnabled: 'Enable pre-discussion web research',
        researchDetect: 'Detecting available search engines…',
        researchNoEngines: 'No search engine was detected; the host web_search still remains available.',
        researchEngines: 'Search engines (detected; check the ones to use)',
        researchNoneChecked: 'Nothing checked = automatic (host web_search; the portable engine uses ModSearch / Doubao)',
        researchRegion: 'Region focus',
        researchRegionAuto: 'Auto',
        researchRegionCn: 'Domestic',
        researchRegionIntl: 'International',
        researchRegionBoth: 'Both',
        researchPerEngine: 'Per engine',
        researchTotal: 'Pack size',
        researchTimeout: 'Timeout (s)',
        researchRoundExtra: 'Allow one round-boundary supplemental search',
        researchHostCurrent: 'Current host provider',
        researchTagFollow: 'Host',
        researchTagCn: 'CN',
        researchTagIntl: 'INTL',
        researchReady: 'ready',
        researchUnit: 'items',
        researchHostRegistered: (ids) => `Host providers: ${ids}`,
        researchBytedMissing: (reason) => `Doubao Search unavailable: ${reason}`,
        researchNotReady: (ids) => `ModSearch engines not ready: ${ids}`,
      },
    }

    const S = {
      page: {
        display: 'flex',
        flexDirection: 'column',
        width: '100%',
        height: '100%',
        minHeight: 0,
        overflow: 'auto',
        color: 'var(--dsw-alias-label-primary)',
        background: 'var(--dsw-alias-bg-base)',
        fontSize: 14,
        lineHeight: 1.6,
      },
      content: { width: '100%', maxWidth: 920, margin: '0 auto', padding: '28px clamp(20px, 4vw, 48px) 56px' },
      h1: { margin: '0 0 6px', fontSize: 20, lineHeight: 1.4, fontWeight: 600 },
      subtitle: { margin: '0 0 24px', color: 'var(--dsw-alias-label-secondary)' },
      card: {
        border: '1px solid var(--dsw-alias-border-l2)',
        borderRadius: 12,
        background: 'var(--dsw-alias-bg-layer-1)',
        padding: '16px 18px',
        marginBottom: 16,
      },
      cardTitle: { margin: '0 0 4px', fontSize: 15, fontWeight: 600 },
      cardHint: { margin: '0 0 14px', color: 'var(--dsw-alias-label-tertiary)', fontSize: 13 },
      field: { marginBottom: 14 },
      label: { display: 'block', marginBottom: 6, fontWeight: 500 },
      hint: { color: 'var(--dsw-alias-label-tertiary)', fontSize: 12, marginLeft: 8 },
      input: {
        width: '100%',
        boxSizing: 'border-box',
        padding: '8px 10px',
        borderRadius: 8,
        border: '1px solid var(--dsw-alias-border-l2)',
        background: 'var(--dsw-alias-bg-base)',
        color: 'inherit',
        font: 'inherit',
      },
      textarea: {
        width: '100%',
        boxSizing: 'border-box',
        minHeight: 76,
        resize: 'vertical',
        padding: '8px 10px',
        borderRadius: 8,
        border: '1px solid var(--dsw-alias-border-l2)',
        background: 'var(--dsw-alias-bg-base)',
        color: 'inherit',
        font: 'inherit',
      },
      row: { display: 'flex', gap: 12, flexWrap: 'wrap' },
      col: { flex: '1 1 200px', minWidth: 180 },
      segment: {
        display: 'inline-flex',
        border: '1px solid var(--dsw-alias-border-l2)',
        borderRadius: 8,
        overflow: 'hidden',
      },
      segmentItem: (active) => ({
        padding: '6px 14px',
        cursor: 'pointer',
        border: 'none',
        background: active ? 'var(--dsw-alias-card-fill-hover)' : 'transparent',
        color: 'inherit',
        font: 'inherit',
      }),
      group: { borderTop: '1px solid var(--dsw-alias-border-l1)', padding: '10px 0 4px' },
      groupHead: { display: 'flex', alignItems: 'baseline', gap: 8, marginBottom: 6 },
      groupName: { fontWeight: 600 },
      groupId: { color: 'var(--dsw-alias-label-tertiary)', fontSize: 12 },
      model: { display: 'flex', alignItems: 'center', gap: 8, padding: '3px 0 3px 4px' },
      modelName: { flex: '1 1 auto', minWidth: 0, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' },
      modelId: { color: 'var(--dsw-alias-label-tertiary)', fontSize: 12 },
      badge: {
        flex: '0 0 auto',
        fontSize: 11,
        padding: '1px 6px',
        borderRadius: 999,
        border: '1px solid var(--dsw-alias-border-l3)',
        color: 'var(--dsw-alias-label-secondary)',
      },
      footer: {
        position: 'sticky',
        bottom: 0,
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'space-between',
        gap: 12,
        flexWrap: 'wrap',
        marginTop: 8,
        padding: '12px 0 0',
        background: 'var(--dsw-alias-bg-base)',
      },
      status: { color: 'var(--dsw-alias-label-secondary)', fontSize: 13 },
      statusError: { color: 'var(--dsw-alias-state-error-primary)', fontSize: 13 },
      buttons: { display: 'flex', gap: 8, alignItems: 'center' },
      button: (primary) => ({
        padding: '7px 14px',
        borderRadius: 8,
        cursor: 'pointer',
        font: 'inherit',
        border: primary ? 'none' : '1px solid var(--dsw-alias-border-l2)',
        background: primary ? 'var(--dsw-alias-state-business-primary)' : 'transparent',
        color: primary ? 'var(--dsw-alias-label-primary-foreground)' : 'inherit',
      }),
      notice: {
        marginTop: 12,
        padding: '10px 12px',
        borderRadius: 8,
        border: '1px solid var(--dsw-alias-border-l1)',
        background: 'var(--dsw-alias-card-fill)',
        color: 'var(--dsw-alias-label-secondary)',
        fontSize: 13,
      },
    }

    /** One row per sidebar/menu entry; the sidebar supplies the requested edge. */
    function DiscussIcon({ size }) {
      const edge = typeof size === 'number' ? size : 16
      return h(
        'svg',
        { width: edge, height: edge, viewBox: '0 0 16 16', fill: 'none', 'aria-hidden': true },
        h('circle', { cx: 8, cy: 3.4, r: 1.7, stroke: 'currentColor', strokeWidth: 1.3 }),
        h('circle', { cx: 3.2, cy: 9.6, r: 1.7, stroke: 'currentColor', strokeWidth: 1.3 }),
        h('circle', { cx: 12.8, cy: 9.6, r: 1.7, stroke: 'currentColor', strokeWidth: 1.3 }),
        h('path', { d: 'M7 4.9 4.2 8.1M9 4.9l2.8 3.2M4.9 10.6h6.2', stroke: 'currentColor', strokeWidth: 1.3, strokeLinecap: 'round' }),
      )
    }

    function routeKey(route) {
      return route.provider + '\u0000' + route.model
    }

    function splitRoute(key) {
      const index = key.indexOf('\u0000')
      return { provider: key.slice(0, index), model: key.slice(index + 1) }
    }

    function routesOf(value) {
      return Array.isArray(value) ? value.filter(route => route !== null && typeof route === 'object') : []
    }

    function researchRegion(value) {
      return value === 'cn' || value === 'intl' || value === 'both' ? value : 'auto'
    }

    function integerOr(value, fallback, low, high) {
      if (!Number.isInteger(value)) return fallback
      return Math.min(high, Math.max(low, value))
    }

    function format(template, count) {
      return typeof template === 'function' ? template(count) : String(template).replace('${n}', String(count))
    }

    async function copyText(text) {
      try {
        if (navigator.clipboard && navigator.clipboard.writeText) {
          await navigator.clipboard.writeText(text)
          return true
        }
      } catch (_error) {
        /* fall through to the legacy path */
      }
      try {
        const area = document.createElement('textarea')
        area.value = text
        area.style.position = 'fixed'
        area.style.opacity = '0'
        document.body.appendChild(area)
        area.select()
        const ok = document.execCommand('copy')
        document.body.removeChild(area)
        return ok
      } catch (_error) {
        return false
      }
    }

    /** Matches the Plugins page's own row actions while it shows this bundle. */
    const ACTION_STYLE = {
      padding: '6px 14px',
      borderRadius: 8,
      cursor: 'pointer',
      font: 'inherit',
      border: '1px solid var(--dsw-alias-border-l2)',
      background: 'transparent',
      color: 'inherit',
    }

    /** "Open round table" on this bundle's page in Plugins. */
    function OpenPanelAction({ subject, packageName, onOpen, t }) {
      if (subject === null || typeof subject !== 'object') return null
      if (subject.kind !== 'bundle' && subject.kind !== 'row') return null
      if (subject.pkg === null || typeof subject.pkg !== 'object' || subject.pkg.name !== packageName) return null
      if (subject.kind === 'row' && (subject.row === null || subject.row.moduleName !== packageName)) return null
      return h('button', { type: 'button', style: ACTION_STYLE, onClick: onOpen }, t('openPanel'))
    }

    /** The version this bundle reports on its own page. */
    function VersionBadge({ subject }) {
      if (subject === null || typeof subject !== 'object') return null
      if (subject.pkg === null || typeof subject.pkg !== 'object' || subject.pkg.name !== PACKAGE_NAME) return null
      return h('span', { style: { fontSize: 12, color: 'var(--dsw-alias-label-secondary)' } }, 'v' + VERSION)
    }

    function useFormSnapshot(form) {      const [snapshot, setSnapshot] = useState(() => form.getSnapshot())
      useEffect(() => {
        setSnapshot(form.getSnapshot())
        return form.subscribe(() => { setSnapshot(form.getSnapshot()) })
      }, [form])
      return snapshot
    }

    function DiscussPage({ t, form, subagentForm, loadCatalog, checkUpdate, runUpdate, detectResearch }) {
      const snapshot = useFormSnapshot(form)
      const subSnapshot = useFormSnapshot(subagentForm)

      const ready = snapshot.status === 'ready'
      const writable = ready && subSnapshot.status === 'ready'

      const [appUpdate, setAppUpdate] = useState({ phase: 'idle' })
      useEffect(() => {
        let cancelled = false
        if (typeof checkUpdate !== 'function') return undefined
        Promise.resolve(checkUpdate())
          .then((candidate) => {
            if (cancelled || candidate === undefined) return
            setAppUpdate((previous) => (previous.phase === 'idle' ? { phase: 'available', candidate } : previous))
          })
          .catch(() => { /* a failed check stays silent; saving and discussing still work */ })
        return () => { cancelled = true }
      }, [checkUpdate])

      const startUpdate = useCallback(async () => {
        if (appUpdate.phase !== 'confirm' || typeof runUpdate !== 'function') return
        const target = appUpdate.candidate
        setAppUpdate({ phase: 'running', candidate: target })
        let next
        try {
          const outcome = await runUpdate(target)
          if (!outcome || !outcome.ok) {
            next = { phase: 'error', candidate: target, message: (outcome && outcome.message) || 'unknown failure' }
          } else {
            const result = outcome.result || {}
            const application = result.result && result.result.application
            if (application === 'applied' || application === 'restart-required') {
              next = { phase: 'done', candidate: target }
            } else {
              const error = result.result && result.result.error
              const message = error && (error.diagnostic || error.message || error.code) ? String(error.diagnostic || error.message || error.code) : 'unknown failure'
              next = { phase: 'error', candidate: target, message }
            }
          }
        } catch (error) {
          next = { phase: 'error', candidate: target, message: String((error && error.message) || error) }
        }
        setAppUpdate(next)
      }, [appUpdate, runUpdate])

      const [draft, setDraft] = useState(null)
      const [detected, setDetected] = useState({ status: 'loading', engines: [], notes: [] })
      useEffect(() => {
        let cancelled = false
        if (typeof detectResearch !== 'function') {
          setDetected({ status: 'ready', engines: [], notes: [] })
          return undefined
        }
        Promise.resolve(detectResearch())
          .then((result) => {
            if (cancelled) return
            setDetected({
              status: 'ready',
              engines: (result && Array.isArray(result.engines)) ? result.engines : [],
              notes: (result && Array.isArray(result.notes)) ? result.notes : [],
            })
          })
          .catch((error) => {
            if (cancelled) return
            setDetected({ status: 'failed', engines: [], notes: [String((error && error.message) || error)] })
          })
        return () => { cancelled = true }
      }, [detectResearch])

      useEffect(() => {
        if (!ready) return
        setDraft((previous) => {
          if (previous !== null) return previous
          const value = snapshot.value || {}
          return {
            rounds: Number.isInteger(value.rounds) ? value.rounds : 3,
            mode: value.mode === 'text' || value.mode === 'artifact' ? value.mode : 'auto',
            models: new Set(routesOf(value.models).map(routeKey)),
            rEnabled: value.researchEnabled === true,
            rEngines: new Set(Array.isArray(value.researchEngines) ? value.researchEngines : []),
            rRegion: researchRegion(value.researchRegion),
            rPerEngine: integerOr(value.researchPerEngine, 3, 1, 10),
            rTotal: integerOr(value.researchTotal, 8, 1, 20),
            rTimeout: integerOr(value.researchTimeoutSeconds, 20, 5, 120),
            rRoundExtra: value.researchRoundExtra === true,
          }
        })
      }, [ready, snapshot.value])

      const current = useMemo(() => {
        const value = snapshot.value || {}
        return {
          rounds: Number.isInteger(value.rounds) ? value.rounds : 3,
          mode: value.mode === 'text' || value.mode === 'artifact' ? value.mode : 'auto',
          models: new Set(routesOf(value.models).map(routeKey)),
          rEnabled: value.researchEnabled === true,
          rEngines: new Set(Array.isArray(value.researchEngines) ? value.researchEngines : []),
          rRegion: researchRegion(value.researchRegion),
          rPerEngine: integerOr(value.researchPerEngine, 3, 1, 10),
          rTotal: integerOr(value.researchTotal, 8, 1, 20),
          rTimeout: integerOr(value.researchTimeoutSeconds, 20, 5, 120),
          rRoundExtra: value.researchRoundExtra === true,
        }
      }, [snapshot.value])

      const dirty = draft !== null && (() => {
        if (draft.rounds !== current.rounds) return true
        if (draft.mode !== current.mode) return true
        if (draft.models.size !== current.models.size) return true
        for (const key of draft.models) if (!current.models.has(key)) return true
        if (draft.rEnabled !== current.rEnabled) return true
        if (draft.rRegion !== current.rRegion) return true
        if (draft.rPerEngine !== current.rPerEngine) return true
        if (draft.rTotal !== current.rTotal) return true
        if (draft.rTimeout !== current.rTimeout) return true
        if (draft.rRoundExtra !== current.rRoundExtra) return true
        if (draft.rEngines.size !== current.rEngines.size) return true
        for (const key of draft.rEngines) if (!current.rEngines.has(key)) return true
        return false
      })()

      const selection = draft === null ? current.models : draft.models

      const [catalog, setCatalog] = useState({ status: 'loading', groups: [], failures: 0 })
      const generation = useRef(0)
      const load = useCallback(async () => {
        const ticket = ++generation.current
        setCatalog((previous) => ({ ...previous, status: 'loading' }))
        let next
        try {
          const result = await loadCatalog()
          if (ticket !== generation.current) return
          next = result && result.ok
            ? { status: 'ready', groups: result.value.groups || [], failures: (result.value.failures || []).length }
            : { status: 'error', groups: [], failures: 0, message: describeFailure(result) }
        } catch (error) {
          if (ticket !== generation.current) return
          next = { status: 'error', groups: [], failures: 0, message: String((error && error.message) || error) }
        }
        setCatalog(next)
      }, [loadCatalog])
      useEffect(() => { void load() }, [load])

      const [query, setQuery] = useState('')
      const [saving, setSaving] = useState(false)
      const [feedback, setFeedback] = useState(null)
      const [copyState, setCopyState] = useState(null)

      const update = useCallback((patch) => {
        setDraft((previous) => (previous === null ? previous : { ...previous, ...patch }))
        setFeedback(null)
      }, [])

      const toggle = useCallback((provider, model) => {
        const key = routeKey({ provider, model })
        setDraft((previous) => {
          if (previous === null) return previous
          const models = new Set(previous.models)
          if (models.has(key)) models.delete(key)
          else models.add(key)
          return { ...previous, models }
        })
        setFeedback(null)
      }, [])

      const toggleEngine = useCallback((id) => {
        setDraft((previous) => {
          if (previous === null) return previous
          const engines = new Set(previous.rEngines)
          if (engines.has(id)) engines.delete(id)
          else engines.add(id)
          return { ...previous, rEngines: engines }
        })
        setFeedback(null)
      }, [])

      const onSave = useCallback(async () => {
        if (!writable || draft === null || saving) return
        setSaving(true)
        setFeedback(null)
        const routes = [...draft.models].map(splitRoute)
        const authorized = await subagentForm.mutate([
          { op: 'set', path: ['allowedModels'], value: routes },
          { op: 'set', path: ['enabled'], value: routes.length > 0 },
        ], subSnapshot.revision)
        const stored = await form.mutate([
          { op: 'set', path: ['rounds'], value: draft.rounds },
          { op: 'set', path: ['mode'], value: draft.mode },
          { op: 'set', path: ['models'], value: routes },
          { op: 'set', path: ['researchEnabled'], value: draft.rEnabled },
          { op: 'set', path: ['researchEngines'], value: [...draft.rEngines] },
          { op: 'set', path: ['researchRegion'], value: draft.rRegion },
          { op: 'set', path: ['researchPerEngine'], value: draft.rPerEngine },
          { op: 'set', path: ['researchTotal'], value: draft.rTotal },
          { op: 'set', path: ['researchTimeoutSeconds'], value: draft.rTimeout },
          { op: 'set', path: ['researchRoundExtra'], value: draft.rRoundExtra },
        ], snapshot.revision)
        setSaving(false)
        if (!authorized || !stored) {
          setFeedback({
            kind: 'error',
            text: (snapshot.revision !== form.getSnapshot().revision || subSnapshot.revision !== subagentForm.getSnapshot().revision)
              ? t('conflict')
              : t('saveFailed'),
          })
          return
        }
        setDraft(null)
        setFeedback({ kind: 'ok', text: format(t('saved'), routes.length) })
      }, [draft, form, saving, snapshot.revision, subSnapshot.revision, subagentForm, t, writable])

      const configJson = useMemo(() => {
        const models = {}
        for (const key of selection) {
          const route = splitRoute(key)
          if (models[route.provider] === undefined) models[route.provider] = []
          models[route.provider].push(route.model)
        }
        const value = draft === null ? current : draft
        return JSON.stringify({
          rounds: value.rounds,
          mode: value.mode,
          models,
          research: {
            enabled: value.rEnabled,
            engines: [...value.rEngines],
            region: value.rRegion,
            perEngine: value.rPerEngine,
            total: value.rTotal,
            timeoutSeconds: value.rTimeout,
            roundExtra: value.rRoundExtra,
          },
        }, null, 2)
      }, [current, draft, selection])

      const onCopy = useCallback(async () => {
        const ok = await copyText(configJson)
        setCopyState(ok ? 'ok' : 'error')
        window.setTimeout(() => { setCopyState(null) }, 2400)
      }, [configJson])

      const groups = catalog.groups
      const lowerQuery = query.trim().toLowerCase()
      const visibleGroups = useMemo(() => {
        if (!lowerQuery) return groups
        return groups
          .map((group) => {
            const providerHit = String(group.name || group.id).toLowerCase().includes(lowerQuery)
            const models = providerHit
              ? group.models
              : group.models.filter((model) => String(model.id).toLowerCase().includes(lowerQuery)
                || String(model.name || '').toLowerCase().includes(lowerQuery))
            return { ...group, models }
          })
          .filter((group) => group.models.length > 0)
      }, [groups, lowerQuery])

      const values = draft === null ? current : draft

      const updateControls = (() => {
        if (appUpdate.phase === 'idle' || appUpdate.candidate === undefined) return null
        const version = appUpdate.candidate.to
        if (appUpdate.phase === 'available') {
          return h('button', {
            type: 'button',
            style: S.button(true),
            onClick: () => { setAppUpdate({ phase: 'confirm', candidate: appUpdate.candidate }) },
          }, format(t('updateTo'), version))
        }
        if (appUpdate.phase === 'confirm') {
          return h('span', { style: { display: 'inline-flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' } },
            h('span', { style: S.hint }, format(t('updateConfirm'), version)),
            h('button', { type: 'button', style: S.button(true), onClick: () => { void startUpdate() } }, t('updateNow')),
            h('button', { type: 'button', style: S.button(false), onClick: () => { setAppUpdate({ phase: 'idle' }) } }, t('cancel')))
        }
        if (appUpdate.phase === 'running') return h('span', { style: S.hint }, format(t('updating'), version))
        if (appUpdate.phase === 'done') return h('span', { style: S.status }, format(t('updateInstalled'), version))
        return h('span', { style: S.statusError }, format(t('updateFailed'), appUpdate.message))
      })()

      return h('div', { style: S.page },
        h('div', { style: S.content },
          h('div', { style: { display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 12, flexWrap: 'wrap' } },
            h('div', { style: { display: 'flex', alignItems: 'baseline', gap: 10 } },
              h('h1', { style: S.h1 }, t('title')),
              h('span', { style: { color: 'var(--dsw-alias-label-tertiary)', fontSize: 12 } }, 'v' + VERSION)),
            updateControls),
          h('p', { style: S.subtitle }, t('subtitle')),

          h('section', { style: S.card },
            h('h2', { style: S.cardTitle }, t('basics')),
            h('div', { style: S.row },
              h('div', { style: S.col },
                h('label', { style: S.label, htmlFor: 'dsp-rounds' }, t('rounds'), h('span', { style: S.hint }, t('roundsHint'))),
                h('input', {
                  id: 'dsp-rounds',
                  type: 'number',
                  min: 1,
                  max: 8,
                  step: 1,
                  style: S.input,
                  value: values.rounds,
                  onChange: (event) => {
                    const next = Number(event.target.value)
                    update({ rounds: Number.isFinite(next) ? Math.min(8, Math.max(1, Math.trunc(next))) : 1 })
                  },
                }),
              ),
              h('div', { style: S.col },
                h('span', { style: S.label }, t('mode')),
                h('div', { style: S.segment, role: 'group' },
                  [['auto', t('modeAuto')], ['text', t('modeText')], ['artifact', t('modeArtifact')]].map(([value, label]) =>
                    h('button', {
                      key: value,
                      type: 'button',
                      'aria-pressed': values.mode === value,
                      style: S.segmentItem(values.mode === value),
                      onClick: () => { update({ mode: value }) },
                    }, label)),
                ),
              ),
            ),
          ),

          h('section', { style: S.card },
            h('h2', { style: S.cardTitle }, t('research')),
            h('p', { style: S.cardHint }, t('researchHint')),
            h('label', { style: { display: 'flex', alignItems: 'center', gap: 8, cursor: 'pointer' } },
              h('input', {
                type: 'checkbox',
                checked: values.rEnabled,
                disabled: !writable,
                onChange: (event) => { update({ rEnabled: event.target.checked }) },
              }),
              h('span', { style: { fontSize: 13 } }, t('researchEnabled'))),
            values.rEnabled ? h('div', { style: { marginTop: 12 } },
              h('div', { style: { fontSize: 12, color: 'var(--dsw-alias-label-secondary)', marginBottom: 6 } }, t('researchEngines')),
              detected.status === 'loading' ? h('p', { style: S.hint }, t('researchDetect')) : null,
              detected.status === 'ready' && detected.engines.length === 0
                ? h('p', { style: S.hint }, t('researchNoEngines'))
                : null,
              detected.engines.map((engine) => {
                const checked = values.rEngines.has(engine.id)
                const tag = engine.region === 'cn'
                  ? t('researchTagCn')
                  : engine.region === 'intl' ? t('researchTagIntl') : t('researchTagFollow')
                return h('label', {
                  key: engine.id,
                  style: { display: 'flex', alignItems: 'center', gap: 8, padding: '4px 0', cursor: 'pointer', flexWrap: 'wrap' },
                },
                h('input', {
                  type: 'checkbox',
                  checked,
                  disabled: !writable,
                  onChange: () => { toggleEngine(engine.id) },
                }),
                h('span', { style: { fontSize: 13 } }, engine.label),
                h('span', { style: S.badge }, tag),
                engine.note ? h('span', { style: { fontSize: 11, color: 'var(--dsw-alias-label-tertiary)' } }, engine.note) : null)
              }),
              h('p', { style: { ...S.hint, marginLeft: 0, marginTop: 6 } }, t('researchNoneChecked')),
              detected.notes.map((note, index) => h('p', { key: 'dsp-note-' + index, style: { ...S.hint, marginLeft: 0, marginTop: 2 } }, note)),
              h('div', { style: { display: 'flex', gap: 12, flexWrap: 'wrap', alignItems: 'flex-end', marginTop: 12 } },
                h('div', { style: { display: 'flex', flexDirection: 'column', gap: 2 } },
                  h('span', { style: S.label }, t('researchRegion')),
                  h('div', { style: S.segment, role: 'group' },
                    [['auto', t('researchRegionAuto')], ['cn', t('researchRegionCn')], ['intl', t('researchRegionIntl')], ['both', t('researchRegionBoth')]].map(([value, label]) =>
                      h('button', {
                        key: value,
                        type: 'button',
                        'aria-pressed': values.rRegion === value,
                        style: S.segmentItem(values.rRegion === value),
                        onClick: () => { update({ rRegion: value }) },
                      }, label)))),
                h('div', { style: { display: 'flex', flexDirection: 'column', gap: 2 } },
                  h('label', { style: S.label, htmlFor: 'dsp-r-per' }, t('researchPerEngine')),
                  h('input', {
                    id: 'dsp-r-per', type: 'number', min: 1, max: 10, step: 1,
                    style: { ...S.input, width: 96 },
                    value: values.rPerEngine,
                    onChange: (event) => { update({ rPerEngine: integerOr(Number(event.target.value), 3, 1, 10) }) },
                  })),
                h('div', { style: { display: 'flex', flexDirection: 'column', gap: 2 } },
                  h('label', { style: S.label, htmlFor: 'dsp-r-total' }, t('researchTotal')),
                  h('input', {
                    id: 'dsp-r-total', type: 'number', min: 1, max: 20, step: 1,
                    style: { ...S.input, width: 96 },
                    value: values.rTotal,
                    onChange: (event) => { update({ rTotal: integerOr(Number(event.target.value), 8, 1, 20) }) },
                  })),
                h('div', { style: { display: 'flex', flexDirection: 'column', gap: 2 } },
                  h('label', { style: S.label, htmlFor: 'dsp-r-timeout' }, t('researchTimeout')),
                  h('input', {
                    id: 'dsp-r-timeout', type: 'number', min: 5, max: 120, step: 5,
                    style: { ...S.input, width: 96 },
                    value: values.rTimeout,
                    onChange: (event) => { update({ rTimeout: integerOr(Number(event.target.value), 20, 5, 120) }) },
                  }))),
              h('label', { style: { display: 'flex', alignItems: 'center', gap: 8, marginTop: 10, cursor: 'pointer' } },
                h('input', {
                  type: 'checkbox',
                  checked: values.rRoundExtra,
                  disabled: !writable,
                  onChange: (event) => { update({ rRoundExtra: event.target.checked }) },
                }),
                h('span', { style: { fontSize: 13 } }, t('researchRoundExtra'))),
            ) : null,
          ),

          h('section', { style: S.card },
            h('h2', { style: S.cardTitle }, t('models')),
            h('p', { style: S.cardHint }, t('modelsHint')),
            h('input', {
              type: 'search',
              style: S.input,
              placeholder: t('search'),
              value: query,
              onChange: (event) => { setQuery(event.target.value) },
            }),
            h('div', { style: { marginTop: 8, color: 'var(--dsw-alias-label-tertiary)', fontSize: 12 } },
              `${format(t('selectedCount'), selection.size)} · ${format(t('providerCount'), groups.length)}`),
            catalog.status === 'loading' ? h('p', { style: S.hint }, t('loading')) : null,
            catalog.status === 'error'
              ? h('p', { style: S.statusError }, t('loadFailed'), ' ',
                h('button', { type: 'button', style: S.button(false), onClick: () => { void load() } }, t('retry')))
              : null,
            catalog.status === 'error' && catalog.message ? h('p', { style: S.hint }, catalog.message) : null,
            catalog.status === 'ready' && catalog.failures > 0 ? h('p', { style: S.hint }, t('partial')) : null,
            snapshot.status === 'loading' ? h('p', { style: S.hint }, t('loadingSettings')) : null,
            snapshot.status === 'unavailable' ? h('p', { style: S.statusError }, t('unavailablePanel')) : null,
            catalog.status === 'ready' && visibleGroups.length === 0 ? h('p', { style: S.hint }, t('empty')) : null,
            visibleGroups.map((group) => h('div', { key: group.id, style: S.group },
              h('div', { style: S.groupHead },
                h('span', { style: S.groupName }, group.name || group.id),
                h('span', { style: S.groupId }, group.id)),
              group.models.map((model) => {
                const key = routeKey({ provider: group.id, model: model.id })
                const checked = selection.has(key)
                return h('label', { key, style: S.model },
                  h('input', {
                    type: 'checkbox',
                    checked,
                    disabled: !writable,
                    onChange: () => { toggle(group.id, model.id) },
                  }),
                  h('span', { style: S.modelName }, model.name || model.id),
                  h('span', { style: S.modelId }, model.id === (model.name || model.id) ? '' : model.id),
                  checked ? h('span', { style: S.badge }, t('authorizedBadge')) : null,
                )
              }),
            )),
          ),

          h('div', { style: S.notice },
            h('strong', null, t('nextSteps')),
            h('div', null, t('step1')),
            h('div', null, t('step2')),
            h('div', null, t('step3')),
          ),

          h('div', { style: S.footer },
            h('div', { style: feedback && feedback.kind === 'error' ? S.statusError : S.status },
              feedback ? feedback.text
                : copyState === 'ok' ? t('copied')
                  : copyState === 'error' ? t('copyFailed')
                    : dirty ? t('dirty') : t('upToDate'),
            ),
            h('div', { style: S.buttons },
              h('button', { type: 'button', style: S.button(false), onClick: () => { void onCopy() } }, t('copyConfig')),
              h('button', {
                type: 'button',
                style: S.button(true),
                disabled: !writable || saving || !dirty,
                onClick: () => { void onSave() },
              }, saving ? t('saving') : t('save')),
            ),
          ),
        ),
      )
    }

    /**
     * The live model catalogue moved between DSH versions: 0.2 answered
     * `remote.session.modelCatalog()`, and 0.3 answers `remote.models.catalog()`
     * (the namespace the Subagent settings page injects). Resolve the one this
     * running build serves instead of binding to one name.
     */
    function catalogLoader(remote) {
      if (remote !== null && typeof remote === 'object') {
        const models = remote.models
        if (models !== null && typeof models === 'object' && typeof models.catalog === 'function') {
          return () => models.catalog()
        }
        const session = remote.session
        if (session !== null && typeof session === 'object' && typeof session.modelCatalog === 'function') {
          return () => session.modelCatalog()
        }
      }
      return undefined
    }

    function describeFailure(result) {
      const error = result && result.error
      if (error && typeof error === 'object') return String(error.diagnostic || error.message || error.code || JSON.stringify(error))
      return typeof error === 'string' ? error : 'unknown failure'
    }

    return {
      inject: ['slots', 'locale', 'remote', 'remote.models', 'remote.pluginManager', 'remote.web', 'configForms', 'layout'],
      apply(ctx) {
        ctx.effect(() => ctx.locale.register(NS, DICTS), 'discuss-panel: dictionaries')
        const form = ctx.configForms.get(PANEL_ID)
        const subagentForm = ctx.configForms.get(SUBAGENT_NS)
        const face = () => ({
          form,
          subagentForm,
          loadCatalog: async () => {
            const load = catalogLoader(ctx.remote)
            if (load === undefined) throw new Error('this DSH build serves no model catalogue')
            return load()
          },
          // The Plugins page draws "update to X" from the same Remote calls: the
          // host lists newer registry versions and installs the chosen one.
          checkUpdate: async () => {
            const manager = ctx.remote.pluginManager
            if (manager === null || typeof manager !== 'object' || typeof manager.listVersions !== 'function') return undefined
            const answer = await manager.listVersions(PACKAGE_NAME, {})
            if (!answer || answer.ok !== true || !answer.value || answer.value.status !== 'listed') return undefined
            const list = answer.value
            const candidate = (list.versions || []).find((version) =>
              version !== null && typeof version === 'object'
              && version.bundle === true && version.incompatible === undefined
              && version.deprecated === undefined && !version.prerelease)
            if (candidate === undefined) return undefined
            return { from: list.installed, to: candidate.version, registry: list.registry }
          },
          runUpdate: async (target) => {
            const manager = ctx.remote.pluginManager
            if (manager === null || typeof manager !== 'object' || typeof manager.updateBundle !== 'function') {
              return { ok: false, message: 'the plugin manager is unavailable' }
            }
            const requestId = typeof crypto !== 'undefined' && crypto !== null && typeof crypto.randomUUID === 'function'
              ? crypto.randomUUID()
              : undefined
            const options = requestId === undefined
              ? { registry: target.registry }
              : { registry: target.registry, requestId }
            const answer = await manager.updateBundle(PACKAGE_NAME, target.to, options)
            if (!answer || answer.ok !== true) return { ok: false, message: describeFailure(answer) }
            return { ok: true, result: answer.value }
          },
          // Read-only engine detection for the research section: registered host
          // providers, the pinned host provider, ready ModSearch engines, and
          // whether the Doubao Search credential is configured.
          detectResearch: async () => {
            const notes = []
            let host = { providers: [], current: null }
            let byted = { available: false, reason: '' }
            try {
              const response = await fetch('/discuss-panel/research')
              if (response && response.ok) {
                const body = await response.json()
                if (body !== null && typeof body === 'object') {
                  if (body.host !== null && typeof body.host === 'object') host = body.host
                  if (body.byted !== null && typeof body.byted === 'object') byted = body.byted
                }
              }
            } catch (error) {
              notes.push('检测接口：' + String((error && error.message) || error))
            }
            if (!Array.isArray(host.providers) || host.providers.length === 0) {
              try {
                const web = ctx.remote.web
                if (web !== null && typeof web === 'object' && typeof web.listProviders === 'function') {
                  const answer = await web.listProviders()
                  if (answer && answer.ok === true && answer.value && Array.isArray(answer.value.search)) {
                    host = {
                      ...host,
                      providers: answer.value.search
                        .filter((provider) => provider !== null && typeof provider === 'object')
                        .map((provider) => ({ id: provider.id, title: provider.title || provider.id })),
                    }
                  }
                }
              } catch (_error) {
                /* the fallback is best effort */
              }
            }
            let readiness = []
            try {
              const response = await fetch('/modsearch/config?doctor=1')
              if (response && response.ok) {
                const body = await response.json()
                if (body !== null && typeof body === 'object' && Array.isArray(body.readiness)) readiness = body.readiness
              }
            } catch (_error) {
              /* ModSearch is optional */
            }
            const engines = []
            if ((Array.isArray(host.providers) && host.providers.length > 0) || host.current) {
              const current = host.current ? ' · ' + host.current : ''
              const registered = (host.providers || []).map((provider) => provider.id).filter(Boolean).join(', ')
              engines.push({ id: 'host', label: '宿主 web_search' + current, region: 'follow', note: registered, available: true })
            }
            const names = {
              firecrawl: 'Firecrawl', keenable: 'Keenable', youcom: 'You.com',
              'antigravity-cli': 'Antigravity CLI', tavily: 'Tavily', exa: 'Exa',
            }
            const seen = new Set()
            const notReady = []
            for (const item of readiness) {
              if (item === null || typeof item !== 'object') continue
              const name = String(item.engine || '')
              if (!name) continue
              if (item.ready === true) {
                if (seen.has(name)) continue
                seen.add(name)
                engines.push({ id: 'modsearch:' + name, label: names[name] || name, region: 'intl', note: 'ModSearch', available: true })
              } else if (names[name]) {
                notReady.push(names[name])
              }
            }
            if (byted && byted.available === true) {
              engines.push({ id: 'byted', label: '豆包搜索', region: 'cn', note: '火山引擎 · 国内', available: true })
            } else {
              notes.push('豆包搜索：' + (byted && byted.reason ? String(byted.reason) : '未检测到 WEB_SEARCH_API_KEY'))
            }
            if (notReady.length > 0) notes.push('ModSearch 未就绪：' + notReady.join('、'))
            return { engines, notes }
          },
        })
        ctx.slots.inject('main', () => ctx.slots.register({
          name: 'main',
          key: PANEL_ID,
          locale: NS,
          inject: face,
        }, DiscussPage))
        ctx.slots.inject('sidebar.panellist', () => ctx.slots.register({
          name: 'sidebar.panellist',
          id: PANEL_ID,
          order: 5,
          locale: NS,
          label: () => ctx.locale.bind(NS)('panel'),
        }, DiscussIcon))
        // This bundle's own page in Plugins: a shortcut to the panel, and the
        // version it implements. The registry-driven "update to X" button is
        // drawn by the Plugins page itself from the npm registry.
        ctx.slots.inject('plugins.detail.actions', () => ctx.slots.register({
          name: 'plugins.detail.actions',
          id: 'discuss-panel-open',
          order: 20,
          locale: NS,
          inject: () => ({
            packageName: PACKAGE_NAME,
            onOpen: () => { ctx.layout.selectPanel(PANEL_ID) },
          }),
        }, OpenPanelAction))
        ctx.slots.inject('plugins.detail.badge', () => ctx.slots.register({
          name: 'plugins.detail.badge',
          id: 'discuss-panel-version',
          order: 20,
          locale: NS,
          inject: () => ({ packageName: PACKAGE_NAME }),
        }, VersionBadge))
      },
    }
  },
})
