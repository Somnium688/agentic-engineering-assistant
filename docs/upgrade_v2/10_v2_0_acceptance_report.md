# V2.0 第一阶段验收报告

## 1. 验收结论

**结论：部分通过，不建议立即进入 V2.1。**

核心架构目标已经实现，旧入口和 V1 回滚路径保留；静态检查和手工 smoke assertions 通过。阻塞完整验收的主要问题是当前环境无法安装/运行 pytest，以及旧 Agent 数据集尚有回归与策略差异。

## 2. 验收项

| 验收项 | 状态 | 证据 |
|---|---|---|
| 统一 State 初始化 | 通过 | `src/agent/service.py:build_initial_state`；三个入口均 import service |
| compiled workflow 复用 | 通过 | `get_compiled_workflow` 使用 `lru_cache` |
| ErrorInfo/ToolResult/Evidence/Step | 通过 | `src/tools/models.py`、`src/models/diagnosis.py` |
| 保留旧 State 字段 | 通过 | `src/graph/state.py` 同时包含 V1/V2 字段 |
| 基础症状/环境提取 | 通过 | `normalize_request`；规则型、范围有限 |
| 信息完整性与明确追问 | 通过 | “设备坏了怎么办”走 `ask_clarification`，不执行工具 |
| 结构化调查计划 | 通过 | 按七类任务生成 2～5 个步骤，不无条件调用全部工具 |
| 五工具适配 | 通过 | `TOOL_FUNCTIONS` 保留五个旧底层工具 |
| success/empty/failed/skipped | 通过 | 直接 smoke assertions 通过 |
| 同参去重 | 通过 | `tool_call_key` + previous results |
| 路径越界保护 | 通过 | 原工具保护保留；适配结果为 failed |
| 错误不成为 Evidence | 通过 | 仅 success 分支创建 Evidence；失败无 matched source |
| Evidence 显式评估 | 通过 | `evaluate_evidence` 更新状态、充分性和 confidence；仍为 V2.0 规则 |
| 执行预算终止 | 通过 | `max_tool_calls=0` 工作流安全到 clarification/END |
| LLM 失败降级 | 通过 | monkeypatch smoke assertion 验证规则答案 |
| V1 可回滚 | 通过 | `build_v1_workflow`、`build_workflow(version)` |
| Streamlit/CLI 命令不变 | 通过 | 文件入口及命令未改名；compileall 通过 |
| Streamlit 最小增量展示 | 通过 | 计划、证据、工具状态、信息完整性 expander |
| 历史兼容 | 通过 | 旧读取按 `.get`；新记录增加 schema/run 和结构化字段 |
| pytest 测试代码 | 通过 | 新增两份 pytest 文件，覆盖要求的主要场景 |
| pytest 实际结果 | 未通过 | 当前两套 Python 均无 pytest；联网安装因 SSL EOF 失败 |
| regression | 部分通过 | 最终完整运行 23/25（92%） |
| challenge | 部分通过 | 11/14（78.6%） |

## 3. 工作流证据

V2 节点序列：

```text
normalize_request → classify_fault → check_information
→ ask_clarification → END
或
→ build_investigation_plan → execute_investigation
→ evaluate_evidence → ask_clarification/generate_answer_v2 → END
```

V1 完整节点和条件循环仍位于 `src/graph/nodes.py` 与 `build_v1_workflow`，未删除。

## 4. 已知限制

- 无 checkpoint 和跨请求多轮恢复，符合本阶段排除范围。
- 无 RAG metadata filter、rerank、score threshold，留待 V2.1。
- 无 ReAct、FastAPI、Docker或页面重做，符合范围。
- 工具适配无强制异步超时。
- 信息完整性规则对模糊工程问题尚需标注集定标。
- LLM 输出仍非完全确定性；需要结构化回答校验或更合适的质量指标。

## 5. 进入下一阶段的前置条件

1. 在可访问包索引的环境安装 `requirements-dev.txt` 并运行 `pytest -q`。
2. 完整重跑 regression 和 challenge，验证实施日志中最后两项修正。
3. 决定三类模糊 challenge 应“先追问”还是“先扫描”，更新产品规则与 gold label，而不是单纯迎合旧断言。
4. 对 Streamlit 和 CLI 各做一次人工启动验收，确认本机 DeepSeek/Chroma 配置下的体验。

在以上条件完成前，建议把当前状态标记为 **V2.0 第一阶段候选版本（RC）**，不宣称完全验收完成。
