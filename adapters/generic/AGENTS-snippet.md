# 通用兜底（没有技能/命令机制的宿主）

追加到 `AGENTS.md`（或 `CLAUDE.md`、`.trae/rules/`、`.agents/rules/`）即可。

```markdown
## /discuss 多模型圆桌讨论

当用户输入以 `/discuss` 开头时，按下面的规则处理（参数 = 用户原句里 `/discuss` 之后的文本）：

1. 读 `./discuss/SKILL.md`（装了别处就换成实际路径），严格照它的命令语法和流程执行；没有参数时执行 `show`。
2. 参数恰为 `update` 时只执行 `python3 "<技能实际安装目录>/scripts/discuss.py" update`，报告结果后停止，不当成讨论问题；不要对当前项目执行更新。其他配置命令也先按 SKILL.md 分流。
   讨论用本目录下的脚本跑：

   ```sh
   python3 <discuss 目录>/scripts/discuss.py run "<参数>" --quiet
   ```

   脚本最后一行是 `RESULT_FILE: <路径>`，读那个 JSON，再按 SKILL.md 的结论格式输出。
3. 配置在 `~/.discuss/config.json`（或 `./.discuss/config.json`），`/discuss models {...}`、`/discuss rounds 3` 都写这个文件。
4. 跨厂商模型走这个 Python 引擎；不要指望宿主的子 agent 能换 provider。
```

## 让命令看起来像 `/discuss`

宿主如果支持自定义命令目录（见 `references/hosts.md`），优先用那里的命令文件；不支持就上面这段规则文本——用户照样能打 `/discuss ...`，agent 会按规则解析。
