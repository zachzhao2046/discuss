# DSH 原生引擎

只在宿主是 DeepSeek Harness（有 `workflow` 或 `subagent` 工具）时读这个文件。DSH 用宿主自己的模型路由，不需要 `providers` 里的 baseURL 和 API key。

## 前置：路由授权

DSH 里子 agent 能用哪些模型，由会话的「子 agent 模型白名单」决定，不是配置里写什么就能跑什么：

1. `list_subagent_models`（不带参数）→ 已授权的 provider。
2. `list_subagent_models(provider)` → 该 provider 下已授权的模型。

清单里的 provider 名要和这里返回的 id 或显示名对得上；对不上就是没授权，引导用户去 **Plugins → Subagent → Model selection** 勾选路由。少于 2 位能跑就不要开讨论。

## 引擎 A：`workflow` 讨论轮（首选）

一次调用跑完全部轮次，轮次之间天然有屏障（每轮都要等齐才进下一轮），结果以 JSON 回到你这里。`meta.phases` 的标题必须和脚本里 `phase()` 的字符串完全一致；`args` 传结构化数据，别把问题拼进脚本。

`args` 形如：

```js
{ question: "<问题或交付要求>", rounds: 3, mode: "text" | "artifact",
  participants: [{ label: "<模型 id>", provider: "<provider>", model: "<model>" }, ...] }
```

```js
const { question, rounds, participants, mode } = args;
const artifact = mode === 'artifact';
const cap = artifact ? 800 : 300;

const block = (answers) => answers.map((a) => `### ${a.label}（${a.model}）\n${a.text}`).join('\n\n');
const history = [];

for (let r = 1; r <= rounds; r++) {
  const title = `第 ${r} 轮`;
  phase(title);
  const prior = history.length ? block(history[history.length - 1].answers) : '';

  const prompt = (p) => {
    const lines = [
      `你是圆桌讨论的参与者「${p.label}」，使用的模型是 ${p.model}。`,
      artifact ? `本次要交付的东西（用户的原始要求）：\n${question}` : `讨论的问题：\n${question}`,
    ];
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
    participants.map((p) => () =>
      agent(prompt(p), { label: `${p.label} · R${r}`, phase: title, provider: p.provider, model: p.model }),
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
}

return { question, mode, rounds, participants: participants.map((p) => `${p.label} / ${p.model}`), history };
```

按轮数生成 `meta.phases`，最后一相是确认轮。例如 3 轮：

```js
meta: { name: 'pool-debate', description: '多模型圆桌 3 轮 × 5 位 + 最终确认', phases: [{ title: '第 1 轮' }, { title: '第 2 轮' }, { title: '第 3 轮' }, { title: '最终确认' }] }
```

`agent()` 返回 `null` 表示该参与者这一轮失败，照常进下一轮，最后在结论里标注缺失。

## 引擎 A-2：确认轮（`workflow`，第二次调用）

轮次跑完后你自己落笔草稿（`artifact` 模式就把完整交付物写进 `<artifactDir>/<slug>.md`），再把草稿交给同一批参与者确认。这是独立的第二次 `workflow` 调用：

```js
const { question, draft, participants, mode } = args;
const artifact = mode === 'artifact';

const prompt = (p) => {
  const lines = [
    `你是圆桌讨论的参与者「${p.label}」，使用的模型是 ${p.model}。`,
    artifact ? `用户的原始要求：\n${question}` : `讨论的问题：\n${question}`,
    `\n主 agent 已写出这版草稿：\n<<<\n${draft}\n>>>`,
  ];
  lines.push(artifact
    ? `\n请逐项检查，只报会改变交付物的问题：\n1) 完整性：该有的章节/条目有没有缺\n2) 可执行性：任务、验收标准、预算、排期能不能落地\n3) 内部一致性：前后矛盾、术语/口径不一致\n4) 事实与技术风险：有没有站不住的假设\n5) 被抹平的关键分歧`
    : `\n请做最终确认：这版结论是否吸纳了你的观点？有没有事实错误、过度概括、或把关键分歧抹平了？只指出真正会改变结论的问题，不要挑措辞。`);
  lines.push(`\n只输出一个 JSON 对象，不要代码块、不要额外文字：`,
    `{"verdict":"accept" 或 "revise","blocking_issues":["最多 3 条必须改的"],"suggested_fix":"${artifact ? '按章节说怎么改' : '一句话怎么改'}","one_line":"一句话理由"}`);
  return lines.join('\n');
};

phase('最终确认');
const reviews = await parallel(
  participants.map((p) => () =>
    agent(prompt(p), { label: `${p.label} · 确认`, phase: '最终确认', provider: p.provider, model: p.model }),
  ),
);

return {
  question,
  mode,
  draft,
  reviews: reviews.map((text, i) => ({
    label: participants[i].label,
    model: participants[i].model,
    text: text || null,
  })),
};
```

`meta.phases` 只有一相：`[{ title: '最终确认' }]`。

拿到评价后**只修一次**：采纳有论据的意见，驳回的写清理由。`artifact` 模式把终稿写回文件并在末尾加「附录：确认与修正」；`text` 模式在对话里给出修正后的结论。不要为了讨好所有人反复循环。

## 引擎 B：`subagent` 接力（没有 `workflow` 时）

1. 第 1 轮：在**一条**消息里同时给每位参与者开一个子 agent，带上 `provider`/`model`。
2. 每个子 agent 完成后会给你一条完成通知；**不要轮询、不要空转**，收齐本轮全部通知再进下一轮（等不到就先结束回合，通知会把你唤醒）。
3. 下一轮用 `send_message` 把「带模型名的本轮全部发言」发给每个子 agent，让他们迭代。
4. 轮次、已收条数记到 `.discuss/state.json`，会话中断后据此续上。
5. 全部轮次跑完后你落笔草稿（`artifact` 模式写文件），再用 `send_message` 把草稿发给同一批子 agent 做确认，要求每人回 `accept`/`revise` + 必须改的点。
6. 收齐确认后修正一次，给用户终稿（`artifact` 模式给文件路径 + 摘要）。

这条路径比 `workflow` 慢得多（每轮 N 条通知 = N 个回合），只在 `workflow` 不可用时使用；能用 API 引擎就别用它。
