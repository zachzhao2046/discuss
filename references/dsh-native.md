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

### A3 第 2…R 轮：一条消息里并行 `send_message`

在**同一条** assistant 消息里发 N 个 `send_message`，`agent` 参数用 A1 的名字。发完就结束本回合——完成通知会把你唤醒。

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
- 个别参与者确实没回来（其余都回了、又等过一轮）：标记该位本轮缺失、照常推进，最后在结论/文件里写清，不能默认他同意了。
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

### A7 有人掉线怎么办

名字找不到 / `send_message` 报错（不可恢复）/ 子 agent 上下文撑爆 → 只能开一个替补。替补的提示词里把它前几轮的发言原文贴回去，并写明：

```text
你的实例在第 <k> 轮重建。以下是你在前几轮说过的话，以之为你的立场继续，不要推翻没有理由的结论。
<它前几轮的发言>
```

结论/交付物里标注「某位从第 k 轮起换了实例」。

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

`scripts/discuss.py`：任何能跑 shell 的宿主都能用，每次调用都是无状态的 HTTP 请求——它靠把上一轮全部发言写进 prompt 来「延续」，同样没有真记忆。非 DSH 宿主、或要用配置里 API 直连的厂商时用它（命令见 SKILL.md）。DSH 能用原生路由就别用它。

## 常见坑

- 第 1 轮一个人一条消息地开 → 后面的人等太久；必须一条消息里 N 个 `subagent` 调用。
- 第 2 轮重新 `subagent` 开人 → 就是失忆 bug：新人不知道自己上一轮说过什么、为什么那么说。
- 把「上一轮全部发言」连同他自己那条一起发回去 → 复读机；只发别人的。
- 用 `subagent_fork` 当参与者 → 他看到你和用户的全部对话，第 1 轮就不独立了。
- 把没回来的参与者当「弃权/默认同意」→ 结论里必须显式标注缺失。
- 每轮把历轮原文全贴进 prompt → 上下文爆炸；持久参与者路线每轮只发上一轮，`workflow` 单跑只回灌自己的。
