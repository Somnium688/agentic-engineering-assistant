# 工程资料智能排障 Agent 项目面试准备用技术说明

> 基于当前仓库真实代码整理，文件名、函数名、流程和限制均以现有实现为准。本文面向实习面试准备，重点帮助把项目讲清楚、讲真实、讲出工程价值。

## 一、项目整体背景和目标

### 1. 这个项目解决什么问题

`Agentic Engineering Assistant` 是一个面向工程项目资料理解和排障问答的 Agent。它解决的问题不是单纯“从知识库里问答”，而是当用户遇到工程问题时，系统能先去当前项目里找证据，例如项目结构、源码、配置、README、本地知识库和可选的外部 Chroma 向量库，然后基于证据生成排障分析报告。

项目当前能处理的典型问题包括：

- 项目结构解释：例如 `state.py`、`nodes.py`、`workflow.py`、`main.py` 各自负责什么。
- 依赖安装问题：例如 `ModuleNotFoundError: No module named dotenv`。
- 环境变量 / API Key 问题：例如 `DEEPSEEK_API_KEY`、`.env`、`load_dotenv` 相关排查。
- 项目启动问题：例如 `python -m src.main` 或 `streamlit run streamlit_app.py` 无法启动。
- README / 文档问答。
- 报错日志通用分析。
- 缺失文件防胡编：例如用户问 `docker-compose.yml`，项目中没有该文件时，系统会说明证据不足。

### 2. 为什么要做工程资料智能排障 Agent

普通 RAG 项目通常回答“资料里有没有某段知识”，但工程排障经常需要组合多类证据：

- 先看项目目录和入口文件。
- 再查依赖、环境变量、import、README。
- 必要时读取关键源码。
- 再结合经验知识或外部知识库。
- 最后判断证据是否足够，避免模型直接猜。

所以本项目把 RAG 检索扩展成 LangGraph 多节点工作流：先分类问题，再路由工具，工具结果写入 State，最后由 LLM 生成有证据约束的回答。

### 3. 它和普通 RAG 问答系统有什么区别

普通 RAG 的主链路通常是：

用户问题 -> 检索知识库 -> 拼接上下文 -> LLM 回答。

本项目的链路是：

用户问题 -> `plan_task` 分类 -> LangGraph 条件路由 -> 项目扫描 / 源码搜索 / 文件读取 / 本地知识库 / 外部 Chroma -> `judge_context_enough` 判断证据是否足够 -> 必要时 `rewrite_query` 重试 -> `analyze_problem` 分析 -> `generate_answer` 生成报告。

核心区别：

- 有 `EngineeringAssistantState` 保存任务类型、上下文、工具历史、命中文件、缺失实体、重试次数等状态。
- 有多个工具节点，不只是向量检索。
- 有条件边和重试逻辑。
- 有 `context_enough` 和 `missing_entities` 防胡编机制。
- 有 Streamlit 页面、历史记录和 Markdown 报告。
- 但当前不是成熟多智能体系统，也不是完整 ReAct Agent。

### 4. 它适合什么业务场景

适合以下场景：

- 内部工程项目问答和新人上手。
- 本地代码库结构理解。
- 常见依赖、启动、环境变量问题排查。
- 工程文档、README、源码、经验笔记联合检索。
- 面试或学习场景下展示 Agent 工程化能力。

当前不适合直接说成生产级线上排障系统，因为它还没有权限体系、线上监控、任务持久化、复杂多轮记忆和完整生产数据接入。

### 5. 一句适合面试的介绍

我做了一个基于 LangGraph 的工程资料智能排障 Agent，它会根据用户问题自动扫描项目、搜索源码、读取文件、检索本地知识库和外部 Chroma 向量库，并通过 `context_enough` 和 `missing_entities` 控制证据边界，最终生成可复盘的工程排障报告。

## 二、项目目录结构和核心文件作用

### 主要目录结构

```text
agentic_engineering_assistant/
├── src/
│   ├── main.py
│   ├── graph/
│   │   ├── state.py
│   │   ├── nodes.py
│   │   └── workflow.py
│   ├── tools/
│   │   ├── project_scanner_tool.py
│   │   ├── code_search_tool.py
│   │   ├── file_reader_tool.py
│   │   ├── rag_search_tool.py
│   │   └── vector_rag_tool.py
│   ├── llm/
│   │   └── client.py
│   └── utils/
│       └── history_manager.py
├── streamlit_app.py
├── tests/
│   ├── eval_agent.py
│   ├── eval_cases.json
│   ├── challenge_cases.json
│   └── test_vector_rag_tool.py
├── data/
│   └── knowledge_base/
│       ├── agent_project_notes.md
│       ├── python_env_notes.md
│       └── troubleshooting_notes.md
├── docs/
│   ├── architecture.md
│   ├── demo_script.md
│   ├── interview_notes.md
│   ├── project_summary.md
│   ├── resume_description.md
│   └── version_log.md
├── outputs/
│   ├── history/
│   └── reports/
├── eval_results/
├── README.md
├── requirements.txt
├── requirements-dev.txt
├── .env.example
└── .gitignore
```

### 核心文件说明

| 文件 | 作用 |
|---|---|
| `src/main.py` | CLI 主入口，调用 `build_workflow()`，初始化 State，执行 `app.invoke(...)`，打印任务类型、分析过程、最终回答，并调用 `save_run_outputs(...)` 保存历史和报告。 |
| `src/graph/state.py` | 定义 `EngineeringAssistantState(TypedDict)`，是 LangGraph 节点间共享状态。 |
| `src/graph/workflow.py` | 定义 `build_workflow()`，用 `StateGraph(EngineeringAssistantState)` 注册节点、普通边、条件边，并 `compile()` 成可执行图。 |
| `src/graph/nodes.py` | 项目最核心逻辑文件，包含任务分类、路由函数、工具节点、上下文充分性判断、查询改写、分析和回答生成。 |
| `src/tools/project_scanner_tool.py` | 提供 `scan_project_tree(root_dir=".")`，扫描当前项目目录结构，带有路径安全限制和忽略目录。 |
| `src/tools/code_search_tool.py` | 提供 `search_code_files(keyword, root_dir=".")`，在项目文本文件中按关键词搜索。 |
| `src/tools/file_reader_tool.py` | 提供 `read_text_file(file_path)`，读取当前项目内文本文件，最多显示前 200 行。 |
| `src/tools/rag_search_tool.py` | 提供 `search_knowledge_base(query, kb_dir="data/knowledge_base")`，对本地 Markdown / txt 知识库做关键词检索。 |
| `src/tools/vector_rag_tool.py` | 提供 `search_vector_knowledge_base(query, top_k=3, persist_dir=None)`，接入外部或本地 Chroma 持久化目录，使用 HuggingFace embeddings 查询。 |
| `src/llm/client.py` | 提供 `call_llm(prompt)`，通过 OpenAI-compatible API 调 DeepSeek，默认模型 `deepseek-chat`，`temperature=0.2`。 |
| `src/utils/history_manager.py` | 提供 `save_history_record()`、`load_history_records()`、`clear_history()`、`save_markdown_report()`、`save_run_outputs()`，用于历史和 Markdown 报告。 |
| `streamlit_app.py` | Streamlit 页面入口，包含 `build_initial_state()`、`run_agent()`，展示核心状态、最终报告、检索上下文、工具历史、命中文件和历史记录。 |
| `tests/eval_agent.py` | 自动评测脚本，加载 regression / challenge 用例，调用 LangGraph，统计各项指标并写入 `eval_results/`。 |
| `tests/eval_cases.json` | 25 条 regression 测试集，覆盖结构解释、依赖、环境变量、启动、文档、缺失文件、向量知识库等。 |
| `tests/challenge_cases.json` | 14 条 challenge 测试集，覆盖模糊启动、模糊 key、缺失配置、Chroma 查询、工具轨迹、防胡编等。 |
| `tests/test_vector_rag_tool.py` | 手动测试外部向量知识库检索的脚本式文件，定义 `main()` 循环查询若干关键词；当前不是 pytest 断言测试。 |
| `data/knowledge_base/*.md` | 本地知识库资料，供 `rag_search_tool.py` 关键词检索。 |
| `docs/*.md` | 项目架构、演示、简历、面试、版本日志等文档。 |
| `outputs/history/agent_history.jsonl` | 本地运行历史记录。当前仓库里存在运行产物，但 `.gitignore` 配置了不上传输出文件。 |
| `outputs/reports/*.md` | 每次运行生成的 Markdown 报告。 |
| `eval_results/*.json` | 本地评测结果 JSON。 |
| `README.md` | 项目说明、启动方式、架构、评估命令和示例问题。 |
| `.env.example` | 环境变量示例，包括 `DEEPSEEK_API_KEY`、`VECTOR_RAG_CHROMA_DIR`、`EMBEDDING_MODEL_NAME` 等。 |
| `.gitignore` | 排除 `.env`、`.venv/`、`outputs/*`、`eval_results/*`、`data/chroma/`、`chroma_db/` 等运行产物。 |

