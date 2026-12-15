# DSH 原生引擎

只在宿主是 DeepSeek Harness（有 `subagent` + `send_message`，退一步至少有 `workflow`）时读这个文件。DSH 用宿主自己的模型路由，不需要 `providers` 里的 baseURL 和 API key。

## 前置：路由授权

DSH 里子 agent 能用哪些模型，由会话的「子 agent 模型白名单」决定，不是配置里写什么就能跑什么：

1. `list_subagent_models`（不带参数）→ 已授权的 provider。
2. 对上一步返回的**每一个 provider** 调 `list_subagent_models(provider)` → 该 provider 下已授权的模型。全部查询结束后再按 `(provider ID, model ID)` 去重并与参战清单求交集；只查第一家不能推出总共只有 1 位。查询失败或未查询的组标未知，不算未授权。

清单里的 provider 名要按精确 ID 优先、其次完整显示名解析；仅在授权清单完整查询成功且无匹配时，才判定未授权。引导用户去 **Plugins → Subagent → Model selection** 勾选所缺路由。至少 2 位参战者已核实本会话授权才能开讨论。白名单在会话创建时采样，修改 Host 授权后要新开对话；当前已授权的路由不必再授权或新开会话。

已授权只是允许尝试委派，不等于调用成功。show/config 不创建付费测试调用；未调用过时写「本会话已授权，实际调用未测试」。不要以 CLI show 的环境变量缺失或 config.providers 缺项否定原生路由，也不要通过扫描凭据文件来宣称能跑。凭据、网络、余额、端点错误在实际讨论失败时据实标注。完整检查协议见 SKILL.md 的 `/discuss show`。

## 铁律：整场讨论里，每位参与者只有一个 agent 实例

- DSH 的 `subagent` 工具：每次调用开一个**具名**子 agent，调用立刻返回 `started subagent <name>`；它的最终回答通过**完成通知**回来。子 agent 这一轮结束后**还能**用 `send_message` 唤醒它接着干——它的 Session 里留着前几轮自己的推理、别人的发言和自己的结论。这是 DSH 里唯一能保住跨轮记忆的机制。
- `workflow` 不行：脚本里每次 `agent()` 都是一次全新的委派（新子 agent、没有句柄可续），工具只把最终 JSON 返回给你，连中间子 agent 的消息都看不到。用它跑 3 轮，等于第 2、3 轮给每位讨论者换了个失忆的新人——正是这个 skill 最初踩的坑。
- `subagent_fork` 也不行：fork 会带上**你**（主 agent）的完整对话，别人第 1 轮的答案全在里面，第 1 轮的独立性当场破功。

所以 DSH 的正确路由是：`subagent` 开人 + `send_message` 续聊；`workflow` 只在「一次跑完、不打算续聊」时用（见引擎 B）。

## 引擎 A：持久参与者（首选）

### A1 先给每位讨论者起一个固定的名字

`subagent` 的 `name` 规则：1–32 个字符，只允许小写字母、数字、连字符，必须以字母开头，不能叫 `lead`，同一父 agent 下不能重名。所以：

- 取模型 id，转小写，`.` `_` `+` 等非字母数字一律换成 `-`，合并连续的 `-`，去掉首尾的 `-`；
- 前面加 `p-` 保证以字母开头，总长截到 32；
- 撞名（同一个模型配在两个 provider 下）追加 `-2`、`-3`。

例：`deepseek-v4.1-flash-economy` → `p-deepseek-v4-1-flash-economy`；`MiniMax-M3.1-Flash` → `p-minimax-m3-1-flash`；重名的第二个 → `p-minimax-m3-1-flash-2`。

这个名字同时当讨论者的 `label` 用，省掉一层映射。把它连同 `provider`/`model` 写进状态文件（A6），后面每轮都靠它找回人。

### A2 第 1 轮：一条消息里并行开 N 个

在**同一条** assistant 消息里发 N 个 `subagent` 调用，每个带 `name`、`description`、`prompt`、`provider`、`model`（`cwd` 可选）。不要一个人一个人地开——第 1 轮必须同时开跑。

每个提示词：

```text
你是圆桌讨论的参与者「<name>」，使用的模型是 <model>。
讨论的问题：
<用户原话，不要改窄>

这是第 1 轮，请独立作答：先给结论，再给关键理由或证据，并写明你不确定的地方。不要假设别人会说什么。
不超过 <cap> 字；用与问题相同的语言作答。
把回答直接写完作为你的最终输出，不要中途用 send_message 给我发消息。
```

