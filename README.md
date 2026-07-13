# Agentic Engineering Assistant

当前应用版本：**2.3.0**

Agentic Engineering Assistant 是一个面向本地工程项目理解与排障的 LangGraph Agent。它把问题规范化、故障分类、信息完整性检查、调查计划、工具执行、Evidence 评估和受证据约束的回答组织成可复盘工作流，并提供 CLI、Streamlit、多轮会话、SQLite checkpoint、运行 Trace 和离线评测。

## 核心能力

- 扫描项目、搜索代码、读取文件并检索本地知识库。
- 可选连接外部 Chroma 向量库；不可用时以失败结果隔离并继续降级。
- 将项目文件、本地知识库、向量知识库和用户补充统一为结构化 Evidence。
- 对 Evidence 规范化、去重、规则过滤、确定性排序，Prompt 默认只使用 accepted top 8。
- Evidence 不足时生成澄清问题；LLM 不可用时提供规则型降级回答。
- 在同一 session 中累计消息、事实、症状、环境、排除原因和待补信息。
- 将最新完整 State 保存至本地 SQLite，并支持用户显式选择恢复。
- 记录 workflow、node、tool、LLM、storage 等 TraceEvent，聚合 run/session 指标。
- 保存 JSONL 历史和 Markdown 运行报告，执行 regression/challenge 离线评测。

## 技术栈

Python、LangGraph、LangChain、OpenAI 兼容客户端（DeepSeek Chat API）、Streamlit、SQLite、Chroma、Hugging Face embeddings、sentence-transformers、pytest。

## 系统架构

```mermaid
flowchart TB
    U[用户] --> CLI[CLI: src.main]
    U --> UI[Streamlit]
    CLI --> S[Agent Service]
    UI --> S
    S --> G[LangGraph V2 Workflow]
    G --> T[工程工具执行器]
    T --> P[项目文件]
    T --> K[本地知识库]
    T --> C[可选 Chroma]
    G --> E[Evidence Pipeline]
    E --> L[LLM / 规则降级回答]
    S --> DB[(SQLite sessions.db)]
    S --> O[Trace 与运行指标]
    CLI --> R[JSONL / Markdown 报告]
    UI --> R
```

核心入口由 `src/agent/service.py` 统一，CLI 和页面不各自实现诊断流程。版本与默认配置分别集中在 `src/core/version.py` 和 `src/core/config.py`。详见 [架构说明](docs/architecture.md)。

## LangGraph V2 工作流

```mermaid
flowchart LR
    A[normalize_request] --> B[classify_fault]
    B --> C[check_information]
    C -->|信息不足| D[ask_clarification]
    C -->|可以调查| E[build_investigation_plan]
    E --> F[execute_investigation]
    F --> G[evaluate_evidence]
    G -->|证据不足| D
    G -->|可回答| H[generate_answer_v2]
    D --> X((END))
    H --> X
```

调查计划是有限步骤列表，工具调用受默认 8 次预算约束，不是无限自主循环。仓库保留旧图用于显式回滚，但默认入口使用 V2。详见 [工作流说明](docs/workflow.md)。

## Evidence 处理链路

```mermaid
flowchart LR
    A[ToolResult / 用户补充] --> B[Evidence 适配]
    B --> C[规范化与去重]
    C --> D[规则过滤]
    D --> E[accepted / rejected]
    E --> F[确定性排序与 E1..En]
    F --> G[accepted top-k]
    G --> H[回答 Prompt]
    H --> I[引用一致性校验/离线评测]
```

过滤依据包括空内容、无效来源、工具失败、显式文件匹配、关键词匹配和向量相关度阈值。排序是透明的工程规则，不是语义蕴含模型；rejected Evidence 会保留及记录原因。详见 [Evidence Pipeline](docs/evidence_pipeline.md)。

## 多轮会话与 SQLite 恢复

```mermaid
flowchart LR
    A[新问题] --> B[创建 session / turn]
    B --> C[运行 V2 工作流]
    C --> D[追加 assistant message]
    D --> E[(保存最新完整 State)]
    E --> F[最近会话列表]
    F -->|用户显式选择恢复| G[加载兼容 State]
    G --> H[合并新一轮输入]
    H --> C
```

默认数据库为 `outputs/sessions/sessions.db`，可用 `AGENT_SESSION_STORE_PATH` 覆盖。系统兼容旧 State schema，并拒绝未知的未来 schema。页面不会自动恢复上次会话；SQLite 也不是分布式或多用户数据库。详见 [多轮会话说明](docs/multiturn_sessions.md)。

## Trace 与运行指标

每轮运行记录带 `run_id`、`session_id`、`turn_id` 的结构化事件，包含事件类型、名称、状态、时间、耗时、摘要、错误和 metadata。聚合指标包括事件/节点/工具/LLM/storage 数量、成功/空/失败计数、总耗时、最慢事件/工具、错误、警告、重试和 fallback 标志，并提供跨轮 session 汇总。

