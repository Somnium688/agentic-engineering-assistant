# Agentic Engineering Assistant

基于 LangGraph 的工程资料智能排障 Agent。项目面向工程项目排障场景，能够根据用户问题自动判断任务类型，调用项目扫描、源码搜索、文件读取、本地知识库检索等工具，并结合 LLM 生成基于证据的工程分析报告。

当前版本：V1.3.1。V1.3.1 优化 Streamlit 页面布局和历史记录展示体验，将示例问题与历史记录移动到 sidebar，主页面聚焦问题输入和分析结果。

## V1.3.1 Streamlit 页面优化

- 页面使用 wide layout。
- Sidebar 展示：
  - 项目简介
  - 示例问题选择
  - 使用示例问题按钮
  - 最近历史记录
  - 清空历史记录按钮
- 主页面保留：
  - 页面标题
  - 简短能力说明
  - 用户问题输入框
  - 开始分析按钮
  - 分析结果区域
- 历史记录默认展示最近 10 条。
- 历史记录展开后展示用户问题、任务类型、context_enough、missing_entities、matched_files、tool_history、报告文件路径和 final_answer。
- 主页面分析结果展示 Agent 核心状态卡片、最终分析报告、报告保存路径、证据来源和执行轨迹。

V1.3 新增历史记录与分析报告保存能力。每次 Agent 分析完成后，会自动保存 JSONL 历史记录和 Markdown 报告，便于回看、展示和复盘。

## V1.3 历史记录与报告保存

新增目录：

```text
outputs/history/
outputs/reports/
```

新增工具：

```text
src/utils/history_manager.py
```

每次 Agent 运行后自动保存：

- JSONL 历史记录：
  ```text
  outputs/history/agent_history.jsonl
  ```
- Markdown 分析报告：
  ```text
  outputs/reports/report_<timestamp>.md
  ```

保存内容包括：

- timestamp
- user_question
- task_type
- context_enough
- retry_count / max_retry
- missing_entities
- matched_files
- tool_history
- query_history
- knowledge_context 摘要
- vector_context 摘要
- final_answer

命令行运行完成后会输出报告路径：

```bash
python -m src.main
```

Streamlit 页面新增“历史记录”区域：

- 展示最近 10 次分析记录
- 显示时间、任务类型、问题摘要、context_enough
- 可展开查看 final_answer、tool_history、matched_files、missing_entities
- 支持清空历史记录
- 展示当前运行生成的 Markdown 报告文件路径

保存失败不会影响 Agent 主流程，会在命令行或页面中给出友好提示。

V1.2.5 修复 V1.2.4 引入的 regression missing_entities 回归问题，确保明确提到的关键缺失文件会稳定写入 `missing_entities`。

## V1.2.5 Missing Entities 修复

- 稳定识别以下明确文件实体：
  - `docker-compose.yml`
  - `docker-compose.yaml`
  - `Dockerfile`
  - `config.yaml`
  - `config.yml`
  - `settings.yaml`
  - `settings.yml`
- 如果用户明确提到这些文件，但当前项目文件证据没有命中，则写入 `missing_entities`。
- 本地知识库和向量知识库命中相关内容不能替代当前项目文件证据。
- 缺失关键文件时 `context_enough=False` 的逻辑保持不变。

V1.2.4 基于 challenge 评估结果做最小修复，优化模糊启动问题、模糊 API Key 问题、项目关系/执行轨迹解释问题的分类，并强化 Docker/config 缺失场景的上下文不足判断。

## V1.2.4 Challenge 最小修复

- 模糊启动类问题，如“跑不起来”“启动不了”“运行不了”“怎么启动”“怎么运行”，优先归类为项目启动问题。
- 模糊 API Key / 环境变量问题，如“配了 key 但还是报错”，优先归类为环境变量 / API Key 配置问题。
- “第一个 RAG 项目和当前 Agent 项目关系”“工具调用轨迹 / tool_history / matched_files / context_enough”等解释类问题归类为通用工程问题分析。
- 通用工程问题会补充读取 README 和 `src/graph` 核心文件，支持项目关系和执行轨迹解释。
- Docker / docker-compose / Dockerfile 相关问题如果当前项目没有命中对应文件，`context_enough=False`。
- config.yaml / config.yml / settings.yaml 等配置文件问题如果当前项目没有命中文件，`context_enough=False`。