`artifact` 模式把中间一段换成：`这是第 1 轮，请按下面的结构作答：1) 交付物的章节大纲（一行一个章节名，含每章要回答的问题）2) 关键决策（3–6 条）：每条写你的选择 + 理由 + 代价 3) 你认为最容易翻车的两点。不要写正文，不要写客套话。`

若 `config.research.enabled` 为真，先按 SKILL.md「讨论前检索（research）」生成共享资料包，并把 `last-research.md` 的编号资料块放在「讨论的问题」之后、第 1 轮要求之前，**所有参与者收到完全同一份**。第 1 轮必须带；后续轮次无需重复整份资料（子 agent 的上下文里仍然有）。

### A3 第 2…R 轮：一条消息里并行 `send_message`

**先按上一轮结果确定实例，再并行分发**：对每个固定 label，只有上一轮成功返回并被采纳有效回答的实例才允许续用；包括成功恢复的分叉/替补，`send_message` 的 agent 参数取状态里的 `activeAgent`，不能始终使用 A1 初始名字。上一轮最终缺失的参与者，淘汰该轮失败实例（不删除历史），必须用 `subagent` 新建同 provider/model 实例参加新一轮，不复用失败实例，也不回退到更早成功过的旧实例。新实例按 A7 的可见历史恢复方式交接，上一轮缺失明确标注，不能补造答案。

在**同一条** assistant 消息里并行发送成功者的 `send_message` 和缺失者的 `subagent`。发完就结束本回合——完成通知会把你唤醒。轮首重建属于新一轮初始化，**不占用本轮失败恢复的替换名额**。创建前单独记录 `roundStartRebuildAttempts:1`、`reason:previous-round-missing`，并初始化本轮 `continueAttempts:0`、`replacementAttempts:0`；轮首初始化仅尝试一次，不循环创建。该轮首实例如失败，仍可向它最多两次发送「继续」，再使用本轮一次分叉/同模型重建名额。若轮首创建本身失败、没有可续聊实例，记录继续无法执行后，仍可使用本轮一次恢复替换名额；该恢复失败才标记本轮缺失。不能把本轮恢复中新建的替补再次算作轮首初始化来重置预算。

发给每个人的内容 = **其他人**上一轮的发言 + 本轮要求。他自己上一轮说了什么、为什么那么说，都在他的上下文里，**不要再整段贴回去**（贴回去只会让他复读）；但也别只发结论不标名字，点名时对不上号。

```text
第 <r> 轮。下面是其他人上一轮的发言（这份里没有你自己那条——你自己上一轮的发言和推理都在你的上下文里）。

<block：### 参与者名（模型）\n发言 …，只列别人>

现在进入第 <r> 轮：先指出别人错在哪、漏了什么（可以点名），再修正或坚持自己的观点，最后给出你更新后的结论。聚焦增量与分歧，不要整段复述原文。
不超过 <cap> 字；用与问题相同的语言作答。把回答直接写完作为最终输出。
```

`artifact` 模式把本轮要求换成：`现在进入第 <r> 轮：只就分歧点交锋——逐条列出你反对的决策、你的替代方案和理由；同意的不要复述。最后给出你要求保留 / 要求改动的清单。`

### A4 确认轮：草稿发给同一批人

轮次跑完你自己落笔草稿（`artifact` 模式先把完整交付物写进 `<artifactDir>/<slug>.md`），再用 `send_message` 发给**同一批**子 agent（发不到就说明它已经失忆，结论里要标注）。提示词除了草稿，必须加一句：

```text
你在前几轮的观点和推理都在你的上下文里，请对照你自己的立场检查这份草稿，不要只看它写得好不好。
```

`text` 模式：

```text
主 agent 已把全场讨论整理成下面这版结论草稿：
<<<
<draft>
>>>

请做最终确认：这版结论是否吸纳了你的观点？有没有事实错误、过度概括、或把关键分歧抹平了？只指出真正会改变结论的问题，不要挑措辞。
只输出一个 JSON 对象，不要代码块、不要额外文字：
{"verdict":"accept" 或 "revise","blocking_issues":["最多 3 条必须改的"],"suggested_fix":"一句话怎么改","one_line":"一句话理由"}
```

