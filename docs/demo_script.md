# 面试演示脚本

> 目标：用约 5 分钟展示 Agentic Engineering Assistant 2.3.0 的结构化诊断、Evidence、多轮恢复和可观测评测。

## 演示前准备

```bash
streamlit run streamlit_app.py
```

外部 Chroma 或 LLM 不可用也可以演示降级路径，但应提前说明本地环境状态。

## 0:00–0:40 项目定位

口述：

> 这是一个基于 LangGraph 的本地工程排障 Agent。它不是直接把问题发给 LLM，而是先检查信息、生成 Investigation Plan、执行工程工具，再把结果统一成 Evidence，经过过滤、排序和引用校验后回答；证据不足会进入多轮追问。

展示 README 的总体架构或工作流图，指出 CLI/Streamlit 共用 `src.agent.service`。

## 0:40–2:00 首轮诊断

推荐问题：

```text
请解释当前项目的 V2 工作流、Evidence pipeline 和 SQLite 会话恢复分别由哪些模块负责。
```

运行后展示：

- `investigation_plan`：工具步骤与参数明确，调用受预算限制；
- `tool_results`：success/empty/failed/skipped 可区分；
- `evidence`：来源、locator、status、rank score 和 `E1...En`；
- 最终回答：引用 accepted Evidence，而不是直接复述模型知识。

说明 ToolResult 是执行结果，EvidenceItem 是可用于诊断和引用的数据，两者职责不同。

## 2:00–3:00 多轮与 SQLite 恢复

准备一个会触发澄清的问题，例如：

```text
我的项目启动失败了，帮我排查。
```

展示 Agent 返回澄清问题和 `awaiting_user_input`。随后补充具体错误，说明系统在同一 session 中新增 turn/run，并累计消息、症状、环境和确认事实。

再演示：

1. 页面中新建或完成一个 session；
2. 从“最近会话”列表选择它；
3. 点击恢复并继续提问；
4. 强调 SQLite 保存的是每个 session 最新完整 State，恢复是用户显式操作，不是自动恢复。

## 3:00–4:00 Trace 与指标

打开“运行观测”，展示：

- 当前 run 和 session totals；
- 节点执行顺序；
- 工具调用数量、状态和耗时；
- LLM fallback、错误与最慢事件；
- Trace 详情中的 run/session/turn 作用域。

说明这是本地 TraceEvent、RunMetrics、SessionMetrics，不是 LangSmith 或 OpenTelemetry。

## 4:00–5:00 自动化验证

```bash
python -m pytest -q
python -m tests.eval_agent --mode regression
python -m tests.eval_agent --mode challenge
```

当前记录：pytest 108 passed、regression 25/25、challenge 14/14。口述时必须补充：这些是固定本地用例结果，不代表生产真实场景准确率 100%。

## 备选演示问题

### 缺失文件与 citation 边界

```text
请分析这个项目的 docker-compose.yml 为什么启动失败。
```

项目没有该文件时，应记录缺失信息或追问，不能假装读取过文件。Evidence validation 可检查无 accepted Evidence 时的强结论风险。

### 外部向量资料

```text
请从向量知识库中查找 wifi.sbx 相关工程线索。
```

有 Chroma 时展示 vector Evidence 和 relevance；不可用时展示 failed ToolResult 如何被隔离，其他证据链仍可继续。

## 结束语

> 项目的重点是形成工程闭环：LangGraph 负责可控流程，Investigation Plan 和 ToolResult 负责执行，Evidence pipeline 负责事实边界，多轮 SQLite 负责连续诊断，Trace 和评测负责复盘与回归。当前仍是本地单机系统，没有 FastAPI、Docker、分布式存储或实时流式 Trace。
