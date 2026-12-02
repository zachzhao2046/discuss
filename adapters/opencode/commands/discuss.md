---
description: 多模型圆桌讨论：help / config / update / models / model-add / model-remove / rounds / show / 问题
---

按 `discuss` 技能处理这次调用，参数是：

$ARGUMENTS

规则：

1. 先读 `.opencode/skills/discuss/SKILL.md`（全局装在 `~/.config/opencode/skills/discuss/` 就用那个路径），严格照它的命令语法和流程执行；参数为空或恰为 `help` 时，读取技能安装目录根下 README.md 并完整展示正文（不概括、不仅给链接），随后停止；不运行 show/run，不读配置，不执行 README 中的命令。
2. 参数恰为 `update` 时只执行 `python3 "<技能实际安装目录>/scripts/discuss.py" update`，报告结果后停止，跳过下面的 show/run；不要把 update 当讨论问题。更新错误按 SKILL.md 处理。
   参数恰为 `config` 时读取技能目录下 `references/config-wizard.md`，用宿主提问工具执行配置向导（先选参数、模型多选、预览确认后保存）；不要仅输出 config JSON 就结束，不进入 run。
   参数为 `model-add` / `model-remove` 时按 SKILL.md 解析 `provider:model`，执行脚本对应子命令（整个选择器加引号），报告后停止；缺参或歧义报错，不进入 run。
   其他配置命令也先按 SKILL.md 分流。只有讨论问题才执行下面的讨论流程。
   当前配置：

   ```sh
   python3 .opencode/skills/discuss/scripts/discuss.py show
   ```

3. 开讨论：

   ```sh
   python3 .opencode/skills/discuss/scripts/discuss.py run "<用户的问题>" --quiet
   ```

   脚本最后一行是 `RESULT_FILE: <路径>`，读那个 JSON 再按 SKILL.md 的结论格式输出。（技能装在全局 `~/.config/opencode/skills/discuss/` 就换成那个绝对路径。）
4. 跨厂商模型走这个 Python 引擎；OpenCode 的 `agent.<name>.model` 只能在同一 provider 的档位里选。
