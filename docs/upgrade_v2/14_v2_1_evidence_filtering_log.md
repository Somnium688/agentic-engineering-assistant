# V2.1 Evidence 相关性阈值与接纳规则实施日志

> 实施日期：2026-07-12。范围仅限 V2.1 第三个小任务：对统一 Evidence 增加可配置、可解释的确定性接纳规则。

## 1. 完成内容

- 新增 `src/evidence/filtering.py`，集中实现 Evidence 审核，不在 `v2_nodes.py` 堆叠过滤细节。
- 新增 `src/evidence/config.py`，集中保存阈值配置。
- `evaluate_evidence` 在去重和稳定编号后调用过滤模块，再根据 accepted Evidence 判断充分性。
- rejected Evidence 不删除，继续保存在 State 中用于调试。
- 最终回答及其 LLM Prompt 仍只读取 accepted Evidence。
- 两个 RAG 底层检索实现未修改。

## 2. 集中配置

默认配置为：

```python
EvidenceFilterConfig(
    vector_min_relevance=0.5,
    local_kb_min_token_matches=1,
)
```

`0.5` 是本阶段用于建立可测试行为的保守工程默认值，不声称经过大规模语料实验或离线调参验证。调用方可以传入新的不可变配置实例进行测试或后续配置接入，规则内部没有散落阈值常量。

## 3. 分 source_type 接纳规则

### project

- content 必须非空，source 必须有效，且不能标记为工具失败。
- 没有明确文件实体时，延续真实文件读取、代码搜索和项目扫描证据可接纳的现有策略。
- 用户明确询问文件时，项目证据的 source 或合并来源必须命中该文件；普通目录扫描或其他文件证据会以 `explicit_entity_not_matched` 拒绝。

### local_kb

- `relevance=None` 不会导致自动拒绝。
- source 和 content 有效后，使用查询 token 与 source/content 的确定性包含匹配。
- 英文和数字使用长度不少于 2 的 token；中文使用连续文本的双字 token。
- 未达到配置的最少命中数时记录 `query_token_not_matched`。

### vector_kb

- relevance 不低于 `vector_min_relevance` 才接纳。
- 低于阈值或缺少 relevance 时记录 `below_relevance_threshold`。
- 只做最低阈值过滤，不重排、不改变输入顺序。

若去重后的证据同时合并了 local_kb 和 vector_kb 来源，则任一来源通过对应规则即可接纳；例如有效本地关键词命中不会因为合并条目的向量 relevance 较低而被错误拒绝。

## 4. 状态与拒绝原因

过滤后 Evidence 状态为 `accepted` 或 `rejected`；进入审核前仍支持 `unreviewed`。

拒绝原因写入：

```text
metadata.rejection_reasons
```

当前可记录：

- `below_relevance_threshold`
- `empty_content`
- `invalid_source`
- `tool_failed`
- `explicit_entity_not_matched`
- `query_token_not_matched`

同一 Evidence 可以同时保留多个原因。accepted Evidence 的 `rejection_reasons` 为空列表。

## 5. 明确文件与充分性

明确文件实体从 `key_entities` 中提取。过滤时，无关项目证据被拒绝；充分性判断时，只统计 accepted Evidence，并基于主 source 与 `metadata.merged_sources` 检查文件是否真实命中。

因此，用户询问 `config.yaml` 时，即使普通扫描返回了 `README.md` 或 `src/main.py`，也不能让 `context_enough=True`。

## 6. pytest

新增 `tests/test_evidence_filtering.py`，覆盖：

- 高相关向量证据 accepted；
- 低相关向量证据 rejected 并记录原因；
- relevance=None 的本地关键词证据按 token 正常判断；
- 空内容拒绝；
- 明确文件未命中时普通扫描证据不能使 context_enough 为 true；
- rejected Evidence 不进入最终回答 Prompt；
- 修改阈值后行为可测试；
- 合并 local/vector 来源时，任一有效来源可支持接纳。

仅运行本任务及直接相邻证据链路 pytest：

```text
.\.venv\Scripts\python.exe -m pytest -q tests/test_evidence_filtering.py tests/test_evidence_normalization.py tests/test_rag_evidence_adapter.py tests/test_v2_models_and_service.py
28 passed in 0.38s
```

随后运行：

```text
git diff --check
```

检查通过。Git 仅提示 Windows 工作区未来可能进行 LF 到 CRLF 转换，不属于 diff 错误。

## 7. 明确未实施

- 未修改本地关键词 RAG 或 Chroma RAG 底层实现；
- 未做重排；
- 未做混合检索；
- 未做多轮检索；
- 未引入 embedding、LLM 或新模型进行过滤；
- 未修改页面；
- 未继续实施 V2.1 其他任务。
