# 项目总结

## 项目概况

- 名称：Agentic Engineering Assistant
- 当前版本：2.3.0
- 定位：面向本地代码仓库和工程资料的证据驱动排障 Agent
- 入口：CLI、Streamlit

## 核心流程

LangGraph V2 将一次诊断拆成请求规范化、故障分类、信息检查、Investigation Plan、工具执行、Evidence 评估和答案生成。信息或证据不足时生成澄清问题并等待下一轮输入，不再使用 V1 `route_tools/rewrite_query` 作为默认主链。

工具执行统一产生 `ToolResult`；项目文件、本地知识库、外部 Chroma 和用户反馈统一转换为 `EvidenceItem`。Evidence 经过去重、规则过滤、确定性排序和 citation 编号，回答只使用 accepted top-k，并由 validation 检查引用一致性。

## 工程能力

- `src.agent.service` 统一 CLI、Streamlit 和恢复入口。
- Session State 累计消息、症状、环境、事实、排除原因和用户操作。
- SQLite 保存每个 session 的最新完整 checkpoint；Streamlit 支持手动恢复与删除。
- TraceEvent 记录 workflow/node/tool/LLM/storage，RunMetrics 和 SessionMetrics 提供运行聚合。
- LLM 或外部 Chroma 失败时隔离错误并降级，不破坏已完成诊断结果。
- JSONL 历史、Markdown 报告和离线评测用于复盘。

## 技术亮点

1. 把工程排障建模为显式、有限预算的结构化工作流。
2. 用 ToolResult/EvidenceItem 解耦工具执行与答案生成。
3. 用可解释过滤、排序和 citation validation 约束证据使用。
4. 支持跨请求多轮状态与 SQLite checkpoint 兼容恢复。
5. 用本地 Trace 和自动化评测建立可观察、可回归的工程闭环。

## 当前验证

- pytest：108 passed
- regression：25/25
- challenge：14/14

这些结果只说明当前仓库测试和固定离线用例通过，不代表真实工程场景准确率 100%。

## 当前边界

项目是本地单机应用，没有 FastAPI、Docker、分布式数据库、LangSmith 或实时流式 Trace。Evidence 规则不是语义蕴含模型，SQLite 只保存每个 session 的最新 State，页面恢复需要用户显式选择。

## 汇报顺序

建议按“问题背景 → LangGraph 工作流 → ToolResult/Evidence → 多轮 checkpoint → Trace/评测 → 限制”讲解，突出可控性、证据链和工程验证，而不是夸大为生产级自治系统。