### 占位或非核心逻辑文件

- `src/__init__.py`、`src/graph/__init__.py`、`src/tools/__init__.py`、`src/llm/__init__.py`、`src/utils/__init__.py`、`tests/__init__.py` 只包含包说明字符串，当前未实现实际业务逻辑。
- `outputs/.gitkeep`、`outputs/history/.gitkeep`、`outputs/reports/.gitkeep`、`eval_results/.gitkeep` 只是保留目录结构的占位文件。
- `__pycache__/` 和 `.pyc` 是 Python 缓存，不是项目源码逻辑。

## 三、从用户输入问题到最终回答的完整技术流程

### 1. CLI 链路

文件：`src/main.py`

1. 用户运行：

```bash
python -m src.main
```

2. `main()` 通过 `input(...)` 接收 `user_question`。
3. 调用 `build_workflow()` 构建 LangGraph。
4. 初始化 State，字段包括 `user_question`、`task_type`、`retrieved_context`、`tool_history`、`retry_count`、`context_enough` 等。
5. 执行：

```python
result = app.invoke({...})
```

6. 打印：

- `result["task_type"]`
- `result["analysis"]`
- `result["final_answer"]`

7. 调用 `save_run_outputs(result)` 保存历史和报告。

### 2. Streamlit 链路

文件：`streamlit_app.py`

1. 用户运行：

```bash
streamlit run streamlit_app.py
```

2. 页面文本框 `st.text_area("用户问题", key="question")` 接收问题。
3. 点击 `开始分析` 后调用 `run_agent(question)`。
4. `run_agent()` 内部执行：

```python
app = build_workflow()
return app.invoke(build_initial_state(user_question))
```

5. 页面调用 `save_run_outputs(result)` 保存报告和历史。
6. 页面展示：

- 任务类型
- `context_enough`
- 重试次数
- 命中文件数量
- `missing_entities`
- 最终回答
- `retrieved_context`
- `knowledge_context`
- `vector_context`
- `tool_history`
- `matched_files`
- `vector_matched_files`
- `query_history`
- `analysis`

### 3. LangGraph 节点流转

文件：`src/graph/workflow.py`

`build_workflow()` 中真实节点如下：

```text
plan_task
route_tools
scan_project
search_imports
search_env_config
read_source_files
retrieve_context
search_knowledge_base
search_vector_knowledge_base
judge_context_enough
rewrite_query
analyze_problem
generate_answer
```

完整边关系：

```text
START
 -> plan_task
 -> route_tools
 -> 条件路由到以下之一：
    - scan_project
    - search_imports
    - search_env_config
    - read_source_files
    - retrieve_context
 -> search_knowledge_base
 -> search_vector_knowledge_base
 -> judge_context_enough
 -> 条件路由：
    - context_enough=True 或 retry_count >= max_retry -> analyze_problem
    - 否则 -> rewrite_query -> route_tools
 -> generate_answer
 -> END
```

### 4. 每一步输入输出

| 步骤 | 文件 / 函数 | 输入 | 输出 / State 更新 |
|---|---|---|---|
| 初始化 | `src/main.py` 或 `streamlit_app.py` 的 `build_initial_state()` | 用户问题字符串 | 初始 State。 |
| 任务分类 | `nodes.py::plan_task(state)` | `user_question` | 写入 `task_type`、`key_entities`，清空上下文和工具记录。 |
| 工具路由 | `nodes.py::route_tools(state)` | `task_type` | 返回下一个工具节点名。 |
| 路由中转节点 | `nodes.py::route_tools_node(state)` | State | 原样返回 State。 |
| 项目扫描 | `nodes.py::scan_project(state)` | `search_query`、`key_entities` | 调用 `scan_project_tree()`、`search_code_files()`、`read_text_file()`，写入 `retrieved_context`、`tool_history`、`matched_files`。 |
| 依赖搜索 | `nodes.py::search_imports(state)` | `search_query` | 读取 `requirements.txt`，搜索 `import`、`from`、`langgraph` 等，写入 State。 |
| 环境配置搜索 | `nodes.py::search_env_config(state)` | `search_query` | 读取 `.env.example`，搜索 API Key、`load_dotenv`、Chroma 配置等，写入 State。 |
| 核心源码读取 | `nodes.py::read_source_files(state)` | `search_query` | 读取 `src/graph/state.py`、`src/graph/nodes.py`、`src/graph/workflow.py`、`src/main.py`。 |
| 通用补充检索 | `nodes.py::retrieve_context(state)` | `task_type`、`search_query` | 针对日志、文档、通用问题补充 README、requirements、核心源码等。 |
| 本地知识库 | `nodes.py::search_knowledge_base_node(state)` | `task_type`、`user_question`、`missing_entities` | 调用 `search_knowledge_base()`，写入 `knowledge_context`，同时追加到 `retrieved_context`。 |
| 外部 Chroma | `nodes.py::search_vector_knowledge_base_node(state)` | `task_type`、`user_question` 或 `search_query` | 调用 `search_vector_knowledge_base()`，写入 `vector_context`、`vector_matched_files`、`matched_files`、`tool_history`。 |
| 上下文判断 | `nodes.py::judge_context_enough(state)` | `retrieved_context`、`matched_files`、`key_entities`、`vector_matched_files` | 写入 `context_enough` 和 `missing_entities`。 |
| 判断后路由 | `nodes.py::route_after_judge(state)` | `context_enough`、`retry_count`、`max_retry` | 返回 `analyze_problem` 或 `rewrite_query`。 |
| 查询改写 | `nodes.py::rewrite_query(state)` | `task_type`、`missing_entities`、`user_question` | 写入新的 `search_query`、追加 `query_history`、`retry_count + 1`，清空部分上下文。 |
| 问题分析 | `nodes.py::analyze_problem(state)` | 上述所有上下文 | 写入 `analysis`。 |
| 答案生成 | `nodes.py::generate_answer(state)` | `analysis`、`retrieved_context`、`knowledge_context`、`vector_context` 等 | 构造 Prompt，调用 `call_llm()`；失败时使用规则回答；写入 `final_answer`。 |
| 保存产物 | `history_manager.py::save_run_outputs(state)` | 最终 State | 保存 Markdown 报告和 JSONL 历史。 |

### 5. State 如何流转

LangGraph 每个节点接收一个 `EngineeringAssistantState` 字典，并返回更新后的字典。项目中大量使用：

```python
return {**state, "field": new_value}
```

工具节点通过 `_update_tool_state(...)` 统一写入：

- `retrieved_context`
- `tool_history`
- `matched_files`

本地知识库额外写入：

- `knowledge_context`

向量知识库额外写入：

- `vector_context`
- `vector_matched_files`

判断节点写入：

- `context_enough`
- `missing_entities`

最终生成节点写入：

- `final_answer`

## 四、LangGraph 相关实现讲解

### 1. 为什么使用 LangGraph，而不是普通 LangChain Chain

这个项目有明显的状态机特征：不同问题需要不同工具，工具结果会影响下一步是否继续检索，证据不足时需要查询改写并重试。普通 Chain 更像线性流水线，而 LangGraph 更适合表达：

- 多节点流程。
- 条件边路由。
- 循环重试。
- 共享 State。
- 每个节点职责清晰。

本项目的 `workflow.py::build_workflow()` 明确使用 `StateGraph`、`add_node()`、`add_edge()`、`add_conditional_edges()`。

### 2. State 是怎么定义的

文件：`src/graph/state.py`

```python
class EngineeringAssistantState(TypedDict):
    """Shared state passed between LangGraph nodes."""
```

它是 `TypedDict`，不是 Pydantic Model。它只做类型约束，不做复杂校验。

### 3. State 字段说明

| 字段 | 作用 |
|---|---|
| `user_question` | 用户输入问题。 |
| `task_type` | 任务分类结果，例如依赖安装问题、环境变量问题、项目启动问题等。 |
| `retrieved_context` | 项目扫描、源码搜索、文件读取、本地知识库等聚合上下文。 |
| `knowledge_context` | `data/knowledge_base` 本地知识库检索结果。 |
| `vector_context` | 外部 Chroma 向量库检索结果。 |
| `analysis` | `analyze_problem` 节点生成的过程分析。 |
| `final_answer` | 最终回答。 |
| `tool_history` | 工具节点调用记录。 |
| `matched_files` | 从项目上下文和检索结果中提取的命中文件。 |
| `vector_matched_files` | 向量知识库返回的 source 列表。 |
| `key_entities` | 从用户问题中抽取出的显式文件或实体，例如 `README.md`、`Dockerfile`。 |
| `missing_entities` | 用户提到但当前证据没覆盖的实体。 |
| `search_query` | 当前检索查询。 |
| `query_history` | 查询改写历史。 |
| `retry_count` | 已重试次数。 |
| `max_retry` | 最大重试次数，初始为 2。 |
| `context_enough` | 当前证据是否足够进入最终分析。 |