这是本地运行完成后的内存/State 观测能力，不包含 LangSmith、OpenTelemetry、告警系统或实时流式 Trace。详见 [可观测性说明](docs/observability.md)。

## Streamlit 功能

- 新建会话、提交问题、继续当前多轮会话。
- 列出最近 20 个 checkpoint，手动恢复或删除会话。
- 展示回答、调查计划、结构化 Evidence、工具状态和信息完整性。
- 展示运行/会话指标、节点顺序、工具耗时与 Trace 详情。
- 保存 SQLite checkpoint、JSONL 历史和 Markdown 报告。

页面布局没有实时 token 流式输出，也不会在刷新后自动选中旧会话。

## 安装与启动

建议使用 Python 3.10 或 3.11。

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
pip install -r requirements-dev.txt
Copy-Item .env.example .env
```

CLI：

```powershell
python -m src.main
```

Streamlit：

```powershell
streamlit run streamlit_app.py
```

没有 `DEEPSEEK_API_KEY` 或 LLM 调用失败时，主流程仍可用规则型回答运行；向量检索依赖可访问的 Chroma 数据与 embedding 模型。

## 环境变量

| 变量 | 用途 | 默认/行为 |
| --- | --- | --- |
| `DEEPSEEK_API_KEY` | LLM API key | 缺失时走降级回答 |
| `DEEPSEEK_BASE_URL` | OpenAI 兼容 API 地址 | `https://api.deepseek.com` |
| `DEEPSEEK_MODEL` | Chat 模型 | `deepseek-chat` |
| `VECTOR_RAG_CHROMA_DIR` | Chroma 持久化目录 | 未配置时尝试项目既有候选路径 |
| `VECTOR_RAG_COLLECTION_NAME` | Chroma collection | 工具按配置解析 |
| `EMBEDDING_MODEL_NAME` / `EMBEDDING_MODEL` | embedding 模型名 | 支持二者 |
| `EMBEDDING_MODEL_LOCAL_PATH` | 本地 embedding 路径 | 可选 |
| `HF_HUB_OFFLINE` | Hugging Face 离线模式 | `.env.example` 为 `1` |
| `TRANSFORMERS_OFFLINE` | Transformers 离线模式 | `.env.example` 为 `1` |
| `AGENT_SESSION_STORE_PATH` | Streamlit session SQLite 路径 | 默认 `outputs/sessions/sessions.db` |

## 测试与评测

```powershell
python -m pytest -q
python -m tests.eval_agent --mode regression
python -m tests.eval_agent --mode challenge
```

当前本地验收记录：

- pytest：108 passed
- regression：25/25
- challenge：14/14

这些数字表示仓库当前确定性测试和离线用例通过情况，不代表真实工程场景准确率 100%。评测结果写入 `eval_results/`。

## 项目目录

```text
agentic_engineering_assistant/
├── src/
│   ├── agent/           # 统一运行与恢复服务
│   ├── core/            # 应用版本与集中默认配置
│   ├── evidence/        # 规范化、过滤、排序、引用校验
│   ├── graph/           # State、V1/V2 节点与 LangGraph
│   ├── models/          # 诊断、会话、Evidence 数据模型
│   ├── observability/   # TraceEvent 与指标聚合
│   ├── retrieval/       # ToolResult 到 Evidence 的适配
│   ├── storage/         # SQLite session checkpoint
│   ├── tools/           # 项目、代码、文件、RAG 工具
│   └── utils/           # JSONL 历史与 Markdown 报告
├── data/knowledge_base/ # 本地 Markdown 知识库
├── docs/                # 正式说明与历史升级记录
├── tests/               # pytest、regression、challenge
├── outputs/             # sessions、history、reports 运行产物
├── eval_results/        # 离线评测 JSON
├── streamlit_app.py     # Streamlit 入口
├── requirements.txt
└── requirements-dev.txt
```

## 已知限制

- 仅面向本地单机运行；没有 FastAPI、Docker 或分布式数据库。
- 外部 Chroma 的可用性依赖路径、collection、embedding 模型与本地资源匹配。
- Evidence filtering/ranking 是确定性启发式规则，不是语义蕴含或学习排序模型。
- 调查计划按有限预算执行，不是开放式自主 ReAct 循环。
- checkpoint 只保存每个 session 的最新 State；没有自动恢复、版本回滚历史或并发锁增强。
- Trace 不实时流式传输，也未接入 LangSmith、OpenTelemetry 或长期指标存储。
- LLM 失败会降级，降级回答的表达能力低于可用 LLM 时。

## 后续扩展方向

可在后续独立版本评估 API 服务、容器化、并发存储、实时事件流、外部可观测平台、学习型 reranker/语义一致性模型、更丰富的报告导出和更大规模人工标注评测集；这些能力当前均未实现。
