# 版本演进摘要

> 本文件用于求职与项目讲解，不替代 `docs/upgrade_v2/` 中按任务保存的详细历史记录。当前应用版本为 2.3.0。

## V1：可运行工程问答原型

- 建立项目扫描、代码搜索、文件读取、本地知识库与外部 Chroma 工具。
- 用 LangGraph V1 条件路由组织工具调用、上下文判断和有限查询改写。
- 提供 CLI、Streamlit、JSONL 历史、Markdown 报告和初版离线评测。

V1 graph 目前只作为显式回滚兼容保留，不是默认主流程。

## V2.0：结构化诊断工作流

- 默认切换为 `normalize -> classify -> information check -> plan -> execute -> evidence evaluation -> answer/clarification`。
- 引入 Diagnosis State、Investigation Plan、ToolResult、工具 registry/executor 与运行预算。
- 明确信息不足追问、工具失败隔离和规则型 LLM fallback。

## V2.1：Evidence Pipeline

- 将项目、本地知识库和 Chroma 结果统一为 EvidenceItem。
- 实现 Evidence 规范化、去重、可解释过滤、确定性排序和稳定 citation ID。
- Prompt 仅使用 accepted top-k；增加 citation validation 和离线一致性评测。

## V2.2：多轮会话与 Checkpoint

- 增加 messages、turn/run 链和累计诊断事实等 Session State。
- 支持继续上一轮 State，保留 Evidence 和 citation 语义。
- 使用 SQLite 保存每个 session 的最新完整 State，兼容旧 schema。
- Streamlit 支持最近会话列表、手动恢复与删除。

## V2.3：Trace、指标与评测

- 引入 TraceEvent，覆盖 workflow、node、tool、LLM、storage 等事件。
- 聚合 RunMetrics 和 SessionMetrics，并在 Streamlit 展示运行观测信息。
- 离线评测增加耗时、工具失败、fallback、Evidence 和 citation 等指标。

## V2.4：配置、文档与低风险清理

- 统一应用版本 2.3.0、State schema、评测报告 schema 和默认配置来源。
- 更新 README、架构、工作流、Evidence、多轮、可观测性及求职材料。
- 审计目录并清理缓存、一次性日志和经哈希确认的重复评测副本。

## 当前验证与边界

- pytest：108 passed
- regression：25/25
- challenge：14/14

上述结果是当前固定测试集记录，不代表生产准确率。当前没有 FastAPI、Docker、分布式数据库、LangSmith 或实时流式 Trace；页面会话恢复需要用户显式操作。