### 4. 当前有哪些 Node

真实节点都在 `src/graph/nodes.py`：

- `plan_task`：规则关键词分类。
- `route_tools_node`：路由前的 pass-through 节点。
- `scan_project`：扫描项目结构和启动相关文件。
- `search_imports`：依赖和 import 搜索。
- `search_env_config`：环境变量和 API Key 搜索。
- `read_source_files`：读取 LangGraph 核心源码。
- `retrieve_context`：通用补充检索。
- `search_knowledge_base_node`：本地知识库检索。
- `search_vector_knowledge_base_node`：外部 Chroma 向量知识库检索。
- `judge_context_enough`：证据充分性判断。
- `rewrite_query`：上下文不足时改写查询。
- `analyze_problem`：生成结构化分析。
- `generate_answer`：构造 Prompt，调用 LLM 或规则 fallback。

### 5. Edge 和 conditional edge

普通边：

- `plan_task -> route_tools`
- 每个工具节点 -> `search_knowledge_base`
- `search_knowledge_base -> search_vector_knowledge_base`
- `search_vector_knowledge_base -> judge_context_enough`
- `rewrite_query -> route_tools`
- `analyze_problem -> generate_answer`
- `generate_answer -> END`

条件边一：`route_tools`

`route_tools(state)` 根据 `task_type` 返回工具节点：

- `代码结构解释` -> `read_source_files`
- `项目启动问题` -> `scan_project`
- `依赖安装问题` -> `search_imports`
- `环境变量 / API Key 配置问题` -> `search_env_config`
- `报错日志分析` -> `retrieve_context`
- `文档问答` -> `retrieve_context`
- `通用工程问题分析` -> `retrieve_context`

条件边二：`route_after_judge`

```python
if state.get("context_enough"):
    return "analyze_problem"
if state.get("retry_count", 0) >= state.get("max_retry", 2):
    return "analyze_problem"
return "rewrite_query"
```

### 6. 是否存在循环、重试、异常分支

存在有限循环：`judge_context_enough -> rewrite_query -> route_tools -> ... -> judge_context_enough`。由 `retry_count` 和 `max_retry=2` 控制，不是无限循环。

异常处理：

- 工具函数多返回错误字符串，而不是抛异常。
- `call_llm()` 捕获导入错误、API Key 缺失、调用异常，返回 `LLM_ERROR: ...`。
- `generate_answer()` 如果发现 `LLM_ERROR:`，会使用规则回答 fallback。
- `src/main.py` 和 `streamlit_app.py` 保存历史失败时会捕获异常并提示，但主流程结果仍保留。

当前没有复杂异常分支节点，也没有专门的 retry node 或 reviewer node。

### 7. 更准确的定位

当前项目更准确地说是“基于 LangGraph 的多节点 Agent 工作流”或“工程排障 Agent 原型”，不是成熟多智能体系统。代码中没有多个独立 Agent 角色，也没有 Planner / Executor / Reviewer 多智能体协作。

## 五、Agent 工具调用机制

### 1. 项目中有哪些工具

工具函数在 `src/tools/`：

- `scan_project_tree`
- `search_code_files`
- `read_text_file`
- `search_knowledge_base`
- `search_vector_knowledge_base`

它们在 `nodes.py` 中被封装成 LangGraph 节点：

- `scan_project`
- `search_imports`
- `search_env_config`
- `read_source_files`
- `retrieve_context`
- `search_knowledge_base_node`
- `search_vector_knowledge_base_node`

### 2. 每个工具的输入、输出和作用

| 工具 | 输入 | 输出 | 作用 |
|---|---|---|---|
| `scan_project_tree(root_dir=".")` | 项目内目录路径 | 目录树字符串或错误字符串 | 获取项目结构。 |
| `search_code_files(keyword, root_dir=".")` | 关键词 | 命中行列表，格式如 `path:line: content` | 搜索源码、README、配置示例。 |
| `read_text_file(file_path)` | 项目内文件路径 | 带行号的文件内容，最多 200 行 | 读取关键文件作为证据。 |
| `search_knowledge_base(query, kb_dir="data/knowledge_base")` | 查询字符串 | 本地知识库命中行 | 检索本地经验笔记。 |
| `search_vector_knowledge_base(query, top_k=3, persist_dir=None)` | 查询字符串、top_k、可选 Chroma 路径 | Chroma 诊断信息和命中文档片段 | 读取第一个 RAG 项目的 Chroma 向量库。 |

### 3. 工具是否由 LLM 自动选择

不是。当前工具选择由 `plan_task()` 的规则分类和 `route_tools()` 的固定映射决定，不是 LLM function calling，也不是 ReAct 中“模型思考后选择工具”。

面试时要说清楚：本项目是规则路由 + LangGraph 条件边编排，LLM 主要负责最终报告生成，不负责自主选择工具。

### 4. RAG 工具如何封装和调用

本地知识库：

- `nodes.py::search_knowledge_base_node()` 组织 query。
- 调用 `rag_search_tool.py::search_knowledge_base(query)`。
- 结果写入 `knowledge_context`，同时通过 `_update_tool_state()` 追加到 `retrieved_context` 和 `tool_history`。

外部 Chroma：

- `nodes.py::search_vector_knowledge_base_node()` 取 `search_query` 或 `user_question`。
- 调用 `vector_rag_tool.py::search_vector_knowledge_base(query, top_k=3)`。
- 从返回文本中解析 `source:` 行，写入 `vector_matched_files`。
- 同时追加 `matched_files` 和 `tool_history`。

### 5. 是否有外部 API、文件、计算、搜索工具

- 外部 API：只有 LLM 调用，位于 `src/llm/client.py`，调用 DeepSeek OpenAI-compatible API。
- 文件工具：有 `read_text_file()` 和 `scan_project_tree()`。
- 搜索工具：有 `search_code_files()`、`search_knowledge_base()`、`search_vector_knowledge_base()`。
- 计算工具：没有专门计算工具。
- Web 搜索工具：没有互联网搜索。
- 系统命令执行工具：没有让 Agent 执行 shell 命令。

### 6. 工具调用结果如何写回 State

大部分工具节点通过 `_update_tool_state(state, tool_name, title, content)` 写入：

- `retrieved_context`
- `tool_history`
- `matched_files`

知识库节点额外写入：

- `knowledge_context`

向量节点额外写入：

- `vector_context`
- `vector_matched_files`

### 7. 和真正 ReAct / Function Calling Agent 的区别

当前机制：

- 规则分类决定任务类型。
- 条件边固定路由工具。
- 工具调用顺序基本由图结构决定。
- LLM 不直接发起工具调用。

ReAct / Function Calling Agent：

- LLM 可以根据上下文决定下一步调用哪个工具。
- 通常有 Thought / Action / Observation 循环。
- 工具 schema 会暴露给模型。
- 模型可以多轮自主规划工具调用。

所以当前项目不能说“实现完整 ReAct Agent”，更适合说“实现了 LangGraph 多节点工具编排工作流”。

## 六、RAG 工具接入说明

### 1. 如何接入第一个 RAG 项目的 Chroma

文件：`src/tools/vector_rag_tool.py`

默认路径：

```python
WORKSPACE_ROOT = Path(__file__).resolve().parents[3]
PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CHROMA_DIR = WORKSPACE_ROOT / "rag_agent_knowledge_assistant" / "data" / "chroma"
```

也支持环境变量：

```env
VECTOR_RAG_CHROMA_DIR=../rag_agent_knowledge_assistant/data/chroma
VECTOR_RAG_COLLECTION_NAME=knowledge_base
```

`_candidate_chroma_dirs()` 会按顺序尝试：

- 调用参数 `persist_dir`
- 环境变量 `VECTOR_RAG_CHROMA_DIR`
- 兄弟项目 `rag_agent_knowledge_assistant/data/chroma`
- 兄弟项目 `rag_agent_knowledge_assistant/chroma_db`
- 工作区 `chroma_db`
- 当前项目 `chroma_db`
- 当前项目 `data/chroma`

### 2. 调用了哪些模块或函数

主要函数：

