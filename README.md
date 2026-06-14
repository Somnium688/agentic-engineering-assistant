# Agentic Engineering Assistant

Agentic Engineering Assistant 是一个基于 LangGraph 的工程资料智能排障 Agent。它面向真实工程项目，能够扫描项目结构、搜索源码、读取文件、检索本地知识库，并可接入第一个 RAG 项目构建的 Chroma 向量库，最终生成有证据约束的问答结果和 Markdown 报告。

当前仓库是正式独立 Agent 项目，可以单独配置、运行和评估。外部 Chroma 向量库是可选增强能力；即使没有外部 Chroma，Agent 仍可使用项目扫描、源码搜索、文件读取、本地知识库检索和 LLM 报告生成。

## 项目背景

普通 RAG 项目擅长从知识库中检索资料，但工程排障和项目理解还需要读取项目结构、定位源码、检查关键文件，并判断当前证据是否足够回答问题。本项目的目标是把 RAG 能力扩展为工程化 Agent：先查证据，再组织上下文，最后生成可复盘的工程分析报告。

第一个 RAG 项目负责知识库构建、embedding 生成和 Chroma 持久化；当前 Agent 项目负责 LangGraph 工作流、工具编排、防胡编机制、交互页面、历史记录、Markdown 报告和评估体系。两个项目通过外部 Chroma 目录松耦合连接。

## 技术栈

- Python
- 推荐 Python 3.10 或 3.11
- LangGraph
- LangChain 工具接口
- Chroma
- sentence-transformers
- DeepSeek Chat API
- Streamlit
- dotenv
- Markdown

## 核心功能

- 项目扫描：读取项目结构，理解目录和模块分布。
- 源码搜索：根据用户问题定位相关源码、配置或文档。
- 文件读取：读取关键文件内容，为回答提供证据。
- 本地知识库检索：检索当前项目沉淀的说明、经验和面试材料。
- 外部 Chroma 检索：读取第一个 RAG 项目的向量知识库。
- `context_enough` 判断：判断上下文是否足够，决定是否继续检索。
- `missing_entities` 记录：标记未被证据覆盖的关键实体，降低胡编风险。
- Streamlit 页面：提供可演示的交互入口。
- 历史记录保存：保留问题、回答和运行过程，便于复盘。
- Markdown 报告保存：生成结构化项目分析报告。
- regression / challenge 评估：验证核心能力稳定性和复杂问题处理能力。

## 项目结构

```text
agentic_engineering_assistant/
├── src/                         # Agent 核心逻辑、工具和工作流
├── docs/                        # 项目总结、面试材料、版本日志、简历描述
├── tests/                       # regression / challenge 评估入口
├── streamlit_app.py             # Streamlit 页面入口
├── requirements.txt             # 运行依赖
├── requirements-dev.txt         # 开发和测试依赖
├── .env.example                 # 环境变量示例
├── .gitignore                   # Git 排除规则
├── outputs/                     # 历史记录和 Markdown 报告输出
└── eval_results/                # 评估结果输出
```

## 系统架构

系统分为四层：

1. 交互层：Streamlit 接收用户问题并展示回答。
2. 编排层：LangGraph 维护 State，控制节点执行和条件路由。
3. 工具层：封装项目扫描、源码搜索、文件读取、本地知识库检索和 Chroma 检索。
4. 生成层：LLM 基于工具证据生成回答，并保存历史记录和 Markdown 报告。

## LangGraph 工作流

工作流围绕 State 运转。State 保存用户问题、历史消息、项目扫描结果、源码搜索结果、文件读取结果、本地知识库检索结果、Chroma 检索结果、`context_enough`、`missing_entities` 和最终回答。

条件边根据 State 决定下一步：如果缺少项目结构，就扫描项目；如果需要代码证据，就搜索源码或读取文件；如果需要背景知识，就检索本地知识库或外部 Chroma；如果 `context_enough` 为真，就进入最终回答和报告生成。

## 工具调用机制

工具节点遵循“先收集证据，再生成回答”的原则。项目扫描提供目录级上下文，源码搜索定位相关文件，文件读取补充代码细节，本地知识库提供项目说明，Chroma 检索补充外部 RAG 知识。LLM 不直接猜测项目事实，而是基于工具返回的上下文生成最终回答。

## 本地知识库与外部 Chroma

