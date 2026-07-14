# Agentic Engineering Assistant

> 一个面向本地工程项目理解与故障排查的 Agent 助手，通过任务分类、工具调用、证据检索和多轮状态管理生成可追溯诊断报告。

当前版本：**2.3.0**

Agentic Engineering Assistant 是一个基于 LangGraph 的工程排障 Agent。系统面向真实本地代码仓库，将问题理解、信息完整性检查、调查计划、工具执行、RAG 检索、Evidence 评估、回答生成与 Trace 记录组织为一条可复盘的诊断链路，并通过 Streamlit 提供多轮交互与会话恢复能力。

它关注的不是一次性生成“可能正确”的回答，而是让每条诊断结论能够回到项目文件、知识库结果或用户补充信息，便于开发者核验、继续调查和复现过程。

## 核心能力

- **工程项目理解**：扫描目录、搜索代码、读取文件，建立当前仓库的结构与上下文。
- **Agent 工作流**：对请求进行规范化、任务分类和信息检查，再生成有限步骤的 Investigation Plan。
- **RAG 与证据检索**：统一检索本地知识库和可选 Chroma 向量库，并将结果适配为结构化 Evidence。
- **Evidence Pipeline**：完成证据规范化、去重、过滤、确定性排序、top-k 选择与引用校验。
- **多轮状态管理**：累计症状、环境、已确认事实、已排除原因和待补信息；信息不足时主动追问。
- **工具调用**：通过统一执行器调用项目扫描、代码搜索、文件读取和知识检索工具，并隔离失败结果。
- **Checkpoint 与恢复**：使用 SQLite 保存每个 session 的最新完整 State，支持显式恢复和继续诊断。
- **Trace / Observability**：记录 workflow、node、tool、LLM、storage、validation 事件，聚合 run/session 指标。

## 技术架构

```mermaid
flowchart TB
    U[用户输入] --> UI[Streamlit UI]
    UI --> S[Agent Service]
    S --> G[LangGraph Workflow]
    G --> W[任务分类 / 信息检查 / 调查计划 / 工具执行 / Evidence 评估]

    W --> SCAN[项目扫描与代码搜索]
    W --> READ[文件读取]
    W --> RAG[RAG 检索 / Chroma]
    SCAN --> E[Evidence Pipeline]
    READ --> E
    RAG --> E
    E --> VALIDATE[Evidence 过滤、排序与引用验证]
    VALIDATE --> REPORT[可追溯诊断报告]

    S <--> DB[(SQLite Checkpoint)]
    G -. TraceEvent .-> OBS[Trace / Observability]
    OBS --> REPORT
```

系统以 `src/agent/service.py` 作为统一服务入口，Streamlit、CLI 和离线评测复用同一套 LangGraph 诊断流程。各层职责如下：

- **交互层**：接收问题、展示多轮消息、诊断详情、Evidence、工具状态与运行观测数据。
- **服务层**：创建或恢复 State，调用工作流，追加会话消息，聚合指标并按需持久化。
- **编排层**：使用 LangGraph 表达任务分类、追问分支、调查计划、工具执行、Evidence 评估和回答生成。
- **工具与检索层**：访问本地项目文件、Markdown 知识库和可选 Chroma 向量库。
- **证据层**：把多来源结果统一为 Evidence，完成筛选、排序、top-k 与引用一致性校验。
- **存储与观测层**：保存 SQLite checkpoint，并记录 workflow/node/tool/LLM/storage/validation TraceEvent。

详细设计见 [系统架构](docs/architecture.md) 与 [LangGraph 工作流](docs/workflow.md)。

## Agent Workflow

```mermaid
flowchart LR
    A[normalize_request] --> B[classify_fault]
    B --> C[check_information]
    C -->|信息不足| D[ask_clarification]
    C -->|可开始调查| E[build_investigation_plan]
    E --> F[execute_investigation]
    F --> G[evaluate_evidence]
    G -->|证据不足| D
    G -->|可生成结论| H[generate_answer_v2]
    D --> X((END))
    H --> X
```

工作流在信息或证据不足时结束当前轮并向用户追问，下一次显式输入会开启新 turn。调查计划采用有限步骤和工具调用预算，避免不可控的无限自主循环；回答只使用通过筛选的 top-k Evidence，LLM 不可用时可退化为规则型回答。

## 核心技术说明

### LangGraph