V1.2.3 区分回归测试集和挑战测试集，让评估结果更真实：回归集用于稳定性验证，挑战集用于观察 Agent 在模糊、开放问题上的鲁棒性。

## V1.2.3 回归集与挑战集

测试集：

- `tests/eval_cases.json`：regression cases，保留当前 25 条已知功能用例。
- `tests/challenge_cases.json`：challenge cases，新增 14 条更模糊、更真实、更开放的问题。

运行命令：

```bash
python -m tests.eval_agent --mode regression
python -m tests.eval_agent --mode challenge
python -m tests.eval_agent --mode all
```

默认模式仍是 regression：

```bash
python -m tests.eval_agent
```

报告保存路径：

```text
eval_results/eval_report_regression_latest.json
eval_results/eval_report_challenge_latest.json
eval_results/eval_report_all_latest.json
```

说明：

- regression cases 用于验证已知功能稳定性，目标是高通过率。
- challenge cases 用于发现边界问题，不追求 100% 通过。
- `--mode all` 会分别输出 regression 和 challenge 的 summary，不会把两个通过率混成唯一指标。
- 回归集 100% 通过只说明已知功能稳定，不代表 Agent 泛化能力 100%。

V1.2.2 基于 V1.2 评估报告继续做最小修复，优化依赖安装、环境变量配置、项目启动和文档问答的 `context_enough` 判断边界，同时保持缺失实体严格逻辑。

## V1.2.2 最小修复

- 依赖安装问题：命中 `requirements.txt`、import 相关源码或本地 Python 排障知识库时，可支持初步分析。
- 环境变量 / API Key 配置问题：命中 `.env.example`、README、LLM client、vector RAG 配置工具、config/settings 等配置相关文件时，可支持初步分析。
- 项目启动问题：命中 `src/main.py`、`README.md`、`tests/eval_agent.py`、`requirements.txt` 等入口或运行说明文件时，可支持初步分析。
- 分类边界：`python -m`、`tests.eval_agent`、运行失败、入口排查等启动意图优先归类为项目启动问题；明确 `ModuleNotFoundError` / `No module named` 时依赖安装问题优先。
- 缺失文件防胡编逻辑保持不变：`docker-compose.yml`、`config.yaml`、`Dockerfile` 等缺失关键实体仍强制 `context_enough=False`。

V1.2.1 基于 V1.2 评估报告做最小修复，优化启动类问题中用户点名文件的读取，以及 `VECTOR_RAG_*` 环境变量配置问题的分类和检索。

## V1.2.1 最小修复

- 项目启动问题会额外读取用户问题中明确提到的项目文件，例如 `streamlit_app.py`、`tests/eval_agent.py`。
- `python -m tests.eval_agent` 这类模块路径会映射到 `tests/eval_agent.py`，用于支持启动排查。
- `VECTOR_RAG_CHROMA_DIR`、`VECTOR_RAG_COLLECTION_NAME` 会优先归类为环境变量 / API Key 配置问题。
- 环境变量检索会搜索 `VECTOR_RAG_CHROMA_DIR` 和 `VECTOR_RAG_COLLECTION_NAME`。

V1.2 扩展自动评估体系，将测试集扩展到 25 条，并输出任务分类、上下文判断、缺失实体识别、工具调用、命中文件、答案关键词和向量检索等分项指标。

## V1.2 扩展评估体系

测试集位置：

```text
tests/eval_cases.json
```

当前测试规模：25 条。

覆盖类别：