`artifact` 模式检查项换成：`1) 完整性：该有的章节/条目有没有缺 2) 可执行性：任务、验收标准、预算、排期能不能落地 3) 内部一致性：前后矛盾、术语/口径不一致 4) 事实与技术风险：有没有站不住的假设 5) 被抹平的关键分歧`，`suggested_fix` 要求按章节说怎么改。

拿到评价后**只修一次**：采纳有论据的意见，驳回的写清理由。`artifact` 模式把终稿写回文件并在末尾加「附录：确认与修正」；`text` 模式在对话里给修正后的结论。不要为了讨好所有人反复循环。

### A5 收回答：靠通知，不靠轮询

- `subagent` / `send_message` 的调用结果只是一句「已受理」，真正的回答在**完成通知**里。极少数情况下子 agent 会先给你发一条消息再结束——两种都算这一轮的同一份回答，别重复计数。
- 收满本轮 N 份再进下一轮；**不要 sleep、不要空转、不要反复 `list_agents` 轮询**。没被唤醒就把这一回合结束掉，通知会把你叫起来。
- 个别参与者收到明确失败通知时，先按 A7 有界恢复；仅暂时没回来不能当失败重发。恢复耗尽或确认无法取得本轮结果后标记缺失、照常推进，最后在结论/文件里写清，不能默认他同意了。
- `wait_agent` 只在「发完发现迟迟没人唤醒」时兜底；拿它当轮询会白烧回合。

### A6 状态文件：把名字和发言存下来

路径 `<配置目录>/last-session.json`（配置目录见 SKILL.md 的查找顺序）。每轮结束写一次。主 agent 上下文被压缩、会话断了重开时从这里恢复——同一会话里 `send_message` 用名字还能找到人。

```json
{
  "question": "...",
  "mode": "text",
  "rounds": 3,
  "round": 1,
  "participants": [
    {"name": "p-deepseek-v4-1-flash-economy", "label": "deepseek-v4.1-flash-economy",
     "provider": "arkcli-agent-plan", "model": "deepseek-v4.1-flash-economy"},
    {"name": "p-minimax-m3-1-flash", "label": "MiniMax-M3.1-Flash",
     "provider": "minimax-cn", "model": "MiniMax-M3.1-Flash"}
  ],
  "answers": [
    {"round": 1, "label": "deepseek-v4.1-flash-economy", "text": "..."}
  ]
}
```

会话彻底重开（新 Session）时，旧子 agent 不在同一棵 subagent 树里，名字找不回来——只能重跑，别假装续上了。

### A7 有人掉线怎么办：两次继续，再一次分叉或同模型重建

适用于讨论轮和最终确认阶段。每个 `(参与者 label, 逻辑轮次/确认批次)` 单独计数；原始执行失败后最多 2 次原实例继续 + 1 次替换恢复。替换优先指定源分叉；不支持时同模型重建，二者共用一次名额，不是各一次。改 agent 名或换实例不重置预算，不无限重试。

