# 项目汇报总结

## 一句话介绍

这是一个基于 LangGraph 的工程资料智能排障 Agent，能够自动判断工程问题类型，调用项目扫描、源码搜索、文件读取、本地知识库检索等工具，并结合 LLM 生成基于证据的排障分析报告。

## 为什么做这个项目

真实工程排障通常需要综合项目结构、依赖文件、源码、README、环境变量配置和经验文档。普通问答模型容易直接给模板建议，缺少对当前项目证据的检查，也容易在关键文件不存在时胡编分析。

这个项目的目标是构建一个可追踪、可解释、可评估的 Agent 工作流，让工程问题分析过程更接近真实排障流程。

## 系统整体流程

1. 用户输入工程问题。
2. `plan_task` 判断任务类型。
3. `route_tools` 根据任务类型选择工具节点。
4. 工具节点读取项目结构、源码、文件或知识库。
5. `judge_context_enough` 判断上下文是否足够。
6. 如果不足，`rewrite_query` 改写查询并重新检索。
7. `analyze_problem` 汇总分析依据。
8. `generate_answer` 调用 LLM 生成证据化报告。
9. Streamlit 页面展示最终报告和执行轨迹。

## 核心模块说明

- `src/graph/state.py`：定义 Agent 状态，包括用户问题、任务类型、检索上下文、工具历史、命中文件、缺失实体、重试次数等。
- `src/graph/nodes.py`：实现任务分类、工具节点、上下文判断、query rewrite、分析和回答生成。
- `src/graph/workflow.py`：使用 LangGraph StateGraph 组装条件边工作流。
- `src/tools/`：实现项目扫描、源码搜索、文件读取和知识库检索。
- `src/llm/client.py`：封装 DeepSeek / OpenAI-compatible LLM 调用。
- `streamlit_app.py`：提供可视化交互页面。
- `tests/eval_agent.py`：自动评估 Agent 流程正确性。

## 技术亮点

- 使用 LangGraph 条件边实现动态工具路由。
- 支持多轮检索和 query rewrite。
- 设计 `context_enough` 判断，决定是否继续检索。
- 设计 `key_entities` / `missing_entities`，避免分析不存在的文件。
- 将项目证据和知识库经验建议区分开，降低 LLM 胡编风险。
- 提供 Streamlit 页面展示执行轨迹。
- 提供自动评估脚本，9 条测试用例全部通过。

## 难点与解决方案

## 难点 1：如何避免 LLM 胡编

解决方案：从用户问题中提取明确实体，例如 `docker-compose.yml`。如果项目证据中没有命中，就写入 `missing_entities`，并在 Prompt 中要求 LLM 必须说明证据不足。

## 难点 2：如何判断是否需要再次检索

解决方案：设计 `judge_context_enough`，综合判断 `matched_files`、`retrieved_context`、失败提示和缺失实体。如果不足，则进入 `rewrite_query`，最多重试 2 次。

## 难点 3：如何让工具调用过程可解释

解决方案：所有工具调用都写入 `tool_history`，命中文件写入 `matched_files`，查询改写写入 `query_history`，页面直接展示这些状态。

## 当前测试结果

自动评估脚本覆盖 9 条测试用例：

```text
Total: 9
Passed: 9
Failed: 0
Pass rate: 100.0%
```

## 如何向面试官介绍这个项目

可以这样介绍：

这个项目不是简单调用大模型回答问题，而是用 LangGraph 搭了一个工程排障 Agent。它会先判断问题类型，再动态选择工具，比如扫描项目结构、搜索源码、读取 README 或 requirements、检索本地知识库。检索后会判断上下文是否足够，如果不足就改写查询重新检索。为了避免胡编，我做了 `missing_entities` 机制，如果用户问的文件不存在，Agent 会明确说明没有证据。最后再把项目证据和知识库经验交给 LLM，生成结构化排障报告。项目还提供 Streamlit 页面和自动评估脚本，目前 9 条回归用例全部通过。
