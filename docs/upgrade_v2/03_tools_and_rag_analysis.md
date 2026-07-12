# 工具与 RAG 审计

## 1. 底层工具清单

| 工具/函数 | 文件 | 输入 | 输出 | 真实逻辑与外部依赖 | 校验/异常/超时重试 | V2 建议 |
|---|---|---|---|---|---|---|
| `scan_project_tree` | `src/tools/project_scanner_tool.py` | `root_dir="."` | 文本目录树或错误文本 | 真实递归文件系统；无外部服务 | 路径越界、存在性和目录校验；无统一异常、超时、重试 | 保留，增加深度/数量预算和结构化结果 |
| `search_code_files` | `src/tools/code_search_tool.py` | `keyword`, `root_dir="."` | `path:line: text`，最多 80 条 | 真实遍历文本文件 | 空参数/路径校验、编码处理；无 OSError 统一处理、超时、重试 | 保留，支持 glob/路径/最大文件大小；输出 Evidence |
| `read_text_file` | `src/tools/file_reader_tool.py` | `file_path` | 带行号文本，最多前 200 行 | 真实读文件 | 路径/文件/编码校验；无范围参数、超时、重试 | 保留，增加起止行和结构化错误 |
| `search_knowledge_base` | `src/tools/rag_search_tool.py` | `query`, `kb_dir` | 文件:行号:内容，最多 60 条 | 本地 Markdown/TXT 关键词 OR 检索 | 空查询、路径、编码处理；无排序、阈值、超时/重试 | 保留作稀疏检索，并改为段落级结果 |
| `search_vector_knowledge_base` | `src/tools/vector_rag_tool.py` | `query`, `top_k=3`, `persist_dir=None` | 诊断头、source、score、metadata、片段文本 | 真实 Chroma + 本地 embedding；依赖外部/相邻项目数据 | 多数导入/配置/查询异常转文本；无调用超时/重试 | 保留，但隔离配置诊断与检索结果 |

这些工具没有固定 mock 返回；均调用真实逻辑。但输出和错误均为字符串，且复合节点加入大量固定话术和固定文件，因此整体仍偏演示型。

## 2. 工作流复合“工具节点”

`src/graph/nodes.py` 中的 `scan_project`、`search_imports`、`search_env_config`、`read_source_files`、`retrieve_context` 是复合节点。它们直接调用上述函数，不是注册到 ToolNode 的标准工具。

- `scan_project` 固定读 `src/main.py`、`requirements.txt`、`README.md`。
- `search_imports` 固定读 requirements，默认搜 `import`、`from`、`langgraph`。
- `search_env_config` 固定读 `.env.example` 并搜一组环境变量词。
- `read_source_files` 固定读四个核心文件。
- `retrieve_context` 同时包含真实文件检索与固定排障建议，职责混合。

职责重复主要出现在目录扫描、README/requirements 读取和代码关键词搜索。V2 应保留底层原子工具，把“调查计划”与“工具执行”分开。

## 3. 当前 RAG 调用条件

本地 RAG 的 `KNOWLEDGE_TASKS` 为依赖、环境、启动、日志；其他任务仅在 `missing_entities` 非空时调用。向量 RAG 的集合覆盖依赖、环境、启动、日志、文档、通用，结构解释任务默认跳过。

RAG 是**工作流节点包装的普通 Python 函数**，不是 LLM 自主调用工具。

## 4. 查询生成与改写

- 首轮本地查询：`search_query + user_question + missing_entities + task_type`。
- 首轮向量查询：优先 `search_query`，否则 `user_question`。
- `rewrite_query` 支持查询改写，但使用固定任务词表或缺失实体映射，不使用检索反馈、LLM 或术语扩展模型。
- `query_history` 去重保存改写后的字符串。

## 5. 检索能力矩阵

| 能力 | 当前状态 |
|---|---|
| 元数据过滤 | 未实现；metadata 仅输出展示 |
| 混合检索 | 两类结果都进入上下文，但没有统一排名/融合 |
| 重排 | 未实现 |
| 阈值 | 未实现；向量 top-k 总是接受 |
| 来源 | 本地有路径/行号；向量有 source/metadata |
| 正式引用 | 未实现；最终答案无稳定 citation ID |
| 证据—结论一致性 | 未实现；只有 Prompt 约束 |
| 去重 | 仅按字符串区段去重，非文档/语义去重 |
| 空检索 | 返回说明文本，继续进入判断流程 |
| 错误隔离 | 错误文本可能被当成上下文传给 LLM |

Chroma 的 `similarity_search_with_score` 返回值被标为 `score`，当前没有解释具体后端的分数方向，也未据此过滤；相关性含义需在 V2 实现时确认。

## 6. 结果进入 LLM 的方式

本地结果同时进入 `retrieved_context` 和 `knowledge_context`；向量结果进入 `vector_context` 并从 `source:` 文本解析文件。`generate_answer` 截取若干行后把三类上下文直接拼入 Prompt。Prompt 明确区分项目事实与外部知识，但没有程序化验证，因此当前仍属于“召回结果直接交给 LLM 总结”。

## 7. 结论

RAG 已经接入真实诊断链路，但融合深度有限：它是补充上下文，不是由假设和调查计划驱动的证据采集系统。V2 应优先把结果结构化为 `EvidenceItem`，再做过滤、重排、支持度判断和引用，而不是立即替换现有检索后端。