- `_load_dotenv_if_available()`
- `_configure_offline_embedding_env()`
- `_embedding_model_config()`
- `_candidate_chroma_dirs()`
- `_find_chroma_dir()`
- `_load_chroma_class()`
- `_load_embeddings_cached()`
- `_diagnose_collections()`
- `_load_vectorstore_cached()`
- `search_vector_knowledge_base()`

依赖：

- `chromadb.PersistentClient`
- `langchain_chroma.Chroma` 或 `langchain_community.vectorstores.Chroma`
- `langchain_huggingface.HuggingFaceEmbeddings` 或 `langchain_community.embeddings.HuggingFaceEmbeddings`

### 3. 是否复用第一个项目的向量库、embedding、检索函数

当前复用的是第一个 RAG 项目的 Chroma 持久化目录，不是直接 import 第一个项目的 Python 检索函数。

embedding 模型配置默认：

```python
DEFAULT_EMBEDDING_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
```

支持环境变量：

- `EMBEDDING_MODEL_NAME`
- `EMBEDDING_MODEL`
- `EMBEDDING_MODEL_LOCAL_PATH`

代码中设置：

```python
HF_HUB_OFFLINE=1
TRANSFORMERS_OFFLINE=1
```

表示倾向于使用本地缓存模型，避免运行时联网下载。

### 4. RAG 结果如何进入 Agent 流程

`search_vector_knowledge_base_node()` 把召回结果写入：

- `vector_context`
- `vector_matched_files`
- `matched_files`
- `tool_history`

随后 `judge_context_enough()` 会结合 `retrieved_context`、`matched_files`、`vector_matched_files` 判断上下文是否足够。

### 5. Agent 如何基于 RAG 结果生成排障建议

`generate_answer()` 构造 Prompt 时会把以下内容传给 LLM：

- 用户问题
- 任务类型
- 工具调用记录
- 命中文件
- 向量知识库命中文件
- `missing_entities`
- `context_enough`
- `query_history`
- `analysis`
- `retrieved_context`
- `knowledge_context`
- `vector_context`

Prompt 明确要求：

- 当前项目事实来自 `retrieved_context` 和 `matched_files`。
- 本地知识库只是经验性建议。
- 外部 Chroma 只是补充参考，不能替代当前项目文件证据。

### 6. 当前 RAG 工具是否支持引用来源

支持一定程度的来源展示，但不是严格引用系统。

- 本地知识库返回格式类似 `data/knowledge_base/python_env_notes.md:line: content`。
- 向量知识库返回 `source:`、`score:`、`metadata:` 和文档片段。
- Streamlit 页面展示 `matched_files`、`vector_matched_files`、`knowledge_context`、`vector_context`。

不足：最终答案没有强制逐条引用来源编号，也没有严格 citation 校验。

### 7. 当前 RAG 工具和第一个 RAG 项目的关系

第一个 RAG 项目负责知识库构建、embedding 和 Chroma 持久化。当前 Agent 项目通过目录读取 Chroma，把它作为一个工具节点使用。两者是松耦合关系：当前项目不依赖第一个项目源码 import，只依赖它产出的 Chroma 数据目录。

### 8. 如果没有外部 Chroma

`search_vector_knowledge_base()` 会返回诊断字符串，说明未找到 Chroma，并列出尝试路径。当前 Agent 仍能使用项目扫描、源码搜索、文件读取、本地知识库和 LLM 生成基础回答。

## 七、LLM 调用与 Prompt 设计

### 1. 使用什么大模型

文件：`src/llm/client.py`

默认使用 DeepSeek Chat API：

```python
model = os.getenv("DEEPSEEK_MODEL", "deepseek-chat").strip()
base_url = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com").strip()
```

通过 OpenAI SDK 的 `OpenAI(api_key=..., base_url=...)` 调用。

### 2. 模型如何配置

通过 `.env` 或系统环境变量：

```env
DEEPSEEK_API_KEY=your_api_key_here
DEEPSEEK_BASE_URL=https://api.deepseek.com
DEEPSEEK_MODEL=deepseek-chat
```

`call_llm()` 会调用 `load_dotenv()`。

### 3. Prompt 模板在哪里

没有独立 prompt 文件。Prompt 写在：

- `src/llm/client.py` 的 system message。
- `src/graph/nodes.py::generate_answer()` 的长 user prompt。

### 4. 不同节点是否有不同 Prompt

当前只有 `generate_answer()` 调用 LLM，因此没有多节点多 Prompt。`analyze_problem()` 是规则模板，不调用 LLM。

### 5. Prompt 如何约束输出

`client.py` 的 system message：

```text
你是一个严谨的工程排障助手。你必须只基于用户提供的项目上下文、工具结果和分析依据回答，不允许编造未提供的文件内容或运行结果。
```

`generate_answer()` 的 Prompt 要求：

- 只能基于给定上下文回答。
- 不允许编造不存在的文件、日志、配置或运行结果。
- 如果 `missing_entities` 不为空，必须说明哪些关键文件 / 实体没有找到。
- 如果 `context_enough=False`，必须说明证据不足。
- 回答必须包含六个小节：问题判断、分析依据、可能原因、建议处理步骤、验证命令或验证方式、证据不足说明。

### 6. 是否有结构化输出

有面向自然语言的结构化报告小节，但没有 JSON schema、Pydantic structured output 或函数调用式结构化输出。

### 7. 是否设置 temperature

设置了：

```python
temperature=0.2
```

原因：工程排障更重视稳定和严谨，低温度可以减少发散和不必要的编造。

### 8. 当前 Prompt 不足和优化方向

不足：

- Prompt 写在代码里，不方便版本管理和 A/B 测试。
- 没有强制 JSON 结构，评测只能靠关键词命中。
- 没有严格引用编号和来源校验。
- 没有针对不同任务类型拆分专门 Prompt。
- 没有让 LLM 输出工具调用决策。

后续优化：

- 把 Prompt 抽到独立模板文件。
- 为不同 `task_type` 设计不同 Prompt。
- 使用 Pydantic / JSON structured output。
- 增加 citation 字段，把每条结论绑定到文件或 source。
- 引入 reviewer 节点检查是否越过证据边界。

## 八、流程自动化与排障逻辑

### 1. 项目如何理解工程排障

当前项目把工程排障理解为：围绕用户问题，从项目事实和经验知识中收集证据，判断问题类型，给出可能原因、处理步骤和验证方式。它强调“先查证据，再生成回答”。

### 2. 是否自动判断问题类型

是。`nodes.py::plan_task()` 用关键词规则判断：

- `依赖安装问题`
- `环境变量 / API Key 配置问题`
- `项目启动问题`
- `代码结构解释`
- `报错日志分析`
- `文档问答`
- `通用工程问题分析`

不是 LLM 分类。

### 3. 是否会生成排查步骤

是。`generate_answer()` 的 Prompt 要求包含“建议处理步骤”和“验证命令或验证方式”。如果 LLM 失败，规则 fallback 的 `answer_map` 也会给出步骤。

### 4. 是否会根据资料检索结果给原因分析

是，但要区分：

- 当前项目事实来自 `retrieved_context` 和 `matched_files`。
- 本地知识库与 Chroma 是补充经验或外部资料。
- 如果缺少关键实体，会在 `missing_entities` 中说明不能直接判断。

### 5. 是否有异常处理、错误分类、修复建议

有基础版：

- 错误分类体现在 `plan_task()`。
- 修复建议体现在 `analysis_map`、`answer_map` 和 LLM prompt。
- 异常处理主要是工具返回错误字符串、LLM fallback、保存失败捕获。

没有复杂的错误码体系或生产级异常分类。

### 6. 排障逻辑是规则驱动、LLM 驱动还是二者结合

二者结合，但以规则编排为主：

- 任务分类、路由、上下文判断、查询改写主要是规则驱动。
- 最终报告表达和综合说明由 LLM 完成。
- LLM 失败时有规则 fallback。

### 7. 相比普通问答多了哪些流程能力

- 自动任务分类。
- 工具路由。
- 项目结构扫描。
- 源码关键词搜索。
- 文件读取。
- 本地知识库和外部 Chroma 联合检索。
- 上下文充分性判断。
- 缺失实体记录。
- 查询改写与有限重试。
- 历史记录和 Markdown 报告。
- 自动评测。

## 九、前端页面 / API / 交互方式

### 1. 用户如何启动项目

Streamlit：

```bash
streamlit run streamlit_app.py
```

CLI：

```bash
python -m src.main
```

自动评测：

```bash
python -m tests.eval_agent --mode regression
python -m tests.eval_agent --mode challenge
python -m tests.eval_agent --mode all
```

### 2. 用户如何输入问题

