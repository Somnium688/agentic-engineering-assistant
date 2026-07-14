# V2.4 诊断详情分区与信息密度优化日志

## 目标与范围

本轮仅调整 Streamlit 展示层，将原先连续排列的调查计划、Evidence、ToolResult、信息完整性和运行观测区域整理为三个 Tab：

- 诊断详情
- 证据与工具
- 运行观测

未修改 Agent、RAG、Evidence 数据、会话语义、SQLite、Trace、metrics、评测逻辑或 `final_answer`。

## 展示调整

### 顶部诊断摘要

- 正常状态集中显示任务类型、证据数、工具调用数、总耗时和引用验证结果。
- 信息不足状态显示“等待补充信息”、工具是否执行和当前置信度。
- 摘要只读取当前 State，不回写或改造 State。

### 诊断详情 Tab

- 展示任务类型、置信度、风险等级和信息完整性状态。
- 信息不足时突出 pending question，并列出 missing information。
- 调查计划继续使用现有步骤摘要卡片。
- 分区展示 confirmed facts、eliminated causes 和 user actions。
- 原始调查计划与信息完整性数据统一收入“开发者数据：计划与信息完整性”折叠区。

### 证据与工具 Tab

- 显示 accepted Evidence 总数，默认只展示排名前 6 条。
- 超过 6 条时提供“显示全部 accepted Evidence”折叠入口；只限制默认显示量，不删除或截断 State 数据。
- rejected Evidence 默认展示总数和 rejection reason 统计，卡片放入折叠区。
- Evidence 卡片保留 citation id、source、locator、content 摘要和 rank score。
- 工具区先展示 success、empty、skipped、failed 数量。
- 默认重点展示 failed、skipped 和最慢工具，并提供全部工具调用折叠入口。
- 原始 Evidence 与 ToolResult 收入开发者数据折叠区。

### 运行观测 Tab

- 默认展示总耗时、节点数、工具调用、LLM 调用、fallback、error 和 citation validation。
- 展示当前 Session 的 run 数、累计耗时和简化执行路径。
- Trace 事件与 Session 运行历史分别放入默认折叠的开发者入口。
- 原始 Trace 与 metrics 继续保留，并经过既有展示脱敏处理。

## 兼容与安全

- 缺失字段、旧格式列表和错误类型数据均安全降级为空摘要或默认值。
- 展示层继续过滤敏感键、API Key、`.env` 内容和本机绝对路径，并截断长文本。
- Trace 中非结构化 error 字符串在开发者 JSON 中以脱敏占位符显示。
- 聊天消息、多轮增量展示、会话标题、恢复顺序和运行状态清理逻辑保持不变。
- 未增加复杂 CSS。

## 测试覆盖

新增 `tests/test_streamlit_diagnostic_tabs.py`，并同步既有 Streamlit AppTest 断言，覆盖：

- 三个 Tab 及诊断详情字段；
- accepted Evidence 默认 top 6 和全部展示入口；
- rejected reason 汇总与折叠卡片；
- 工具状态汇总，以及 failed、skipped、最慢工具的优先展示；
- 运行观测摘要、简化路径、Trace 与 Session 历史默认折叠；
- 信息不足状态摘要；
- 旧 State 安全降级；
- 原聊天、多轮恢复和会话列表回归。

## 验证结果

- `python -m compileall -q src streamlit_app.py tests`：通过。
- 相关 Streamlit pytest：18 passed。
- `python -m pytest -q`：138 passed。
- `python -m tests.eval_agent --mode regression`：25/25 passed，100%。
- `python -m tests.eval_agent --mode challenge`：14/14 passed，100%。
- `git diff --check`：通过。
