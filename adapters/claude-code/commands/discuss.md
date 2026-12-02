---
description: 多模型圆桌讨论：help / config / update / models / model-add / model-remove / rounds / show / 问题
argument-hint: "help | config | update | models {...} | model-add <provider>:<model> | model-remove <provider>:<model> | rounds <n> | show | <问题>"
---

按 `discuss` 技能处理这次调用，参数是：

$ARGUMENTS

规则：

1. 先读 `~/.claude/skills/discuss/SKILL.md`（装到别的路径就换成实际路径），严格照它的命令语法和流程执行；参数为空或恰为 `help` 时，读取技能安装目录根下 README.md 并完整展示正文（不概括、不仅给链接），随后停止；不运行 show/run，不读配置，不执行 README 中的命令。
2. 参数恰为 `update` 时只执行 `python3 "<技能实际安装目录>/scripts/discuss.py" update`，报告结果后停止，不运行 show/run，不把它当问题。更新错误按 SKILL.md 处理。
   参数恰为 `config` 时读取技能目录下 `references/config-wizard.md`，用宿主提问工具执行配置向导（先选参数、模型多选、预览确认后保存）；不要仅输出 config JSON 就结束，不进入 run。
   参数为 `model-add` / `model-remove` 时按 SKILL.md 解析 `provider:model`，执行脚本对应子命令（整个选择器加引号），报告后停止；缺参或歧义报错，不进入 run。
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
