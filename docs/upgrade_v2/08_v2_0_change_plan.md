# V2.0 详细改造计划（仅规划，不实施）

## 1. 最小可行目标

V2.0 不追求自主 ReAct、完整多轮或替换 Chroma。最小目标是：在保持 Streamlit/CLI 可运行和现有工具可复用的前提下，建立结构化诊断 State 与显式“信息检查—调查计划—证据评估—风险检查”流程，使证据不足、工具失败和循环预算可被程序判断。

## 2. 保留的现有代码

- `project_scanner_tool.py`、`code_search_tool.py`、`file_reader_tool.py` 的路径保护与真实逻辑。
- 两种 RAG 后端及 Chroma 加载缓存。
- `call_llm` 的 OpenAI-compatible 接入和规则降级思想。
- `history_manager.py` 的 JSONL/Markdown 输出，先兼容扩展。
- 现有任务分类词表和 39 个评测用例，作为回归基线。
- Streamlit 当前展示布局，V2.0 只改调用层和新增少量状态展示。

## 3. 重构范围

- 拆分 `nodes.py` 中分类、工具组合、证据判断、回答模板的混合职责。
- 统一 Streamlit、CLI、评测的 State 初始化和 graph 调用。
- 用 `ToolResult` 适配现有字符串工具；V2.0 不必立即重写全部底层函数。
- `judge_context_enough` 从硬编码文件命中升级为信息完整性 + Evidence 支持度判断，同时保留兼容规则。
- LLM 错误不再仅靠 `LLM_ERROR:` 前缀传播。

## 4. 建议新增 State 字段

```text
run_id, session_id（V2.0 可只生成不持久恢复）
fault_category, symptoms, environment, missing_information
hypotheses, investigation_plan, current_step
evidence, tool_results, errors
needs_clarification, clarification_question
risk_level, confidence
node_history, execution_budget, started_at
```

旧字段 `task_type`、三类 context、tool_history、matched_files 等在 V2.0 保留，以兼容页面和旧评测。

## 5. 建议新增节点与条件边

### 节点

1. `normalize_request`：规范问题并提取症状/环境。
2. `classify_fault`：从现有 `plan_task` 演进。
3. `check_information`：判断是否缺少必须由用户提供的信息。
4. `build_investigation_plan`：生成结构化步骤，不直接执行工具。
5. `execute_investigation_step`：通过适配器调用现有工具。
6. `evaluate_evidence`：接纳/拒绝证据，更新假设和充分性。
7. `risk_check`：检查高风险命令、无证据确定结论和敏感信息。
8. `ask_clarification`：生成明确问题；V2.0 CLI/UI 可返回问题并结束本次 run。
9. `generate_final_answer`：只消费已接纳 Evidence。

### 条件边

- `check_information`：需要用户信息 → `ask_clarification`；否则 → `build_investigation_plan`。
- `execute_investigation_step`：步骤失败但可恢复 → 下一/替代步骤；预算耗尽 → `evaluate_evidence`。
- `evaluate_evidence`：充分 → `risk_check`；不足且有计划 → 继续执行；不足且需用户 → `ask_clarification`；预算耗尽 → 谨慎回答。
- `risk_check`：通过 → 最终回答；不通过 → 修正/降级回答。

## 6. 建议工作流

```mermaid
flowchart TD
    S([START]) --> N[normalize_request]
    N --> C[classify_fault]
    C --> I[check_information]
    I -->|缺少用户信息| Q[ask_clarification]
    I -->|信息可调查| P[build_investigation_plan]
    P --> X[execute_investigation_step]
    X --> E[evaluate_evidence]
    E -->|证据足够| R[risk_check]
    E -->|不足且有剩余步骤/预算| X
    E -->|需用户补充| Q
    E -->|预算耗尽| R
    R --> F[generate_final_answer]
    Q --> Z([END])
    F --> Z
```

## 7. 工具调整

