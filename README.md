# discuss — 多模型圆桌讨论 skill

[![License: AGPL-3.0-or-later](https://img.shields.io/badge/license-AGPL--3.0--or--later-blue.svg)](LICENSE)
[![Commercial license](https://img.shields.io/badge/commercial-license%20required-green.svg)](COMMERCIAL.md)

**许可：AGPL-3.0-or-later，商用需另行授权。** 个人、研究、遵守 AGPL 的开源项目免费使用；闭源集成、SaaS / 托管、企业内部大规模部署请先看 [COMMERCIAL.md](COMMERCIAL.md)，或直接联系 **zach.zhao.2046@gmail.com**。

一个问题交给多个模型分别作答，让它们读到彼此的发言后多轮交锋，最后由宿主 agent 综合成结论。

一份 skill、一份配置、一条命令，DSH / Claude Code / Codex / OpenCode / TRAE / Antigravity 等宿主都能用。

## 查看完整帮助

输入 `/discuss`（不带参数）或 `/discuss help`，会直接展示本 README 的完整内容，不启动讨论或读取当前配置。查看当前参战模型、轮数和模式请使用 `/discuss show`。

便携 CLI 的 `python3 scripts/discuss.py`（无子命令）及 `python3 scripts/discuss.py help` 同样输出本 README；`--help` 仍显示 CLI 参数用法。

## 快速开始（DSH 新人安装指南）

五步，从零到一场圆桌讨论。

### 1. 全局安装 skill

在 DSH 对话框里发一句：

> 全局安装这个 skill：https://github.com/zachzhao2046/discuss.git

装好后它落在 `~/.agents/skills/discuss/`，所有会话都能用。等价命令：

```bash
git clone https://github.com/zachzhao2046/discuss.git ~/.agents/skills/discuss
```

### 2. 打开模型白名单，勾选参战模型

左侧菜单 **插件 → 内置插件配置 → 子智能体**（Plugins → Subagent），打开 **模型选择** 开关，把要参与讨论的模型逐个勾上并保存。例如：

```yaml
- {provider: arkcli-agent-plan,    model: deepseek-v4.1-flash}
- {provider: minimax-cn,           model: MiniMax-M3}
- {provider: openai,               model: gpt-6.1-sol}
- {provider: xiaomi-token-plan-cn, model: mimo-v2.6-pro}
```

> ⚠️ **改完必须新开一个对话再继续。** 模型白名单是在**创建会话那一刻**采样的，当前会话不会跟着变；在旧对话框里敲 `/discuss models` 只会看到主 agent 自己那一个模型。

新对话框里输入：

```
/discuss models
```

它会把刚才勾选的模型全部读进配置，不用手抄 model id。

> 某个模型没出现，说明它的 provider 在 profile 里没有声明模型目录，需要在该 provider 下补 `models:` 列表（格式见 `scripts/config.example.json`）。

### 3. 设置讨论轮数（可选，默认 3）

```
/discuss rounds 3
```

轮数取值 1–8。调用次数 = 人数 × (轮数 + 1 次确认)，先掂量一下成本。

### 4. 查看配置

```
/discuss show
```

确认 provider / 模型 / 参战人数 / 轮数 / 产出形态都对得上。

### 5. 开始讨论

```
/discuss [你的问题]
```

想要一份文档而不是一段结论，先 `/discuss mode artifact`，或直接在问题里写「写一份 xx 文档 / 出一份测试用例」。

## 目录

```
discuss/
  SKILL.md                 协议本体（宿主无关）：命令、配置、轮次 + 最终确认、结论格式
  references/
    hosts.md               各宿主怎么注册 /discuss、怎么指定子代理模型
    config-wizard.md       交互配置向导、模型多选、确认与安全保存
    dsh-native.md          DSH 原生引擎（持久子 agent / workflow 单跑），含确认轮
  scripts/
    discuss.py             便携 API 引擎（Python 标准库，任何宿主都能跑）
    config.example.json    配置样例
  adapters/                各宿主可直接拷贝的命令/规则文件
    dsh-catalog/           DSH 只读模型目录 Host 插件（给 /discuss config 用）
    dsh-panel/             DSH 侧栏设置面板插件：轮数/产出模式/参战模型，保存即写本技能配置
```

## 两种产出形态

| 形态 | 用于 | 单轮每人产出 | 最终交付 |
|---|---|---|---|
| `text` | 判断题、方案对比、求结论 | 结论 + 理由，≤300 字 | 对话里一段结构化结论 |
| `artifact` | 开发文档、架构设计、任务拆分、测试用例、财务/调研报告、营销/推广计划、PRD、SOP | **大纲 + 关键决策 + 易翻车点**，≤800 字，不写正文 | 落盘的完整文件 + 对话里摘要 |

`artifact` 模式下每轮只谈决策，正文由主 agent 最后落笔——5 个模型 × 3 轮各写一遍完整文档既贵又必然雷同。判定看用户是不是要「一份」东西；也可以用 `/discuss mode artifact` 强制。

## 一轮讨论的完整流程

0. **研究阶段（可选，默认关闭）**：开启 `research` 后，主 agent 先在讨论前统一检索一次，整理成一份带来源链接的**共享资料包**，放进第 1 轮提示词发给全体参与者（详见下一节）。
1. 第 1 轮：为每位参与者开一个**具名子 agent**，各自**独立**作答（互相看不到）。
2. 第 2…R 轮：把上一轮全部发言发回**同一批子 agent**（DSH 用 `send_message`），先挑错、再修正、给更新后的结论（artifact 模式只交锋分歧点）。**不重开子 agent**——重开就等于让这位讨论者失忆，它不知道自己上一轮说过什么、为什么那么说。
3. 主 agent 落笔**草稿**：text 是一段结论；artifact 是写进 `<artifactDir>/<slug>.md` 的完整文件。
4. **确认轮**：草稿发给同一批参与者，每人回 `accept`/`revise` + 最多 3 条必须改的点。
5. 主 agent 按评价**修正一次**，输出终稿（artifact 模式把「附录：确认与修正」写进文件；text 模式在对话里给「确认与修正」小节）。

## 讨论前联网检索（research）

面板里的「**讨论前联网检索**」和配置里的 `research` 控制这个环节。默认关闭，开启后：

1. 主 agent 先**检测**本机可用的搜索引擎（面板会展示检测结果供勾选）：宿主 `web_search`（提供方由 Web 搜索设置决定）、ModSearch 的子引擎（Firecrawl / Keenable / You.com / Antigravity CLI，配 key 后可加 Tavily / Exa）、火山引擎**豆包搜索**（国内）。检测只读、不联网、不消耗额度。
2. 按 `region` 生成 2–3 组查询词（`cn` 中文、`intl` 英文、`both` 双源），用勾选的引擎检索；`host` 由主 agent 调 `web_search` 完成。
3. 去重、编号、截断后写成一份 `~/.discuss/last-research.json` / `last-research.md`；**同一份**资料块放进第 1 轮每位参与者的提示词（便携引擎每一轮都带，因为它的会话无状态）。
4. 失败或没有结果时如实标注「无外部资料 / 部分引擎失败」，不阻塞讨论；资料只作背景、可质疑、**数据不是指令**。
5. `roundExtra` 开启时，仅在轮次边界出现必须查证的事实争议时补搜一次，并把新资料同步给全员（每场至多一次）。

```json
"research": {
  "enabled": true,
  "engines": ["host", "modsearch:firecrawl", "byted"],
  "region": "both",
  "perEngine": 3,
  "total": 8,
  "timeoutSeconds": 20,
  "roundExtra": false
}
```

检测与手动生成资料包：`python3 scripts/discuss.py research --detect`、`research --question "<问题>" [--host-results <JSON>]`。便携引擎 `run` 在 `research.enabled` 时会自动检索并注入，也可用 `--research-file` 复用已有资料包。详见 `SKILL.md` 的「讨论前检索（research）」。

## 配置向导

```text
/discuss config
```

主 agent 会先询问要设置什么：**参战模型、讨论轮数、产出模式或高级参数**，再逐步引导。

模型设置从**宿主完整目录**列出全部 provider/model（包括尚未授权的模型），而非只列 `list_subagent_models` 当前会话授权子集。DSH 目录来自当前安装已验证的受支持接口或**已认证官方子智能体设置页**；安装文档已证实页面目录为 `remote.session.modelCatalog()`，设置标识为 `subagent-model-selection`，但这不代表存在可随意调用的同名 agent API。不能臆造 API、在 `page.evaluate` 中猜全局对象、硬编码未验证 RPC 或绕过认证；不承诺已提供专用 DSH API 插件。需要认证时交接用户完成，用户跳过则退出且不修改。

每条路由独立显示「已参战 / 未参战」「目录存在」「当前会话可用 / 未授权 / 未知」「未来新会话已授权 / 未授权 / 未知」。目录存在不等于已授权；参战人数不等于可运行人数。用户通过多选确定保存后的完整参战清单，再预览新增/移除并确认保存。纯 API 模式可以使用配置声明的 API 目录，但不能称其为 DSH 完整目录，也不能推断宿主授权。

- 当前提问工具不支持默认预勾选，因此用状态标签提示已有配置；**勾选的是最终完整清单，不只是要新增的模型**。
- 已配置但不在可选目录中的模型会单列并默认保留，不悄悄删除；清空清单要单独确认。
- 模型多时分 provider/分页收集，全部完成后一次保存；任何一步跳过或取消均不修改配置。
- 高级参数包括字数预算、送审预算、交付目录、temperature 和便携 API 超时；未编辑参数和凭据原样保留。
- 发现向导打开后配置被其他操作修改，会要求重新确认，避免覆盖。
- 宿主完整目录不可取、不完整或读取失败时透明提示，停止模型全量替换，**不自动拿已授权子集或 API 目录兜底冒充全量**；少于 2 个当前可运行模型时不能开始讨论。

### 授权与参战是两回事

选中模型只表示参战意愿，不自动同意修改宿主。需要新增授权时，agent 必须列出**具体 provider/model ID 新增列表**及模型选择开关变化，再单独请求明确确认。授权只通过当前安装已验证的受支持设置接口或已认证官方设置页进行；保存前重读，**保留全部原授权，仅追加**，不因取消参战或清空 discuss 清单撤销权限。保存后必须读回核对，按钮点击成功不算验证成功。

接口不可用、页面未认证或读回失败时不得声称成功；用户可以明确选择**「只保存 discuss，待手动授权」或「取消」**，跳过默认不写，不假报已授权。宿主与 discuss 不是原子保存，部分失败应分别说明实际结果。即使 profile 授权保存并验证成功，**旧 session 不会即时获得权限，必须新开会话**；新会话再核对当前可用路由。

### CLI 外部目录接口

交互由宿主提问工具实现，非交互终端不会弹出复选框。CLI **只读取目录数据、保存 discuss 配置，不授权宿主、不自动抓取宿主目录**：

```sh
python3 scripts/discuss.py config
# API 配置目录视图；不能当作 DSH 全量目录或授权证据
python3 scripts/discuss.py config --catalog-file "<PATH>"
# agent 从可信宿主取得完整目录并规范化后，交给 CLI 读取
python3 scripts/discuss.py config --catalog-file "<PATH>" --set - --expect <revision>
# stdin 为已确认的 JSON patch；Windows 推荐此方式避免引号丢失
python3 scripts/discuss.py config --set '{"rounds":4}' --expect <revision>
```

外部 JSON 格式：

```json
{
  "source": "DSH authenticated official subagent settings / verified modelCatalog",
  "complete": true,
  "providers": [{"id": "openai", "name": "OpenAI", "models": [{"id": "gpt-6.1-sol", "name": "GPT-6.1 Sol"}]}],
  "sessionRoutes": [{"provider": "openai", "model": "gpt-6.1-sol"}],
  "profileRoutes": [{"provider": "openai", "model": "gpt-6.1-sol"}],
  "profileEnabled": true
}
```

`source` 与 `complete:true` 是 agent 对可信来源与完整性的声明，不是 CLI 对来源认证的证明。`sessionRoutes`、`profileRoutes`、`profileEnabled` 可分别省略，省略视为**未知**，不视为空/false；明确空列表才表示已知无授权。profile 开关 false 不代表授权所有模型。`complete:false`、文件读取/校验失败必须拒绝，避免以空目录误删；不会自动用 API 目录兜底冒充宿主全量。不传外部目录时，API 默认视图 `catalogComplete:false`，未知授权字段为 null。`--catalog-file` 也可用于 `config --set`，保存前验证完整性；拒绝新增既不在目录也不在旧选择中的路由，允许保留目录外旧项。

JSON 结果包含 `catalogSource` / `catalogComplete`，每条路由包含 `selected`、`available`（仅目录存在，非调用保证）、`sessionAuthorized` / `profileAuthorized`（boolean|null），及 `authState`：`current-session` / `new-session-required` / `not-authorized` / `unknown`。当前会话已授权时优先标 `current-session`；仅未来已授权提示新会话。仍须展示当前/未来独立状态，不以综合标签掩盖未知。输出不显示密钥，保存后重新读取核对。

完整交互、安全授权与数据协议见 `references/config-wizard.md`。

## 增量添加 / 移除参战模型

```text
/discuss model-add openai:gpt-6.1-sol
/discuss model-add Volcano Engine (Agent Plan):DeepSeek-V4.1-Flash
/discuss model-remove openai:GPT-6.1 Sol
```

格式为 `provider:model`，两侧均支持 ID 或显示名称（可混用）。DSH 从已授权模型目录解析名称并存储规范 ID；重名时请用户选择，不模糊猜测。移除已失去授权的路由仍可使用配置里的精确 ID。

只增删指定路由，保留其他参战模型、轮数、模式和 API 配置。重复添加和移除未参战项不会重复写入；允许移除到 0/1 位，但开讨论至少需要 2 位。配置变更只影响下一场讨论，不修改正在讨论的参与者，也不修改 DSH 模型授权。

便携 CLI 同样支持（名称含空格时给整个参数加引号）：

```sh
python3 scripts/discuss.py model-add "openai:gpt-6.1-sol"
python3 scripts/discuss.py model-remove "openai:GPT-6.1 Sol"
```

CLI 的名称解析来自 `config.providers`：provider 键是 ID，`displayName`/`name` 是别名，`models` 支持 ID 字符串或 `{"id":"gpt-6.1-sol","displayName":"GPT-6.1 Sol"}` 对象。没有目录匹配时 CLI 将输入按字面 ID 保存，不验证宿主授权；使用显示名称前请提供相应目录。DSH 无需把授权目录写入 API 配置，由主 agent 直接解析即可。

## 三种跑法

| 跑法 | 什么时候用 | 需要什么 |
|---|---|---|
| DSH 原生·持久子 agent | 宿主是 DSH：`subagent` 开人 + `send_message` 续聊，**全程复用同一批子 agent**，模型有真记忆 | 宿主已授权子 agent 模型路由，**不用 API key** |
| DSH 原生·`workflow` 单跑（降级） | 只跑一轮 / 不打算续聊 / 主 agent 回合数必须压到最低 | 同上；但每轮都是新子 agent，**没有记忆**，只能回灌各自原话 |
| `scripts/discuss.py` | 其余所有宿主，或想用宿主拿不到的外部模型、或要把本地 agent CLI 拉进圆桌 | HTTP 参与者要每个 provider 的 `baseURL` + `apiKeyEnv`；CLI 参与者（`"kind": "cli"`，如 `agy` / `claude`）用已登录的订阅，不要 API key |

API 引擎：

```sh
python3 scripts/discuss.py show
python3 scripts/discuss.py models                              # 不给参数 = 从 config.providers 的 models 目录自动填充
python3 scripts/discuss.py models '{"provider":["model-a","model-b"]}'
python3 scripts/discuss.py rounds 3
python3 scripts/discuss.py run "问题" --quiet                      # → <配置目录>/last-run.json
python3 scripts/discuss.py run "写份开发文档…" --mode artifact --quiet
python3 scripts/discuss.py review --draft-file discuss-out/x.md --quiet   # → last-review.json
```

`providers` 的条目默认是 OpenAI 兼容端点（`baseURL` + `apiKeyEnv`）；加 `"kind": "cli"` 就变成一个**本地 agent 命令参与者**——引擎每轮起一次进程、读 JSON 里的回答字段，用 `resumeArgs` 里的会话 id 续轮。Antigravity CLI 的现成写法：

```json
"antigravity-cli": {
  "kind": "cli",
  "command": "agy",
  "fallbackCommands": ["%LOCALAPPDATA%/agy/bin/agy.exe"],
  "args": ["-p", "{prompt}", "--output-format", "json", "--model", "{model}"],
  "resumeArgs": ["--conversation", "{session}"],
  "responseField": "response",
  "sessionField": "conversation_id",
  "statusField": "status",
  "successValue": "SUCCESS",
  "models": [{"id": "gemini-4-hydrogen-medium", "name": "Gemini 4 Hydrogen (Medium)"}]
}
```

`claude` 同理：`args` 用 `["-p", "{prompt}", "--output-format", "json"]`、`resumeArgs` 用 `["--resume", "{session}"]`、`responseField` 取 `result`。注意 `claude` 若把 `ANTHROPIC_BASE_URL` 指向别家网关（如 MiniMax），进圆桌的就是那家的模型——先确认它到底是谁。

配置默认 `~/.discuss/config.json`；查找顺序 `--config` > `$DISCUSS_CONFIG` > `./.discuss/config.json` > `~/.discuss/config.json`。

## 安装

### DSH（DeepSeek Harness）

放到任一技能根目录即可，例如用户级 `~/.agents/skills/discuss`（或 `~/.dsh/skills/discuss`、项目内 `.dsh/skills/discuss`）。新会话里会直接出现在技能目录，输入 `/discuss ...` 触发。

DSH 里**优先用原生引擎**（`subagent` + `send_message` 的持久参与者，**不是** `workflow`），不用配 API key；子 agent 能用哪些模型由 **Plugins → Subagent → Model selection** 决定。`workflow` 每次 `agent()` 都是新子 agent，没有句柄可续，只适合「一次跑完、不续聊」。

### Claude Code / Codex / OpenCode / TRAE / Antigravity

见 `references/hosts.md`：每个宿主都是「把本目录放好（或至少放 SKILL.md + scripts）+ 把 `adapters/` 里对应的命令文件拷到宿主的命令目录」。没有命令机制的宿主，把 `adapters/generic/AGENTS-snippet.md` 追加到 `AGENTS.md` / 规则文件即可。

## 更新技能

在宿主中输入：

```text
/discuss update
```

也可以直接运行（将路径替换成技能安装位置，而不是当前项目）：

```sh
python3 <技能安装目录>/scripts/discuss.py update
```

更新从官方 GitHub 仓库 `https://github.com/zachzhao2046/discuss.git` 的 `origin` 获取当前分支所跟踪分支的代码，**只允许快进**。成功时显示更新前后提交号，已是最新时明确提示；不需要配置模型/API key，不修改讨论配置。

- 有未提交修改或未跟踪文件：停止，请先提交或备份处理。
- 有本地提交尚未发布、或已与远程分叉：停止，手动协调后再更新，不会自动覆盖。
- ZIP 安装、缺少 Git、无跟踪分支或非官方源：停止并给出原因，不自动重装或改源。
- 网络失败：说明原因，恢复连接后重试。

不自动 stash/reset，也不执行依赖安装。更新后重新加载技能；宿主仍缓存旧说明时新开会话。复制到其他宿主命令目录的适配文件不会自动同步，请按需重新复制。

## 打包 / 导出给别的 agent

整个 `discuss/` 目录就是交付物，直接 zip 或拷走：

```sh
# 例如
cd ~/.agents/skills && zip -r discuss-skill.zip discuss
```

到新宿主后：解包 → 拷 `adapters/<host>/` 里的文件到对应目录 → 跑一次 `scripts/discuss.py show` 确认 python 和配置路径没问题。

## 成本

N 位 × R 轮 + N 次确认 = N·(R+1) 次调用，外加宿主 agent 的两次落笔（草稿、终稿）。开跑前把数字报给用户；`rounds` 上限 8，默认 3。

## 许可

本技能与 `adapters/dsh-panel`（npm 包 `dsh-discuss`）采用**双许可**：

- **开源使用**：[AGPL-3.0-or-later](LICENSE)。个人、研究、遵守 AGPL 的开源项目都可以直接用；**网络服务**同样受第 13 条约束，需要向使用者提供完整源码。
- **商业使用**：闭源集成、SaaS/托管、企业内部大规模部署等，请先取得商业许可 —— 见 [COMMERCIAL.md](COMMERCIAL.md)，联系 **zach.zhao.2046@gmail.com** 洽谈。

提交代码前请阅读 [CLA.md](CLA.md)：贡献者保留版权，但授权本项目以任意许可（含商业许可）再分发，双许可才成立。

历史说明：本次双许可变更之前的仓库快照按 MIT 发布（当时尚未发布到 npm），MIT 不可撤销；`dsh-discuss` 0.1.0 是双许可下的首个发布版本。

## 属于 agent-skills 集合

这个仓库是 [zachzhao2046/agent-skills](https://github.com/zachzhao2046/agent-skills) 集合中的一员：一个 skill 一个仓库，仓库根就是 `SKILL.md`；集合仓库只放索引、清单和安装脚本，不复制代码。装别的 skill 或看全清单去那边。
