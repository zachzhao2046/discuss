---
description: 多模型圆桌讨论：models / rounds / show / 问题
---

按 `discuss` 技能处理这次调用，参数是：

$ARGUMENTS

规则：

1. 先读 `.opencode/skills/discuss/SKILL.md`（全局装在 `~/.config/opencode/skills/discuss/` 就用那个路径），严格照它的命令语法和流程执行；参数为空时执行 `show`。
2. 当前配置：

   !`python3 scripts/discuss.py show`

3. 开讨论：

   !`python3 .opencode/skills/discuss/scripts/discuss.py run "$ARGUMENTS" --quiet`

   脚本最后一行是 `RESULT_FILE: <路径>`，读那个 JSON 再按 SKILL.md 的结论格式输出。（技能装在全局 `~/.config/opencode/skills/discuss/` 就换成那个绝对路径。）
4. 跨厂商模型走这个 Python 引擎；OpenCode 的 `agent.<name>.model` 只能在同一 provider 的档位里选。
