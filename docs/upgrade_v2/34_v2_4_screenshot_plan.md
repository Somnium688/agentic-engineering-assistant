# V2.4 截图规划与旧图片审计

> 审计日期：2026-07-13。基于当前 Streamlit 页面、README 和实际图片内容。本轮没有删除图片、生成截图、修改业务代码或引用不存在的新图片。

## 1. 审计方法与结论

- 逐张查看 `docs/images/` 中四个 PNG 的实际画面、文字与隐私信息。
- 对照当前 `streamlit_app.py` 的聊天输入、session 状态、最近会话、恢复/删除、V2 详情和运行观测区域。
- 检索 README 与 `docs/upgrade_v2/` 之外正式文档中的 Markdown 图片引用和文件名引用。

结论：四张旧图目前均未被 README 或其他正式文档引用。两张页面图展示的是 2026-06-14 的 V1 风格单轮 UI；两张评测图虽然用例数量仍与当前结果一致，但缺少 V2.3 的新评测指标。GitHub 最终展示建议重新采集 6 张真实运行截图，旧图本轮全部保留。

## 2. 现有图片逐张审计

| 文件 | 当前展示内容 | 是否符合 V2.3/V2.4 | 正式文档引用 | 建议 |
| --- | --- | --- | --- | --- |
| `docs/images/streamlit_home.png` | 旧版“LangGraph 工程资料智能排障 Agent”首页；左侧是项目简介、示例问题、最近历史，主区是 textarea 和“开始分析”按钮 | **不符合**。当前页面标题应含应用名与 `v2.3.0`，使用 chat input；侧栏是新建会话、SQLite 最近会话、恢复/删除；旧图没有 session ID、turn index、聊天消息或运行观测 | 无 | **替换**。新首页截图完成后可归档为 V1 UI 对照；确认没有外部简历引用后再决定是否删除 |
| `docs/images/agent_answer.png` | 旧版单轮回答页，显示任务类型、`context_enough=False`、重试 2/2、命中文件和 Markdown 报告保存路径 | **不符合**。当前页面重点是聊天消息、Investigation Plan、Evidence、ToolResult、信息完整性和 Trace；图中还暴露 `C:\Users\Dream\...` 本机绝对路径，不适合公开 README | 无 | **优先替换**。不应继续公开展示；本轮保留，后续确认外部用途后归档或删除 |
| `docs/images/eval_regression.png` | 终端评测摘要：25/25、旧 metrics（task type、context enough、missing entities、tool history 等） | **部分符合**。25/25 仍是当前结果，但截图没有 citation validation、耗时分位数、fallback、Evidence 计数等 V2.3 指标；终端截图信息密度也低于 README 文本 | 无 | **建议归档或替换**。最终 4–6 张额度优先给产品页面，不建议单独占一张；如确需评测图，应重新运行真实命令并截取当前完整摘要 |
| `docs/images/eval_challenge.png` | 终端评测摘要：14/14 和旧 metrics | **部分符合**。14/14 仍匹配当前记录，但同样缺少新指标，而且画面未显示报告路径完整区 | 无 | **建议归档或替换**。README 用文本列出测试结果即可，不纳入首选 6 张页面截图 |

### 旧图风险

1. 页面信息架构与当前代码明显不同，会让读者误认为项目仍是单轮表单和历史 JSONL 展示。
2. `agent_answer.png` 包含本机用户名和绝对路径，公开前应停止引用，而不是通过裁切伪装成当前页面。
3. 评测图中的 100% 可能被误读为真实准确率；新版 README 已明确它只代表固定离线用例。
4. 文件修改时间早于多轮 session、SQLite 恢复和 observability UI，不能证明这些当前能力。

## 3. 最终建议截图集（6 张）

所有截图都应来自本地真实 Streamlit 运行和真实诊断结果，不使用 mock State、测试 fixture、手工拼接 JSON 或图片生成工具。可用同一真实 session 连续完成第 2、5 张，用一次正常真实运行完成第 3、4、6 张。

### 截图 1：项目首页与新建会话

- **推荐问题**：无需提交；保持新会话空白状态。可在 chat input 中看到占位文案。
- **展开区域**：全部折叠；侧栏保留“新建会话”和“最近会话”。若列表包含隐私问题文本，应先使用一个专门演示数据库或删除敏感 session，但不能伪造数据。
- **截图范围**：浏览器内容区全宽，覆盖侧栏、`Agentic Engineering Assistant v2.3.0` 标题、session/turn 状态和 chat input；裁掉浏览器书签、系统托盘等无关区域。
- **建议文件名**：`streamlit_home_v2_3_0.png`
- **README 位置**：项目定位与核心能力之后、系统架构之前，作为第一张产品概览。

### 截图 2：信息不足时主动追问

- **推荐问题**：`我的项目启动失败了，帮我排查。`
- **展开区域**：展开“V2 信息完整性”，确保真实显示 `needs_clarification`、`clarification_question`、`missing_information`、`pending_question`、`awaiting_user_input`。
- **截图范围**：当前用户消息、assistant 澄清问题、session ID/turn index 和信息完整性 expander；不要包含其他历史 session 内容。
- **建议文件名**：`clarification_required_v2_3_0.png`
- **README 位置**：LangGraph V2 工作流章节，在“信息不足 → ask_clarification”说明之后。

### 截图 3：正常诊断结果与 Investigation Plan

