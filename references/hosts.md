# 各宿主接入表

协议在 `SKILL.md`，引擎在 `scripts/discuss.py`。本文件只讲「装到哪、怎么触发、谁能选模型」。

## 一句话结论

- **能不能让不同厂商的模型同台**：只有 DSH 的原生委派能按子任务指定 `provider + model`（`subagent` 的 `provider`/`model`，以及 `workflow` 里 `agent()` 的 `provider`/`model`）。其中只有 `subagent` 开的子 agent 能跨轮续聊复用（`send_message`），`workflow` 每次 `agent()` 都是新子 agent。其他宿主的子 agent 只能选自家模型档位。**跨厂商圆桌一律走 `scripts/discuss.py`。**
- **参数怎么进来**：能替换占位符的宿主用 `$ARGUMENTS`；不替换的（TRAE、Antigravity 等）让 agent 取用户原句里 `/discuss` 之后的文本——`SKILL.md` 已写死这条兜底规则。

## 对照表

| 宿主 | 技能目录 | 触发 `/discuss` | 参数 | 子 agent 能否换 provider | 规则文件 |
|---|---|---|---|---|---|
| DSH | `~/.agents/skills`、`~/.dsh/skills`、`<项目>/.dsh/skills` | 输入框输入 `/discuss`（技能即命令） | `/discuss` 之后原文 | **能**（`subagent` 带 `provider`/`model`，且全程可用 `send_message` 续聊；`workflow` 的 `agent()` 也能指定但每次都是新子 agent） | —（技能本身） |
| Claude Code | `~/.claude/skills`、`.claude/skills` | `/discuss`（技能已并入命令） | `$ARGUMENTS`、`$1` | 不能（只能 sonnet/opus/haiku/inherit） | `CLAUDE.md`、`.claude/rules/*.md` |
| Codex CLI | `~/.agents/skills`、`.agents/skills` | `/skills` 或 `$discuss` | 跟在后面的文本 | 不能（`model_provider` 不覆盖父会话） | `AGENTS.md` |
| OpenCode | `~/.config/opencode/skills`、`.opencode/skills` | `.opencode/commands/discuss.md` 里的 `/discuss` | `$ARGUMENTS` | 不能换 provider，但每个子 agent 可指定 `provider/model` 档位 | `AGENTS.md`、`instructions` |
| TRAE | `~/.trae/skills`、`.trae/skills` | `.trae/commands/discuss.md` 输入 `/` 调 | 未查到占位符，取原句 | 不能（仅内置模型如 `gpt-5.4`/`minimax-m3`） | `.trae/rules/*.md`、`AGENTS.md` |
| Antigravity | `~/.gemini/config/skills`、`<workspace>/.agents/skills` | `/<skill-name>` 直接触发 | 未查到占位符，取原句 | 不能（`model: inherit/flash/pro`） | `AGENTS.md`、`GEMINI.md`、`.agents/rules/*.md` |
| MiniMax Code | 插件包内 `skills/<name>/SKILL.md` | 插件暴露为 `<plugin>:<skill>`；TUI `/skills` 检索 | 取原句 | 不能（provider 用 `mcode provider add` 全局配） | `AGENTS.md` |

来源：[Claude Code skills](https://code.claude.com/docs/en/skills)、[Claude Code sub-agents](https://code.claude.com/docs/en/sub-agents)、[Codex skills](https://learn.chatgpt.com/docs/build-skills)、[Codex subagents](https://learn.chatgpt.com/docs/agent-configuration/subagents)、[OpenCode skills](https://opencode.ai/docs/skills/)、[OpenCode commands](https://opencode.ai/docs/commands/)、[OpenCode agents](https://opencode.ai/docs/agents/)、[TRAE skills](https://docs.trae.ai/ide/skills)、[TRAE slash commands](https://docs.trae.ai/ide/slash-commands)、[TRAE subagents](https://docs.trae.ai/ide/subagents)、[Antigravity skills](https://antigravity.google/docs/skills)、[Antigravity subagents](https://antigravity.google/docs/subagents)、[MiniMax Code 插件](https://agent.minimaxi.com/docs/code/agents/plugin-submission)。

## 安装步骤

### DSH
把整个 `discuss/` 放进任一技能根目录。DSH 里优先走 `references/dsh-native.md` 的「持久参与者」引擎（`subagent` 开人 + `send_message` 续聊，**不要用 `workflow` 跑多轮**）；子 agent 能用哪些模型由 **Plugins → Subagent → Model selection** 决定。

### Codex
`~/.agents/skills` 就是 Codex 的技能根之一，本仓默认装在那里，**开箱即用**。用 `/skills` 找到它，或 `$discuss <参数>`。Codex 的自定义 prompt（`~/.codex/prompts`）官方已建议改用 skills，别再用。

### Claude Code
放 `~/.claude/skills/discuss/` 即可，`/discuss` 直接可用；要给参数补全提示，再把 `adapters/claude-code/commands/discuss.md` 拷到 `~/.claude/commands/`。在技能正文里可以用 `${CLAUDE_SKILL_DIR}` 指到脚本。

### OpenCode
技能放 `.opencode/skills/discuss/`，命令文件 `adapters/opencode/commands/discuss.md` 拷到 `.opencode/commands/discuss.md`（或全局 `~/.config/opencode/commands/`）。适配入口先按 SKILL.md 识别 update/models 等命令，再执行对应脚本；不要在命令预处理阶段把 `$ARGUMENTS` 无条件送进 `run`，否则 `update` 也会被当成讨论问题。

### TRAE
技能放 `.trae/skills/discuss/`（或全局 `~/.trae/skills/`）；命令文件 `adapters/trae/commands/discuss.md` 拷到 `.trae/commands/discuss.md`。TRAE 没有参数占位符，命令正文要写「从用户这句话里取 `/discuss` 之后的部分」。

### Antigravity
放 `<workspace>/.agents/skills/discuss/`，`/discuss` 由技能名直接触发，不需要额外命令文件。`run_command` 执行 python。

### MiniMax Code
以插件形态分发：`my-plugin/skills/discuss/SKILL.md`，frontmatter 的 `name` 必须和目录名一致且 `description` 非空，运行时暴露成 `<plugin>:discuss`。没有用户级自定义斜杠命令文件，所以走插件的 `/skills` 检索或让 agent 自己读 SKILL.md。

### 兜底（任何宿主）
没技能机制？把 `adapters/generic/AGENTS-snippet.md` 追加进 `AGENTS.md` / `CLAUDE.md` / `.trae/rules/`，脚本放 `./.discuss/scripts/discuss.py`，路径写死即可。

## Windows 注意

- 解释器可能叫 `python` 而不是 `python3`；用 `python scripts\discuss.py show` 先确认能跑。
- PowerShell 传给原生程序的 JSON 会把内层双引号吞掉，用 `models -` 从 stdin 喂，或直接让 agent 用文件写工具改 `config.json`。
- 控制台默认 GBK，脚本的中文讨论正文请写到 `last-run.json` 再读，别指望直接打印可读（`--quiet` 就是干这个的）。