- Streamlit：页面 `st.text_area("用户问题")`。
- CLI：`input(...)`。
- 评测：从 JSON 用例读取 `question` 字段。

### 3. 页面如何调用 Agent

`streamlit_app.py::run_agent(user_question)`：

```python
app = build_workflow()
return app.invoke(build_initial_state(user_question))
```

### 4. 返回结果包含哪些内容

LangGraph 返回最终 State，包括：

- `task_type`
- `retrieved_context`
- `knowledge_context`
- `vector_context`
- `analysis`
- `final_answer`
- `tool_history`
- `matched_files`
- `vector_matched_files`
- `missing_entities`
- `query_history`
- `retry_count`
- `context_enough`

### 5. 是否展示中间步骤、工具调用记录、引用来源、历史记录

Streamlit 展示：

- 工具调用去重视图。
- 完整 `tool_history`。
- `matched_files`。
- `vector_matched_files`。
- `query_history`。
- `retrieved_context`。
- `knowledge_context`。
- `vector_context`。
- 最近历史记录。

引用来源是文件和 source 级展示，不是严格 citation。

### 6. 历史记录如何保存

文件：`src/utils/history_manager.py`

- `save_markdown_report(state)` 保存到 `outputs/reports/report_<timestamp>.md`。
- `save_history_record(state)` 追加到 `outputs/history/agent_history.jsonl`。
- `save_run_outputs(state)` 先保存 Markdown 报告，再保存历史记录。
- `load_history_records(limit=20)` 从 JSONL 读取最近记录。
- `clear_history()` 清空历史。

### 7. 当前是否真正多轮对话

不是。虽然有历史记录展示，但每次 Agent 调用只使用当前 `user_question` 初始化 State，没有把历史对话作为上下文传入 LangGraph。因此当前是单轮问答 + 历史回看，不是真正多轮对话记忆。

## 十、评测与测试

### 1. 是否有测试集

有。

- `tests/eval_cases.json`：25 条 regression。
- `tests/challenge_cases.json`：14 条 challenge。

### 2. 测试问题存放在哪里

在上述两个 JSON 文件中。每条包含：

- `id`
- `category`
- `question`
- `expected_task_type`
- `expected_context_enough`
- `expected_missing_entities`
- `expected_tools`
- `expected_vector_tools`
- `expected_matched_files`
- `expected_answer_keywords`

### 3. 评测脚本如何运行

文件：`tests/eval_agent.py`

命令：

```bash
python -m tests.eval_agent --mode regression
python -m tests.eval_agent --mode challenge
python -m tests.eval_agent --mode all
```

### 4. 评测指标有哪些

`build_report()` 中指标：

- `task_type_accuracy`
- `context_enough_accuracy`
- `missing_entities_accuracy`
- `tool_history_hit_rate`
- `matched_files_hit_rate`
- `answer_keyword_hit_rate`
- `vector_tool_hit_rate`
- `overall_pass_rate`

### 5. 是否统计工具调用准确率、答案命中率、步骤完整性

- 工具调用：通过 `tool_history_hit_rate` 和 `vector_tool_hit_rate` 统计。
- 答案命中：通过 `answer_keyword_hit_rate` 统计。
- 命中文件：通过 `matched_files_hit_rate` 统计。
- 排障步骤完整性：当前没有专门指标，只通过关键词间接验证。

### 6. 当前评测结果

当前 `eval_results/eval_report_all_latest.json` 显示：

- regression：25/25，通过率 100.0%。
- challenge：14/14，通过率 100.0%。
- 各项指标当前均为 100.0%。

面试中建议说“当前本地评测结果是 25 条 regression 和 14 条 challenge 均通过，具体以本地运行结果为准”，不要夸大成真实生产准确率。

### 7. 覆盖场景

覆盖：

- 代码结构解释。
- 依赖安装。
- requirements 读取。
- `.env` / API Key。
- 启动命令。
- README 文档问答。
- 缺失文件防胡编。
- Traceback / Exception 通用排障。
- Chroma 向量知识库查询。
- 第一 RAG 项目关系。
- 工具轨迹解释。
- LLM 证据约束。

### 8. 评测不足

- 主要是规则指标和关键词指标，不是人工专家评分。
- 没有真实生产工单数据。
- 没有统计端到端响应时间。
- 没有严格验证引用来源是否支持每个结论。
- 没有评测多轮对话。
- `tests/test_vector_rag_tool.py` 是手动脚本，不是 pytest 断言测试。

## 十一、项目中做过的优化

| 优化点 | 原问题 | 改进 | 效果 | 对应文件 |
|---|---|---|---|---|
| LangGraph 工作流 | 简单 LLM 调用无法表达多步骤排障 | 用 `StateGraph` 拆分节点和边 | 流程更可控，可复盘 | `src/graph/workflow.py` |
| State 管理 | 工具结果和判断缺少统一承载 | 定义 `EngineeringAssistantState` | 节点之间能共享上下文、工具历史、重试状态 | `src/graph/state.py` |
| 任务分类与工具路由 | 不同问题需要不同证据 | `plan_task()` + `route_tools()` | 依赖、环境、启动、结构等问题能进入不同工具节点 | `src/graph/nodes.py` |
| 项目扫描 | Agent 不知道项目结构 | `scan_project_tree()` | 可读取目录结构和入口文件 | `src/tools/project_scanner_tool.py` |
| 源码搜索 | 只看 README 不足以排障 | `search_code_files()` | 可定位 import、配置和关键行 | `src/tools/code_search_tool.py` |
| 文件读取 | 需要读取关键源码内容 | `read_text_file()` | 支持带行号读取前 200 行 | `src/tools/file_reader_tool.py` |
| 本地知识库 | 排障经验难复用 | `search_knowledge_base()` | 能检索 `data/knowledge_base` 经验笔记 | `src/tools/rag_search_tool.py` |
| 外部 Chroma 接入 | 第一个 RAG 项目和 Agent 项目需要解耦复用 | `search_vector_knowledge_base()` 读取外部 Chroma | 当前 Agent 可复用第一个 RAG 项目产物 | `src/tools/vector_rag_tool.py` |
| 防胡编 | 模型容易分析不存在文件 | `context_enough` + `missing_entities` | 缺少 `docker-compose.yml`、`Dockerfile` 时会说明证据不足 | `src/graph/nodes.py` |
| 查询改写与重试 | 第一次检索可能不足 | `rewrite_query()` + `max_retry=2` | 可有限补充检索 | `src/graph/nodes.py` |
| LLM fallback | API Key 缺失或 LLM 调用失败会中断 | `call_llm()` 返回 `LLM_ERROR`，`generate_answer()` 使用规则回答 | 无 LLM 时仍能输出基础结果 | `src/llm/client.py`、`src/graph/nodes.py` |
| Streamlit 页面 | CLI 不利于演示 | 增加 `streamlit_app.py` | 可展示状态、轨迹、上下文和报告 | `streamlit_app.py` |
| 历史与报告 | 运行结果不可复盘 | `save_run_outputs()` | 生成 JSONL 历史和 Markdown 报告 | `src/utils/history_manager.py` |
| 自动评测 | 缺少回归保障 | regression / challenge 两套数据 | 可量化核心能力和边界场景 | `tests/eval_agent.py`、`tests/*.json` |
| 配置管理 | API Key 和 Chroma 路径不应硬编码 | `.env.example` | 启动配置更清晰 | `.env.example` |

## 十二、项目技术栈及作用

| 技术栈 | 当前项目中的作用 |
|---|---|
| Python | 主开发语言。 |
| LangGraph | 构建 StateGraph、多节点、条件边和循环重试工作流。 |
| LangChain / Chroma 相关库 | 用于接入 Chroma vectorstore 和 HuggingFace embeddings。 |
| ChromaDB | 读取第一个 RAG 项目或本地的向量知识库。 |
| sentence-transformers / HuggingFaceEmbeddings | 加载 embedding 模型，默认 `sentence-transformers/all-MiniLM-L6-v2`。 |
| OpenAI SDK | 以 OpenAI-compatible 方式调用 DeepSeek。 |
| DeepSeek Chat API | 最终报告生成模型，默认 `deepseek-chat`。 |
| python-dotenv | 加载 `.env` 中的 API Key、模型和 Chroma 配置。 |
| Streamlit | Web 交互页面。 |
| pytest | 开发依赖中存在，但当前主要评测脚本是自定义 CLI，`test_vector_rag_tool.py` 不是断言式 pytest。 |
| json / pathlib / datetime | 保存历史、报告、评测结果、读取文件路径。 |

没有使用 FastAPI、Docker、数据库、Celery、Redis、线上监控等。

## 十三、项目不足和后续升级方向

