# 工程资料智能排障 Agent：项目审计总报告

> 审计基线：当前工作区真实源码与配置；审计日期：2026-07-12。本文只描述已确认实现，无法从仓库确认的部署行为标记为“未确认”。

## 1. 项目定位与完成度

项目定位是面向 Python 工程资料、启动、依赖、环境变量和日志问题的智能排障助手。它以 LangGraph 编排规则分类、项目文件检索、本地关键词知识库、外部 Chroma 向量库和 DeepSeek LLM，并通过 Streamlit/CLI 输出报告。

当前版本字符串为 V1.3.1（`src/main.py`、`src/graph/workflow.py`）。整体已形成可运行原型：主链路、真实文件工具、两类 RAG、有限重试、LLM 降级、历史报告和规则型评测均已实现；但诊断领域状态、真正多轮会话、结构化证据、统一异常、可观测性仍缺失。综合判断约处于“功能完整的演示型工作流 Agent”，尚不是可长期维护的工程化排障 Agent。

## 2. 主要技术栈

- Python、LangGraph `StateGraph`
- Streamlit 与交互式 CLI
- OpenAI Python SDK 调用 DeepSeek OpenAI-compatible API
- Chroma、LangChain、HuggingFace Embeddings、sentence-transformers
- 本地 Markdown/TXT 关键词检索
- JSONL 历史与 Markdown 报告
- JSON 测试集与自定义评测脚本

依赖定义见 `requirements.txt`、`requirements-dev.txt`；环境变量模板见 `.env.example`。

## 3. 已实现的核心能力

1. `plan_task` 基于关键词完成七类故障/问题分类。
2. `route_tools` 通过条件边选择首轮检索节点。
3. `scan_project_tree`、`search_code_files`、`read_text_file` 操作真实工作区，并有路径越界保护。
4. `search_knowledge_base` 检索 `data/knowledge_base/`。
5. `search_vector_knowledge_base` 连接外部持久化 Chroma。
6. `judge_context_enough` 识别缺失实体并决定是否改写查询。
7. `rewrite_query` 最多触发两轮补充检索。
8. `generate_answer` 用证据约束 Prompt；LLM 失败时返回规则答案。
9. Streamlit 展示状态、上下文、工具轨迹、命中文件和历史报告。
10. 25 个回归用例和 14 个挑战用例可由 `tests/eval_agent.py` 重复执行。

## 4. 最主要的技术问题

1. **状态不是诊断模型**：没有症状、设备、环境、假设、调查计划、已执行步骤、已排除原因、置信度和风险等级。
2. **证据链不结构化**：工具、错误和 RAG 都返回拼接字符串；无检索阈值、重排、证据一致性检查和可验证引用。
3. **不是真正多轮排障**：每次提交创建新 State；历史只是运行记录，不能恢复并延续诊断。
4. **路由和充分性判断硬编码**：大量关键词、文件名和固定模板集中于 `src/graph/nodes.py`。
5. **工程可靠性不足**：除 LLM 外无统一超时；无工具重试、结构化错误、节点指标或总执行预算。
6. **测试证明力有限**：主要验证关键词和“至少调用一个预期工具”，未严格验证参数、路径、异常恢复和诊断正确性。

## 5. 保留与优先升级

最值得保留：显式 LangGraph 编排、真实工作区工具、路径安全、项目证据/外部知识的概念区分、有限检索循环、LLM 降级、历史报告以及现有评测数据集。

最需优先升级：结构化诊断 State、结构化 ToolResult/Evidence、明确的调查计划与证据评估、统一异常边界，以及可验证的节点路径测试。

## 6. 优先级结论

### P0

- 统一 State 初始化，消除 Streamlit、CLI、评测脚本三份重复。
- 建立 `ToolResult`、`EvidenceItem`、`ErrorInfo`。
- 将分类、信息完整性、调查计划、证据评估显式化为节点。
- 增加图级循环/调用预算和统一异常边界。
- 建立真正的 pytest 单元与路径测试，固定依赖版本。

### P1

- RAG 融合、阈值、重排、引用和结论—证据一致性检查。
- LangGraph checkpoint、thread/session ID、诊断状态恢复。
- 节点、工具、LLM 的耗时、次数和错误指标。

### P2

- Streamlit 流式进度、引用跳转、置信度和风险展示。
- FastAPI/Docker、CI、配置分层、数据集版本与人工质量评测。

## 7. V2.0～V2.4 路线

| 版本 | 主题 | 核心结果 |
|---|---|---|
| V2.0 | 诊断工作流重构 | 结构化 State；分类、信息完整性、计划、调查、证据评估显式节点；保持现有工具可运行 |
| V2.1 | 工具与 RAG 深融 | 结构化证据、混合检索、过滤、重排、引用、一致性检查 |
| V2.2 | 多轮状态管理 | 主动追问、checkpoint、会话恢复、步骤与假设持续更新 |
| V2.3 | 评测与可观测性 | 单元/路径/异常测试，时延、调用、成本、检索与诊断质量指标 |
| V2.4 | 页面与工程化 | UI 解耦、FastAPI 可选层、Docker、CI、配置与文档收口 |

详细依据见同目录 `01`～`08` 文档。