1. **确认失败后才恢复**：以运行失败通知、不可继续的工具错误或明确失败结果为准。`running`、`inactive`、暂时无回复、send_message 已受理，都不等于本轮失败或成功。原执行仍在进行时不能重复唤醒/分叉；先处理其他参与者，不忙轮询。
2. **第一次继续**：记录尝试计数后，向该参与者当前实例调用 `send_message({agent: <当前实例名>, message: "继续"})`。原任务及本轮提示仍在它的上下文中，不补入未到该轮时点的其他人发言，尤其不泄露第 1 轮答案。等待这次完成通知；返回本轮有效答案就停止恢复。
3. **第二次继续**：仅当第一次继续明确失败时，再向同一个实例发送一次「继续」，等待结果。消息受理不是成功，第二次明确失败才进入下一步。已经不可寻址/不可续聊的实例可记录对应尝试无法执行，不要伪造两次已发送。
4. **一次指定源分叉**：两次继续均未恢复时，只有宿主提供**已验证、可指定源 agent/session** 的分叉接口，且源为这个失败参与者时，才执行一次。保留原 provider/model、本轮任务、源实例在本轮时点的历史与立场；不要混入主 agent/其他参与者的新上下文。分叉后发送「继续」属于这一次分叉恢复，不再给该失败逻辑轮重新分配两次继续或递归分叉预算。分叉恢复成功后，后续轮次改向新实例续聊，label 不变。
5. **当前 DSH 工具限制**：`subagent_fork` 分叉的是调用者，本身没有 `source_agent` / `session_id` 参数。主 agent 直接调用它不能分叉失败的子 agent，禁止臆造参数、内部 RPC、复制内部会话文件，或把主 agent 分叉/新建 subagent + 粘贴文本称为「保留记忆的分叉」。缺少受支持指定源接口时记录 `fork-unavailable`；不得声称已完成分叉。仅以已有子 agent 工具为条件也不能假定损坏的源还能执行自分叉。
6. **不支持分叉时同模型重建**：只有指定源分叉不可用且本轮替换名额尚未使用时，调用 `subagent` 新建一个具名替补，显式使用参与者快照中的同一 provider/model（不要只匹配 model 名或换成默认路由），保留原 label，使用唯一的新 agent 名。创建前先将本轮 `replacementAttempts` 置为 1；创建失败也消耗这一次名额。提示词必须注明「这是新实例，不保留原实例内部记忆，以下只是可见历史恢复」，包含用户原问题、模式/字数限制、该参与者此前各轮发言、它按协议已收到的其他人发言，以及原本本轮任务；确认阶段包含同一送审草稿。第 1 轮不得附上其他参与者答案。只补充已授权可见的历史，不编造隐藏推理。替补的这一轮执行即唯一的重建恢复，失败后不再给它两次继续、不再分叉或新建；成功后后续轮次续聊此替补。分叉已经尝试但失败时，不再另建替补。
7. **恢复耗尽后继续**：替换失败或仍无有效回答时，标注本轮/确认缺失并推进其余讨论，不把失败或缺失当 accept。下一轮必须按 A3 检查：上一轮有有效回答则续用返回该答案的实例；上一轮最终缺失则淘汰失败实例，轮首同 provider/model 重建一次（独立初始化，不占新一轮恢复替换名额），不能仅因为旧实例又变得可续聊就复用。不同逻辑轮的继续预算独立；同一失败轮在主 agent 恢复/压缩后不能重置预算。最后讨论轮进入最终确认阶段时也遵守此实例选择规则；确认批次间同理。

**状态与去重**：每次恢复尝试前后更新 A6 状态文件，而不只在轮末保存。至少记录 `label`、`phase/round/batch`、`activeAgent`、`lastSuccessfulRound`、`answerAgent`（每轮已采纳答案的实际实例名）、`retiredAgents`（不再分发任务的旧实例）、`roundStartRebuildAttempts`（0–1，独立初始化次数）、`continueAttempts`（0–2）、`forkAttempts`（0–1）、`replacementAttempts`（0–1，分叉与新建共用）、`replacementKind`（fork/rebuild）、`sourceAgent`、`replacementAgent`（如有）、错误摘要及 `pending/succeeded/failed/unavailable` 状态。跨上下文恢复先核对未完成尝试，不能重复发送。一个逻辑回答只入账一次；原实例迟到的结果不能覆盖已采纳的分叉回答，也不能重复计票。分叉后不要再向旧实例分发后续轮次。

**报告与费用**：说明哪位在哪一轮经历几次继续、是否分叉或同模型重建、是否恢复或缺失；重建时明确记忆不连续。成功的恢复补齐原逻辑任务，不增加讨论轮数/参与者票数，但最多增加 3 次恢复执行（2 次继续 + 1 次替换，原始执行或轮首初始化在外）；若上一轮缺失，轮首还会单独尝试 1 次新建初始化，不扣恢复预算，须另记调用与费用；实际费用与上下文消耗增加。若分叉接口将创建与继续分为多个工具调用，分别记工具调用，但仍算一次分叉恢复尝试。用户明确取消、要求停止或权限拒绝时立即遵守，不用恢复机制绕过；明确需登录/补凭据/充值等人工处理时也应报告原因，不重复付费探测。

## 引擎 B：`workflow` 单跑（无记忆，降级方案）

什么时候用：只跑 1 轮；或只想要「每个模型各开一版、我自己汇总」；或必须把主 agent 的回合数压到最低（一次工具调用跑完全部轮次，中间没有回合）。

代价：脚本里每个 `agent()` 都是全新子 agent，没有记忆，也看不到自己上一轮的推理。所以第 2 轮起必须把**该参与者自己的上一轮原话**一起回灌，并明说「你没有记忆」。它省回合，但不省「失忆」这件事。

`args` 形如 `{ question, rounds, mode, participants: [{ label, provider, model }] }`；`meta.phases` 的标题必须和脚本里 `phase()` 的字符串完全一致。

