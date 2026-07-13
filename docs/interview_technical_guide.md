# Agentic Engineering Assistant 面试技术指南

> 当前应用版本：2.3.0。本文件用于技术面试讲解，事实基线为当前代码与 README。

## 一、这是什么

Agentic Engineering Assistant 是一个基于 LangGraph 的本地工程项目理解与排障 Agent。它不是把检索文本直接交给模型的一次性 RAG，而是把用户问题转成结构化诊断流程：规范化请求、故障分类、信息检查、生成 Investigation Plan、执行工程工具、评估 Evidence，最后生成带 citation 的回答或向用户追问。

一句话介绍：**我用 LangGraph 做了一个证据驱动的工程排障 Agent，让项目文件、知识库和用户反馈进入统一 Evidence 链路，并支持多轮 checkpoint 与可观测评测。**

## 二、解决什么问题

工程排障与普通知识问答不同：答案可能藏在目录结构、源码、配置、依赖、日志和外部资料中；资料缺失时还必须承认证据不足。项目重点解决：

- 多种工程工具如何按有限计划协作；
- 不同检索后端如何形成统一、可引用的数据；
- 证据不足时如何追问而不是猜测；
- 多轮补充信息如何持续进入同一 session；
- 工作流失败、降级和耗时如何复盘；
- 如何用自动化测试防止升级回归。

## 三、为什么这样设计

### 1. 为什么使用 LangGraph

当前流程有明确状态、条件分支和结束条件。LangGraph 将每个诊断阶段建模为 node，将“需要澄清还是继续调查”“证据不足还是可以回答”建模为 conditional edge，比散落在 UI 或单个 Prompt 中更容易测试和观察。

### 2. 为什么先生成 Investigation Plan

计划把“应该查什么”显式化为有限的 `InvestigationStep` 列表，包含工具名和参数。统一 executor 校验白名单、预算和重复调用，并输出结构化 `ToolResult`。这不是开放式无限 ReAct 循环，默认最多 8 次工具调用。

### 3. 为什么统一 Evidence

项目文件、本地知识库、Chroma 和用户反馈原本格式不同。统一为 `EvidenceItem` 后，才能稳定执行去重、接纳过滤、确定性排序、citation 编号、Prompt top-k 和引用校验。

### 4. 为什么单独保存 session checkpoint

JSONL/Markdown 适合展示与归档，但不能可靠继续对话。SQLite 以 `session_id` 保存最新完整 State，支持刷新后从列表手动恢复，同时保留旧 schema 兼容检查。

### 5. 为什么自建轻量 Trace

项目需要离线、可测试且不依赖外部平台的运行观测。`TraceEvent` 覆盖 workflow、node、tool、LLM 和 storage，随后聚合 `RunMetrics` 与 `SessionMetrics`。这是本地可观测层，不是生产监控平台。

## 四、关键实现

### 1. 总体链路

```text
CLI / Streamlit
  -> src.agent.service
  -> LangGraph V2 workflow
  -> Investigation Plan
  -> ToolResult
  -> EvidenceItem pipeline
  -> clarification 或 citation-aware answer
  -> SQLite / JSONL / Markdown / metrics
```

### 2. V2 LangGraph 节点

```text
normalize_request
  -> classify_fault
  -> check_information
       -> ask_clarification -> END
       -> build_investigation_plan
            -> execute_investigation
            -> evaluate_evidence
                 -> ask_clarification -> END
                 -> generate_answer_v2 -> END
```

- `normalize_request`：规范当前输入并提取实体。
- `classify_fault`：形成故障类别、症状与环境信息。
- `check_information`：判断是否必须先追问。
- `build_investigation_plan`：生成有限工具步骤。
- `execute_investigation`：由 registry/executor 执行并记录 `ToolResult`。
- `evaluate_evidence`：完成 Evidence pipeline 并计算充分性、置信度和风险。
- `generate_answer_v2`：只使用 accepted top-k；LLM 失败时返回规则型降级回答。

仓库保留 V1 graph 作为显式回滚路径，但默认入口不是旧的 `route_tools -> rewrite_query` 主链。V2 仍复用旧文件中的少量分类与实体提取函数，因此不能直接删除 V1 文件。

### 3. ToolResult 与工具层

主要工具包括项目扫描、代码搜索、文件读取、本地知识库搜索和可选 Chroma 搜索。统一 executor：

- 只允许注册工具；
- 校验参数和路径边界；
- 识别 success、empty、failed、skipped；
- 避免相同工具参数重复执行；
- 把异常变成可观察结果和 Trace，而不是污染 Evidence。

### 4. Evidence pipeline

```text
ToolResult / 用户补充
  -> Evidence adapter
  -> normalize + deduplicate
  -> filter accepted/rejected
  -> deterministic ranking
  -> E1...En citation IDs
  -> accepted top 8 for Prompt
  -> citation validation
```

过滤检查空内容、来源、工具失败、显式文件匹配、本地关键词匹配与向量 relevance 阈值。排序考虑来源类型、直接项目证据、显式实体、相关度、locator 和跨来源支持。rejected Evidence 不丢弃，而是保留拒绝原因。

`validate_answer_evidence` 检查引用是否存在、是否 accepted、是否在 Prompt top-k 内，以及无 accepted Evidence 时是否出现强结论。它已接入页面观察和离线评测，但当前生产回答不会因校验失败而二次阻断或自动重写。

### 5. 多轮 session state

