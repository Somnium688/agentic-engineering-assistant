# 当前 Agent 工作流分析

## 1. Agent 类型结论

当前是**规则驱动的工作流 Agent**，不是标准 ReAct Agent，也不是 ReAct/工作流混合：LLM 不负责逐步选择工具、生成工具参数或观察结果后自主循环；工具由 `task_type` 和硬编码条件边决定。LLM 只在最终 `generate_answer` 节点生成报告。

## 2. 当前 State

`src/graph/state.py:EngineeringAssistantState` 包含：

```text
user_question, task_type,
retrieved_context, knowledge_context, vector_context,
analysis, final_answer,
tool_history, matched_files, vector_matched_files,
key_entities, missing_entities,
search_query, query_history,
retry_count, max_retry, context_enough
```

不存在 `messages`，也不存在 reducers、Annotated 消息合并或 checkpoint 配置。

## 3. 节点输入与输出

所有节点输入和输出名义上均为 `EngineeringAssistantState`；路由函数输出节点名字符串。

| 节点 | 读取的关键字段 | 主要写入字段 | 真实作用 |
|---|---|---|---|
| `plan_task` | `user_question` | `task_type`、实体、空上下文、重试初值 | 关键词分类与实体提取 |
| `route_tools` | 全 State | 无 | 图内占位节点 |
| `scan_project` | 类型、查询、实体 | 项目上下文、工具/文件轨迹 | 扫目录、搜入口、读入口/依赖/README |
| `search_imports` | `search_query` | 同上 | 读 requirements 并搜索 import/from |
| `search_env_config` | `search_query` | 同上 | 读 `.env.example` 并搜索配置词 |
| `read_source_files` | `search_query` | 同上 | 读四个核心图文件 |
| `retrieve_context` | 类型、问题、查询 | 同上 | 日志/文档/通用兜底检索 |
| `search_knowledge_base` | 类型、问题、缺失实体 | `knowledge_context` 等 | 条件式本地关键词 RAG |
| `search_vector_knowledge_base` | 类型、问题/查询 | `vector_context`、来源 | 条件式 Chroma RAG |
| `judge_context_enough` | 上下文、实体、文件 | `context_enough`、`missing_entities` | 启发式证据充分性判断 |
| `rewrite_query` | 类型、问题、缺失实体 | 新查询、历史、重试数；清空部分上下文 | 固定词表查询改写 |
| `analyze_problem` | 类型、上下文、轨迹 | `analysis` | 固定模板形成规则分析 |
| `generate_answer` | 全部证据和分析 | `final_answer` | LLM 报告或规则降级答案 |

## 4. 当前实际工作流

```mermaid
flowchart TD
    A([START]) --> P[plan_task<br/>规则分类/实体提取]
    P --> R[route_tools]
    R -->|结构| RS[read_source_files]
    R -->|启动| SP[scan_project]
    R -->|依赖| SI[search_imports]
    R -->|环境| SE[search_env_config]
    R -->|日志/文档/通用| RC[retrieve_context]
    RS --> K[search_knowledge_base]
    SP --> K
    SI --> K
    SE --> K
    RC --> K
    K --> V[search_vector_knowledge_base]
    V --> J[judge_context_enough]
    J -->|足够| AN[analyze_problem]
    J -->|不足且 retry < max_retry| Q[rewrite_query]
    J -->|不足但达到上限| AN
    Q --> R
    AN --> G[generate_answer]
    G --> Z([END])
```

普通边和条件边定义于 `src/graph/workflow.py:41-77`。首个条件路由为 `route_tools`；第二个为 `route_after_judge`。

## 5. 工具与 RAG 循环

查询不足时，`rewrite_query` 增加 `retry_count`，清空 `retrieved_context`、`matched_files`，再回到首轮工具路由。`knowledge_context`、`vector_context`、`tool_history` 没有清空，因此跨轮累积；这会造成重复工具记录和上下文增长。`max_retry` 默认 2，可避免正常情况下无限循环，但没有 LangGraph recursion limit、总耗时或工具调用预算。

每轮首轮工具之后固定经过两个 RAG 节点，但节点可能按任务类型直接返回原 State。向量 RAG 查询取 `search_query`，否则用原问题；本地 RAG 拼接查询、问题、缺失实体和任务类型。

## 6. 最终答案流程

`analyze_problem` 先按任务类型生成固定分析文本。`generate_answer` 将规则答案、调试信息和 Prompt 组装；Prompt 包含项目上下文、本地知识、向量知识、缺失实体和证据约束。`call_llm` 成功时输出 LLM 报告并附调试信息；失败时输出规则模板及失败原因。

## 7. 已实现与隐式能力边界

| 能力 | 状态 | 说明 |
|---|---|---|
| 故障分类 | 已显式实现 | `plan_task` 七类关键词分类 |
| 信息完整性判断 | 部分显式实现 | `judge_context_enough` 主要检查文件名/字符串，不是语义完整性 |
| 主动追问 | 未实现 | 证据不足仍改写检索，达到上限后直接回答 |
| 候选原因生成 | 部分/模板化 | `analyze_problem` 固定任务模板；LLM 可在最终 Prompt 中生成，但未保存结构化候选 |
| 调查计划 | 未实现 | 最终答案可能写“建议步骤”，但图中没有计划节点或计划 State |
| 证据评估 | 初级启发式 | 无来源可信度、相关度阈值、矛盾和结论支持度 |
| 风险检查 | 未实现 | Prompt 无专门风险等级/危险命令审查节点 |
| 参数化工具决策 | 未实现 | 路由由代码固定，LLM 不选工具 |

## 8. 重复与循环风险

- 相同复合节点在每次重试中再次执行，`tool_history` 会重复。
- 多个节点重复扫描目录、读取 README/requirements 和搜索相同文件。
- 本地/向量上下文跨轮累积，而项目上下文被清空，证据生命周期不一致。
- 达到最大重试后即使证据不足也进入回答，可能产生“带免责声明的弱结论”。
- 当前上限避免了已知循环，但未来增加动态分支时保护不足。
