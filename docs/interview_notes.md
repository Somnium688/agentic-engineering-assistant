# 面试问答速记

> Agentic Engineering Assistant 2.3.0

## 1. 项目是什么？

基于 LangGraph 的本地工程排障 Agent。它生成 Investigation Plan，调用项目与 RAG 工具，把 ToolResult 统一成 EvidenceItem，再依据 accepted Evidence 回答或追问。

## 2. 为什么用 LangGraph？

流程包含结构化 State、多个可观察节点和两个条件分支：信息不足时追问，Evidence 足够时回答。LangGraph 比把逻辑塞进单个 Prompt 更便于测试和追踪。

## 3. 当前主工作流是什么？

`normalize_request -> classify_fault -> check_information -> build_investigation_plan -> execute_investigation -> evaluate_evidence -> generate_answer_v2`。`check_information` 和 `evaluate_evidence` 都可能转到 `ask_clarification`。旧 V1 route/rewrite 图只保留回滚，不是默认主链。

## 4. ToolResult 和 EvidenceItem 有什么区别？

ToolResult 描述一次工具执行及 success/empty/failed/skipped 状态；EvidenceItem 描述可用于诊断的来源、位置、内容、相关度、状态和 citation。失败 ToolResult 不会成为有效 Evidence。

## 5. 如何降低幻觉？

Evidence 先规范化去重，再按来源、工具状态、实体匹配和相关度过滤，随后确定性排序。Prompt 默认只使用 accepted top 8，答案引用 `E1...En`，validation 检查引用存在、状态和范围；不足时追问。

## 6. 多轮如何实现？

Session State 保存 messages、turn/run 链、累计症状与环境、确认事实、排除原因和待回答问题。新输入通过字段级合并进入同一 session，不是单轮历史展示。

## 7. 如何持久化和恢复？

SQLite 每个 session 保存最新完整 State。Streamlit 列出最近会话，用户可手动恢复或删除；不会自动恢复，也不是分布式数据库。

## 8. 可观测性做了什么？

TraceEvent 记录 workflow、node、tool、LLM、storage 的状态与耗时；RunMetrics 汇总单轮，SessionMetrics 汇总多轮。页面展示节点顺序、工具耗时和失败/fallback。

## 9. 如何评测？

pytest 当前 108 passed；regression 25/25；challenge 14/14。评测还统计工具、耗时、fallback、Evidence 和 citation 指标。这是固定离线用例结果，不是生产准确率。

## 10. 最大限制是什么？

工具计划与 Evidence 排序仍含启发式规则；citation validation 不是语义蕴含；只有本地 SQLite 和 Streamlit，没有 FastAPI、Docker、LangSmith、分布式存储或实时 Trace。

## 11. 一分钟介绍

我把普通 RAG 升级成了工程排障工作流：LangGraph 先分析信息并生成调查计划，工具执行结果统一转换成 Evidence，经过过滤、排序和引用校验后再交给 LLM；证据不足则追问。系统支持真正的多轮 State、SQLite checkpoint 和 Streamlit 手动恢复，并用 Trace、运行指标、pytest 与两套离线评测形成闭环。
