# V2.3 统一运行 Trace 与事件模型实施日志

## 范围

本任务新增结构化、可序列化的运行 Trace，覆盖一次诊断中的 workflow、V2 节点、工具、LLM、SQLite 保存/恢复和 citation validation。未修改工作流路由、诊断语义或 Streamlit 页面，未接入第三方可观测依赖。

## 实现

- 新增 `src/observability/models.py`，定义统一 `TraceEvent` 及受支持的事件类型和状态。
- 新增 `src/observability/trace.py`，提供 `start_event`、`finish_event`、`fail_event`、`append_trace_event` 和 `summarize_trace`。
- State 新增 `trace_events` 和 `trace_summary`，schema version 更新为 2.3。
- 在诊断服务入口记录 workflow 开始/结束，并按新一轮 run、turn 隔离事件。
- 用安全节点包装器记录所有 V2 主要节点，不改变 LangGraph 的边和条件路由。
- 工具执行器接受可选 trace 上下文，记录成功、空结果、跳过和失败。
- V2 答案生成记录 LLM 成功/失败以及 citation validation 结果；LLM 仍保持原有规则降级行为。
- SQLite 持久化记录保存事件；恢复后为新 run 记录恢复事件，不沿用上一轮事件。
- Trace 摘要上限为 500 字符；敏感键、环境变量式 secret 和 Bearer token 会脱敏。事件只记录输入/输出摘要，不保存完整 Prompt、API Key 或 `.env` 内容。
- Trace 记录路径均采用防御式处理；记录失败不会使已完成的诊断失败。

## 测试覆盖

新增 `tests/test_trace_model.py`，覆盖：

- 事件开始、完成、失败及非负 duration；
- run/session/turn 关联；
- 敏感字段脱敏和摘要截断；
- 工具、节点和 workflow 事件；
- LLM 失败事件；
- Trace 失败不影响诊断；
- 多轮和多 session 隔离；
- SQLite 恢复后新一轮 Trace。

## 验证结果

- 相关 pytest：`28 passed`。
- 全量 pytest：`89 passed`。
- regression：`25/25 passed`，通过率 100%。
- challenge：`14/14 passed`，通过率 100%。
- `git diff --check`：通过（仅显示 Git 的 LF/CRLF 工作区提示，无 whitespace error）。

## 明确未做

- 未做指标聚合或统计系统。
- 未做页面展示。
- 未接入 LangSmith、OpenTelemetry 或其他第三方监控平台。
