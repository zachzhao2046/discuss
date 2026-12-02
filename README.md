# discuss — 多模型圆桌讨论 skill

一个问题交给多个模型分别作答，让它们读到彼此的发言后多轮交锋，最后由宿主 agent 综合成结论。

一份 skill、一份配置、一条命令，DSH / Claude Code / Codex / OpenCode / TRAE / Antigravity 等宿主都能用。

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
    dsh-native.md          DSH 原生引擎（持久子 agent / workflow 单跑），含确认轮
  scripts/
    discuss.py             便携 API 引擎（Python 标准库，任何宿主都能跑）
    config.example.json    配置样例
  adapters/                各宿主可直接拷贝的命令/规则文件
```

## 两种产出形态

| 形态 | 用于 | 单轮每人产出 | 最终交付 |
|---|---|---|---|
| `text` | 判断题、方案对比、求结论 | 结论 + 理由，≤300 字 | 对话里一段结构化结论 |
| `artifact` | 开发文档、架构设计、任务拆分、测试用例、财务/调研报告、营销/推广计划、PRD、SOP | **大纲 + 关键决策 + 易翻车点**，≤800 字，不写正文 | 落盘的完整文件 + 对话里摘要 |

`artifact` 模式下每轮只谈决策，正文由主 agent 最后落笔——5 个模型 × 3 轮各写一遍完整文档既贵又必然雷同。判定看用户是不是要「一份」东西；也可以用 `/discuss mode artifact` 强制。

## 一轮讨论的完整流程

1. 第 1 轮：为每位参与者开一个**具名子 agent**，各自**独立**作答（互相看不到）。
2. 第 2…R 轮：把上一轮全部发言发回**同一批子 agent**（DSH 用 `send_message`），先挑错、再修正、给更新后的结论（artifact 模式只交锋分歧点）。**不重开子 agent**——重开就等于让这位讨论者失忆，它不知道自己上一轮说过什么、为什么那么说。
3. 主 agent 落笔**草稿**：text 是一段结论；artifact 是写进 `<artifactDir>/<slug>.md` 的完整文件。
4. **确认轮**：草稿发给同一批参与者，每人回 `accept`/`revise` + 最多 3 条必须改的点。
5. 主 agent 按评价**修正一次**，输出终稿（artifact 模式把「附录：确认与修正」写进文件；text 模式在对话里给「确认与修正」小节）。

## 三种跑法

| 跑法 | 什么时候用 | 需要什么 |
|---|---|---|
| DSH 原生·持久子 agent | 宿主是 DSH：`subagent` 开人 + `send_message` 续聊，**全程复用同一批子 agent**，模型有真记忆 | 宿主已授权子 agent 模型路由，**不用 API key** |
| DSH 原生·`workflow` 单跑（降级） | 只跑一轮 / 不打算续聊 / 主 agent 回合数必须压到最低 | 同上；但每轮都是新子 agent，**没有记忆**，只能回灌各自原话 |
| `scripts/discuss.py` | 其余所有宿主，或想用宿主拿不到的外部模型 | 配置里每个 provider 的 `baseURL` + `apiKeyEnv` |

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

## 属于 agent-skills 集合

这个仓库是 [zachzhao2046/agent-skills](https://github.com/zachzhao2046/agent-skills) 集合中的一员：一个 skill 一个仓库，仓库根就是 `SKILL.md`；集合仓库只放索引、清单和安装脚本，不复制代码。装别的 skill 或看全清单去那边。