- 代码结构解释
- 依赖安装问题
- 环境变量 / API Key 配置问题
- 项目启动问题
- README / 文档问答
- requirements 文件读取
- 缺失文件防胡编
- 本地知识库通用排障
- Chroma 向量知识库问题

运行命令：

```bash
python -m tests.eval_agent
```

评估指标：

- `task_type_accuracy`：任务分类准确率。
- `context_enough_accuracy`：上下文充足判断准确率。
- `missing_entities_accuracy`：缺失关键实体识别准确率。
- `tool_history_hit_rate`：预期工具调用命中率。
- `matched_files_hit_rate`：预期文件命中率。
- `answer_keyword_hit_rate`：最终回答关键词命中率。
- `vector_tool_hit_rate`：向量检索工具命中率。
- `overall_pass_rate`：整体 case 通过率。

评估报告保存路径：

```text
eval_results/eval_report_latest.json
eval_results/eval_report_<timestamp>.json
```

示例输出：

```text
PASS case_001_code_structure_core
PASS case_017_vector_wifi_sbx

=== Evaluation Summary ===
Total: 25
Passed: 25
Failed: 0
Pass rate: 100.0%

=== Metrics ===
task_type_accuracy: 100.0%
context_enough_accuracy: 100.0%
missing_entities_accuracy: 100.0%
tool_history_hit_rate: 100.0%
matched_files_hit_rate: 100.0%
answer_keyword_hit_rate: 100.0%
vector_tool_hit_rate: 100.0%
overall_pass_rate: 100.0%
```

V1.1.2 对 V1.1.1 做精修：优化项目启动和文档问答的 `context_enough` 判断，并缓存向量检索中的 embedding / vectorstore，减少自动评估时重复加载模型权重。

## V1.1.2 精修

- 项目启动问题：如果已命中 `src/main.py`、`README.md`、`requirements.txt` 等核心入口/运行说明文件，允许 `context_enough=True`，用于支持初步分析。
- 文档问答：如果命中 `README.md`、`docs/*`、`requirements.txt` 等文档/说明文件，优先判定 `context_enough=True`。
- 缺失文件问题仍保持严格逻辑：如果 `missing_entities` 包含 `docker-compose.yml`、`config.yaml` 等，向量知识库不能把 `context_enough` 改成 True。
- 向量检索工具使用缓存，尽量在同一轮评估中只初始化一次 embedding 模型。
- 优先使用 `langchain_huggingface.HuggingFaceEmbeddings`，不可用时再 fallback 到 `langchain_community.embeddings.HuggingFaceEmbeddings`。

V1.1.1 将第一个 RAG 项目的 Chroma 向量检索工具接入 Agent 主流程，作为 LLM 生成排障报告时的补充证据来源。

## V1.1.1 Agent 接入向量检索

V1.1.1 新增 LangGraph 工具节点：

```text
search_vector_knowledge_base_node
```

调用策略：

- 依赖安装问题
- 环境变量 / API Key 配置问题
- 项目启动问题
- 报错日志分析
- 文档问答
- 通用工程问题分析

代码结构解释类问题默认不调用向量检索，优先读取当前项目源码文件。

LLM 现在会接收三类证据：

1. 当前项目文件证据：来自项目扫描、源码搜索、文件读取。
2. 本地知识库经验：来自 `data/knowledge_base/` 的关键词检索。
3. 向量知识库召回结果：来自第一个 RAG 项目的 Chroma 向量库。

重要边界：

- 向量知识库召回结果是外部资料，只能作为补充参考。
- 向量召回不能替代当前项目文件证据。
- 如果当前项目缺失 `docker-compose.yml`、`config.yaml` 等关键实体，即使向量库有相关内容，也必须继续显示 `missing_entities`，并说明不能直接分析该文件。

测试命令：

```bash
python -m tests.test_vector_rag_tool
python -m tests.eval_agent
```

V1.1.0 新增 Chroma 向量知识库检索工具，为后续接入第一个 RAG 项目的向量检索能力做准备。

## V1.1.0 Chroma 向量知识库工具