- **推荐问题**：`请解释当前项目的 V2 工作流、Evidence pipeline 和 SQLite 会话恢复分别由哪些模块负责。`
- **展开区域**：展开“V2 调查计划”；其余详情先折叠，保证回答开头与计划同时可读。
- **截图范围**：用户问题、assistant 回答的前半部分以及完整 Investigation Plan；优先展示工具名、参数和步骤状态，不截过长空白。
- **建议文件名**：`diagnosis_plan_v2_3_0.png`
- **README 位置**：LangGraph 工作流章节末尾，连接流程图与真实执行效果。

### 截图 4：Evidence、引用与工具执行状态

- **推荐问题**：沿用截图 3 的同一次真实运行，避免重复调用造成不同结果。
- **展开区域**：先截“V2 结构化证据”中前几条 accepted Evidence，包含 `citation_id`、source、locator、status 和 rank metadata；同时展开“V2 工具执行状态”并滚动到可见 success/empty/failed 状态。若一屏无法清晰容纳，优先 Evidence 与回答 citation，工具状态保留关键 1–3 条。
- **截图范围**：回答中的 `[E1]` 等引用，加上对应 Evidence 和 ToolResult；避免截取 `.env` 内容、API key、超长原文或本机绝对敏感路径。
- **建议文件名**：`evidence_and_tools_v2_3_0.png`
- **README 位置**：Evidence 处理链路章节，在 Mermaid pipeline 与过滤/排序说明之后。

### 截图 5：多轮会话恢复

- **推荐问题**：先用截图 2 的问题触发追问，再回答：`启动时报 ModuleNotFoundError: No module named dotenv，使用 Windows PowerShell。` 保存成功后刷新页面，从最近会话选择并点击恢复，再输入：`请基于前两轮信息给出下一步检查命令。`
- **展开区域**：侧栏显示被选中的最近会话和“恢复会话”；主区显示至少前两轮消息、恢复后的第三轮消息以及同一 session 的递增 turn index。无需展开 Evidence。
- **截图范围**：侧栏恢复控件 + 主区消息链和 session/turn 标识。问题与回答必须来自真实 `sessions.db` checkpoint；截图前检查是否含用户名、密钥或私有路径。
- **建议文件名**：`multiturn_session_restore_v2_3_0.png`
- **README 位置**：多轮会话与 SQLite 恢复章节，在恢复流程 Mermaid 图之后。

### 截图 6：运行观测 Trace / RunMetrics / SessionMetrics

- **推荐问题**：沿用截图 3 的正常诊断 session；如需 session totals，可在同一 session 再提出一个相关追问后截图。
- **展开区域**：展开“运行观测”，显示当前 run metrics、session totals、节点顺序、工具耗时和部分 Trace 详情。优先让 `run_count`、event/node/tool/LLM/error/fallback、最慢事件和多轮 totals 可读。
- **截图范围**：完整运行观测 expander 的摘要与关键事件；不必截取全部 Trace JSON，避免图片过长和摘要中出现敏感输入。
- **建议文件名**：`observability_metrics_v2_3_0.png`
- **README 位置**：Trace 与运行指标章节末尾。

## 4. 采集规范

### 真实数据要求

- 使用 `streamlit run streamlit_app.py` 启动当前代码。
- 使用人工输入的公开、安全演示问题，运行真实 V2 workflow。
- 不导入测试 fixture，不 monkeypatch Streamlit，不编辑 SQLite JSON，不手工构造 Evidence/Trace。
- 如果 LLM 或 Chroma 不可用，可以真实展示 fallback/failed 状态，但图片说明必须与实际环境一致。

### 隐私与一致性

- 使用不含真实客户、公司、设备序列号、API key 和私有仓库路径的演示问题。
- 截图前检查 Trace、ToolResult、Evidence、错误消息和报告路径；不得出现 `.env` 内容或用户主目录绝对路径。
- 六张图使用同一浏览器宽度、缩放、主题和应用版本，推荐 PNG；保证文本可读，不为追求全量内容制作超长截图。
- 当前页面没有实时流式 Trace，不应通过截图文案暗示已实现。
- 文件名带 `v2_3_0`，用于明确应用版本；V2.4 是文档阶段，不应把产品版本误写成 2.4.0。

## 5. README 图片布局建议

最终图片生成并人工核验后，可按以下顺序加入 README：

1. 首页图：项目定位之后；
2. 主动追问图：LangGraph 工作流；
3. 诊断计划图：LangGraph 工作流末尾；
4. Evidence/工具图：Evidence pipeline；
5. 多轮恢复图：多轮与 SQLite；
6. 运行观测图：Trace 与指标。

本轮不修改 README：当前 README 没有引用旧图，也不应提前引用尚不存在的六个新文件。评测结果继续使用文本呈现，避免额外两张终端图超过 4–6 张产品截图额度。

## 6. 后续处置建议

- 新截图全部生成并经过隐私、版本和内容核验后，再单独更新 README 引用。
- 旧 `streamlit_home.png`、`agent_answer.png` 可移入明确的 legacy/archive 位置，但移动属于后续人工确认任务。
- 旧评测图可归档；若 README 不需要终端截图，可在确认无外部引用后删除。
- 本轮四张旧图全部原样保留，没有执行删除、移动、覆盖或图片编辑。

本任务到此停止，不进行截图生成或最终验收。