本地知识库保存当前 Agent 项目的说明、工程经验、面试材料和可复用背景信息，适合回答架构、设计思路、版本演进和汇报类问题。

外部 Chroma 向量库由第一个 RAG 项目构建。当前 Agent 通过环境变量读取其持久化目录：

```env
VECTOR_RAG_CHROMA_DIR=../rag_agent_knowledge_assistant/data/chroma
VECTOR_RAG_COLLECTION_NAME=knowledge_base
```

这种设计让第一个 RAG 项目专注知识库构建，当前 Agent 项目专注工具编排和问答生成。没有外部 Chroma 时，当前 Agent 仍可独立运行基础能力。

## 防胡编机制

`context_enough` 用于判断当前证据是否足够回答问题。如果证据不足，Agent 会继续检索、搜索或读取文件，而不是直接输出确定结论。

`missing_entities` 用于记录问题中尚未被证据覆盖的模块、函数、配置项或评估指标。最终回答需要显式说明这些限制，避免把推测写成事实。

## 评估体系

项目包含两类评估：

- regression：25 条，用于核心回归测试，覆盖项目扫描、源码搜索、文件读取、检索和报告保存。
- challenge：14 条，用于模糊和边界问题测试，覆盖跨模块理解、多工具协作、上下文不足和防胡编场景。

最近一次本地 DeepSeek API 环境评估结果：

- regression：25/25，100.0%
- challenge：14/14，100.0%
- overall：39/39，100.0%

常用评估命令：

```bash
python -m tests.eval_agent --mode regression
python -m tests.eval_agent --mode challenge
python -m tests.eval_agent --mode all
```

具体结果以本地运行 `python -m tests.eval_agent --mode all` 为准。

## 项目演示

Streamlit 页面：

![Streamlit 页面](docs/images/streamlit_home.png)

Agent 回答与证据展示：

![Agent 回答](docs/images/agent_answer.png)

Regression 评估结果：

![Regression 评估结果](docs/images/eval_regression.png)

Challenge 评估结果：

![Challenge 评估结果](docs/images/eval_challenge.png)

## 输出目录

Agent 会保存用户问题、回答内容和生成的 Markdown 报告。历史记录用于回看交互过程，Markdown 报告用于项目汇报、面试展示和评估复盘。

`outputs/` 和 `eval_results/` 是运行产物目录。仓库会保留这些目录结构，但不会上传历史记录、报告文件和评估 JSON；目录中的 `.gitkeep` 只用于在 Git 中保留空目录。

## Quick Start

推荐使用 Python 3.10 或 3.11。

1. 创建并激活虚拟环境：

```bash
python -m venv .venv
```

Windows PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
```

macOS / Linux:

```bash
source .venv/bin/activate
```

2. 安装普通运行依赖：

```bash
pip install -r requirements.txt
```

3. 复制 `.env.example` 为 `.env`，并填写 `DEEPSEEK_API_KEY`。

Windows PowerShell:

```powershell
Copy-Item .env.example .env
```

macOS / Linux:

```bash
cp .env.example .env
```

4. 如需外部 Chroma 检索，先准备第一个 RAG 项目并构建 `data/chroma`。

5. 启动 Streamlit：

```bash
streamlit run streamlit_app.py
```

6. 可选 CLI 入口：

```bash
python -m src.main
```

## 开发与测试依赖

普通运行只需要安装主依赖：

```bash
pip install -r requirements.txt
```

如果需要运行单元测试或开发测试，再安装开发依赖：

```bash
pip install -r requirements-dev.txt
```

## 示例问题

- 这个项目的整体架构是什么？
- LangGraph 工作流有哪些节点？
- 当前 Agent 如何决定是否继续调用工具？
- `context_enough` 和 `missing_entities` 如何避免胡编？
- 当前项目如何接入第一个 RAG 项目的 Chroma 向量库？
- regression 和 challenge 评估分别验证什么？
- 请生成一份适合面试讲解的 Markdown 项目报告。

## 后续优化方向

- 增加更细粒度的工具调用轨迹展示。
- 为最终回答增加更严格的证据引用。
- 优化 Chroma 检索召回、重排序和阈值策略。
- 扩展 challenge 评估集，覆盖更多真实工程排障问题。
- 增强报告模板，支持更多导出格式。
