# 面试问答笔记

## 为什么选择 LangGraph？

因为这个项目不是单轮问答，而是有明确状态流转、条件分支和多工具调用。LangGraph 的 StateGraph 很适合表达“先判断任务，再选择工具，再判断上下文是否足够，必要时重试”的 Agent 流程。

## StateGraph 的 State 保存什么？

State 保存 Agent 执行过程中的共享信息，包括：

- 用户问题 `user_question`
- 任务类型 `task_type`
- 项目检索上下文 `retrieved_context`
- 知识库上下文 `knowledge_context`
- 工具调用历史 `tool_history`
- 命中文件 `matched_files`
- 查询历史 `query_history`
- 缺失实体 `missing_entities`
- 上下文是否足够 `context_enough`
- 最终回答 `final_answer`

## add_conditional_edges 起什么作用？

`add_conditional_edges` 用来根据当前 State 动态决定下一步节点。例如 `route_tools` 根据 `task_type` 决定进入 `scan_project`、`search_imports`、`search_env_config` 或 `read_source_files`。`judge_context_enough` 后也通过条件边决定进入分析还是 query rewrite。

## 工具调用是怎么设计的？

工具分成项目证据工具和知识库工具：

- 项目证据工具负责读取当前项目真实文件。
- 知识库工具负责提供经验性建议。

所有工具节点都会把结果写入 State，便于后续判断和页面展示。

## search_code_files、read_text_file、scan_project_tree、search_knowledge_base 分别负责什么？

- `scan_project_tree`：扫描当前项目目录结构。
- `search_code_files`：在项目文本文件中搜索关键词，返回文件路径、行号和命中行。
- `read_text_file`：安全读取项目目录内的指定文本文件。
- `search_knowledge_base`：在本地知识库 Markdown/TXT 文件中做关键词检索。

## 如何判断上下文是否足够？

`judge_context_enough` 会检查：

- 是否有命中文件。
- 检索上下文是否为空。
- 是否出现“未找到”“文件不存在”等失败提示。
- 用户明确提到的关键实体是否都被命中。
- 是否达到最大重试次数。

## missing_entities 如何避免胡编？

如果用户提到 `docker-compose.yml`，但项目中没有该文件，系统会把它记录到 `missing_entities`。后续 Prompt 会要求 LLM 必须说明该文件未找到，不能假装分析了它的内容。

## query rewrite 为什么需要？

第一次检索可能关键词不准确。query rewrite 会根据任务类型生成更合适的关键词，比如依赖问题会补充 `requirements`、`import`、`ModuleNotFoundError`，环境变量问题会补充 `.env`、`API_KEY`、`load_dotenv`。

## LLM Prompt 如何约束只基于证据回答？

Prompt 会明确提供：

- 当前项目文件证据
- 知识库经验建议
- 命中文件
- 缺失实体
- 上下文是否足够

同时要求模型不能编造不存在的文件、日志或配置。如果 `missing_entities` 不为空，必须输出证据不足说明。

## 自动评估脚本测了什么？

评估脚本检查流程正确性，而不是大模型文案是否完美。它检查：

- 任务类型是否正确
- 上下文是否足够
- 缺失实体是否正确
- 工具调用是否合理
- 命中文件是否符合预期
- 最终回答是否包含关键字

## 这个项目和第一个 RAG 项目有什么关系？

第一个 RAG 项目侧重知识库构建和向量检索。本项目先用关键词版本地知识库检索实现 Agent 工具能力，后续可以把 `search_knowledge_base` 替换为第一个项目中的 Chroma 向量检索模块，实现更完整的 RAG Agent。