新增文件：

- `src/tools/vector_rag_tool.py`
- `tests/test_vector_rag_tool.py`

新增函数：

```python
search_vector_knowledge_base(
    query: str,
    top_k: int = 3,
    persist_dir: str | None = None,
) -> str
```

默认读取第一个 RAG 项目的 Chroma 持久化目录：

```text
../rag_agent_knowledge_assistant/data/chroma
```

如果需要指定其他向量库目录，可以通过 `persist_dir` 传入，或在 `.env` 中配置：

```env
VECTOR_RAG_CHROMA_DIR=../rag_agent_knowledge_assistant/data/chroma
```

工具会按顺序自动检测：

```text
../rag_agent_knowledge_assistant/data/chroma
../rag_agent_knowledge_assistant/chroma_db
../chroma_db
./chroma_db
./data/chroma
```

Chroma collection 诊断：

V1.1.0 的向量检索工具会使用 `chromadb.PersistentClient(path=persist_dir)` 打开向量库目录，并列出所有 collection 及其 `count()`。如果没有显式配置 collection，工具会自动选择第一个 `count() > 0` 的 collection。

如果第一个 RAG 项目构建知识库时使用了特定 collection，可以在 `.env` 中配置：

```env
VECTOR_RAG_COLLECTION_NAME=
```

如果检索结果为空，请先检查工具输出中的 collection 诊断信息：

- 是否发现 collection
- collection 的 `count()` 是否大于 0
- 实际使用的 `collection_name` 是否和第一个 RAG 项目构建知识库时一致

如果所有 collection 都为空，工具会提示：

```text
Chroma 向量库存在，但没有发现非空 collection，请检查第一个 RAG 项目的知识库构建脚本。
```

检索时使用 `similarity_search_with_score(query, k=top_k)`，不设置额外相似度阈值，即使分数不高也返回 top_k 结果，方便调试召回情况。

当前工具使用 `sentence-transformers/all-MiniLM-L6-v2` 作为默认 embedding 模型，并优先使用 `langchain_chroma.Chroma`；如果环境中没有 `langchain_chroma`，会尝试使用 `langchain_community.vectorstores.Chroma`。

Embedding 加载策略与第一个 RAG 项目的 `settings.embedding_model` 思路保持一致：优先从环境变量读取模型配置，默认模型为：

```text
sentence-transformers/all-MiniLM-L6-v2
```

`.env` 可配置：

```env
EMBEDDING_MODEL_NAME=sentence-transformers/all-MiniLM-L6-v2
EMBEDDING_MODEL_LOCAL_PATH=
HF_HUB_OFFLINE=1
TRANSFORMERS_OFFLINE=1
```

工具采用离线优先策略：

- 设置 `HF_HUB_OFFLINE=1`
- 设置 `TRANSFORMERS_OFFLINE=1`
- 使用 `local_files_only=True`
- 如果 `EMBEDDING_MODEL_LOCAL_PATH` 不为空，优先从该本地路径加载

如果本地缓存不存在，会返回友好提示：

```text
未找到本地 embedding 模型缓存，请先在第一个 RAG 项目中确认模型缓存，或配置 EMBEDDING_MODEL_LOCAL_PATH。
```

测试命令：

```bash
python -m tests.test_vector_rag_tool
```

如果输出提示：

```text
未找到 Chroma 向量库，请先运行第一个 RAG 项目的知识库构建脚本。
```

说明当前默认路径下还没有可用的 Chroma 数据库，需要先进入第一个 RAG 项目运行知识库构建脚本。

注意：V1.1.0 只新增向量检索工具和测试脚本，尚未接入现有 LangGraph Agent 工作流，因此不会影响：

```bash
python -m src.main
streamlit run streamlit_app.py
python -m tests.eval_agent
```

## V0.9 工程化整理

V0.9 重点进行项目工程化整理与文档完善，不新增复杂功能。

## 项目背景

