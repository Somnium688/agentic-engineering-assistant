# 简历与面试描述

## 项目名称

Agentic Engineering Assistant｜基于 LangGraph 的工程排障 Agent

## 简历项目描述

基于 LangGraph 构建本地工程排障 Agent，将问题分析、调查计划、项目/RAG 工具调用和证据评估组织为结构化工作流；统一 ToolResult 与 EvidenceItem，完成证据去重、过滤、排序及 citation validation。实现多轮 Session State、SQLite checkpoint、Streamlit 会话恢复和本地 Trace 指标，并通过 pytest 与 regression/challenge 离线评测保障迭代稳定性。

## 推荐简历要点

- 设计 LangGraph 结构化诊断流程与有限预算 Investigation Plan，编排项目扫描、代码搜索、文件读取和 RAG 工具。
- 建立统一 Evidence pipeline，以可解释规则完成去重、过滤、排序、top-k 和引用一致性检查，证据不足时主动追问。
- 实现跨请求多轮状态与 SQLite checkpoint，支持 Streamlit 手动恢复会话；以 TraceEvent、RunMetrics 和 SessionMetrics 复盘执行质量。
- 建立自动化验证：108 项 pytest、25 条 regression、14 条 challenge 当前全部通过；该结果仅代表固定本地测试集。

## 技术栈

Python、LangGraph、Streamlit、SQLite、Chroma、DeepSeek/OpenAI-compatible API、pytest。

## 30 秒口述版

我做了一个面向代码仓库的 LangGraph 排障 Agent。它先生成调查计划并调用工程工具，再把结果统一成 Evidence 做过滤、排序和引用校验；证据不足会追问。项目还支持多轮 session、SQLite 手动恢复和运行 Trace，并用 pytest 和两套离线评测保证升级不回归。

## 表述边界

当前是本地单机项目，不要描述为已提供 FastAPI、Docker、分布式数据库、LangSmith 或语义蕴含模型；离线用例全通过也不等于生产准确率 100%。
