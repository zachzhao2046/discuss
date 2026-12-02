# `/discuss config` 配置向导

这是**由主 agent 驱动的交互向导**，不是一次讨论，也不需要创建子 agent。CLI `config` 只提供安全的 JSON 视图和校验保存接口，不会在非交互 shell 中等待 input()。本文件是向导的完整执行协议。

## 1. 读取并选择要配置的项目

1. 按 SKILL.md 配置查找顺序定位路径，记下绝对路径；本次向导始终使用该路径。配置不存在时仅当作空配置，**浏览、取消和跳过不创建文件**。
2. 用文件读取工具读现有配置，或执行 `python3 <skill>/scripts/discuss.py --config "<路径>" config`。JSON 返回 revision、当前/默认参数和目录数据；不返回 API key、headers 或其他凭据。不将完整配置或密钥贴进提问卡片。
3. 调 `ask_user_question`，单选「你想设置哪一项？」：
   - 参战模型（描述当前 N 位；勾选完整清单）
   - 讨论轮数（当前值，默认 3）
   - 产出模式（当前值，默认 auto）
   - 高级参数（字数、送审预算、交付目录、温度、超时）
   - 退出，不修改
4. 选择高级参数后再单选具体字段，不要一口气问完所有数值。无提问工具的宿主以编号菜单和用户回复替代，不能自行选择默认选项。
5. 空 selected 且没有 custom 是**跳过**，退出当前步骤且不写配置，不再追问同一个问题；不能解读为全不选、清空、接受默认值或同意保存。

## 2. 模型设置：宿主完整目录 + 独立状态 + 多选

### 获取目录与权限证据

#### 已实现的 DSH 实时目录工具（优先）

- 工具列表存在 `discuss_model_catalog` 时直接调用。它来自本技能 `adapters/dsh-catalog` Host bundle，逐一读取运行中 `ctx.llm.listProviders()`、`listModels(provider)`、`resolveModelInfo(provider, model)`，不按子 agent 白名单过滤、不读取凭据、不发起推理请求。模型目录元数据查询仍可能由 adapter 访问模型列表 API。
- 完整性门槛：必须 `complete:true`、`failures:[]`，并核对 `counts` 与实际 providers/models 数量。保留零模型 provider；某 provider 失败时出现的空 models 不是有效空目录。目录变化/超时/详情失败都不得做全量替换。这里的全量范围是**当前 Host 已注册 routes 广告的全部模型**，不是所有休眠的可配置厂商或供应商全球模型。
- 可将本次返回 JSON 用文件工具保存到临时目录文件，传给 `discuss.py config --catalog-file PATH`。`profileEnabled` / `profileRoutes` 来自支持的有效 Settings 投影；省略即未知。本会话的 `sessionRoutes` 仍须按 `/discuss show` 协议查询全部授权 provider 后另行补充，不能从该工具推断。
- 保存前再次调用并比较规范化 provider/model 路由、名称和权限（忽略 generatedAt 时间戳）；有变化重新预览确认。工具缺失时不假装可调用，先查插件激活状态；插件安装须获用户授权并通过 plugin_manager，不能为只读 show/config 自动修改 profile。安装说明见 `adapters/dsh-catalog/README.md`。已安装且已授权的读取不要求用户再次浏览器登录。

