# V2.1 Evidence 融合与确定性排序实施日志

> 实施日期：2026-07-12。范围仅限 V2.1 第四个小任务：对规范化、去重和过滤后的 Evidence 进行确定性排序与 Prompt top-k 选择。

## 1. 完成内容

- 新增独立模块 `src/evidence/ranking.py`，排序逻辑未堆入 `v2_nodes.py`。
- `evaluate_evidence` 按“规范化去重 → 接纳过滤 → 确定性排序”处理全部 Evidence。
- accepted Evidence 始终排在 unreviewed/rejected 前；rejected Evidence 不删除。
- 排序完成后重新生成 `E1、E2...`，保证引用编号对应最终顺序。
- 最终 Prompt 只选择排序后的 accepted Evidence，默认最多 8 条。
- top-k 只影响 Prompt，不会从 State 删除其余 accepted 或 rejected Evidence。
- 未修改本地关键词 RAG、Chroma RAG 或其他工具底层实现。

## 2. 集中排序配置

排序权重集中定义在 `src/evidence/config.py::EvidenceRankingConfig`：

| 配置 | 默认值 |
|---|---:|
| project 基础分 | 160 |
| local_kb 基础分 | 200 |
| vector_kb 基础分 | 100 |
| user 基础分 | 80 |
| 直接项目文件/代码工具加分 | 160 |
| 明确文件实体命中加分 | 100 |
| relevance 权重 | 40 |
| locator 加分 | 15 |
| 非空 content 加分 | 10 |
| 每个额外共同来源加分 | 20 |
| Prompt top-k | 8 |

直接项目证据工具默认包括 `read_text_file` 和 `search_code_files`。这些权重是本阶段用于建立明确、可测试优先级的工程启发式默认值，不代表经过模型训练或大规模排序实验。

默认组合使直接读取的项目文件/代码证据优先；明确文件命中的项目证据其次；有效 local_kb 通常优先于 vector_kb；普通目录扫描不会获得“直接项目证据”加分。

## 3. 排序因素

每条 Evidence 至少考虑：

- status：`accepted → unreviewed → rejected`；
- source_type 基础优先级；
- 是否来自直接文件读取/代码搜索；
- source 或 merged_sources 是否命中明确文件实体；
- relevance，限制到 0–1 后按权重计分；
- locator 是否存在；
- content 是否非空；
- merged_sources、backends、source_types 所体现的共同来源数量；
- 原始输入下标，作为最终稳定 tie-breaker。

status 排序键独立于 rank score，因此 rejected Evidence 即使分数较高也不会排到 accepted Evidence 前面。

## 4. 可解释信息

排序不会覆盖过滤阶段的 `rejection_reasons`，并向 metadata 增加：

```text
rank_score
rank_factors
cross_source_support_count
```

`rank_factors` 记录 source_type 基础分、直接项目证据标志、明确实体命中、relevance、locator/content 状态和共同来源数量。

## 5. 稳定引用编号

排序键由 status、负 rank score、原始输入下标组成，不使用随机 `evidence_id`。排序结束后统一重建 citation_id，因此：

- 相同输入及配置得到相同排序；
- 分数相同的证据保持原始相对顺序；
- accepted Evidence 位于前部并获得与最终展示顺序一致的 `E1、E2...`；
- rejected Evidence 也保留可追踪编号，但位于 accepted 之后。

## 6. Prompt top-k

`accepted_evidence_for_prompt` 从已排序列表中选择 accepted Evidence。默认 top 8 来自集中配置；可通过 `EvidenceRankingConfig(prompt_top_k=...)` 测试或通过 State 的 `evidence_top_k` 覆盖单次生成限制。

最终 Prompt 和规则降级回答共用该选择结果。State 中的完整 Evidence 列表不截断，rejected Evidence 也继续保留。

## 7. pytest

新增 `tests/test_evidence_ranking.py`，覆盖：

- 直接项目证据优先于弱向量证据；
- 明确文件实体命中优先；
- 高 relevance 向量证据顺序正确；
- 多 backend/source 共同支持获得加分；
- rejected Evidence 保留并排在 accepted 之后；
- 相同输入得到稳定排序和排序后 citation_id；
- Prompt 只使用排序后 accepted top-k；
- 默认及自定义 top-k 行为。

仅运行本任务和直接相邻证据链路 pytest：

```text
.\.venv\Scripts\python.exe -m pytest -q tests/test_evidence_ranking.py tests/test_evidence_filtering.py tests/test_evidence_normalization.py tests/test_rag_evidence_adapter.py tests/test_v2_models_and_service.py
36 passed in 0.40s
```

随后运行：

```text
git diff --check
```

检查通过。Git 仅提示 Windows 工作区未来可能执行 LF 到 CRLF 转换，不属于 diff 错误。

## 8. 明确未实施

- 未修改任何底层检索或工具实现；
- 未引入 LLM、embedding 或 reranker 模型；
- 未做模型重排；
- 未做混合检索；
- 未做多轮检索；
- 未修改页面；
- 未开始 V2.2；
- 未继续实施其他任务。
