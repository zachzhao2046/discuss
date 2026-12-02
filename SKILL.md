---
name: discuss
description: 多模型圆桌讨论。用户输入以 /discuss 开头（update / models / rounds / mode / show / 问题本句）时使用：让清单里每个模型独立作答、多轮互评，再由本 agent 写成结论或交付物（文档/方案/设计/用例/报告/任务清单），最后经所有参与者确认并修正一次。DSH、Claude Code、Codex、OpenCode 等宿主共用同一套命令与配置。
---

# discuss — 多模型圆桌讨论

一个问题交给多个模型分别作答，让它们读到彼此的发言后多轮交锋，最后由本 agent 汇总——**产出的可能是一段结论，也可能是一份能直接用的交付物**（开发文档、架构设计、任务拆分、测试用例、财务/调研报告、营销/推广计划……）。

三条铁律：第 1 轮谁都不许看到别人的答案（否则立刻趋同）；**同一个讨论者从头到尾只有一个 agent 实例**——第 2 轮起必须续聊，不许重开，重开就等于失忆；修正只做一轮（否则结论被平均化）。

## 第一次用（三行版）

1. 装：`git clone https://github.com/zachzhao2046/discuss.git ~/.agents/skills/discuss`
2. 在 **插件 → 内置插件配置 → 子智能体** 打开模型选择、勾选参战模型，**然后新开一个对话**（白名单在会话创建时采样，旧会话不会变）。
3. 新对话里依次 `/discuss models` → `/discuss rounds 3` → `/discuss show` → `/discuss <问题>`。

安装的分步指南（含常见坑）见仓库 README 的「快速开始」。

## 配置

默认 `~/.discuss/config.json`；查找顺序 `--config` > `$DISCUSS_CONFIG` > `./.discuss/config.json` > `~/.discuss/config.json`（存在即用，写入落回解析到的那个文件）。

```json
{
  "rounds": 3,
  "mode": "auto",
  "maxWords": 300,
  "maxWordsArtifact": 800,
  "reviewDraftChars": 32000,
  "artifactDir": "./discuss-out",
  "providers": {
    "Volcano Engine (Agent Plan)": {
      "baseURL": "https://ark.cn-beijing.volces.com/api/plan/v3",
      "apiKeyEnv": "ARKCLI_AGENT_PLAN_API_KEY"
    }
  },
  "models": {
    "Volcano Engine (Agent Plan)": ["deepseek-v4.1-flash-economy", "kimi-k3.1-pro"],
    "MiniMax": ["MiniMax-M3.1-Flash"]
  }
}
```

- `models` 的键是 provider 名，值是参战模型 id；**每个模型算一位讨论者**。
- `rounds` 1–8，默认 3。`mode` 取 `auto`（按问题判定）/ `text` / `artifact`。
- 可选 `maxWords`（text 每轮 300）、`maxWordsArtifact`（artifact 每轮 800）、`reviewDraftChars`（送审草稿的字数预算）、`artifactDir`（交付物目录）、`temperature`、`timeoutSeconds`。
- 没有配置文件时不要自己编一份，按「未配置」的处理方式回话。

## 产出形态

| 形态 | 什么时候 | 单轮产出 | 最终交付 |
|---|---|---|---|
| `text` | 判断题、选择题、求结论、求方案对比 | 结论 + 理由，≤300 字 | 对话里的一段结构化结论 |
| `artifact` | 要「一份」东西：文档、架构设计、任务拆分、测试用例、报告、计划、PRD、SOP、预算表 | **只给大纲 + 关键决策 + 易翻车点**，≤800 字，不写正文 | 落盘的完整文件 + 对话里的摘要与修正记录 |

判定：出现「给我一份 / 写个文档 / 设计方案 / 任务清单 / 用例 / 报告 / 计划 / 模板」这类交付物诉求，走 `artifact`；拿不准先按 `text` 跑，并在开头说一句「按结论跑，要成文档就 `/discuss mode artifact` 再来一次」。

**artifact 模式下每轮都只谈决策，不写全文**——5 个模型 × 3 轮各写一遍完整文档既贵又必然雷同，正文由你（主 agent）最后落笔。

常见交付物的骨架（给参与者当参考，不是硬模板）：开发文档 = 目标/范围/架构/数据/接口/里程碑/风险；任务拆分 = 模块→任务→验收标准→依赖→估时；测试用例 = 用例表（前置/步骤/预期/优先级）；报告类 = 结论先行 + 证据 + 方法与局限 + 建议；计划类 = 目标→受众→动作→排期→预算→指标→风险。

## 命令

用户消息形如 `/discuss <参数>`；`/discuss` 之后的原文都算参数（Claude Code 是 `$ARGUMENTS`，无占位符的宿主取用户原句，见 `references/hosts.md`）。

### `/discuss update` — 从 GitHub 更新技能

只有 `/discuss` 后的参数恰好为 `update` 时执行更新，不当成讨论题目，也不启动子 agent。