State 除诊断字段外，还包含：

- `session_id`、`turn_id`、`turn_index` 与 `messages`；
- accumulated symptoms/environment/missing information；
- confirmed facts、eliminated causes、user actions；
- pending question、awaiting input、previous run ID。

用户回答澄清问题时，系统在同一 session 创建新 turn/run，合并而不是覆盖已确认信息，并把用户反馈作为 Evidence。每一轮都有新的 Trace 和 RunMetrics。

### 6. SQLite checkpoint 与 Streamlit 恢复

`sessions` 表每个 session 保存一行最新完整 JSON State、最新 run、turn index、schema version 和时间戳。Streamlit 可列出最近 20 个会话，让用户显式恢复或删除。页面刷新后不会自动选择旧会话；需要用户手动恢复。

### 7. Trace 与指标

`TraceEvent` 记录 ID、类型、名称、状态、时间、耗时、输入/输出摘要、错误和 metadata。`RunMetrics` 汇总节点、工具、LLM、storage、失败、fallback、重试和最慢事件；`SessionMetrics` 聚合多轮 runs。Streamlit 展示运行/会话摘要、节点顺序、工具耗时和事件详情。

### 8. 测试和评测

```bash
python -m pytest -q
python -m tests.eval_agent --mode regression
python -m tests.eval_agent --mode challenge
```

当前本地记录：pytest 108 passed、regression 25/25、challenge 14/14。这里只表示当前确定性测试集全部通过，不代表真实工程准确率 100%。评测还输出耗时、工具调用、fallback、Evidence 数量和 citation validation 等指标。

## 五、面试官可能怎么问

### 1. 这算 Agent 还是固定工作流？

它是受约束的 workflow Agent：能根据 State 分支、生成 Investigation Plan、执行多工具并基于 Evidence 决策，但工具选择和排序仍有确定性规则，不是完全开放的自主 ReAct。这样更适合当前本地工程排障场景的可控性和回归测试。

### 2. 如何降低幻觉？

先用工具获取事实，再统一 Evidence；过滤失败和弱相关证据，只把 accepted top-k 放进 Prompt；回答使用 `E1...En`；校验 citation 状态和范围；证据不足则追问；LLM 失败时降级而不是伪造结果。

### 3. 多轮信息如何避免覆盖？

`merge_user_turn` 按字段合并列表和嵌套环境，去重累计事实，并保留 previous run。消息和 Evidence 跨轮保留，当前轮诊断字段与 Trace 则重新初始化。

### 4. 为什么不用 LangGraph 自带 checkpointer？

当前需求是本地、显式、每 session 最新 State 的简单持久化，因此用了可审计的 SQLite store。它不是通用 LangGraph checkpoint history，也没有每 node 快照；后续如果需要中断恢复和并发执行，可再评估原生 checkpointer。

### 5. 外部 Chroma 不可用怎么办？

向量工具返回 failed/empty 的 `ToolResult`，不会产生有效 Evidence；流程仍可依赖项目文件和本地知识库。embedding 路径、模型和 collection 必须与向量库匹配。

### 6. citation validation 是否保证结论真的正确？

它能保证引用 ID、accepted 状态、top-k 范围和若干确定性一致性，不等于语义蕴含或专家事实验证。因此不能宣称每条结论都被模型级 entailment 证明。

### 7. 评测 25/25 和 14/14 说明什么？

说明当前固定 regression/challenge 数据集没有回归。数据规模小、规则特征明显，且没有真实生产工单和人工专家评分，所以不能外推为生产准确率。

### 8. 最大工程亮点是什么？

不是单一模型调用，而是将 service、LangGraph、ToolResult、Evidence、session persistence、Trace 和 evaluation 做成一条可测试的闭环，并保留失败降级和旧 schema 兼容。

## 六、面试表达模板

### 30 秒

我做了一个 LangGraph 工程排障 Agent。它先生成调查计划，调用项目扫描、代码搜索、文件读取和 RAG 工具，再把结果统一成 Evidence，经过过滤、排序和引用校验后回答；证据不足会追问。系统还支持多轮 session、SQLite 手动恢复、运行 Trace，以及 regression/challenge 自动评测。

### 1 分钟

项目解决的是普通 RAG 不擅长直接理解代码仓库的问题。我把流程拆成请求规范化、故障分类、信息检查、调查计划、工具执行、证据评估和答案生成。所有工具输出先成为结构化 ToolResult，再转换为 EvidenceItem，做去重、过滤、排序和 citation validation。多轮状态保存用户消息、确认事实和排除原因，并用 SQLite 保存最新 checkpoint；Streamlit 可以手动恢复。为了验证升级没有破坏能力，我补了 108 项 pytest 和两套离线评测。

## 七、当前限制

- 只提供 CLI 和 Streamlit，没有 FastAPI 或 Docker 部署。
- SQLite 面向本地单机，不是分布式数据库，也没有多用户权限。
- 页面恢复是用户显式操作，不会自动恢复上次会话。
- 工具计划和 Evidence 排序包含启发式规则，不是学习型 planner/reranker。
- citation validation 是结构和规则校验，不是语义蕴含模型。
- Trace 是本地 State/页面能力，没有 LangSmith、OpenTelemetry、告警或实时流式传输。
- checkpoint 只保存每个 session 的最新 State，不提供逐节点历史回放。

面试中应准确陈述这些边界，不把未来扩展说成当前能力。