- **DSH 全量模型选择目录**必须来自当前安装已验证的受支持接口，或**已认证的官方子智能体设置页**。安装文档已证实页面目录使用 `remote.session.modelCatalog()`，模型选择设置为 `subagent-model-selection`；这些名称是已验证的页面能力/设置标识，**不意味着 agent 拥有同名工具或可直接调用的通用 API**。执行前应读取当前安装文档/检查真实可调用的官方接口；不能臆造 URL、RPC、配置写入方法或绕过认证，也不能在 `page.evaluate` 中猜测全局对象、硬编码未验证 RPC，或承诺已提供专用 DSH API 插件。需要用户认证时调用浏览器 handoff；用户跳过则退出，不修改设置或 discuss 配置。浏览器路线先检查页面及登录状态，在官方「插件 → 内置插件配置 → 子智能体 → 模型选择」页读取完整 provider/model 目录；有分页/折叠分组时全部读取并核对完整性。
- **能力存在与本次访问失败分开报告**：官方模型目录可以包含当前 Host 注册的全部 provider/model（不是所有厂商全球供应的模型）；当前 agent 能否取得它，还取决于工具、认证与连接。裸 Web URL 返回 `authentication required` 只证明该浏览器尚未认证；CLI 返回 desktop profile 由 Electron 管理，只证明这个 CLI 操作不支持该 profile。二者均不能推出「DSH 桌面版无法从外部访问设置页/无法取得完整目录」。应说明本次失败的具体入口，按受支持方式 handoff 用户打开应用提供的认证入口；用户跳过则停止，不找 token、复制内部会话或绕过认证。没有读到全量目录就明确说「本次未取得」，不要声称能力不存在。
- `list_subagent_models()` 及逐 provider 查询**仅用于核对当前会话授权路由**，不能作为全量选择目录；它不包含尚未授权或仅未来会话已授权的全部模型。必须遍历返回的**全部 provider** 才统计会话授权总数；漏查/失败的组是未知，不是未授权。具体核对协议见 SKILL.md 的 `/discuss show`。主 agent 当前模型、已保存参战清单、API 配置目录、静态依赖内置模型表也不能冒充宿主实时全量目录。
- **完整目录是全量替换的硬门槛**：无法核实完整性时，不得改用「10 条可核实路由」「已授权的几条」等自选子集继续 config 的全量多选/全选，即使加了限制说明或用户选了保存也不能跳过此门槛。保留原配置，提供返回、取消，或说明用户可另行明确使用 `/discuss models`（仅采用全部会话已授权路由）或增量命令；不得自动执行替代命令。
- 独立读取 profile 的模型选择开关与授权路由；只有受支持接口或已认证官方设置页的读回证据才能判断未来会话权限。读取失败或不完整时标为未知，不将未知当作未授权或已授权。
- **其他宿主**同样优先使用其受支持完整目录及权限接口。纯 API 引擎可明确使用 `config.providers` 声明的 API 目录（有 baseURL 的 provider，models 支持字符串 ID 或 `{id, displayName/name}`），但必须标注“配置声明的 API 目录”，不得称为 DSH/其他宿主完整目录，也不推断宿主授权、不联网探测模型、不展示 key。
- 任一 provider/页面批次读取失败、目录完整性未验证或 `complete:false`，都不当作空目录。透明说明具体限制，停止模型全量替换；不能自动回退 API 目录冒充全量。目录全空或无法取得时说明原因，原清单不动，提供返回或取消；完整目录只有 1 位时仍可在用户明确确认后配置，但提示至少 2 位才能讨论。权限操作不可用时另见第 3 节。

### 与已保存清单对照

1. 以 `(provider ID, model ID)` 为唯一键，不用模型显示名作键，不同 provider 下的同名模型是两条路由。
2. 根据完整目录解析旧配置的 provider 显示名与模型显示名（精确 ID 优先；大小写不敏感完整名称匹配；歧义停止并让用户澄清），形成当前已选集合。
3. 每条路由必须**独立**显示以下状态，不能用一个“可用”混在一起：
   - 参战状态：已参战 / 未参战（`selected`）；
   - 目录存在：存在 / 不存在（`available`，**不是可调用保证**）；
   - 当前会话：已授权可用 / 未授权 / 未知（`sessionAuthorized`）；
   - 未来新会话：profile 已授权且模型选择已启用 / 未授权或开关未启用 / 未知（`profileAuthorized`）；
   - 综合权限说明（`authState`）：区分当前会话可用、仅未来会话已授权、未授权、未知；保留以上独立字段，不让综合标签掩盖当前/未来差异。

   按 provider 分组，提问选项使用唯一编号加 ID，避免同名误选。例如：

   ```text
   01 · [已参战][目录存在][当前可用][未来已授权] openai:gpt-6.1-sol — GPT-6.1 Sol
   02 · [未参战][目录存在][当前未授权][未来已授权，须新会话] minimax-cn:MiniMax-M3.1-Flash
   03 · [未参战][目录存在][当前未知][未来未知] provider:model
   ```

4. 已配置但不在完整目录里的模型单独列“已配置、目录不存在”；默认**保留**，不能因目录缺失静默删除。用户要删除时另行明确确认，或用 model-remove。保留不意味着可运行，权限缺少证据仍标未知。

### 提问与勾选