- **解决什么问题**：将多阶段诊断过程建模为带条件分支的有状态图，统一管理节点执行、追问和终止路径。
- **为什么使用**：工程排障不是单次 Prompt，而是具有明确状态迁移和决策边界的流程；图结构比散落的条件调用更容易测试、观测和维护。

### Agent Workflow

- **解决什么问题**：把任务分类、信息检查、调查计划、工具执行、证据评估和回答生成串成可重复执行的诊断协议。
- **为什么使用**：有限步骤与调用预算能够控制成本和行为边界，同时保留 Agent 根据问题类型选择调查路径的能力。

### RAG

- **解决什么问题**：从当前项目和工程知识中检索与问题相关的上下文，减少仅依赖模型参数记忆产生的泛化回答。
- **为什么使用**：工程诊断必须结合仓库中的真实文件、依赖和配置；检索结果还能作为报告中的可核验证据来源。

### Chroma

- **解决什么问题**：为可选的外部工程知识提供持久化向量检索能力，并返回带相关度的候选内容。
- **为什么使用**：Chroma 适合本地原型和离线知识库场景，接入成本低；同时系统将其设计为可失败依赖，不影响基础文件检索和规则降级路径。

### Evidence Pipeline

- **解决什么问题**：统一项目文件、本地知识库、向量检索和用户补充，处理重复、低相关、失败或不可引用的结果。
- **为什么使用**：RAG 命中不等于证据可靠；显式的规范化、过滤、排序和引用校验可以让诊断依据更透明，并保留 rejected Evidence 及原因用于复盘。

### SQLite Checkpoint

- **解决什么问题**：保存每个 session 的最新完整 State，使多轮诊断能够在页面刷新或进程重启后由用户显式恢复。
- **为什么使用**：SQLite 无需独立服务，适合本地单机项目；State schema 校验与 upsert 机制也便于控制兼容性和数据边界。

### Trace

- **解决什么问题**：记录 workflow、node、tool、LLM、storage 和 validation 的状态、耗时、摘要与错误，并聚合运行和会话指标。
- **为什么使用**：Agent 的质量不仅取决于最终文本，还取决于执行路径、工具成功率、fallback 和证据使用情况；结构化 Trace 能支撑调试、演示和离线评测。

## Demo 展示

以下截图按一次完整产品演示的顺序组织，均来自当前 Streamlit 应用。

### 1. 首页

提供示例问题、会话管理与统一问题输入入口。

![Agentic Engineering Assistant 首页](docs/images/01_home.png)

### 2. Agent 诊断报告

报告展示用户问题、已确认事实、可能原因、建议步骤、证据来源、置信度与风险提示。

![Agent 诊断报告](docs/images/07_diagnosis_report.png)

### 3. 信息不足主动追问

当关键上下文缺失时，工作流暂停调查并明确列出实际命令、完整错误、运行环境和工作目录等待补信息。

![信息不足主动追问](docs/images/02_clarification.png)

### 4. Investigation Plan

诊断详情展示结构化调查步骤、目标工具、目标文件和执行状态。

![Investigation Plan](docs/images/03_investigation_plan.png)

### 5. Evidence Pipeline

证据面板展示 Evidence ID、采纳状态、来源、定位信息和内容摘要，并可继续查看完整证据与工具结果。

![Evidence Pipeline](docs/images/04_evidence_pipeline.png)

### 6. Multi-turn Session

会话状态持续累计新信息、已确认事实和判断变化；侧边栏支持选择并恢复历史 checkpoint。

![Multi-turn Session](docs/images/05_multi_turn_session.png)

### 7. Observability

运行观测页展示总耗时、节点数、工具与 LLM 调用、fallback、错误数、引用验证和简化执行路径。

![Trace 与 Observability](docs/images/06_observability.png)

完整讲解顺序见 [Demo Script](docs/demo_script.md)。

## 项目结构