在真实工程项目中，排障问题通常不是单一问答，而是需要先判断问题类型，再读取项目结构、依赖文件、源码、README、环境变量说明和历史经验文档。传统 RAG 往往只做一次检索，容易忽略工具调用过程、上下文是否足够、关键文件是否真的存在等问题。

本项目尝试用 LangGraph 构建一个可解释、可追踪、可评估的 Agent 工作流，让 Agent 能够围绕工程问题动态选择工具，并在证据不足时明确说明限制，避免“看起来回答了，但其实没有证据”的情况。

## 核心功能

- 任务分类：识别依赖安装、API Key 配置、项目启动、代码结构解释、报错日志分析、文档问答等任务。
- 动态工具路由：通过 LangGraph 条件边选择不同工具节点。
- 项目结构扫描：读取当前项目目录树。
- 源码搜索：在 `.py`、`.md`、`.txt`、`.env.example` 等文本文件中搜索关键词。
- 文件读取：安全读取当前项目内的文本文件。
- 本地知识库检索：基于关键词检索 `data/knowledge_base/` 下的工程排障笔记。
- 多轮检索：上下文不足时自动 query rewrite，最多重试 2 次。
- 防胡编机制：通过 `key_entities` / `missing_entities` 判断用户点名文件是否真实存在。
- LLM 报告生成：基于工具证据生成结构化工程排障报告。
- Streamlit 页面：可视化展示 Agent 执行轨迹和最终报告。
- 自动评估：9 条回归测试用例，评估 Agent 流程正确性。

## 技术栈

- Python
- LangGraph
- OpenAI-compatible API / DeepSeek
- python-dotenv
- Streamlit
- 本地 Markdown 知识库
- JSON 测试集与自定义评估脚本

## 项目结构

```text
agentic_engineering_assistant/
├── .env.example
├── README.md
├── requirements.txt
├── streamlit_app.py
├── data/
│   └── knowledge_base/
│       ├── agent_project_notes.md
│       ├── python_env_notes.md
│       └── troubleshooting_notes.md
├── docs/
│   ├── interview_notes.md
│   ├── project_summary.md
│   ├── resume_description.md
│   └── version_log.md
├── src/
│   ├── main.py
│   ├── graph/
│   │   ├── nodes.py
│   │   ├── state.py
│   │   └── workflow.py
│   ├── llm/
│   │   └── client.py
│   └── tools/
│       ├── code_search_tool.py
│       ├── file_reader_tool.py
│       ├── project_scanner_tool.py
│       └── rag_search_tool.py
└── tests/
    ├── eval_agent.py
    └── eval_cases.json
```

## LangGraph 工作流

核心流程：

```text
plan_task
  -> route_tools
  -> scan_project / search_imports / search_env_config / read_source_files / retrieve_context
  -> search_knowledge_base
  -> judge_context_enough
  -> analyze_problem
  -> generate_answer
```

当上下文不足且未超过最大重试次数时：

```text
judge_context_enough
  -> rewrite_query
  -> route_tools
  -> 工具节点
```

## Agent 工具调用机制

`plan_task` 根据用户问题得到 `task_type`，然后 `route_tools` 通过条件边选择工具节点：

- 代码结构解释 → `read_source_files`
- 项目启动问题 → `scan_project`
- 依赖安装问题 → `search_imports`
- 环境变量 / API Key 配置问题 → `search_env_config`
- 报错日志分析 / 文档问答 / 通用问题 → `retrieve_context`

工具调用记录会保存在 `tool_history` 中，命中文件保存在 `matched_files` 中，便于调试和页面展示。

## 本地知识库检索机制

V0.7 起新增 `search_knowledge_base`。当前实现为关键词版 RAG：

- 读取 `data/knowledge_base/` 下的 `.md` 和 `.txt` 文件。
- 根据用户问题和 query rewrite 关键词进行匹配。
- 返回命中文件路径、行号和相关片段。

知识库内容只作为经验建议，不代表当前项目事实。LLM Prompt 中会明确区分“当前项目文件证据”和“知识库经验性建议”。