- 用 `ask_user_question`，`multi_select: true`，列全部目录路由（包括未授权模型），问题明确写：**“请选择保存后的完整参战清单；未勾选的目录内模型将从清单移除。‘已参战’仅为当前状态标记；选中不等于授权。”**
- 当前提问工具 schema 没有预选字段，**不能声称复选框已经默认勾好**，也不要伪造 checked/selected 参数。未来宿主确实支持预选时才把已参战项预选；当前通过状态标记和最终增删预览弥补。
- 可先单选「逐项勾选 / 保持当前清单 / 采用全部目录模型 / 清空参战清单 / 返回」。保持当前不写；采用全部必须再确认；清空必须单独确认，不能把空选择当清空。
- 目录太大时按 provider 分批提问（或稳定分页），每批明确“第 k/n 批，本批选择的是该组保存后的完整清单”。提供这一组的全部模型与状态。收集完再统一保存，**不能每页立即写盘**。任一页跳过时取消整次模型编辑（原配置不变），不能把未回答页当空集合。
- 用户 custom 给出 ID 或“保持当前”时先按明确意图解析，再预览；不从模糊自然语言猜模型。
- 全新路由必须属于本次完整目录；确认前重新核对目录/权限证据，若变化则重新预览确认，不保存失效快照。
- 最终 proposed models = 明确勾选的目录路由 + 未经用户明确移除的原有目录外路由。仅使用 ID，去重并删除空 provider 键。0/1 位允许在明确确认后保存，但显示“至少 2 位才能开讨论”；参战人数不等于当前可运行人数。

## 3. 宿主授权：与参战配置分离的显式操作

1. 参战选择**不是**宿主授权同意。若所选路由需要新增 profile 授权或启用模型选择，先展示**具体 provider/model ID 新增列表**、现有授权保留列表、开关变化及“仅新会话生效”。单独询问「确认追加上述具体授权（及明确列出的开关变化） / 只保存 discuss，待手动授权 / 取消」。不得把普通“确认保存”、全选、跳过或空回答解释为授权同意。
2. 只有用户明确确认具体新增授权，才通过**当前安装已验证的受支持设置接口或已认证官方浏览器设置页**执行。没有已验证写接口就用官方设置页，不臆造 API，不直接修改内部 profile 文件。没有认证时应交接用户登录/认证，不能绕过。
3. 保存前重读现有 profile 设置，将新增路由与**最新原授权取并集，仅追加**，保留所有其他设置/授权；并发变化须重新预览确认。**取消参战、从 discuss 移除或清空参战清单，都不撤销宿主授权。** 不把本次选中集合覆盖成宿主全部白名单。
4. 保存宿主设置后必须通过受支持接口或已认证设置页**重新读取**开关与完整授权列表，核对新增路由、原授权仍保留及其他字段未被改变。按钮点击成功不是保存成功。失败/读回不符时准确报告实际结果，不声称已授权；两处保存不是原子事务，任一侧失败都须分别报告，不能假称已回滚。
5. 接口不可用、页面未认证、读回无法验证或用户不愿授权时，说明限制并让用户**明确选择「只保存 discuss，待手动授权」或「取消」**；跳过默认不写，不自动降级成成功。仅存 discuss 后明确列出未完成/未知授权，不声称可调用。
6. 即使 profile 读回成功，**旧 session 的授权快照不会即时更新，必须新开会话**；不得以 profile 成功推断当前会话可运行。新会话仍须用当前会话路由证据核对。当前可运行模型不足 2 位时不得开始讨论。

## 4. 其他参数

提问展示当前值和允许范围，用户明确选择或输入后再暂存：

| 参数 | 交互 | 校验 / 默认值 |
|---|---|---|
| rounds | 单选 1–8 | 整数 1–8；默认 3 |
| mode | 单选 auto / text / artifact | auto 自动判断，text 结论，artifact 文件 |
| maxWords | 输入 | 正整数；默认 300 |
| maxWordsArtifact | 输入 | 正整数；默认 800 |
| reviewDraftChars | 输入 | 正整数；默认 32000 |
| artifactDir | 输入目录字符串 | 非空；默认 ./discuss-out；仅保存，不创建/删除目录 |
| temperature | 输入 | 有限数 0–2；默认 0.7；说明有些模型可能不支持 |
| timeoutSeconds | 输入 | 有限正数；默认 180；这是便携 API 引擎请求超时，不控制原生子 agent |

输入数值时拒绝布尔值、NaN、Infinity、小数轮数和零/负预算。用户明确提交无效值才解释错误，请其修正或取消；主动跳过不要反复追问。不要修改未选参数，不在普通参数编辑中修改凭据、Git 源或宿主授权。

## 5. 预览、确认、保存 discuss 配置