```text
agentic_engineering_assistant/
├── src/
│   ├── agent/           # 统一运行、持久化与恢复服务
│   ├── graph/           # State、工作流与 LangGraph 节点
│   ├── evidence/        # Evidence 规范化、过滤、排序与验证
│   ├── retrieval/       # ToolResult 到 Evidence 的适配
│   ├── storage/         # SQLite session checkpoint
│   ├── observability/   # TraceEvent 与 run/session 指标
│   ├── tools/           # 项目扫描、代码搜索、文件读取与 RAG 工具
│   ├── llm/             # OpenAI 兼容 LLM 客户端
│   ├── models/          # 诊断、会话与 Evidence 数据模型
│   ├── core/            # 版本与集中配置
│   └── utils/           # JSONL 历史与 Markdown 报告
├── data/
│   └── knowledge_base/  # 本地 Markdown 工程知识库
├── docs/                # 架构、工作流、Evidence、演示与面试文档
├── tests/               # 单元、集成、UI、回归与挑战用例
├── outputs/             # SQLite、历史记录和报告等运行产物
├── eval_results/        # 离线评测产物
├── streamlit_app.py     # Streamlit 应用入口
├── requirements.txt
└── requirements-dev.txt
```

## 环境与运行

建议使用 Python 3.10 或 3.11，并在虚拟环境中安装依赖。

### 1. 安装

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

如需运行测试，再安装开发依赖：

```powershell
pip install -r requirements-dev.txt
```

### 2. 配置 `.env`

```powershell
Copy-Item .env.example .env
```

至少按需要配置 LLM；未提供 API Key 或 LLM 调用失败时，主流程仍可使用规则型回答运行。

```dotenv
DEEPSEEK_API_KEY=your_api_key_here
DEEPSEEK_BASE_URL=https://api.deepseek.com
DEEPSEEK_MODEL=deepseek-chat
```

向量 RAG 为可选能力，可通过 `.env` 配置 Chroma 目录、collection 和 embedding 模型。完整模板见 [.env.example](.env.example)。

### 3. 启动

```powershell
streamlit run streamlit_app.py
```

也可以通过 CLI 执行单轮诊断：

```powershell
python -m src.main
```

### 4. 测试

```powershell
pytest
```

可选的离线回归与挑战评测：

```powershell
python -m tests.eval_agent --mode regression
python -m tests.eval_agent --mode challenge
```

## 关键配置

| 变量 | 用途 | 默认行为 |
| --- | --- | --- |
| `DEEPSEEK_API_KEY` | LLM API Key | 缺失时使用规则型降级回答 |
| `DEEPSEEK_BASE_URL` | OpenAI 兼容 API 地址 | `https://api.deepseek.com` |
| `DEEPSEEK_MODEL` | Chat 模型 | `deepseek-chat` |
| `VECTOR_RAG_CHROMA_DIR` | Chroma 持久化目录 | 未配置时尝试项目已有候选路径 |
| `VECTOR_RAG_COLLECTION_NAME` | Chroma collection | 由向量检索工具读取 |
| `EMBEDDING_MODEL_NAME` / `EMBEDDING_MODEL` | embedding 模型名 | 支持两种变量名 |
| `EMBEDDING_MODEL_LOCAL_PATH` | 本地 embedding 模型路径 | 可选 |
| `HF_HUB_OFFLINE` | Hugging Face 离线模式 | `.env.example` 中为 `1` |
| `TRANSFORMERS_OFFLINE` | Transformers 离线模式 | `.env.example` 中为 `1` |
| `AGENT_SESSION_STORE_PATH` | SQLite checkpoint 路径 | `outputs/sessions/sessions.db` |

## 工程质量与验证

测试覆盖工作流与服务、多轮 State、SQLite checkpoint、工具执行、Evidence 处理、向量 RAG、Trace 指标、配置版本及 Streamlit 关键交互。离线评测进一步检查任务完成、证据数量、引用有效性、工具失败与 fallback 等指标。

相关文档：

- [Evidence Pipeline](docs/evidence_pipeline.md)
- [多轮会话与 SQLite Checkpoint](docs/multiturn_sessions.md)
- [Trace 与运行指标](docs/observability.md)
- [面试技术指南](docs/interview_technical_guide.md)
- [项目简历描述](docs/resume_description.md)

## 运行边界

- 当前面向本地单机工程项目，不包含 HTTP API、容器部署或分布式存储。
- Chroma 与 LLM 都是可失败的外部依赖；工具错误会被结构化隔离，LLM 可进入规则型 fallback。
- Evidence filtering/ranking 使用可解释的确定性工程规则，不是语义蕴含模型或学习型 reranker。
- SQLite 仅保存每个 session 的最新 State，不提供多用户权限、每轮历史版本或增强型并发控制。
- Trace 保存在运行 State/SQLite checkpoint 中，当前未接入 LangSmith、OpenTelemetry 或实时外部观测平台。
