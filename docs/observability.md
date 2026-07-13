# Trace 与运行指标

## TraceEvent

工作流记录结构化事件，主要字段为 event/run/session/turn ID、event type、name、status、started/finished time、duration、input/output summary、error 和 metadata。摘要默认限制 500 字符，避免把完整业务内容复制到 Trace。

事件类型覆盖 workflow、node、tool、llm、storage 和 validation 等路径；状态包括 running、success、empty、failed、skipped。工具、LLM 与存储失败会留下事件，同时遵循各自的降级或异常策略。

## 指标聚合

`aggregate_run_metrics` 按 run 汇总：

- 总耗时、事件数和节点数；
- 工具调用及 success/empty/failed/skipped 数；
- LLM、storage、validation 调用数；
- error、warning、retry 和 fallback；
- event/status/tool/node 分类计数；
- 最慢事件和最慢工具。

`aggregate_session_metrics` 合并多个 run，保留 per-run 指标并生成 session totals。Streamlit 展示运行与会话摘要、节点顺序、工具耗时和 Trace 详情；离线评测进一步汇总耗时分位数、工具失败、fallback、Evidence 数量与引用校验等指标。

当前 Trace 保存在运行 State/SQLite checkpoint 中，不是实时流式系统，也未接入 LangSmith、OpenTelemetry、外部告警或长期指标数据库。