### 当前不足

1. 不是真正多智能体协作，只有单个 LangGraph 工作流。
2. 不是完整 ReAct 或 Function Calling Agent，工具选择不是 LLM 自动决策。
3. 没有长期记忆，历史记录没有进入下一轮上下文。
4. 缺少复杂任务规划，没有 Planner-Executor-Reviewer。
5. 多轮上下文理解不足。
6. 没有 FastAPI 服务化接口。
7. 没有 Docker 部署、权限、监控和线上日志系统。
8. Chroma 检索没有 rerank、阈值过滤和严格召回质量评估。
9. Prompt 写在代码里，不便版本管理。
10. 最终答案没有严格来源引用编号。
11. 评测偏轻量，主要看规则和关键词。
12. 没有真实业务工单或生产数据。

### 后续优化路线

1. 更标准的 ReAct / Tool Calling：把工具 schema 暴露给模型，让 LLM 根据上下文选择工具。
2. 多 Agent 角色拆分：例如资料检索 Agent、代码分析 Agent、排障建议 Agent、审核 Agent。
3. Planner-Executor-Reviewer：Planner 规划步骤，Executor 执行工具，Reviewer 检查证据和答案质量。
4. 更强 RAG：增加 hybrid search、rerank、阈值过滤、query rewrite、chunk 引用。
5. 多轮对话记忆：把历史对话摘要写入 State，并支持跨轮追问。
6. 任务状态持久化：将 State 存储到数据库，支持恢复和追踪。
7. 工作流可视化：展示 LangGraph 执行路径和节点耗时。
8. 更完善自动评测：加入人工标注集、步骤完整性、引用正确性、延迟指标。
9. FastAPI 服务化：提供 `/ask`、`/history`、`/report` 等接口。
10. Docker 部署与日志监控：增加容器化、结构化日志和错误追踪。

## 十四、和第一个 RAG 项目的区别

| 对比点 | 第一个 RAG 知识库问答项目 | 当前 Agent 项目 |
|---|---|---|
| 项目目标 | 构建知识库并做资料问答 | 面向工程资料理解和排障流程 |
| 技术架构 | 文档处理、切分、embedding、Chroma、检索问答 | LangGraph、State、工具节点、条件边、LLM 报告 |
| LangGraph 工作流 | 不一定有 | 有，`src/graph/workflow.py` |
| 工具调用 | 主要是检索工具 | 项目扫描、源码搜索、文件读取、本地知识库、外部 Chroma |
| State | 普通 RAG 通常只有 query/context/answer | `EngineeringAssistantState` 有工具历史、命中文件、缺失实体、重试等 |
| 排障步骤生成 | 通常是资料问答 | 当前 Prompt 要求生成问题判断、原因、处理步骤、验证方式 |
| RAG 复用 | 负责构建 Chroma | 读取第一个项目产出的 Chroma |
| 面试定位 | 展示 RAG、embedding、向量库能力 | 展示 Agent 编排、工具链、证据约束、评测和工程化 |

面试时可以这样区分：

第一个 RAG 项目解决“资料怎么被向量化、怎么检索”；当前 Agent 项目解决“检索和工程工具怎么被编排成一个排障流程”。两个项目关系是：第一个项目产出 Chroma 知识库，当前项目把它作为一个工具接入 LangGraph。

## 十五、面试官可能会问的问题

### 项目背景类

1. 这个项目主要解决什么问题？
2. 为什么普通 RAG 不够，需要做 Agent？
3. 这个项目适合什么业务场景？
4. 你怎么定义“工程资料智能排障”？

### LangGraph 原理类

5. 为什么选择 LangGraph？
6. LangGraph 在项目里负责什么？
7. `StateGraph` 是怎么构建的？
8. 项目中有没有循环？

### Agent 与 RAG 区别类

9. 这个 Agent 和普通 RAG 有什么区别？
10. 它和第一个 RAG 项目是什么关系？
11. 没有外部 Chroma 时还能运行吗？
12. 这个项目算不算真正 Agent？

### State / Node / Edge 类

13. `EngineeringAssistantState` 有哪些字段？
14. `plan_task` 做了什么？
15. `route_tools` 怎么路由？
16. `judge_context_enough` 怎么判断证据是否足够？
17. `rewrite_query` 什么时候触发？
18. `analyze_problem` 和 `generate_answer` 分别做什么？

### 工具调用类

19. 项目有哪些工具？
20. 工具是 LLM 自动选择的吗？
21. `scan_project_tree` 如何避免读到项目外文件？
22. `search_code_files` 支持哪些文件？
23. `read_text_file` 为什么限制 200 行？
24. 工具结果如何写回 State？

### RAG 接入类

25. 本地知识库和外部 Chroma 有什么区别？
26. `search_knowledge_base` 是向量检索吗？
27. `search_vector_knowledge_base` 如何找到 Chroma 目录？
28. embedding 模型如何配置？
29. 当前是否支持来源引用？

### Prompt 和 LLM 类

30. 使用了什么模型？
31. API Key 怎么配置？
32. Prompt 在哪里？
33. temperature 为什么设为 0.2？
34. LLM 调用失败怎么办？
35. 是否有结构化输出？

### 排障流程类

36. 依赖问题怎么处理？
37. API Key 问题怎么处理？
38. 项目启动问题怎么处理？
39. 缺失 `docker-compose.yml` 时怎么防止胡编？
40. 当前排障逻辑是规则驱动还是 LLM 驱动？

### API / 页面类

41. Streamlit 页面展示哪些内容？
42. 历史记录怎么保存？
43. 当前是否支持多轮对话？
44. 有没有 FastAPI？

### 评测与优化类

45. 评测集有多少条？
46. 评测指标有哪些？
47. 当前评测结果如何？
48. 评测有什么不足？

### 项目不足类

49. 最大不足是什么？
50. 后续如何升级成更标准的 Agent？

### 个人贡献与真实性类

51. 哪些模块是你重点实现的？
52. 如果面试官质疑是不是套壳，你怎么证明？

## 十六、面试问题参考回答

1. 这个项目主要解决什么问题？
答：它解决的是工程项目资料理解和排障问答。用户提问后，系统不是直接让模型回答，而是通过 LangGraph 调用项目扫描、源码搜索、文件读取、本地知识库和外部 Chroma 检索，把证据写入 State，再生成排障报告。

2. 为什么普通 RAG 不够？
答：普通 RAG 主要从知识库里检索文本，但工程排障还要看项目目录、源码、配置、依赖和入口文件。本项目用 LangGraph 把这些工具组织起来，因此比单纯 RAG 多了流程编排和证据判断。

3. 适合什么场景？
答：适合代码库上手、README 问答、依赖和环境变量排查、项目启动排查，以及基于工程文档生成分析报告。目前更适合作为本地工程助手和面试展示项目，还不是生产级平台。

4. 怎么定义工程资料智能排障？
答：我的理解是围绕一个工程问题，先收集项目事实和知识库资料，再判断问题类型、可能原因、处理步骤和验证方式。重点是答案要受证据约束。

5. 为什么用 LangGraph？
答：因为这个项目不是线性问答，有条件路由和重试。例如依赖问题走 `search_imports`，结构问题走 `read_source_files`，证据不足走 `rewrite_query`。LangGraph 的 State 和 conditional edge 很适合表达这种流程。

6. LangGraph 负责什么？
答：`src/graph/workflow.py` 里用 `StateGraph` 注册节点和边，控制从 `plan_task` 到工具节点、知识库、向量库、上下文判断、查询改写、分析和生成的执行顺序。

7. `StateGraph` 怎么构建？
答：`build_workflow()` 先创建 `StateGraph(EngineeringAssistantState)`，然后 `add_node()` 注册节点，`set_entry_point("plan_task")`，再通过 `add_edge()` 和 `add_conditional_edges()` 连接，最后 `compile()`。

8. 有没有循环？
答：有有限循环。`judge_context_enough` 如果判断证据不足，会通过 `route_after_judge` 进入 `rewrite_query`，再回到 `route_tools` 重新检索。`max_retry` 默认是 2，所以不会无限循环。

9. 和普通 RAG 有什么区别？
答：普通 RAG 是 query -> retrieval -> answer。本项目是任务分类 -> 工具路由 -> 多工具证据收集 -> 上下文判断 -> 必要时重试 -> 报告生成，而且有 State 保存工具历史、命中文件和缺失实体。

10. 和第一个 RAG 项目什么关系？
答：第一个 RAG 项目负责构建 Chroma 向量库；当前 Agent 项目通过 `VECTOR_RAG_CHROMA_DIR` 读取那个 Chroma 目录，把它作为外部检索工具接入，不直接依赖第一个项目源码。

