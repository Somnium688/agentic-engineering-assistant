# V2.3 离线评测指标升级实施日志

## 范围

本任务只升级离线评测与报告 schema，将现有 Trace/RunMetrics、Evidence 状态和 citation validation 接入 regression/challenge 报告。未修改 Agent 工作流、RAG、Evidence 规则或 Streamlit 页面。

## 实现

- 主要修改 `tests/eval_agent.py`，新增确定性纯 Python 百分位与评测集合聚合函数。
- 每个案例新增并保留：
  - `total_duration_ms`
  - `node_count`
  - `tool_call_count`
  - `tool_failed_count`
  - `llm_call_count`
  - `llm_failed_count`
  - `fallback_used`
  - `accepted_evidence_count`
  - `rejected_evidence_count`
  - `citation_validation`
  - `context_enough`
  - `retry_count`
- 每个案例同时保留结构化 `run_metrics` 子对象，顶层指标便于旧工具和简单 JSON 查询直接读取。
- 当旧 State 缺少 `run_metrics` 时，优先从 `trace_events` 安全聚合；Trace 也缺失时返回零值默认指标。
- 报告新增 `schema_version: 2.3`、`generated_at` 和 `evaluation_metrics`，保留原有 `timestamp`、`metrics`、`overall_pass_rate`、`cases` 等字段以及 latest JSON 路径。
- 整套评测新增：
  - 总耗时 average/min/max/P50/P95；
  - 平均节点数和工具调用数；
  - 工具失败率、LLM fallback 率；
  - accepted/rejected Evidence 平均数；
  - citation validation rate、context enough rate；
  - 最慢 5 个案例、工具调用最多 5 个案例；
  - fallback 案例列表；
  - 失败原因分类计数。
- 百分位使用排序后线性插值，空集合和单案例均有确定结果，未增加 numpy/pandas。
- 报告写入前递归脱敏和限长，不写 Prompt、Evidence 正文、API Key、Bearer Token 或完整异常内容。
- `all` 汇总报告同样新增 `schema_version` 与 `generated_at`。

## 测试覆盖

新增 `tests/test_eval_metrics.py`，覆盖：

- 空集合、单案例及线性插值百分位；
- 空评测报告；
- 单/多案例质量、性能和调用指标聚合；
- fallback 率和工具失败率；
- 最慢案例及工具调用案例确定性排序；
- fallback 列表和失败原因分类；
- 缺少 metrics 的旧结果默认值；
- API Key、密码、Bearer Token 不进入报告；
- 原有报告字段兼容。

## 验证结果

- 相关 pytest：`31 passed`。
- 全量 pytest：`102 passed`。
- regression：`25/25 passed`，通过率 100%。
- challenge：`14/14 passed`，通过率 100%。
- `git diff --check`：通过，无 whitespace error。

## 明确未做

- 未做页面展示。
- 未做告警。
- 未做 V2.3 最终验收。
- 未接入第三方监控平台。
