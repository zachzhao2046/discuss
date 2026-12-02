---
description: 多模型圆桌讨论：update / models / rounds / show / 问题
---

按 `discuss` 技能处理这次输入。TRAE 不会替换参数占位符，所以**从用户这句话里取 `/discuss` 之后的部分**当参数；没有参数就当 `show`。

规则：

1. 读 `.trae/skills/discuss/SKILL.md`（全局装在 `~/.trae/skills/discuss/` 就用那个路径），严格照它的命令语法和流程执行。
2. 参数恰为 `update` 时只执行 `python3 "<技能实际安装目录>/scripts/discuss.py" update`，报告结果后停止，不把它当讨论问题。更新错误按 SKILL.md 处理；不要更新当前项目。
   跑讨论：

   ```sh
   python3 .trae/skills/discuss/scripts/discuss.py run "<取到的参数>" --quiet
   ```

   读最后一行 `RESULT_FILE:` 指向的 JSON，再按 SKILL.md 的结论格式输出。（技能装在全局 `~/.trae/skills/discuss/` 就换成那个绝对路径。）
3. 跨厂商模型走这个 Python 引擎；TRAE 子 agent 只能选内置模型，换不了 provider。