1. 展示选中字段「原值 → 新值」；模型设置列新增、移除、保留的目录外模型、参战人数及当前可运行人数。单独报告宿主授权阶段的结果，不混同两种保存。说明只影响下一场讨论，不改变运行中的参与者快照。
2. 单选「确认保存 / 返回重选 / 取消」。**只有明确确认保存才落盘**，跳过或取消均不写 discuss 配置。相同值不重写文件；这一步本身不授权宿主。
3. 保存前重读配置；若与开始快照不同，展示新状态并重新确认，不能覆盖其他新修改。优先用 CLI 校验保存接口：

   ```sh
   python3 <skill>/scripts/discuss.py --config "<固定路径>" config --catalog-file "<宿主目录.json>" --set - --expect <revision>
   # stdin 仅含本次确认的 JSON patch，如 {"rounds":4} 或 {"models":{"openai":["gpt-6.1-sol"]}}
   ```

   非模型编辑可不传目录文件。revision 是开始时 `config` 返回的字符串。通过临时 patch 文件/宿主文件工具传输也可，避免 PowerShell 吞引号。CLI 从最新配置合并 patch，保留无关字段，校验失败不写；向导应始终提供 --expect。
4. 保存后用文件工具重新读取并核对本次修改；回显成功字段、参战人数、当前可运行人数及配置路径，不显示密钥。若仅存 discuss，明确提醒手动授权；profile 新增授权已验证时提醒**新开会话**，不自动跑讨论。
5. 再单选「继续设置其他参数 / 完成」。继续时重读配置并刷新 revision，完成/跳过则结束；不擅自循环。

## 6. 便携 CLI 与外部目录协议

`discuss.py config` 输出 JSON，不在终端画复选框；勾选、认证、授权与确认由宿主 agent 执行。`config --set` 仅保存 discuss 配置，**不授权宿主**。

宿主完整目录通过下列接口传入：

```sh
python3 <skill>/scripts/discuss.py config --catalog-file "<PATH>"
```

PATH 是 agent 从**可信宿主来源**获取并规范化的外部 JSON，不是 CLI 自动联网发现的目录。示例：

```json
{
  "source": "DSH authenticated official subagent settings / verified modelCatalog",
  "complete": true,
  "providers": [
    {"id": "openai", "name": "OpenAI", "models": [{"id": "gpt-6.1-sol", "name": "GPT-6.1 Sol"}]}
  ],
  "sessionRoutes": [{"provider": "openai", "model": "gpt-6.1-sol"}],
  "profileRoutes": [{"provider": "openai", "model": "gpt-6.1-sol"}],
  "profileEnabled": true
}
```

- `source` 记录可信来源；`complete:true` 表示 agent 已核对完整目录。CLI 读取/校验数据，**不能仅凭 source 字符串或 complete:true 验证来源真实性**；agent 对来源认证、数据完整性及快照新鲜度负责，禁止编造这些声明。
- `sessionRoutes`、`profileRoutes`、`profileEnabled` 可分别缺省，缺省视为未知，**不是空列表/false**。明确空路由列表是已知无授权；profile 开关 false 表示未来模型选择未启用；判断 profile 已授权必须同时有路由与开关证据。
- 结果包含顶层 `catalogSource` / `catalogComplete`；每条路由包含 `selected`、`available`（仅目录存在）、`sessionAuthorized`、`profileAuthorized` 与 `authState`。权限未知时保留未知值，不能将 `available` 当授权。`sessionAuthorized` / `profileAuthorized` 为 boolean 或 null（未知）；`profileEnabled:false` 时 `profileAuthorized:false`，禁用白名单不代表授权全部。`authState` 枚举为 `current-session`（当前已授权，优先于 profile 状态）、`new-session-required`（当前不为 true、未来已授权）、`not-authorized`（有明确未授权证据且非上述情况）、`unknown`（证据不足）。UI 同时显示当前/未来两列独立证据。
- 外部文件读取失败、无效、目录不完整或 `complete:false` 必须拒绝，不生成用于全量替换的空目录、不写配置，避免误删。**不自动使用 API 配置目录兜底冒充宿主全量目录。**
- `--catalog-file` 也适用于 `config --set`，先验证完整性再保存；拒绝新增既不在完整目录、也不在旧参战清单中的路由，允许保留目录外旧项。
- 不传 --catalog-file 时的 API 配置目录只表示已声明 API 模型，输出 `catalogComplete:false`，授权未知字段为 null；不能用于声称 DSH 全量/授权。DSH 向导无法取得完整目录就说明限制并停止全量模型编辑。
- 无交互 UI 的宿主可显示完整编号列表，等待用户提交最终编号集合并确认；同样遵守取消/空选保护、分页全部完成后一次保存及独立授权确认。
