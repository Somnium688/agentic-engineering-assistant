# 架构说明

## 项目定位

Agentic Engineering Assistant 是一个基于 LangGraph 的工程资料智能排障 Agent。它不是单次问答脚本，而是把项目扫描、源码搜索、文件读取、知识库检索、上下文判断和回答生成组织成一个可复盘的工作流。

## 四层架构

### 1. 交互层

交互层由 `streamlit_app.py` 提供。用户在页面中输入工程问题，系统调用 LangGraph 工作流，并在页面上展示最终回答、核心状态、工具调用记录、命中文件、本地知识库检索结果和向量知识库检索结果。

项目也提供命令行入口 `python -m src.main`，适合在终端中快速验证 Agent 主流程。

### 2. 编排层

编排层位于 `src/graph/`。`workflow.py` 负责构建 LangGraph 状态机，`nodes.py` 负责定义任务分类、工具节点、上下文判断、查询改写、分析和最终回答节点，`state.py` 定义节点之间共享的 State。

工作流入口是 `plan_task`。系统会先判断用户问题属于依赖安装、环境变量、启动问题、代码结构、日志分析、文档问答或通用工程问题，再通过条件边选择对应工具节点。工具结果写回 State 后，系统会进入知识库补充、向量知识库补充和 `context_enough` 判断。

### 3. 工具层

工具层位于 `src/tools/`，负责提供事实证据，不直接生成最终结论。

- 项目扫描：`project_scanner_tool.py` 扫描当前项目目录，帮助 Agent 理解目录结构、入口文件和主要模块分布。
- 源码搜索：`code_search_tool.py` 在项目文本文件中搜索关键词，用于定位 import、配置项、README、源码片段和测试入口。
- 文件读取：`file_reader_tool.py` 读取指定文件内容，为回答提供具体代码或文档证据。
- 本地知识库检索：`rag_search_tool.py` 检索 `data/knowledge_base/` 中的经验说明和项目资料，补充排障背景。
- 外部 Chroma 检索：`vector_rag_tool.py` 通过环境变量读取第一个 RAG 项目的 Chroma 持久化目录，把外部向量知识库作为可选增强来源。

### 4. 生成层

生成层由 `src/llm/client.py` 和 `nodes.py` 中的 `generate_answer` 节点组成。`generate_answer` 会基于 State 中已经收集到的项目证据、知识库结果、向量召回结果和分析过程构造提示词，再调用 DeepSeek Chat API。

如果没有配置 `DEEPSEEK_API_KEY`，或者 LLM 调用失败，系统会返回规则模式下的回答，并保留工具调用记录和证据摘要。最终运行结果会通过 `src/utils/history_manager.py` 保存到 `outputs/history/` 和 `outputs/reports/`。

## LangGraph State 核心字段

`EngineeringAssistantState` 是所有节点共享的数据结构，核心字段包括：

- `user_question`：用户输入的问题。
- `task_type`：任务类型，例如依赖安装问题、环境变量问题、代码结构解释等。
- `retrieved_context`：项目扫描、源码搜索、文件读取等工具返回的项目证据。
- `knowledge_context`：本地知识库检索结果。
- `vector_context`：外部 Chroma 向量知识库检索结果。
- `analysis`：Agent 基于当前证据形成的分析过程。
- `final_answer`：最终回答内容。
- `tool_history`：已经调用过的工具节点记录。
- `matched_files`：项目证据或检索结果中命中的文件。
- `vector_matched_files`：外部向量知识库命中的来源文件。
- `key_entities`：从用户问题中抽取出的关键文件或实体。
- `missing_entities`：用户提到但当前证据没有覆盖的关键实体。
- `search_query`：当前检索查询。
- `query_history`：查询改写历史。
- `retry_count` 和 `max_retry`：上下文不足时的重试次数控制。
- `context_enough`：当前证据是否足够进入最终分析和回答。

## 主要工具作用

项目扫描用于获取目录结构和启动相关上下文，适合回答“项目怎么运行”“入口在哪里”“有哪些模块”这类问题。

源码搜索用于根据关键词定位相关文件和行内容，适合排查依赖、环境变量、入口命令、工具调用记录等问题。

文件读取用于读取关键源码或文档，例如 `src/graph/state.py`、`src/graph/nodes.py`、`src/graph/workflow.py`、`src/main.py`、`README.md` 和 `.env.example`。

本地知识库检索用于补充项目说明、工程经验和面试材料。它提供的是背景和经验性建议，不能替代当前项目文件证据。

外部 Chroma 检索用于复用第一个 RAG 项目构建的向量知识库。它是可选增强能力；没有外部 Chroma 时，当前 Agent 仍可依靠项目扫描、源码搜索、文件读取和本地知识库运行基础流程。

## 防胡编机制

项目主要通过 `context_enough` 和 `missing_entities` 降低胡编风险。

`context_enough` 表示当前证据是否足够回答问题。系统会检查是否有有效上下文、是否命中相关文件、是否出现“未找到”“文件不存在”等证据不足标记。若上下文不足，工作流会进入 `rewrite_query`，改写查询后继续检索；达到最大重试次数后，系统仍会在回答中说明证据限制。

`missing_entities` 用于记录用户明确提到但项目证据没有覆盖的关键文件或实体。例如用户问 `docker-compose.yml`，但当前项目中没有该文件，系统会把它记录为缺失实体。最终回答必须说明这些实体没有找到，不能假装已经分析了不存在的文件。

这两个字段的作用是让 Agent 先查证据，再给结论；如果证据不足，就把限制讲清楚，而不是把推测写成项目事实。
