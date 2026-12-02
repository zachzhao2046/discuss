---
description: 多模型圆桌讨论：update / models / rounds / show / 问题
argument-hint: "update | models {...} | rounds <n> | show | <问题>"
---

按 `discuss` 技能处理这次调用，参数是：

$ARGUMENTS

规则：

1. 先读 `~/.claude/skills/discuss/SKILL.md`（装到别的路径就换成实际路径），严格照它的命令语法和流程执行；参数为空时执行 `show`。
2. 参数恰为 `update` 时只执行 `python3 "<技能实际安装目录>/scripts/discuss.py" update`，报告结果后停止，不运行 show/run，不把它当问题。更新错误按 SKILL.md 处理。
   要跑讨论就执行（技能正文里有完整参数）：

   ```sh
   python3 "$HOME/.claude/skills/discuss/scripts/discuss.py" show
   ```

   正式开跑用：

   ```sh
   python3 "$HOME/.claude/skills/discuss/scripts/discuss.py" run "<问题>" --quiet
   ```

   然后读它最后一行 `RESULT_FILE:` 指向的 JSON，再按 SKILL.md 的结论格式输出。
3. 跨厂商模型必须走这个 Python 引擎；Claude Code 的子 agent 只能换 sonnet/opus/haiku，换不了 provider。