11. 没有外部 Chroma 还能运行吗？
答：可以。没有 Chroma 时，向量检索工具会返回诊断信息，但项目扫描、源码搜索、文件读取、本地知识库和 LLM 报告仍能运行。

12. 算不算真正 Agent？
答：可以说是一个工程化 Agent 原型或多节点 Agent 工作流，因为它有工具、State、条件路由和重试。但它不是成熟多智能体系统，也不是完整 ReAct，因为工具选择不是 LLM 自主完成。

13. State 有哪些关键字段？
答：核心字段包括 `user_question`、`task_type`、`retrieved_context`、`knowledge_context`、`vector_context`、`analysis`、`final_answer`、`tool_history`、`matched_files`、`missing_entities`、`query_history`、`retry_count` 和 `context_enough`。

14. `plan_task` 做什么？
答：它根据用户问题里的关键词规则判断任务类型，例如依赖、环境变量、启动、结构、日志、文档或通用问题，并抽取 `key_entities`。

15. `route_tools` 怎么路由？
答：它根据 `task_type` 返回工具节点名。比如 `代码结构解释` 返回 `read_source_files`，`项目启动问题` 返回 `scan_project`，`依赖安装问题` 返回 `search_imports`。

16. `judge_context_enough` 怎么判断？
答：它会看 `retrieved_context` 是否有内容、`matched_files` 是否命中、是否存在“未找到”等不足标记，还会检查用户提到的文件是否真的在项目证据中出现。缺失时写入 `missing_entities`。

17. `rewrite_query` 什么时候触发？
答：当 `context_enough=False` 且 `retry_count < max_retry` 时触发。它会根据缺失实体或任务类型生成新的 `search_query`，增加 `retry_count` 并重新检索。

18. `analyze_problem` 和 `generate_answer` 区别？
答：`analyze_problem` 用规则模板生成分析摘要；`generate_answer` 构造完整 Prompt 调 LLM 生成最终报告。如果 LLM 失败，会使用规则 fallback。

19. 有哪些工具？
答：有项目扫描 `scan_project_tree`、源码搜索 `search_code_files`、文件读取 `read_text_file`、本地知识库检索 `search_knowledge_base`、外部 Chroma 检索 `search_vector_knowledge_base`。

20. 工具是 LLM 自动选择的吗？
答：不是。当前是规则分类和 LangGraph 条件边选择工具，LLM 不负责 function calling。这个点面试时要如实说明。

21. 项目扫描如何保证安全？
答：`scan_project_tree()` 会把请求路径 resolve 后检查必须在当前项目根目录下，并忽略 `.git`、`.venv`、`__pycache__`、`data/chroma` 等目录。

22. 源码搜索支持哪些文件？
答：`search_code_files()` 支持 `.py`、`.md`、`.txt`、`.example`，以及 `requirements.txt`、`.env.example`。

23. 文件读取为什么限制 200 行？
答：`read_text_file()` 中 `MAX_LINES=200`，可以避免一次性把大文件全部塞进上下文，控制 Prompt 长度和页面展示成本。

24. 工具结果如何写回 State？
答：多数节点用 `_update_tool_state()` 写入 `retrieved_context`、`tool_history`、`matched_files`。知识库和向量库节点还分别写入 `knowledge_context`、`vector_context`。

25. 本地知识库和外部 Chroma 区别？
答：本地知识库是 `data/knowledge_base` 里的 Markdown / txt，用关键词检索；外部 Chroma 是第一个 RAG 项目产出的向量库，用 embedding 做 similarity search。

26. `search_knowledge_base` 是向量检索吗？
答：不是。它是简单关键词检索，会把 query 切成关键词，在 Markdown / txt 文件里找命中行。

27. `search_vector_knowledge_base` 如何找 Chroma？
答：它先看参数和环境变量 `VECTOR_RAG_CHROMA_DIR`，再尝试兄弟 RAG 项目的 `data/chroma`、`chroma_db`，以及当前项目的 `data/chroma`、`chroma_db`。

28. embedding 模型如何配置？
答：默认是 `sentence-transformers/all-MiniLM-L6-v2`，也可以用 `EMBEDDING_MODEL_NAME` 或 `EMBEDDING_MODEL_LOCAL_PATH` 配置。代码默认设置离线加载环境变量。

29. 是否支持来源引用？
答：支持文件来源展示，例如本地知识库返回文件和行号，向量库返回 `source`、`score`、`metadata`。但最终回答还没有严格的逐句 citation。

30. 使用了什么模型？
答：默认使用 DeepSeek 的 `deepseek-chat`，通过 OpenAI SDK 的 compatible API 调用。

31. API Key 怎么配置？
答：在 `.env` 中配置 `DEEPSEEK_API_KEY`、`DEEPSEEK_BASE_URL` 和 `DEEPSEEK_MODEL`，`call_llm()` 会调用 `load_dotenv()` 读取。

32. Prompt 在哪里？
答：system prompt 在 `src/llm/client.py`，最终报告 Prompt 在 `src/graph/nodes.py::generate_answer()`。

33. temperature 为什么 0.2？
答：工程排障更需要稳定和谨慎，低温度可以减少发散和编造，所以设置为 0.2。

34. LLM 调用失败怎么办？
答：`call_llm()` 会返回 `LLM_ERROR`，`generate_answer()` 检测到后会使用规则模板生成回答，并附上调试信息。

35. 是否有结构化输出？
答：目前是 Markdown 小节结构，不是 JSON schema 或 Pydantic 结构化输出。后续可以增加结构化输出方便评测和前端展示。

36. 依赖问题怎么处理？
答：`plan_task` 识别为依赖问题后，路由到 `search_imports`，读取 `requirements.txt` 并搜索 import/from，再结合知识库和向量库，最终建议检查 pip 和 python 是否同一环境。

37. API Key 问题怎么处理？
答：会走 `search_env_config`，读取 `.env.example`，搜索 `API_KEY`、`DEEPSEEK_API_KEY`、`load_dotenv` 等，再给出变量名、加载逻辑和进程重启等建议。

38. 项目启动问题怎么处理？
答：会走 `scan_project`，扫描目录、搜索 `main.py`、`requirements.txt`、`README.md`，读取 `src/main.py` 和 README，给出从项目根目录运行和安装依赖的建议。

39. 缺失 `docker-compose.yml` 怎么防胡编？
答：`judge_context_enough` 会检测用户提到 docker / compose，但项目命中文件里没有 `docker-compose.yml` 或 `Dockerfile` 时，将 `context_enough` 设为 False，并把缺失文件写入 `missing_entities`。

40. 排障逻辑是规则还是 LLM？
答：流程和工具路由主要是规则驱动，最终表达和报告生成由 LLM 完成。整体是规则编排 + LLM 生成的结合。

41. Streamlit 页面展示什么？
答：展示任务类型、`context_enough`、重试次数、命中文件数量、缺失实体、最终报告、检索上下文、本地知识库、向量知识库、工具历史、命中文件和查询历史。

42. 历史记录怎么保存？
答：`save_run_outputs()` 先保存 Markdown 报告到 `outputs/reports/`，再把 JSONL 历史追加到 `outputs/history/agent_history.jsonl`。

43. 是否支持多轮对话？
答：当前不是严格多轮对话。历史记录只用于回看，没有作为下一轮上下文输入。

44. 有没有 FastAPI？
答：没有。当前只有 CLI 和 Streamlit。如果要服务化，可以后续加 FastAPI 接口。

45. 评测集多少条？
答：`eval_cases.json` 有 25 条 regression，`challenge_cases.json` 有 14 条 challenge。

46. 评测指标有哪些？
答：包括任务分类准确率、上下文充分性准确率、缺失实体准确率、工具调用命中率、命中文件命中率、答案关键词命中率、向量工具命中率和整体通过率。

47. 当前评测结果如何？
答：当前 `eval_report_all_latest.json` 显示 regression 25/25、challenge 14/14，都是 100%。但这只是当前本地测试集结果，不代表生产场景准确率。

48. 评测不足是什么？
答：主要是关键词和规则检查，没有人工专家评分，没有真实生产工单，也没有评测多轮对话、引用准确性和排障步骤完整性。

49. 最大不足是什么？
答：我认为最大不足是工具选择还不是 LLM 自主的 ReAct / Tool Calling，流程比较规则化；其次是没有真正多轮记忆和严格引用。

50. 后续如何升级？
答：可以把工具 schema 化，引入 LLM tool calling；拆成 Planner、Executor、Reviewer；增强 RAG 的 rerank 和 citation；加入多轮记忆、FastAPI、Docker 和日志监控。

