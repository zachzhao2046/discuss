# MiniMax Code 打包

MiniMax Code 的技能以**插件包**分发，运行时暴露成 `<plugin>:<skill>`，TUI 里用 `/skills` 检索。这个宿主没有用户级自定义斜杠命令文件，所以别指望 `/discuss` 直接可用——让 agent 读 SKILL.md 或走 `/skills`。

## 目录

```
my-discuss-plugin/
  plugin.json            # 插件元数据（按 MiniMax 插件提交文档填）
  skills/
    discuss/
      SKILL.md           # 直接拷本仓的 SKILL.md
      scripts/
        discuss.py       # 脚本放包内，SKILL.md 里用相对路径引用
```

要点：

- `SKILL.md` 的 `name` 必须和所在目录同名（`discuss`），`description` 非空，否则不会被识别。
- SKILL.md 里引用脚本用**包内相对路径**：`skills/discuss/scripts/discuss.py`。
- provider 用 `mcode provider add`（BYOK）全局配，模型名写成 `provider/model`；讨论清单里的 provider 名要和它对上。

来源：<https://agent.minimaxi.com/docs/code/agents/plugin-submission>
