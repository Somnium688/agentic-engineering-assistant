# V2.1 RAG Evidence 统一实施日志

> 实施日期：2026-07-12。范围仅限 V2.1 第一个小任务：统一本地关键词 RAG 与 Chroma 向量 RAG 的有效结果格式。

## 1. 完成内容

- 保留 `search_knowledge_base` 与 `search_vector_knowledge_base` 两个底层实现及原字符串返回格式，未替换检索后端。
- 新增 `src/retrieval/evidence_adapter.py`，将两类 RAG 的成功命中转换为已有 `EvidenceItem`。
- V2 调查执行节点改为调用统一适配器；原有 `knowledge_context`、`vector_context` 字符串仍继续写入，保持兼容。
- 本地关键词结果按单条命中转换，不再把整段检索输出包装为一条证据。
- Chroma 结果按召回文档转换，保留文档 metadata 和原始 score。

## 2. 统一字段约定

| 字段 | 本地关键词 RAG | Chroma 向量 RAG |
|---|---|---|
| `source` | 知识库文件相对路径 | metadata/原结果中的文档来源 |
| `locator` | `line:<行号>` | 优先使用 `locator`、`page`、`page_number`、`chunk_id`、`start_index`；没有则为 `None` |
| `content` | 单条命中行内容 | 单个召回文档片段 |
| `relevance` | `None`，底层关键词实现没有可信分数 | `1 / (1 + max(distance, 0))`，只统一到 0–1 表示，未据此过滤或排序 |
| `metadata` | `backend=keyword`、原始行号及执行步骤信息 | 原文档 metadata、`backend=chroma`、`raw_score`、score 语义及执行步骤信息 |

Chroma 的原始 `similarity_search_with_score` 值按 distance 处理，保存在 `metadata.raw_score`；映射后的 relevance 只用于统一表达，未改变召回顺序。

## 3. 正常、空结果与错误

- `success`：只有解析出的有效 RAG 命中会生成 `EvidenceItem`。
- `empty`：保留为空 ToolResult，不生成 Evidence。
- `failed`：保留结构化 `ErrorInfo` 并进入 State errors，不生成 Evidence。
- `skipped`：重复调用跳过，不生成 Evidence。

这避免了“未找到”“检索失败”或诊断文本被当成有效证据。

## 4. pytest

新增 `tests/test_rag_evidence_adapter.py`，覆盖：

- 本地关键词多条命中的字段转换；
- Chroma source、locator、content、relevance、metadata 转换；
- empty、failed、skipped 均不生成 Evidence。

仅运行相关测试：

```text
.\.venv\Scripts\python.exe -m pytest -q tests/test_rag_evidence_adapter.py tests/test_tool_executor.py tests/test_v2_models_and_service.py
17 passed in 4.69s
```

同时执行 `git diff --check`，通过。

## 5. 明确未实施

- 未做 metadata filter、阈值过滤或重排；
- 未做多轮检索或查询改写；
- 未修改页面；
- 未继续实施 V2.1 其他任务；
- 未运行全量 regression/challenge，仅运行本任务直接相关 pytest。