```js
const { question, rounds, participants, mode } = args;
const artifact = mode === 'artifact';
const cap = artifact ? 800 : 300;

const block = (answers) => answers.map((a) => `### ${a.label}（${a.model}）\n${a.text}`).join('\n\n');
const history = [];
const own = participants.map(() => '');   // 每人自己的历史原话，用来补偿「没有记忆」

for (let r = 1; r <= rounds; r++) {
  const title = `第 ${r} 轮`;
  phase(title);
  const prior = history.length ? block(history[history.length - 1].answers) : '';

  const prompt = (p, i) => {
    const lines = [
      `你是圆桌讨论的参与者「${p.label}」，使用的模型是 ${p.model}。`,
      artifact ? `本次要交付的东西（用户的原始要求）：\n${question}` : `讨论的问题：\n${question}`,
    ];
    if (own[i]) {
      lines.push(`\n注意：你没有跨轮记忆。下面是你自己之前说过的话，以之为你的立场继续，不要无理由推翻：\n${own[i]}`);
    }
    if (prior) {
      lines.push(artifact
        ? `\n各方上一轮的观点如下：\n${prior}\n\n现在进入第 ${r} 轮：只就分歧点交锋——逐条列出你反对的决策、你的替代方案和理由；同意的不要复述。最后给出你要求保留 / 要求改动的清单。`
        : `\n各方上一轮发言如下：\n${prior}\n\n现在进入第 ${r} 轮：先指出别人错在哪、漏了什么（可以点名），再修正或坚持自己的观点，最后给出你更新后的结论。聚焦增量与分歧，不要整段复述原文。`);
    } else {
      lines.push(artifact
        ? `\n这是第 1 轮，请按下面的结构作答：\n1. 交付物的章节大纲（一行一个章节名，含每章要回答的问题）\n2. 关键决策（3–6 条）：每条写你的选择 + 理由 + 代价\n3. 你认为最容易翻车的两点\n不要写正文，不要写客套话，不要假设别人会说什么。`
        : `\n这是第 1 轮，请独立作答：先给结论，再给关键理由或证据，并写明你不确定的地方。不要假设别人会说什么。`);
    }
    lines.push(`\n不超过 ${cap} 字；用与问题相同的语言作答。`);
    return lines.join('\n');
  };

  const answers = await parallel(
    participants.map((p, i) => () =>
      agent(prompt(p, i), { label: `${p.label} · R${r}`, phase: title, provider: p.provider, model: p.model }),
    ),
  );

  history.push({
    round: r,
    answers: answers.map((text, i) => ({
      label: participants[i].label,
      provider: participants[i].provider,
      model: participants[i].model,
      text: text || '（本轮该参与者无输出）',
    })),
  });
  participants.forEach((p, i) => {
    const said = history[history.length - 1].answers[i].text;
    own[i] = (own[i] ? own[i] + '\n\n' : '') + `第 ${r} 轮你说：\n${said}`;
  });
}

return { question, mode, rounds, participants: participants.map((p) => `${p.label} / ${p.model}`), history };
```

按轮数生成 `meta.phases`，最后一相是确认轮；例如 3 轮：`[{ title: '第 1 轮' }, { title: '第 2 轮' }, { title: '第 3 轮' }, { title: '最终确认' }]`。

`agent()` 返回 `null` 表示该参与者这一轮失败，照常进下一轮，最后在结论里标注缺失。

确认轮是**第二次** `workflow` 调用，同样是新 agent——除了草稿，必须把该参与者自己的历轮原话重新贴上，否则它只能就文论文。`args` 里除了 `question`/`draft`/`participants`/`mode`，再加一个 `ownTexts`：按参与者顺序，把第一次调用 `history` 里属于他的 `第 k 轮你说：…` 拼成一串传进来。

```js
const { question, draft, participants, mode, ownTexts } = args;
const artifact = mode === 'artifact';