1. 定位**本次加载的技能安装目录**（含此 SKILL.md 和 scripts/discuss.py），不要对用户当前项目执行 `git pull`。
2. 执行 `python3 "<技能实际安装目录>/scripts/discuss.py" update`（Windows 可用 `python`）。更新不需要模型配置或 API key，也不修改讨论配置、记录和交付物。
3. 脚本只允许从官方 GitHub 仓库 `zachzhao2046/discuss` 的 `origin`，按当前分支的跟踪分支做快进更新。工作区有未提交/未跟踪文件、无跟踪分支、非官方源、本地提交领先或分叉时停止；**不自动 stash、reset、清理文件或强制覆盖**。
4. 非 Git 安装（如 ZIP）、Git 缺失、网络或权限错误时，说明具体原因；不要擅自改远程地址、删除目录或重新安装。更新命令失败也不要转成讨论。
5. 成功后报告「已是最新」或更新前后提交号；重新读取更新后的 SKILL.md 再处理后续命令。若宿主仍缓存旧技能，提示新开会话。不要自动安装依赖或执行更新代码的安装脚本。

### `/discuss models <JSON>` — 设置参战模型

1. 解析 JSON；不合法就说明期望格式并停下，不猜、不写。
2. 写入配置：新 `models` + 保留 `rounds`/`mode`/`providers` 等其它字段。
3. 回一张对照表（provider/模型 → 宿主路由是否授权 / `providers` 里有没有 baseURL 和 key），再给「参战 N 位，轮数 R，预计 N·(R+1) 次调用」。
4. 写配置优先用宿主的文件写入工具；也可 `scripts/discuss.py models '<json>'`（PowerShell 会吞内层引号，改用 `models -` 走 stdin）。

### `/discuss models`（不给 JSON）— 一键采用全部已授权的模型

**DSH**：调 `list_subagent_models`（无参）拿已授权的 provider 列表，再逐个 `list_subagent_models(provider)` 拿模型 id，用 **provider id**（不是显示名）作为键组装成 `models`，写入配置。这正好是用户已经给子 agent 批准过的全部路由——不用手抄。

- 一个都没有 → 不写文件，说清去 **Plugins → Subagent → Model selection** 勾选。
- **只有 1 位** → 照实写入，但明确提示：讨论至少要 2 位，再去 Model selection 勾一条路由；否则 `/discuss <问题>` 会拒绝开跑。
- 写完回一张表：provider（id / 显示名）、模型数、模型列表，以及「参战 N 位，轮数 R，预计 N·(R+1) 次调用」。
- 授权模型可能很多（一屏放不下）时，先说「共 N 个 provider / M 个模型」，再按 provider 分组列。

**其他宿主 / API 引擎**：`discuss.py models` 不给参数时，从 `config.providers` 里每个 provider 声明的 `models` 目录收集（只取同时有 `baseURL` 的），同样是「把手上能用的都收进来」。

### `/discuss rounds <N>` — 设置轮数

`N` 是 1–8 的整数才当命令：写入 `rounds` 并回一行确认；否则当普通问题。旧写法 `times <N>` 同样语义，并提示已改名。

### `/discuss mode <text|artifact|auto>` — 设置产出形态

写入 `mode` 并回一行确认（`auto` = 每次按问题现判）。

### `/discuss show`，或 `/discuss` 后没有参数

打印 provider/模型、讨论者数量、轮数、产出形态、每个模型能不能跑。只读。

### `/discuss <问题>` — 开讨论

1. 读配置。没有配置 → 回「还没有配置参战模型」，给一段可直接改用的 `models` JSON，**不要**用代替模型假装讨论过。
2. 展平成 `[{label, provider, model}]`，label 用模型 id（同 id 多次出现时加 provider 前缀）。判定 `mode`（配置的 `mode` 或按上面规则现判）。
3. 可跑的少于 2 位 → 不跑，说清缺什么、去哪儿补。
4. 跑讨论（引擎见下；DSH 走「持久参与者」路线，见 `references/dsh-native.md`）。
5. **第一稿是你的活，不要外包**：读完全部轮次，写结论草稿——`text` 就是一段结论；`artifact` 是完整交付物，写到 `<artifactDir>/<slug>.md`。
6. **最终确认**：把草稿发给所有参与者。用 `text` 模板评「结论是否吸纳了你的观点、有没有事实错误/过度概括」；用 `artifact` 模板评「完整性、可执行性、内部一致性、事实与风险、被抹平的分歧」。每人回一个 JSON：`accept`/`revise` + 最多 3 条必须改的 + 按章节怎么改 + 一句话理由。
7. **修正一次**：只采纳有论据的意见，驳回的写清理由。`artifact` 模式把终稿写回同一个文件（或 `v2`），并在文件末尾加「附录：确认与修正」。
8. 某位参与者某轮或确认阶段失败（原生引擎 `null`、API 引擎 `error` 非空）时照常继续，在结论/文件里标注该参与者缺失。