## 多轮检索与 Query Rewrite

当第一次工具检索结果不足时，Agent 会进入 `rewrite_query`：

- 根据任务类型生成新的 `search_query`。
- 记录 `query_history`。
- 增加 `retry_count`。
- 最多重试 `max_retry=2` 次，避免无限循环。

## 防胡编设计

项目使用 `key_entities` 和 `missing_entities` 限制 LLM 的回答边界：

- `key_entities`：从用户问题中提取明确文件名或关键实体，例如 `docker-compose.yml`、`.env`、`requirements.txt`。
- `missing_entities`：用户明确提到但项目证据中没有命中的实体。
- 如果 `missing_entities` 不为空，最终回答必须说明证据不足，不能假装分析不存在的文件。

例如用户问 `docker-compose.yml 为什么启动失败`，但项目中没有该文件，Agent 会明确说明当前项目未找到 `docker-compose.yml`，只能给出通用排查建议。

## LLM 证据化报告生成

`generate_answer` 会优先调用 DeepSeek LLM。Prompt 包含：

- 用户问题
- 任务类型
- 工具调用记录
- 命中文件
- `missing_entities`
- `context_enough`
- `query_history`
- 项目检索上下文
- 知识库检索结果

Prompt 要求模型只基于证据回答，并输出：

1. 问题判断
2. 分析依据
3. 可能原因
4. 建议处理步骤
5. 验证命令或验证方式
6. 证据不足说明

如果没有配置 API Key 或 LLM 调用失败，系统会降级为规则模式。

## 运行方式

安装依赖：

```bash
pip install -r requirements.txt
```

命令行运行：

```bash
python -m src.main
```

Streamlit 页面：

```bash
streamlit run streamlit_app.py
```

自动评估：

```bash
python -m tests.eval_agent
```

## 环境变量配置

复制 `.env.example` 为 `.env`：

```env
DEEPSEEK_API_KEY=your_api_key_here
DEEPSEEK_BASE_URL=https://api.deepseek.com
DEEPSEEK_MODEL=deepseek-chat
```

无 Key 时项目仍可运行，会自动降级为规则模式。

## 自动评估结果

当前测试集：`tests/eval_cases.json`

测试范围：

- 代码结构解释
- 依赖安装问题
- 环境变量 / API Key 配置问题
- 项目启动问题
- docker-compose 缺失文件防胡编
- 知识库通用排障
- requirements 文件读取
- config.yaml 缺失文件防胡编
- README 文档问答

当前结果：

```text
Total: 9
Passed: 9
Failed: 0
Pass rate: 100.0%
```

## 示例问题

```text
请帮我解释这个项目中 state.py、nodes.py、workflow.py、main.py 分别负责什么。
```

```text
运行 python main.py 时报错 ModuleNotFoundError: No module named 'dotenv'，请帮我结合 requirements.txt 和知识库分析原因。
```

```text
运行项目时报错 API key not found，但是我已经创建了 .env 文件，请帮我结合项目文件和知识库分析。
```

```text
请帮我分析这个项目中的 docker-compose.yml 为什么启动失败。
```

## 后续优化方向

- 将关键词版知识库检索替换为 Chroma 向量检索。
- 将工具节点封装为标准 LangChain Tool。
- 为 LLM Prompt 增加模板管理。
- 为 Streamlit 页面增加执行流程图。
- 增加更细粒度的自动评估指标。
- 接入真实工程日志和 CI/CD 配置文件分析。
## Independent Agent Repository Notes

This Agent project can run as an independent Git repository.

To enable Chroma vector retrieval, prepare the first RAG project and build its knowledge base first. By default, this Agent reads the external RAG project's Chroma data through `VECTOR_RAG_CHROMA_DIR`, which points to `../rag_agent_knowledge_assistant_final/data/chroma`.

If the external Chroma database is not available, the Agent can still use project scanning, source code search, file reading, the local knowledge base, and LLM report generation.