const prompt = (p, i) => {
  const lines = [
    `你是圆桌讨论的参与者「${p.label}」，使用的模型是 ${p.model}。`,
    artifact ? `用户的原始要求：\n${question}` : `讨论的问题：\n${question}`,
    `你没有跨轮记忆。你在讨论中说过的要点如下，以之为你的立场：\n${ownTexts[i]}`,
    `\n主 agent 已写出这版草稿：\n<<<\n${draft}\n>>>`,
  ];
  lines.push(artifact
    ? `\n请逐项检查，只报会改变交付物的问题：\n1) 完整性：该有的章节/条目有没有缺\n2) 可执行性：任务、验收标准、预算、排期能不能落地\n3) 内部一致性：前后矛盾、术语/口径不一致\n4) 事实与技术风险：有没有站不住的假设\n5) 被抹平的关键分歧`
    : `\n请做最终确认：这版结论是否吸纳了你的观点？有没有事实错误、过度概括、或把关键分歧抹平了？只指出真正会改变结论的问题，不要挑措辞。`);
  lines.push(`\n只输出一个 JSON 对象，不要代码块、不要额外文字：`,
    `{"verdict":"accept" 或 "revise","blocking_issues":["最多 3 条必须改的"],` +
      `"suggested_fix":"${artifact ? '按章节说怎么改' : '一句话怎么改'}","one_line":"一句话理由"}`);
  return lines.join('\n');
};

phase('最终确认');
const reviews = await parallel(
  participants.map((p, i) => () =>
    agent(prompt(p, i), { label: `${p.label} · 确认`, phase: '最终确认', provider: p.provider, model: p.model }),
  ),
);

return { question, mode, draft, reviews: reviews.map((text, i) => ({ label: participants[i].label, text: text || null })) };
```

`meta.phases` 只有一相：`[{ title: '最终确认' }]`。评价到手后同样只修一次。

## 引擎 C：便携 API 引擎

`scripts/discuss.py`：任何能跑 shell 的宿主都能用。HTTP 参与者每次调用都是无状态的 HTTP 请求，靠把上一轮全部发言写进 prompt 来「延续」；`kind: "cli"` 的参与者每轮起一次本地命令（`agy -p` / `claude -p`），用会话 id 续轮，同样没有真记忆。非 DSH 宿主、或要用配置里 API 直连的厂商时用它（命令见 SKILL.md）。DSH 能用原生路由就别用它。

## CLI 参与者（引擎 A 里混跑）

参战清单里出现 `config.providers.<id>.kind == "cli"` 的参与者（例如 `antigravity-cli`）时，它**不是 subagent**：DSH 子 agent 只能路由到本会话已授权的模型，硬开只会失败。做法：

1. 第 1 轮：同一回合里，DSH 参与者照 A2 开 `subagent`；CLI 参与者用 shell 并行跑它的命令，例如
   `agy -p "<该参与者的完整提示词>" --output-format json --model <model>`，
   从 stdout 的 JSON 取 `response`（即配置里的 `responseField`），记下 `conversation_id`。
2. 第 2…R 轮：`send_message` 仍发给同一批 subagent；CLI 侧带上 `--conversation <id>` 续轮，没有 id 就省略（当新会话）。
3. 每轮把 CLI 输出按 A3 的 `### 名字（模型）` 格式并入 `prior`，和其他人一样对全体可见；自己那条不要再贴回去。
4. 限时与失败：`agy` 默认无时限，建议 `--print-timeout 10m`；超时或非零退出按 A7 记该位本轮缺失，最多两次重试，不无限重发。
5. 提示词里写明「只回答，不要读写文件、不要跑命令」——CLI agent 默认带工具，不约束就容易去改代码。
6. Windows 上 `agy` 常不在当前 PATH（安装后才写进用户 PATH，老会话继承不到）：直接写绝对路径 `%LOCALAPPDATA%\agy\bin\agy.exe`，或让配置里的 `fallbackCommands` 兜底。

**不要**用 `workflow` 的 `agent()` 跑 CLI 参与者：`agent()` 的 `provider`/`model` 只能指向宿主授权路由。

## 常见坑

- 第 1 轮一个人一条消息地开 → 后面的人等太久；必须一条消息里 N 个 `subagent` 调用。
- 第 2 轮重新 `subagent` 开人 → 就是失忆 bug：新人不知道自己上一轮说过什么、为什么那么说。
- 把「上一轮全部发言」连同他自己那条一起发回去 → 复读机；只发别人的。
- 用 `subagent_fork` 当参与者 → 他看到你和用户的全部对话，第 1 轮就不独立了。
- 把没回来的参与者当「弃权/默认同意」→ 结论里必须显式标注缺失。
- 每轮把历轮原文全贴进 prompt → 上下文爆炸；持久参与者路线每轮只发上一轮，`workflow` 单跑只回灌自己的。