51. 哪些模块是重点贡献？
答：可以重点讲 `src/graph/workflow.py` 的 LangGraph 编排，`src/graph/nodes.py` 的任务分类、路由和防胡编机制，`src/tools/vector_rag_tool.py` 的 Chroma 接入，以及 `tests/eval_agent.py` 的评测体系。

52. 怎么证明不是套壳？
答：可以现场打开代码说明：State 字段如何定义，`route_tools` 如何映射任务到工具，`judge_context_enough` 如何处理缺失文件，`generate_answer` 如何约束 Prompt，再运行 `python -m tests.eval_agent --mode all` 看评测和执行轨迹。

## 十七、面试时的讲法

### 30 秒介绍

我做了一个基于 LangGraph 的工程资料智能排障 Agent。它会根据用户问题扫描项目、搜索源码、读取文件、检索本地知识库，并可接入第一个 RAG 项目的 Chroma 向量库。项目用 State 保存工具结果和中间判断，通过条件边路由工具，并用 `context_enough` 和 `missing_entities` 避免证据不足时胡编，最后生成 Markdown 排障报告。

### 1 分钟介绍

这个项目的目标是把普通 RAG 问答升级成面向工程代码库的排障 Agent。用户提出问题后，LangGraph 先通过 `plan_task` 判断任务类型，再由 `route_tools` 路由到项目扫描、依赖搜索、环境变量搜索、源码读取或通用检索节点。工具结果写入 `EngineeringAssistantState`，随后系统补充本地知识库和外部 Chroma 检索，再由 `judge_context_enough` 判断证据是否足够。如果不足，会通过 `rewrite_query` 改写查询并有限重试。最后 `generate_answer` 调用 DeepSeek 生成有证据约束的排障报告。项目还提供 Streamlit 页面、历史记录、Markdown 报告和 regression / challenge 评测。

### 3 分钟详细介绍

我这个项目叫 Agentic Engineering Assistant，定位是工程资料智能排障 Agent。它和普通 RAG 最大区别是，普通 RAG 主要是从知识库检索文本再回答，而工程排障需要同时看项目结构、源码、配置、依赖、README 和知识库。所以我用 LangGraph 把流程拆成多个节点。

入口在 `src/main.py` 和 `streamlit_app.py`。用户输入问题后，系统初始化 `EngineeringAssistantState`，里面保存用户问题、任务类型、检索上下文、工具历史、命中文件、缺失实体、重试次数和最终答案。然后进入 `src/graph/workflow.py` 构建的图。

第一步是 `plan_task`，它用关键词规则把问题分成依赖安装、环境变量、项目启动、代码结构、日志分析、文档问答或通用问题。第二步是 `route_tools`，根据任务类型进入对应工具节点。比如结构问题会读取 `src/graph/state.py`、`nodes.py`、`workflow.py` 和 `src/main.py`；依赖问题会读取 `requirements.txt` 并搜索 import；环境变量问题会读取 `.env.example` 并搜索 `API_KEY` 和 `load_dotenv`。然后系统会检索本地知识库，并可选接入第一个 RAG 项目的 Chroma 向量库。

我重点做了两个防胡编机制。一个是 `context_enough`，判断当前证据是否足够；另一个是 `missing_entities`，记录用户明确提到但项目中没有找到的文件，比如 `docker-compose.yml`。如果证据不足，系统会通过 `rewrite_query` 改写查询并重试；如果仍不足，最终回答必须说明证据限制。

最后 `generate_answer` 会把项目证据、本地知识库、向量召回、工具调用记录和分析过程放进 Prompt，通过 DeepSeek 的 OpenAI-compatible API 生成 Markdown 风格报告。如果 LLM 调用失败，系统会用规则模板 fallback。项目还提供 Streamlit 页面，可以展示 `tool_history`、`matched_files`、`query_history`、`retrieved_context` 等轨迹，并保存 `outputs/history/agent_history.jsonl` 和 `outputs/reports/*.md`。评测上我准备了 25 条 regression 和 14 条 challenge，目前本地最新结果都是通过。

### 问：和 RAG 项目有什么区别

可以回答：

第一个 RAG 项目偏知识库构建，重点是文档切分、embedding 和 Chroma 持久化；当前 Agent 项目偏应用编排，重点是 LangGraph 工作流、工具调用、State 管理、防胡编和报告生成。当前项目会读取第一个 RAG 项目的 Chroma，但不重复构建知识库。

### 问：这算不算真正 Agent

可以回答：

我会谨慎地说它是一个 LangGraph 多节点 Agent 工作流。它具备 Agent 的一些特征，比如工具使用、状态管理、条件路由和有限重试；但还不是成熟多智能体系统，也不是完整 ReAct，因为工具选择主要由规则和条件边控制，而不是 LLM 自主 function calling。

### 问：是不是你自己做的

可以回答：

我可以从代码层面解释每个模块：`state.py` 定义哪些字段，`workflow.py` 怎么连节点，`nodes.py` 里 `plan_task`、`route_tools`、`judge_context_enough` 怎么工作，`vector_rag_tool.py` 怎么接 Chroma，`eval_agent.py` 怎么评测。也可以现场跑 `streamlit run streamlit_app.py` 或 `python -m tests.eval_agent --mode all` 看结果。

### 问：最大亮点是什么

可以回答：

最大亮点是把 RAG 检索扩展成了工程排障工作流：不仅检索资料，还会读项目结构、源码和配置，并用 `context_enough`、`missing_entities` 控制证据边界。它能展示 Agent 工程化设计，而不只是调一次模型。

### 问：最大不足是什么

可以回答：

最大不足是当前工具调用还不是 LLM 自主选择，更多是规则路由；另外还没有真正多轮记忆、严格 citation、FastAPI 服务化和生产级监控。后续我会往 Tool Calling、Planner-Executor-Reviewer、多轮记忆和更强 RAG 方向升级。

## 十八、不能乱说的点

面试时不要这样说：

- 没有真正多智能体，不要说已经实现成熟多智能体协作。
- 没有 ReAct 思考-行动循环，不要说实现完整 ReAct Agent。
- 工具不是 LLM 自动选择，不要说支持完整自动工具调用。
- 没有长期记忆，不要说支持长期记忆。
- 没有 FastAPI，不要说已经提供完整后端 API。
- 没有线上部署，不要说已经上线生产。
- 没有 Dockerfile 和部署配置，不要说支持 Docker 部署。
- 没有复杂任务规划，不要说具备自主规划复杂任务能力。
- 没有真实业务数据，不要说参与生产业务。
- 本地知识库是关键词检索，不要说它是向量 RAG。
- 当前评测是本地测试集，不要说生产准确率 100%。
- `tests/test_vector_rag_tool.py` 没有断言，不要说它是完整单元测试。
- 当前历史记录只是回看，不要说是真正多轮上下文。
- 最终答案没有严格 citation，不要说每条结论都有可验证引用。
- Chroma 是可选增强，不要说没有 Chroma 项目就不能运行。

## 十九、最后总结

### 项目在面试中的定位

这个项目适合定位为“实习生水平里比较完整的 Agent 工程化实践项目”。它不是生产级智能运维平台，也不是成熟多智能体系统，但已经覆盖了一个 Agent 项目从工作流、工具、RAG 接入、LLM 约束、页面、历史、报告到评测的完整闭环。

### 适合证明哪些能力

- 理解 LangGraph 的 State、Node、Edge、conditional edge。
- 能把工程问题拆成多工具流程。
- 能把 RAG 作为 Agent 工具接入，而不是只做普通问答。
- 有防胡编意识，能区分项目事实、知识库经验和外部向量资料。
- 有工程化意识，包括配置、日志历史、报告、页面、评测和文档。
- 能诚实区分已实现能力和后续规划。

### 对 AI 实习岗位的价值

它能证明你不只是会调用大模型 API，还能围绕真实工程问题设计 Agent 流程，做工具封装、状态管理、检索增强、Prompt 约束和效果评测。这些能力和 AI 应用开发、Agent 工程、RAG 应用、智能研发助手岗位都相关。

### 和 RAG 项目、LoRA 项目如何组合介绍

可以按“三层能力”组合：

1. RAG 项目：证明你会做知识库构建、embedding、向量库和检索问答。
2. Agent 项目：证明你会把 RAG 和工程工具编排成可控工作流，具备 Agent 应用工程能力。
3. LoRA 项目：证明你了解模型微调和定制化能力。

面试表达可以是：

我的项目组合覆盖了 AI 应用的三个方向：第一个 RAG 项目解决知识库检索，当前 Agent 项目解决多工具排障编排，LoRA 项目解决模型定制。三者放在一起，可以体现我对检索增强、Agent 工作流和模型训练都有实践理解。