- 保留五个底层工具。
- 新增统一适配器，记录 `tool_name`、参数、状态、内容、证据、错误、开始/结束时间。
- `read_text_file` 后续增加行范围；V2.0 可先由适配器限制参数。
- 将复合节点固定读取清单迁移为 `InvestigationStep`，避免节点既规划又执行。
- 本地 RAG/向量 RAG 先统一成 Evidence，不在 V2.0 强行实现 rerank；V2.1 再做深度融合。

## 8. 分步实施与验证

| 步骤 | 修改/新增文件 | 验证方式 |
|---|---|---|
| 1. 建立基线 | 不改核心；固化当前评测结果 | compileall；运行 regression/challenge；记录环境 |
| 2. 数据模型 | 改 `state.py`；新增 `src/models/diagnosis.py`、`src/tools/models.py` | 类型/构造单测；旧 State 初始化兼容测试 |
| 3. 统一 service | 新增 `src/agent/service.py`；改 `main.py`、`streamlit_app.py`、`eval_agent.py` | 三入口 smoke test；输出字段一致 |
| 4. 工具适配 | 新增 `src/tools/executor.py`；小幅改工具调用节点 | 临时目录工具契约测试；失败/空/成功状态测试 |
| 5. 新诊断节点 | 拆分/新增 graph node 模块，保留旧节点适配 | 每节点纯函数测试；信息不足和计划生成测试 |
| 6. 新图与兼容开关 | 改 `workflow.py` | mock 工具严格断言条件路径、循环预算和终止 |
| 7. 风险与回答 | 改 LLM client、回答节点 | 无证据、LLM 失败、危险建议降级用例 |
| 8. 持久化兼容 | 扩展 `history_manager.py` | 新旧 JSONL 读取、报告生成和缺字段兼容 |
| 9. 回归收口 | 扩展 tests、README | 旧 39 例 + V2 新例；人工核查 UI/CLI |

## 9. 回滚方案

1. 在 V2.0 开发期间保留 `build_workflow(version="v1")` 或独立 `build_v1_workflow`；默认切换前先双跑评测。
2. 新 State 只新增字段，不立即删除旧字段。
3. ToolResult 通过适配器包装旧函数，底层工具可随时回退。
4. 历史写入增加 schema version；读取器兼容无版本旧记录。
5. 每一步独立提交；若路径或评测退化，回退该步骤而非重置用户数据。
6. 不迁移或删除旧报告和 JSONL；V2.0 仅追加新格式。

## 10. V2.0 验收用例

1. 明确 `ModuleNotFoundError`：分类为依赖，计划读取 requirements/搜索 import，证据支持后给出假设。
2. “设备坏了怎么办”且无设备/症状：进入 `ask_clarification`，不盲目扫描和确定诊断。
3. 指定不存在的 `docker-compose.yml`：记录缺失 Evidence，结论明确证据不足。
4. `.env` 存在但 Key 无效：区分“用户陈述”和“项目可见证据”，不读取/暴露真实密钥。
5. 工具抛异常：形成结构化错误，尝试替代步骤或安全终止，图不崩溃。
6. RAG 返回空：不把错误文本当证据，触发下一步骤/追问。
7. LLM 超时：规则降级仍包含已接纳证据和风险说明。
8. 重复检索：相同工具+参数被去重或受预算限制。
9. 预算耗尽：必然终止，`context_enough=False`，不输出确定根因。
10. Streamlit、CLI 和评测使用同一初始化/service；输出关键字段一致。
11. 旧 39 个数据集仍可执行；路径变化有明确迁移后的断言。
12. 历史页面可读取旧记录，V2 新记录包含 schema version、run ID 和结构化摘要。

## 11. V2.0 完成定义

V2.0 完成不以“节点数量增加”为标准，而以以下结果为准：诊断步骤可观察、工具结果可区分成功/空/失败、证据可追踪、信息不足会追问、循环有预算、三个入口复用同一服务、旧版本可以安全回滚。