**长文档分批送审**：交付物超过 `reviewDraftChars`（默认 3.2 万字）时，按章节分两三次 `review`，每批带上「这是第 k/n 批，只评这几章」，最后合并意见。别把一半文档截断后就当全员确认过了。

## 引擎选择

选择顺序：DSH 原生（有 `subagent` + `send_message`）→ 便携 API 引擎（其余宿主）→ `workflow` 单跑（只在不能续聊又必须省回合时）。

1. **DSH 原生（首选）**：`subagent` 给每位讨论者开一个**具名**子 agent（`name` + `provider`/`model`），整场讨论——第 1 轮开人、第 2…R 轮、确认轮——全部用 `send_message` 发给同一批人。只有这样模型才记得住自己前几轮的推理。**不要用 `workflow` 跑多轮**：它每次 `agent()` 都是全新子 agent，工具只回最终 JSON、没有句柄可续，第 2 轮起必然失忆。命名、状态文件、掉线处理、逐轮提示词见 `references/dsh-native.md`。Claude Code / Codex / OpenCode / TRAE / Antigravity 的子 agent 只能在自家模型里选档位，做不了跨厂商，也不能续聊——直接走第 2 条。
2. **便携 API 引擎** `scripts/discuss.py`（只用 Python 标准库），任何能跑 shell 的宿主都能用。它每次调用都是无状态的 HTTP 请求，靠把上一轮全部发言写进 prompt 来「延续」，同样没有真记忆：

```sh
python3 <skill>/scripts/discuss.py run "<问题或交付要求>" --mode artifact --quiet
#   → <配置目录>/last-run.json，最后一行 RESULT_FILE: <路径>

python3 <skill>/scripts/discuss.py review --draft-file <交付物路径> --quiet
#   → <配置目录>/last-review.json（--question 可覆盖，默认从 last-run.json 取）
```

命令：`update` / `show` / `models '<json>'` 或 `models -` / `rounds <N>` / `run "<问题>"`（`--mode`、`--rounds`、`--max-words`、`--out`、`--quiet`）/ `review`（`--draft-file`、`--question`、`--mode`、`--out`、`--quiet`）。

拿到 `RESULT_FILE` 后**用文件读取工具读它**（别指望中文直接打到 GBK 控制台还能看清）。

3. **`workflow` 单跑（可选降级）**：只在「一轮跑完、不续聊」或主 agent 回合数必须压到最低时用；prompt 里要回灌每位参与者自己的上一轮原话，并接受它没有真记忆。脚本见 `references/dsh-native.md` 的引擎 B。

## 结论格式

`text` 模式（对话里直接给）：

```markdown
## 结论
2–5 句可直接使用的答案，把取舍讲清楚。

## 共识
- 各方反复确认的点（标出是哪几位）

## 分歧与最强论据
| 议题 | 一种立场（谁） | 另一种立场（谁） | 谁更强、为什么 |

## 各方最终立场
- 模型 → 一句话立场

## 确认与修正
- 第一稿：谁 accept、谁 revise；哪几条被采纳、哪几条被驳回及理由

## 不确定与建议
```

`artifact` 模式（对话里只给摘要，正文在文件）：

```markdown
交付物：`discuss-out/<slug>.md`（v2，共 N 章，约 M 字）

## 摘要
- 一句话结论 + 3–5 条关键决策

## 讨论怎么影响了这份文档
- 被采纳的关键分歧（谁提出、改了什么）

## 确认与修正
- 谁 accept、谁 revise；采纳/驳回清单

## 未解决 / 建议下一步验证
```

文件本身要能独立成立：自带标题、目录、章节号、术语表（必要时）、附录（确认与修正记录）。不要塞「本文档由 AI 生成」这类废话。

## 注意

- 成本：N 是参与者数量，R 是讨论轮数；N·(R+1) 是参与者的作答任务数（含 1 次最终确认），不是底层模型 API 请求数，也不是主 agent 的回合数。复用子 agent 不增加讨论轮数或作答任务数；相比 `workflow` 脚本协调，主 agent 需要逐轮收集回答、分发消息，通常增加协调步骤，但多份通知可能一起处理，额外回合数没有固定公式。参与者的会话上下文也会按轮累积。开跑前说明作答任务数和协调方式；草稿、终稿由主 agent 自己完成，长文档分批送审会额外增加确认任务。
- 讨论是「先独立、后互评」；不要在第 1 轮把别人的答案漏给参与者。
- **第 2 轮起不要重新开子 agent**：发给上一轮那批（DSH 用 `send_message`）。宿主没有续聊能力就走 API 引擎，别用「新 agent + 贴旧文本」假装有记忆。
- 不要把用户的问题改窄了再分发；改写了就说明。
- 装到别的宿主上按 `references/hosts.md` 注册 `/discuss`；没有原生 fan-out 就老实走 API 引擎，别调用不存在的工具。
